"""The subscriber of Annotation, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``HANDLERS`` to its handler, first when the record
joins the outbox and again when it arrives (pacha.shared_kernel.bus).

The handlers of this file derive nine kinds of rows from records:

- The rows of a partition: the lock, the batches, their memberships and held fields, and the
  removal that ends a lock (UC-06).
- A coordinator's cancellation, deletion, freeing or change of batches, and the discard of their
  answers, which count only when their records arrive as the earliest act on the batches,
  through pacha.annotation.batch_records (UC-06 V2, V6, V8, V9, V10; D-370).
- The assignment that a take or a coordinator issues, and its changes, a batch's release, and
  the answers, doubts, behaviour spans and not-public marks of an annotator's work, through
  pacha.annotation.answer_records (UC-01, UC-02, UC-07).
- The organisation's settings of the version that arrived last (UC-07 V7).
- The first consensus rule, the default observation fields, their dependencies and the starting
  values of their lists for an organisation, from its founding record (D-1098).
- The catalogue of individuals: each individual with its photos, each characteristic of a
  species' list, and each merge of two individuals, whose arrival judges the fields that name
  either one again (UC-49), through the handlers of pacha.annotation.catalogue.
- The sequences in repair and the withdrawn sequences, from Media's records of media and
  sequences (D-301, D-302), through the handlers of pacha.annotation.media_records.
- A coordinator's erasure of a message's text, through the handler of
  pacha.annotation.conversation_records (UC-45 V7).
- The state of each field of a sequence, which the consensus rule derives again after an answer,
  a flag, a rule version or the field's own record, through
  pacha.annotation.consensus.field_states (D-235, D-694).
- The fields whose answers a coordinator showed on purpose, and the answers that this closes or
  marks not blind, through pacha.annotation.shown_records (UC-52, UC-09 V3; D-744, D-1018).

Each handler writes with ``INSERT OR IGNORE`` or ``INSERT OR REPLACE`` on an identifier that the
record gives. Each handler therefore leaves the same rows after a second handing (C52 of
D-1079).

No handler relies on the order of two records of one act. Records made in one millisecond have
different identifiers, but the order of those identifiers within the millisecond is random
(D-1091).
"""

# pylint: disable=too-many-lines  # Every reaction of the module shares these helpers.

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from functools import partial
from types import MappingProxyType
from typing import Final, Self

from pacha.annotation.adapters import ExpertsInForceView
from pacha.annotation.answer_records import (
    ANSWER,
    ANSWER_TABLES,
    BEHAVIOUR_SPAN,
    MESSAGE,
    NOT_PUBLIC_MARK,
    AnswerHandler,
    AssignmentRecordHandler,
    MessageHandler,
    NotPublicMarkHandler,
)
from pacha.annotation.arrival_roles import RolesHeld
from pacha.annotation.batch_records import (
    CANCELLATION,
    DISCARD,
    FREEING,
    BatchRecordHandler,
    Coverage,
    FreeingHandler,
    discarded_fields,
    ends_a_batch,
    refresh_sequences,
    withheld_by_act,
)
from pacha.annotation.batch_recount import AskedFieldRows, CompleteSequences
from pacha.annotation.batch_versions import BatchVersion, BatchVersionRows
from pacha.annotation.box_records import (
    BOUNDING_BOX,
    FIELD_OF_A_SEQUENCE,
    TRACK,
    TRACK_ROWS,
    BoundingBoxHandler,
    FieldOfASequenceHandler,
    TrackHandler,
    handle_track_removal,
    handle_work_removal,
)
from pacha.annotation.calibration_records import (
    CALIBRATION_TABLES,
    AuditFlagsHandler,
    AuditHandler,
    CalibrationHandler,
    CalibrationPreparedHandler,
    calibrated_fields,
)
from pacha.annotation.catalogue import (
    CATALOGUE_TABLES,
    CHARACTERISTIC,
    INDIVIDUAL,
    MERGE,
    REFERENCE_PHOTO,
    CharacteristicHandler,
    IndividualHandler,
    MergeHandler,
    ReferencePhotoHandler,
    handle_photo_removal,
)
from pacha.annotation.closing_records import (
    HAND_BACK,
    REASSIGNED_KEY,
    REASSIGNMENT,
    CancellationRecordHandler,
    DiscardRecordHandler,
    HandBackHandler,
    ReassignmentHandler,
    ReassignmentJudge,
    ReplacementTie,
)
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.field_states import (
    ExpertsLeft,
    FieldJudge,
    RoleAtArrival,
    RoleOfLateAnswers,
    TouchedFields,
    answered_field,
    ended_fields,
    field_of_the_version,
    fields_of_the_setting,
    flagged_field,
    recorded_field,
    ruled_fields,
    versioned_fields,
)
from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.consensus.species_list import (
    fields_answered_in_group,
    fields_answered_with_taxon,
    fields_final_at_removed_value,
)
from pacha.annotation.conversation_records import (
    CONVERSATION_TABLES,
    MESSAGE_ERASURE,
    MessageErasureHandler,
)
from pacha.annotation.defaults import (
    DEFAULT_FIELDS,
    DEFAULT_RULE,
    FIRST_RULE_NUMBER,
    RULE_PARAMETERS,
    DefaultField,
    DefaultValue,
    FieldRole,
)
from pacha.annotation.domain import (
    ASSIGNMENT_KIND,
    BatchAssignment,
    BatchPeople,
    ConsensusRule,
    OrganisationSettings,
    PartitionLock,
    RemovalRecord,
    TaxonomicGroup,
    ThreatCategoryProposal,
    scope_from_json,
)
from pacha.annotation.escalation_records import (
    ESCALATION,
    ESCALATION_CHANGE,
    GIVE_BACK,
    EscalationHandler,
    GiveBackHandler,
    NoFirstVersion,
)
from pacha.annotation.experts_check import CHECK_TABLES
from pacha.annotation.experts_check_records import (
    FOLLOW_UPS,
    PERSON,
    PERSON_REMOVAL,
    ROLE_GRANT,
    CheckFollower,
    ExpertsChangeHandler,
)
from pacha.annotation.field_records import (
    FIELD_CONSENSUS_SETTING,
    FIELD_TABLES,
    FIELD_VALUE,
    NUMBER_FIELD_SETTING,
    OBSERVATION_FIELD,
    SPECIES,
    SPECIES_CONSENSUS_SETTING,
    FieldRows,
    FieldValueHandler,
    ObservationFieldHandler,
    SettingHandler,
)
from pacha.annotation.late_answers import (
    LATE_ACTS_DECISION,
    LateActsDecisionHandler,
    decided_answers,
    decided_fields,
    leave_out_of_take,
    taken_answers,
    taken_fields,
)
from pacha.annotation.media_records import (
    CARD_MEDIUM,
    MEDIA_TABLES,
    SEQUENCE,
    MediumRepairHandler,
    SequenceWithdrawalHandler,
    withdraw_from_batches,
)
from pacha.annotation.merges import merged_fields
from pacha.annotation.ports import BatchLimits, ExchangesOfRecords, ModelReads, RolesOnArrival
from pacha.annotation.proposal_records import PROPOSAL, ProposalHandler, proposed_field
from pacha.annotation.queue_records import (
    PRIORITISED_SET,
    REVIEW_QUEUE_ENTRY,
    PrioritisedSetHandler,
    ReviewQueueEntryHandler,
)
from pacha.annotation.rule_records import RULE_SETTING_TABLES, ConsensusRuleHandler
from pacha.annotation.sequence_fields import field_counted_on
from pacha.annotation.shown_records import (
    SHOWN_FIELD,
    SHOWN_TABLES,
    ShownFieldHandler,
    set_locks_of_the_assignment,
)
from pacha.annotation.value_records import TaxonomicGroupHandler, ThreatCategoryProposalHandler
from pacha.annotation.voted_spans import VotedSpanHandler
from pacha.shared_kernel.bus import (
    EVERY_ROW,
    DerivedRows,
    HandlerFactory,
    RecordHandler,
    Subscriber,
)
from pacha.shared_kernel.coordinators import CoordinatorsInForce, CoordinatorsInForceView
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BatchKind,
    BatchState,
    FieldReaders,
    Role,
)
from pacha.shared_kernel.files import Module, OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PartitionLockId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.review_waits import ENTRY_WAITS_FOR_AN_EXPERT
from pacha.shared_kernel.values import ArrivalKey, Interval
from pacha.shared_kernel.views import PeopleView

# The statements that delete one batch, each over the batch's identifier as its only parameter.
_FORGET_BATCH: Final = (
    'DELETE FROM annotation_batch_asked_fields WHERE "annotation_batch" = ?',
    'DELETE FROM batch_membership WHERE "batch" = ?',
    'DELETE FROM held_field WHERE "review_batch" = ?',
    "DELETE FROM annotation_batch WHERE id = ?",
    "DELETE FROM review_batch WHERE id = ?",
    "DELETE FROM batch WHERE id = ?",
)


def find_field_of_a_sequence(
    connection: sqlite3.Connection, sequence: SequenceId, field: ObservationFieldId
) -> FieldOfASequenceId | None:
    """Find the row of one field of one sequence, which a doubtful field names.

    A field answered for each animal has a row for each track, and a doubt names the sequence and
    the field only, so the row that arrived first stands for the field. Of the rows with one stamp,
    the row without a track comes first, then the lowest identifier. A row whose record waits is on
    its author's computer alone, so it never holds the doubt (D-370). Every computer that handled
    the same records therefore picks the same row (C52 of D-1079). A match changes no pick: the row
    of a joined track still stands for the field, and an arrival that a match lent to a row is not
    that row's own. A batch split after the match therefore names the row that the first batch
    named, also once the tracks part.

    Args:
        connection: The connection to Annotation's own file.
        sequence: The sequence.
        field: The observation field.

    Returns:
        The identifier of the row, or None when the field has no arrived row.
    """
    row = connection.execute(
        'SELECT id FROM field_of_a_sequence WHERE "sequence" = ? AND "field" = ?'
        " AND arrived_at IS NOT NULL AND arrived_by_match IS NULL"
        " ORDER BY arrived_at, track IS NOT NULL, id LIMIT 1",
        (str(sequence), str(field)),
    ).fetchone()
    return None if row is None else FieldOfASequenceId(uuid.UUID(str(row[0])))


def _uuid(body: Mapping[str, object], name: str) -> uuid.UUID:
    return uuid.UUID(str(body[name]))


def _text(body: Mapping[str, object], name: str) -> str:
    return str(body[name])


def _json(value: object) -> str:
    # The column keeps a value in the form that to_column writes: sorted keys, no spaces.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class PartitionLockHandler:
    """Derives the lock rows from the records of type PartitionLock (UC-06 main.2, D-535).

    Two locks collide when they are of one kind, belong to two coordinators and share a sequence.
    The one whose record arrived first holds, and the later one never gets a row, so every
    computer that replays the records in arrival order keeps the same lock (D-370, D-694).

    A lock that lapsed blocks no lock whose record was made 10 minutes or more after its own
    (D-904, UC-06 E6). The marks that keep a lock alive live in the cloud store, and no replay
    can read them. The handler therefore counts the lapse from the times of the two records,
    which every computer holds alike.

    A lock row stays provisional, with no arrival, until its record arrives. A provisional row
    never decides a collision, because the record that arrived first holds whatever any
    computer showed in the meantime.

    A lock that loses on arrival takes with it the rows of the removals that name it. A removal
    that waited wrote its row while the lock still showed, and no replay of the arrived records
    writes that row for a lock that never held.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep or drop the lock row of one record.

        Args:
            record: The lock's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """
        lock = PartitionLock(
            PartitionLockId(record.identifier),
            record.author,
            scope_from_json(record.body["scope"]),
            frozenset(SequenceId(uuid.UUID(str(text))) for text in _list(record.body["sequences"])),
            record.time,
            arrival=arrival,
        )
        if record.verdict is Verdict.NOT_COUNTED:
            self._drop(lock.id)
            return
        arrived_rivals = [
            rival.arrival for rival in self._rivals(lock) if rival.arrival is not None
        ]
        if arrival is None:
            # A waiting record changes nothing that arrival decided already, and a lock that
            # an arrived rival holds never shows a row.
            if not arrived_rivals:
                self._connection.execute(
                    "INSERT OR IGNORE INTO partition_lock (id, holder, scope) VALUES (?, ?, ?)",
                    (str(lock.id), str(lock.holder), lock.column()),
                )
        elif any(earlier < arrival for earlier in arrived_rivals):
            self._drop(lock.id)
        else:
            self._connection.execute(
                "INSERT OR REPLACE INTO partition_lock (id, holder, scope) VALUES (?, ?, ?)",
                (str(lock.id), str(lock.holder), lock.column()),
            )

    def _rivals(self, lock: PartitionLock) -> list[PartitionLock]:
        rows = self._connection.execute(
            "SELECT id, holder, scope FROM partition_lock WHERE holder != ? AND id != ?",
            (str(lock.holder), str(lock.id)),
        ).fetchall()
        rivals = [PartitionLock.from_row(*map(str, row)) for row in rows]
        # A rival lapsed for this lock when the lock's record was made 10 minutes or more after
        # the rival's own. The rival's record is the only answer of its computer that the
        # records show (D-904).
        return [
            rival
            for rival in rivals
            if lock.blocks(rival.holder, rival.scope.kind, rival.sequences)
            and rival.holds_at(lock.made_at, None)
        ]

    def _drop(self, lock: PartitionLockId) -> None:
        self._connection.execute("DELETE FROM partition_lock WHERE id = ?", (str(lock),))
        # The lock handler deletes the removal rows, not the removal handler, because a removal
        # that arrives a second time after it ended its lock must keep its row (C52 of D-1079).
        self._connection.execute("DELETE FROM removal_record WHERE removed = ?", (str(lock),))


def _list(value: object) -> list[object]:
    if not isinstance(value, list):
        message = f"a record body holds a list here, not {value!r}"
        raise TypeError(message)
    return value


class RemovalHandler:
    """Ends the lock that a removal record names, and keeps the removal (D-228, D-265).

    Only the lock's holder ends it: a removal written by another person removes nothing. The
    handler expects a lock's record before the removal that ends it, as arrival order gives them.

    A removal that only waits ends the lock for its author at once: its row hides the lock from
    every read of the module. The lock's own row stays until the removal arrives, because a
    waiting record never changes what an arrival judges (D-370, D-488). Otherwise the author's
    file would keep a later lock that every other computer drops, since on those computers the
    lock still holds until the removal arrives.

    A removal that names an act removes a reference photo, and the catalogue's rules judge it
    (pacha.annotation.catalogue). A removal that names the type it removes ends an annotator's
    box, answer or span, or a track that she drew (pacha.annotation.box_records).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._own = own
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the removal's row, and delete the removed lock's row once the removal arrives.

        Args:
            record: The removal's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if "act" in record.body:
            # Only the removal of a reference photo names an act, and no lock is ever one.
            handle_photo_removal(self._connection, record)
            return
        if handle_track_removal(self._own, record, arrival) or handle_work_removal(
            self._own, record, arrival
        ):
            # Only the removal of an annotator's box, answer, span or track names what it
            # removes.
            return
        if record.verdict is Verdict.NOT_COUNTED:
            # A removal that does not count ends nothing, so the standing that it showed while
            # it waited goes, and the lock holds again.
            self._connection.execute(
                "DELETE FROM removal_record WHERE id = ?", (str(record.identifier),)
            )
            return
        removed = _text(record.body, "removed")
        holder = str(record.author)
        if arrival is None:
            found = self._connection.execute(
                "SELECT 1 FROM partition_lock WHERE id = ? AND holder = ?", (removed, holder)
            ).fetchone()
            ended = found is not None
        else:
            deleted = self._connection.execute(
                "DELETE FROM partition_lock WHERE id = ? AND holder = ?", (removed, holder)
            )
            ended = deleted.rowcount > 0
        # The row records only a removal that ended a lock of its author's, so a forged removal
        # and a second handing of a real one leave no trace.
        if ended:
            self._connection.execute(
                "INSERT OR IGNORE INTO removal_record (id, removed) VALUES (?, ?)",
                (str(record.identifier), removed),
            )


class _BatchRows:
    """Writes the rows that every batch has, whatever its kind."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def insert(self, record: Record, *, coordinators_only: bool) -> None:
        """Insert the batch's row from its record, open and on offer, if it has none yet."""
        body = record.body
        survey = body["survey"]
        self._connection.execute(
            "INSERT OR IGNORE INTO batch (id, code, cancel_reason, deleted_at, difficulty_override,"
            " computed_difficulty, completed_at, state, on_offer, coordinators_only, survey,"
            " partition_lock)"
            " VALUES (?, ?, NULL, NULL, NULL, ?, NULL, ?, 1, ?, ?, ?)",
            (
                str(record.identifier),
                _text(body, "code"),
                _text(body, "computed_difficulty"),
                BatchState.OPEN.value,
                int(coordinators_only),
                None if survey is None else str(survey),
                # The lock tells apart the batches of two acceptances in one millisecond (D-1114).
                _text(body, "lock"),
            ),
        )

    def forget(self, batch: RecordId) -> None:
        """Delete every row of a batch whose record does not count."""
        for statement in _FORGET_BATCH:
            self._connection.execute(statement, (str(batch),))


class AnnotationBatchHandler:
    """Derives an annotation batch, with the fields it asks, from its records (UC-06 main.4).

    The batch's first record creates it. A later record supersedes the batch's last one and sets
    its hold off the offer, as a release does (UC-07 V9, D-265). A release has no arrival rule,
    so it shows at once on its author's computer. The batch keeps every later version, and its
    row shows the last counted one; a lost release holds the batch off again only when no
    counted version came after the hold it released (``pacha.annotation.batch_versions``).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._rows = _BatchRows(own.connection)
        self._versions = BatchVersionRows(own.connection)
        self._endings = BatchRecordHandler(own)
        self._fields = FieldRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Insert the batch's rows, or forget the batch when its record does not count.

        Args:
            record: The batch's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if ends_a_batch(record):
            self._endings.handle(record, arrival)
            return
        if record.superseded_record is not None:
            self._apply_version(record, record.superseded_record)
            return
        # A batch that a change made shows only once the act that ended the batches it came from
        # arrived as the earliest, and it stands or falls with that act (UC-06 V9.4).
        if record.verdict is Verdict.NOT_COUNTED or withheld_by_act(
            self._connection, record, arrival
        ):
            self._rows.forget(record.identifier)
            return
        fields = [uuid.UUID(str(text)) for text in _list(record.body["asked_fields"])]
        self._rows.insert(record, coordinators_only=self._asks_coordinators_only(fields))
        batch = BatchId(record.identifier)
        # The batch keeps the fields that its record names, and the rows of the fields that it
        # asks follow from them and from the versions of those fields that arrived, so a
        # retirement, a deletion or a change of dependencies that arrived first leaves the same
        # rows as one that arrives later (UC-43 Update step 4 and Delete step 2, D-805, D-904,
        # C52 of D-1079). Only an open batch follows them: once it is cancelled or deleted it
        # keeps the fields that its answers were given to, so a second handing of its record
        # changes no row.
        self._connection.execute(
            "INSERT OR IGNORE INTO annotation_batch"
            " (id, blind, held_off_offer, priority, sequences, recorded_fields, arrived,"
            " cut_from) VALUES (?, ?, 0, NULL, '[]', ?, 0, ?)",
            (
                str(batch),
                int(bool(record.body["blind"])),
                to_column(frozenset(fields)),
                record.body.get("cut_from"),
            ),
        )
        # The batch frees no sequence while its record waits, since that record is on its
        # author's computer alone and every other computer frees the sequences at its arrival
        # (D-370, C52 of D-1079).
        if arrival is not None:
            self._connection.execute(
                "UPDATE annotation_batch SET arrived = 1 WHERE id = ?", (str(batch),)
            )
        AskedFieldRows(self._connection, self._fields.history).follow_batch(batch)
        refresh_sequences(self._connection, record.identifier)
        CompleteSequences(self._connection).judge_batch(batch, arrival)

    def _apply_version(self, record: Record, superseded: RecordId) -> None:
        # The row follows from every version that the file keeps, never from the last one
        # handed, because the bus hands a waiting version again after each catch-up and two
        # computers receive the versions in different orders (D-694, C52 of D-1079).
        version = BatchVersion(
            record=record.identifier,
            supersedes=superseded,
            held_off_offer=bool(record.body["held_off_offer"]),
            counts=record.verdict is not Verdict.NOT_COUNTED,
        )
        self._versions.keep(BatchId(_uuid(record.body, "batch")), version)

    def _asks_coordinators_only(self, fields: list[uuid.UUID]) -> bool:
        # A field kept to the coordinators puts the batch on the coordinators' offer only
        # (D-1021). A field with no row here counts as open to every member.
        return any(
            self._connection.execute(
                "SELECT 1 FROM observation_field WHERE readers = ? AND id = ?",
                (FieldReaders.COORDINATORS_ONLY.value, str(field)),
            ).fetchone()
            is not None
            for field in fields
        )


def refresh_coordinators_only(connection: sqlite3.Connection, batch: RecordId) -> None:
    """Offer a review batch to coordinators only when a field it holds is kept to them.

    The rule of D-1021 reads the batch's held fields, so each handler that adds, ends or removes a
    held field, or the batch itself, calls this after its write. The result then does not depend
    on which of the batch's records the bus hands over first. A holding whose period ended holds
    nothing, so it does not count. A batch with no row in ``review_batch`` keeps its flag, since
    an annotation batch reads its asked fields instead.

    Args:
        connection: The connection to Annotation's own file.
        batch: The review batch's identifier.
    """
    connection.execute(
        "UPDATE batch SET coordinators_only = EXISTS ("
        " SELECT 1 FROM held_field h"
        " JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence"
        " JOIN observation_field o ON o.id = f.field"
        " WHERE h.review_batch = batch.id AND h.held = 1 AND o.readers = ?)"
        " WHERE id = ? AND id IN (SELECT id FROM review_batch)",
        (FieldReaders.COORDINATORS_ONLY.value, str(batch)),
    )


class BatchMembershipHandler:
    """Derives the membership of one sequence in one annotation batch (UC-06 main.4)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Insert the membership, or delete it when its record does not count.

        Args:
            record: The membership's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = record.body
        batch = RecordId(_uuid(body, "batch"))
        if record.verdict is Verdict.NOT_COUNTED or withheld_by_act(
            self._connection, record, arrival
        ):
            self._connection.execute(
                "DELETE FROM batch_membership WHERE id = ?", (str(record.identifier),)
            )
        else:
            rank = body["rank"]
            self._connection.execute(
                "INSERT OR IGNORE INTO batch_membership"
                " (id, rank, period, held, freed_because, sequence, batch, freeing, arrived)"
                " VALUES (?, ?, ?, 1, NULL, ?, ?, NULL, 0)",
                (
                    str(record.identifier),
                    None if rank is None else int(str(rank)),
                    _json(body["period"]),
                    _text(body, "sequence"),
                    str(batch),
                ),
            )
            # A stay whose record waits is on its author's computer alone, so no rule frees its
            # sequence before the record arrives (D-370, C52 of D-1079).
            if arrival is not None:
                self._connection.execute(
                    "UPDATE batch_membership SET arrived = 1 WHERE id = ?",
                    (str(record.identifier),),
                )
            # A batch never holds a withdrawn sequence, even when its membership arrives after
            # the withdrawal (D-537).
            withdraw_from_batches(self._connection, SequenceId(_uuid(body, "sequence")))
            # A sequence that is complete already, such as one whose last unanswered field
            # ended before the membership arrived, leaves the batch as it enters, in whichever
            # order the file's records come (UC-43 Update step 4, D-904, C52 of D-1079).
            CompleteSequences(self._connection).judge_sequences(
                [SequenceId(_uuid(body, "sequence"))], arrival
            )
        refresh_sequences(self._connection, batch)


class ReviewBatchHandler:
    """Derives a review batch from its record (UC-06 V5, D-503)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._rows = _BatchRows(own.connection)
        self._endings = BatchRecordHandler(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Insert the batch's rows, or forget the batch when its record does not count.

        Args:
            record: The batch's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if ends_a_batch(record):
            self._endings.handle(record, arrival)
            return
        if record.verdict is Verdict.NOT_COUNTED or withheld_by_act(
            self._connection, record, arrival
        ):
            self._rows.forget(record.identifier)
            return
        # The batch starts open to the experts' offer. Its held fields decide whether a field
        # kept to coordinators puts it on their offer only (D-1021), and a held field may reach
        # the file before the batch's record does, so the flag is read after this write.
        self._rows.insert(record, coordinators_only=False)
        self._connection.execute(
            "INSERT OR IGNORE INTO review_batch (id, is_experts_check, cut_by) VALUES (?, ?, ?)",
            (
                str(record.identifier),
                int(bool(record.body["is_experts_check"])),
                record.body["cut_by"],
            ),
        )
        refresh_coordinators_only(self._connection, record.identifier)


class HeldFieldHandler:
    """Derives the holding of one doubtful field by one review batch (UC-06 V5).

    A later version of a holding supersedes the first record and ends the period, so the review
    batch stops holding the field and the field leaves the batch (UC-19 main.2).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Insert the held field, or delete it when its record does not count.

        A holding whose record arrives before every row of its field gets no row in the file on
        any computer, because its link to the field of a sequence has nothing to name. A replay
        gives none either, since the replay clears the fields too and hands every record in the
        order of arrival (D-1091).

        The coordinator's computer picks the row while her record waits, and the arrival of the
        record picks it again. Two files may share one stamp, so a row that arrived in between can
        come before the first pick, and the other computers pick at the arrival alone (QA-4).

        Args:
            record: The holding's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = record.body
        batch = RecordId(_uuid(body, "review_batch"))
        if record.superseded_record is not None:
            self._end(record, arrival, batch)
            return
        if record.verdict is Verdict.NOT_COUNTED or withheld_by_act(
            self._connection, record, arrival
        ):
            self._connection.execute(
                "DELETE FROM held_field WHERE id = ?", (str(record.identifier),)
            )
            refresh_coordinators_only(self._connection, batch)
            return
        held = self._field_held(body)
        if held is None:
            return
        self._connection.execute(
            "INSERT INTO held_field"
            " (id, period, held, review_batch, field_of_a_sequence, named_field)"
            " VALUES (?, ?, 1, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET"
            " field_of_a_sequence = excluded.field_of_a_sequence,"
            " named_field = excluded.named_field",
            (str(record.identifier), _json(body["period"]), str(batch), *map(to_column, held)),
        )
        # A review batch never holds a field of a withdrawn sequence either (D-537).
        withdraw_from_batches(self._connection, SequenceId(_uuid(body, "sequence")))
        refresh_coordinators_only(self._connection, batch)

    def _end(self, record: Record, arrival: ArrivalKey | None, batch: RecordId) -> None:
        # The version holds the whole holding with its period ended, so it writes the row itself
        # when it arrives before the first record. The first record's insert then picks the
        # field's row again and leaves the period and the end as the version wrote them, in any
        # arrival order (C52 of D-1079).
        body = record.body
        if record.verdict is Verdict.NOT_COUNTED:
            # The author's computer ended the holding while the version waited, so a version that
            # does not count returns the holding as its first record gave it, as on a computer
            # that received the refused version first (D-370). Only the row that this version
            # ended returns, since another version may have ended it.
            period = body["period"]
            if isinstance(period, dict):
                self._connection.execute(
                    "UPDATE held_field SET period = ?, held = 1, passed_by = NULL"
                    " WHERE id = ? AND json_remove(period, '$.waiting') = ?",
                    (
                        _json({**period, "end": None}),
                        str(record.superseded_record),
                        _json(period),
                    ),
                )
                refresh_coordinators_only(self._connection, batch)
            return
        held = self._field_held(body)
        if held is None:
            return
        # The batch loses the doubt at once on the author's computer, and on every other computer
        # only when the version arrives. The period says so until then, because every computer
        # judges an arrival by the doubts that the arrived records leave in the batch (D-370,
        # pacha.annotation.arrived_state). The bus hands a waiting version again after each
        # arrival, so one that finds the holding ended leaves it as the arrived record did, such
        # as the withdrawal of the sequence (D-537).
        period = body["period"]
        if arrival is None and isinstance(period, dict):
            period = {**period, "waiting": True}
        self._connection.execute(
            "INSERT INTO held_field"
            " (id, period, held, review_batch, field_of_a_sequence, named_field, passed_by)"
            " VALUES (?, ?, 0, ?, ?, ?, ?) ON CONFLICT (id)"
            " DO UPDATE SET period = excluded.period, held = 0, passed_by = excluded.passed_by"
            " WHERE ? OR held_field.held = 1",
            (
                str(record.superseded_record),
                _json(period),
                str(batch),
                *map(to_column, held),
                str(record.author),
                arrival is not None,
            ),
        )
        refresh_coordinators_only(self._connection, batch)

    def _field_held(
        self, body: Mapping[str, object]
    ) -> tuple[FieldOfASequenceId, FieldOfASequenceId | None] | None:
        # The holding counts on the animal's field while the track of its row counts on another,
        # as every row that names a field does, and goes back with it (UC-37, D-694).
        picked = find_field_of_a_sequence(
            self._connection,
            SequenceId(_uuid(body, "sequence")),
            ObservationFieldId(_uuid(body, "field")),
        )
        return None if picked is None else field_counted_on(self._connection, picked)


# The type that Synchronisation and membership writes to found an organisation. Annotation reads
# its body through the kernel's Record and never imports that module's file (C14 of D-1066).
FOUNDING_RECORD: Final = "FoundingRecord"

# The 18 parameters of the rule are the columns of the table with the same names, so the
# parameters of the statement are the names of RuleValues, and a test holds the two lists
# together.
_INSERT_RULE: Final = (
    "INSERT OR IGNORE INTO consensus_rule (id, number, signed_at, arrived_at, in_force,"
    " ordinary_target, sensitive_target, annotator_starting_reliability,"
    " expert_starting_reliability, minimum_agreeing_people, animal_answer_weight,"
    " blank_answer_weight, blank_minimum_annotators, detector_blank_weight,"
    " answers_before_experts, sensitive_species_experts, annotators_beside_one_expert,"
    " individual_needs_expert, count_tolerance_share, blank_audit_share, random_check_share,"
    " audit_line, box_match_overlap, organisation, organisation_ruled, signed_by, replaces,"
    " arrived_record)"
    " VALUES (:id, :number, :signed_at, :arrived_at, :in_force,"
    " :ordinary_target, :sensitive_target, :annotator_starting_reliability,"
    " :expert_starting_reliability, :minimum_agreeing_people, :animal_answer_weight,"
    " :blank_answer_weight, :blank_minimum_annotators, :detector_blank_weight,"
    " :answers_before_experts, :sensitive_species_experts, :annotators_beside_one_expert,"
    " :individual_needs_expert, :count_tolerance_share, :blank_audit_share,"
    " :random_check_share, :audit_line, :box_match_overlap,"
    " :organisation, :organisation_ruled, :signed_by, NULL, :arrived_record)"
)
# Only the start of the span moves, because a later version of the rule closes the span's end.
_MOVE_ARRIVAL: Final = (
    "UPDATE consensus_rule SET arrived_at = ?, in_force = json_set(in_force, '$.start', ?)"
    " WHERE id = ?"
)
# A default field has no description, is not retired, has its program off and no model chosen
# (models '[]'), and has a Camtrap DP column, so has_standard_column is 1. The detector and the
# species program always run, whatever model_on says (model: ObservationField.modelOn).
_INSERT_FIELD: Final = (
    "INSERT OR IGNORE INTO observation_field (id, name, description, kind, several_values,"
    " answer_granularity, level_of_measurement, fixed, retired, readers, model_on,"
    " camtrap_column, has_standard_column, models, organisation)"
    " VALUES (?, ?, NULL, ?, ?, ?, ?, ?, 0, ?, 0, ?, 1, '[]', ?)"
)
# A starting value is neither shown first nor retired, since both start false in the model
# (FieldValue.shownFirst and retired). The position keeps the value's place in its field's list,
# which UC-43 shows in order and the agreement on the life stage reads (D-793).
_INSERT_VALUE: Final = (
    "INSERT OR IGNORE INTO field_value (id, name, definition, shown_first, camtrap_term,"
    " added_at, retired, field, position) VALUES (?, ?, ?, 0, ?, ?, 0, ?, ?)"
)
# A split or a merge links a retired value to the values that replace it (A198). When a field
# goes, every link that names one of its values goes too, at either end.
_FORGET_REPLACEMENTS: Final = (
    "DELETE FROM field_value_replacing_values"
    " WHERE replaced_values IN (SELECT id FROM field_value WHERE field = :field)"
    " OR replacing_values IN (SELECT id FROM field_value WHERE field = :field)"
)
# One row of A66 for each dependency: the first column names the field that is depended on, the
# second the field that depends on it, as the columns of the table name them.
_INSERT_DEPENDENCY: Final = (
    "INSERT OR IGNORE INTO observation_field_dependents (depends_on, dependents) VALUES (?, ?)"
)


def _derived_identifier(founding: RecordId, role: str) -> uuid.UUID:
    # Each computer derives the same identifier from the founding record, so every computer
    # holds the same rows and a second handing finds them (C52 of D-1079). The prefix keeps
    # these identifiers apart from the ones that Synchronisation and membership derives from
    # the same record.
    return uuid.uuid5(founding, f"annotation: {role}")


def _field_identifier(founding: RecordId, role: FieldRole) -> uuid.UUID:
    return _derived_identifier(founding, f"observation field: {role.value}")


def _value_identifier(founding: RecordId, role: FieldRole, value: DefaultValue) -> uuid.UUID:
    # The Spanish name tells the values of one field apart, and no release changes it, so the
    # identifier of a starting value never changes either (C52 of D-1079).
    return _derived_identifier(founding, f"field value: {role.value}: {value.name.original}")


class FoundingRecordHandler:
    """Writes the first consensus rule and the default fields of a new organisation (D-1098).

    Every organisation starts with PACHA's values: version 1 of the rule with the defaults of
    UC-37, the six fields of UC-43, the dependencies between them (D-510, D-805), and the
    starting values of the four list fields (D-808). Each row takes an identifier that the
    founding record gives, so every computer that receives the record holds the same rows (A113,
    A186, A66, A65). A second handing finds the rows and writes nothing.

    The rows do not wait for the record's arrival. The founder's computer shows the organisation
    at once (D-1056), with the record's own time as the version's arrival. The arrival then moves
    the start of the version's span to the record's stamp, and nothing else changes, because a
    later version of the rule may have closed the span by then (D-694).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the rule and the fields of the organisation, or take them away.

        A record that failed the arrival check gives no row, and the rows that it gave while it
        waited go (D-370). A body that names no organisation gives none either: the check
        refuses such a record, and a handler that raised on it would hold every later record of
        the subscriber back for good.

        Args:
            record: The founding record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """
        if record.verdict is Verdict.NOT_COUNTED:
            self._forget(record.identifier)
            return
        try:
            organisation = OrganisationId(_uuid(record.body, "organisation"))
        except (KeyError, ValueError):
            return
        self._write_rule(record, organisation, arrival)
        for default in DEFAULT_FIELDS:
            self._write_field(record.identifier, organisation, default)
            self._write_values(record, default)
        # The dependencies come after every field, since a row names two fields that exist.
        for default in DEFAULT_FIELDS:
            self._write_dependencies(record.identifier, default)
        # The rows above are the ones that PACHA gave. A version of a field or value that arrived
        # since changed or deleted some of them, and a second handing of this record must not
        # undo it, so the versions show again over the rows (C52 of D-1079, UC-43 Delete).
        rows = FieldRows(self._connection)
        for default in DEFAULT_FIELDS:
            rows.show_field(_field_identifier(record.identifier, default.role))

    def _write_rule(
        self, record: Record, organisation: OrganisationId, arrival: ArrivalKey | None
    ) -> None:
        rule = _derived_identifier(record.identifier, "consensus rule")
        # The founder signed the version by signing the founding record, with her computer's key.
        # A waiting record has no arrival, so its own time stands in until the arrival comes.
        arrived_at = record.time if arrival is None else arrival.stamp
        self._connection.execute(
            _INSERT_RULE,
            {
                "id": to_column(rule),
                "number": to_column(FIRST_RULE_NUMBER),
                "signed_at": to_column(record.time),
                "arrived_at": to_column(arrived_at),
                # The founding record carries the first version, so its arrival puts the version
                # in force; its identifier orders it among the records of its file (D-1091).
                "arrived_record": to_column(record.identifier),
                "in_force": to_column(Interval(arrived_at, None)),
                "organisation": to_column(organisation),
                # The first version is the one in force (A204).
                "organisation_ruled": to_column(organisation),
                "signed_by": to_column(record.author),
                **{name: to_column(getattr(DEFAULT_RULE, name)) for name in RULE_PARAMETERS},
            },
        )
        if arrival is not None:
            self._connection.execute(
                _MOVE_ARRIVAL, (to_column(arrival.stamp), to_column(arrival.stamp), str(rule))
            )

    def _write_field(
        self, founding: RecordId, organisation: OrganisationId, default: DefaultField
    ) -> None:
        field = _field_identifier(founding, default.role)
        self._connection.execute(
            _INSERT_FIELD,
            (
                to_column(field),
                to_column(default.name),
                to_column(default.kind),
                to_column(default.several_values),
                to_column(default.answer_granularity),
                to_column(default.level_of_measurement),
                to_column(default.fixed),
                # Every member reads and answers a default field until a coordinator restricts
                # it (D-360).
                to_column(FieldReaders.EVERY_MEMBER),
                default.camtrap_column,
                to_column(organisation),
            ),
        )
        if default.unit is not None:
            self._connection.execute(
                "INSERT OR IGNORE INTO number_field (id, unit) VALUES (?, ?)",
                (to_column(field), default.unit),
            )

    def _write_values(self, record: Record, default: DefaultField) -> None:
        field = to_column(_field_identifier(record.identifier, default.role))
        self._connection.executemany(
            _INSERT_VALUE,
            [
                (
                    to_column(_value_identifier(record.identifier, default.role, value)),
                    to_column(value.name),
                    to_column(value.definition),
                    value.camtrap_term,
                    # The founder added the value by making the record, and every computer reads
                    # that time from the record, so the arrival leaves it as it is.
                    to_column(record.time),
                    field,
                    position,
                )
                for position, value in enumerate(default.values)
            ],
        )

    def _write_dependencies(self, founding: RecordId, default: DefaultField) -> None:
        dependent = _field_identifier(founding, default.role)
        for role in default.depends_on:
            self._connection.execute(
                _INSERT_DEPENDENCY,
                (to_column(_field_identifier(founding, role)), to_column(dependent)),
            )

    def _forget(self, founding: RecordId) -> None:
        self._connection.execute(
            "DELETE FROM consensus_rule WHERE id = ?",
            (to_column(_derived_identifier(founding, "consensus rule")),),
        )
        for default in DEFAULT_FIELDS:
            field = to_column(_field_identifier(founding, default.role))
            # A link to a field that no longer exists names nothing, whichever end the field is.
            self._connection.execute(
                "DELETE FROM observation_field_dependents WHERE depends_on = ? OR dependents = ?",
                (field, field),
            )
            # A value of a field that no longer exists names nothing, whichever record added it,
            # and so does a link that names such a value.
            self._connection.execute(_FORGET_REPLACEMENTS, {"field": field})
            self._connection.execute("DELETE FROM field_value WHERE field = ?", (field,))
            self._connection.execute("DELETE FROM number_field WHERE id = ?", (field,))
            self._connection.execute("DELETE FROM observation_field WHERE id = ?", (field,))


# The key of the column of covered sequences under which a take keeps its record's body while it
# waits for the reassignment that issues it (UC-07 V1.2).
_WAITING_KEY: Final = "waiting"

# The name under which the module's file declares the handler of the takes (C52 of D-1079). A
# version that judges takes in another way changes this text, and every file then replays once. A
# file whose name ends in «the places of the batch» comes from a core that knew no limit, so it may
# hold takes beyond the places, and the replay drops them (D-370, UC-07 E7).
_TAKES_BY_ROLE_AND_PLACES: Final = (
    "pacha.annotation.subscriber.BatchAssignmentHandler by the taker's role at the arrival and the"
    " places that the rule counts"
)

# The states in which an assignment holds its place in the batch's limit: its holder works the
# batch or finished it. An assignment that ended otherwise gives its place back (UC-05).
_HOLDING: Final = (
    AssignmentState.ISSUED.value,
    AssignmentState.BEING_WORKED.value,
    AssignmentState.COMPLETE.value,
)


class BatchAssignmentHandler:
    """Derives an assignment from its record, whether a take or a coordinator issued it.

    A take issues the assignment to its author (UC-01 main.3, main.4), and a coordinator's
    assignment names the person she chose (UC-07 main.3). Both are judged alike at arrival.

    The author's computer keeps the take at once, as rows with no arrival, which say that the take
    has not been judged yet. The assignment shows only once the take counts (UC-01 main.4, E9).
    When the record arrives, the take counts if its batch is still there and fewer people than
    the batch's limit hold it through takes that arrived earlier, so every computer that replays
    the records in arrival order keeps the same takes (D-370, D-694). A take that does not count
    loses its rows, as a lock that loses does (PartitionLockHandler), and a person who finds no
    row for a take she made reads that another take came first.

    Only takes that arrived earlier fill the places of the batch's limit (D-901, UC-01 main.4),
    and a take that still waits fills none, because every act is judged when its record arrives
    (D-370). The handler reads the other takes' arrival from their rows and compares it with this
    one's, and a take that counted keeps the verdict of its arrival, so a record handed twice
    leaves the same rows (C52 of D-1079).

    A take that its holder made herself also needs the role of the batch's kind at its arrival
    (UC-01 V1, E4). The arrival check cannot see which kind of batch a take names, so an
    annotator's take of a review batch reaches this handler, and each answer that she gave there
    would weigh as an expert's (CE-7, D-1114). The role is judged before the places, so a refused
    take fills none (D-901). It reads the grants that counted at the arrival, so a replay keeps the
    same takes. An assignment that a coordinator gives to someone else follows her choice of
    people (UC-07). A take that the arrival check marks not counted loses its rows all the same.
    A take that a coordinator's decision counts needs a role that its author had held (CE-7).

    Each take that arrives also leaves a row in ``arrived_take``, whether or not it counts. A
    coordinator may count the answers of a take that keeps no assignment, and the row then tells
    in which role they vote (``consensus.field_states.AnswerRoles``). An answer may come before its
    take, so the take that arrives first leaves out the earlier answers that no decision may count
    (``late_answers.leave_out_of_take``).

    A take that counts covers the sequences of its record that no counted freeing took from the
    batch before its arrival, and it becomes Complete at its own stamp when nothing is left for
    its person to answer (UC-06 V8.2). The freeing narrows the takes that arrived before it, so a
    replay in arrival order rebuilds the same rows (C52 of D-1079).

    The assignment that a reassignment issues carries a mark, and it counts only once the
    reassignment that it names counted and names it as its replacement (UC-07 V1.2). A mark on a
    person's own take therefore gains her nothing, and a new assignment whose reassignment the
    arrival check refused never counts. A new assignment that arrives before its reassignment
    waits, kept in its row of covered sequences with its record's body, and the reassignment issues
    it where the reassignment itself arrived. The replaced assignment is closed by then, so its
    place in the batch's limit is free for the new one, whichever record of the act this computer
    handles first (D-370, D-545). On its author's computer the new assignment loses its row of
    the assignment and keeps only the row of covered sequences while it waits.

    A reassignment that does not count drops the new assignment that waits for it, so that no
    computer keeps a row that a rebuild lacks (UC-07 V1.2; C52 of D-1079). It does not count when
    another closing arrived first or the arrival check refused it. A refused reassignment that
    arrives before the new assignment finds nothing to drop, and the take then waits for good. Its
    row of covered sequences keeps the take on every computer and in a rebuild, and no reader of
    the assignments sees it. The bus never hands that reassignment again over the rows that it
    built, since it clears the file before it replays (``catch_up``), so no computer reaches the
    state in which a second handing would drop the waiting take.
    """

    def __init__(
        self,
        own: OwnFile,
        limits: BatchLimits | None = None,
        people: RolesOnArrival | None = None,
    ) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
            limits: How many people may hold a batch, or None when no adapter gives it; no take
                then loses by the limit.
            people: Reads who held a role when a take arrived, or None when no reader is wired; no
                take then loses by the role.
        """
        self._connection = own.connection
        self._limits = limits
        self._roles = RolesHeld(people)
        self._reassignments = ReassignmentJudge(own.connection)

    @property
    def reaction(self) -> str:
        """The name of the reaction, which stays the same whichever limit judges the takes.

        The class judged takes before the places and the role counted, so its own name would let a
        file of that time keep takes beyond them. The limit and the reader of the roles stay out
        of the name, so that one record store gives one file whatever reads it (C52 of D-1079).
        """
        return _TAKES_BY_ROLE_AND_PLACES

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep, move forward or forget the rows of one take.

        Args:
            record: The take's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """
        identifier = AssignmentId(record.identifier)
        if arrival is not None:
            self._keep_arrived(record, arrival)
        if record.verdict is Verdict.NOT_COUNTED:
            self._forget(identifier)
            return
        body = record.body
        batch = BatchId(_uuid(body, "batch"))
        counts_at = arrival
        if arrival is not None and REASSIGNED_KEY in body:
            counts_at = self._position_of_replacement(record, identifier, batch, arrival)
            if counts_at is None:
                return
        if counts_at is not None and self._lacks_the_role(record, body, batch, counts_at):
            self._forget(identifier)
            return
        self._judge_and_keep(body, identifier, batch, counts_at)

    def issue(
        self, replacement: AssignmentId, *, reassignment: Record, batch: BatchId, at: ArrivalKey
    ) -> None:
        """Issue the new assignment that waited, if the reassignment's author issued it.

        The reassignment counted, so the new assignment counts by the rules of a take, at the
        reassignment's arrival. One that the reassignment's author did not issue, or that names
        another batch, loses its rows. An assignment that is not waiting, because its record has
        not arrived or counted already, stays as it is (UC-07 V1.2; D-370).

        Args:
            replacement: The new assignment, as the reassignment names it.
            reassignment: The reassignment's record.
            batch: The batch of the assignment that the reassignment closed.
            at: The reassignment's arrival.
        """
        waiting = self._waiting_body(replacement)
        if waiting is None:
            return
        if (
            waiting["assigned_by"] != str(reassignment.author)
            or waiting["batch"] != str(batch)
            or self._lacks_the_role(reassignment, waiting, batch, at)
        ):
            self._forget(replacement)
            return
        self._judge_and_keep(waiting, replacement, batch, at)

    def drop(self, replacement: AssignmentId, *, reassignment: RecordId) -> None:
        """Forget the new assignment that waits for a reassignment that did not count.

        Only an assignment whose mark names that reassignment goes, so a reassignment that did not
        count cannot take away the waiting assignment of another act. An assignment that is not
        waiting, because its record has not arrived or counted already, stays as it is, and so a
        second handing of a reassignment that counted changes nothing (UC-07 V1.2; C52 of D-1079).

        Args:
            replacement: The new assignment, as the reassignment names it.
            reassignment: The identifier of the reassignment's record.
        """
        waiting = self._waiting_body(replacement)
        if waiting is None:
            return
        mark = ReassignmentJudge.mark_in(waiting)
        if mark is not None and mark.reassignment == reassignment:
            self._forget(replacement)

    def _keep_arrived(self, take: Record, arrival: ArrivalKey) -> None:
        # Nothing checked the body of a refused take, so one that names no batch or no person
        # leaves no row, and neither does a take of a batch that this file does not hold.
        try:
            batch, holder = BatchId(_uuid(take.body, "batch")), PersonId(_uuid(take.body, "holder"))
        except (KeyError, ValueError):
            return
        work = self._kind_of(batch)
        if work is None:
            return
        kind = ASSIGNMENT_KIND[work]
        kept = self._connection.execute(
            "INSERT OR IGNORE INTO arrived_take (id, holder, kind, qualified) VALUES (?, ?, ?, ?)",
            (
                str(take.identifier),
                str(holder),
                kind.value,
                int(self._roles.ever_qualified(holder, kind, arrival)),
            ),
        )
        # A second handing finds answers that came after the take, which their own arrival judged.
        if kept.rowcount:
            leave_out_of_take(self._connection, AssignmentId(take.identifier))

    def _waiting_body(self, take: AssignmentId) -> dict[str, object] | None:
        row = self._connection.execute(
            "SELECT covered_sequences FROM batch_assignment WHERE id = ?", (str(take),)
        ).fetchone()
        waiting = None if row is None else json.loads(str(row[0])).get(_WAITING_KEY)
        return waiting if isinstance(waiting, dict) else None

    def _position_of_replacement(
        self, record: Record, take: AssignmentId, batch: BatchId, arrival: ArrivalKey
    ) -> ArrivalKey | None:
        # The new assignment counts where its reassignment sits, at the arrival's stamp, which the
        # records of one act share, so every computer judges it at one position. A mark that the
        # reassignment does not bear out, or a take that its author did not issue herself, loses
        # its rows; one whose reassignment has not counted waits for it (UC-07 V1.2).
        mark = ReassignmentJudge.mark_of(record)
        if mark is None or record.body.get("assigned_by") != str(record.author):
            self._forget(take)
            return None
        tie = self._reassignments.tie(take, batch, mark)
        if tie is ReplacementTie.REFUSED:
            self._forget(take)
            return None
        if tie is ReplacementTie.WAITS:
            self._wait_for_reassignment(record, take, batch)
            return None
        return ArrivalKey(arrival.stamp, mark.reassignment)

    def _wait_for_reassignment(self, record: Record, take: AssignmentId, batch: BatchId) -> None:
        # Only the row of covered sequences is kept, beside the record's body, so no reader that
        # starts from the assignment's row sees the take: it fills no place and shows to nobody
        # until its reassignment counts (UC-07 V1.2). The author's computer holds the take's rows
        # from the moment she acts, as for a take that waits for its arrival, and loses the
        # assignment's row here. If her reassignment then never counts, her file holds what every
        # other computer and a rebuild hold, and the person named may be named again (D-370).
        column = _json(
            {
                "arrival": None,
                "sequences": sorted(str(text) for text in _list(record.body["covered_sequences"])),
                _WAITING_KEY: record.body,
            }
        )
        self._connection.execute(
            "INSERT INTO batch_assignment (id, covered_sequences, batch) VALUES (?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET covered_sequences = excluded.covered_sequences",
            (str(take), column, str(batch)),
        )
        self._connection.execute("DELETE FROM assignment WHERE id = ?", (str(take),))

    def _judge_and_keep(
        self,
        body: Mapping[str, object],
        identifier: AssignmentId,
        batch: BatchId,
        arrival: ArrivalKey | None,
    ) -> None:
        if arrival is not None and self._judged_at(identifier, arrival):
            # A take keeps the verdict and the coverage that its own arrival gave it, whatever
            # arrived after it: a later cancellation or freeing changed its rows itself, and
            # judging the take again would undo them (C52 of D-1079).
            return
        # The answers that a reassignment discards count as given by nobody for the place of its new
        # assignment, as they did when the coordinator named the person (UC-07 V1.1, V1.2).
        mark = ReassignmentJudge.mark_in(body)
        discarded = frozenset() if mark is None else mark.discarded
        if arrival is not None and not self._counts(batch, identifier, arrival, discarded):
            self._forget(identifier)
            return
        kind = self._kind_of(batch)
        if kind is None:
            # A take of a batch that this file holds no row of has nothing to derive from; the
            # record keeps the take, and a replay after the batch's record gives the rows (S2 of
            # D-1061).
            return
        covered = frozenset(
            SequenceId(uuid.UUID(str(text))) for text in _list(body["covered_sequences"])
        )
        # The shown assignment takes its kind from its batch and its state from the take, and
        # neither is ever set by a person (D-235).
        taken = BatchAssignment(
            identifier,
            PersonId(_uuid(body, "holder")),
            PersonId(_uuid(body, "assigned_by")),
            dt.datetime.fromisoformat(_text(body, "issued_at")),
            kind=ASSIGNMENT_KIND[kind],
            batch=batch,
            covered_sequences=covered,
            arrival=arrival,
        )
        self._write(taken, _time_limit(body["time_limit"]))
        if arrival is not None:
            # A freeing that arrived earlier found no assignment of this take to narrow (UC-06
            # V8.2, D-370).
            Coverage(self._connection).at_take(identifier, batch, arrival)

    def _judged_at(self, take: AssignmentId, arrival: ArrivalKey) -> bool:
        row = self._connection.execute(
            "SELECT covered_sequences FROM batch_assignment WHERE id = ?", (str(take),)
        ).fetchone()
        return row is not None and BatchAssignment.read_column(str(row[0]))[1] == arrival

    def _counts(
        self,
        batch: BatchId,
        take: AssignmentId,
        arrival: ArrivalKey,
        discarded: frozenset[ObservationId],
    ) -> bool:
        row = self._connection.execute(
            "SELECT state FROM batch WHERE id = ?", (str(batch),)
        ).fetchone()
        if row is None or row[0] in {BatchState.CANCELLED.value, BatchState.DELETED.value}:
            return False
        if self._limits is None:
            return True
        people = self._people_before(batch, take, arrival)
        allowed = self._limits.people_allowed(batch, people, discarded)
        return allowed is None or len(people) < allowed

    def _people_before(
        self, batch: BatchId, take: AssignmentId, arrival: ArrivalKey
    ) -> BatchPeople:
        rows = self._connection.execute(
            "SELECT a.holder, a.state, b.covered_sequences FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id WHERE b.batch = ? AND a.id != ?",
            (str(batch), str(take)),
        ).fetchall()
        placed: list[tuple[PersonId, bool]] = []
        for holder, state, column in rows:
            _, earlier = BatchAssignment.read_column(str(column))
            if state in _HOLDING and earlier is not None and earlier < arrival:
                # A person's own computer shows her assignment Complete before that record
                # arrives, and she counts as a holder until then, as elsewhere (D-370).
                finished = BatchAssignment.completion_arrived(str(column))
                placed.append((PersonId(uuid.UUID(str(holder))), finished))
        return BatchPeople.of(placed)

    def _lacks_the_role(
        self, act: Record, body: Mapping[str, object], batch: BatchId, at: ArrivalKey
    ) -> bool:
        # The act is the take, or the reassignment that issues it, and its author says who made
        # the take. The body's «assigned_by» does not, since a changed copy of PACHA can write a
        # coordinator's name there. The holder compares as an identifier, since a text in capitals
        # names the same person.
        if act.author != _uuid(body, "holder"):
            return False
        kind = self._kind_of(batch)
        return kind is not None and not self._roles.may_take(act, kind, at)

    def _kind_of(self, batch: BatchId) -> BatchKind | None:
        if (
            self._connection.execute("SELECT 1 FROM batch WHERE id = ?", (str(batch),)).fetchone()
            is None
        ):
            return None
        is_review = self._connection.execute(
            "SELECT 1 FROM review_batch WHERE id = ?", (str(batch),)
        ).fetchone()
        return BatchKind.ANNOTATION if is_review is None else BatchKind.REVIEW

    def _write(self, taken: BatchAssignment, time_limit: int | None) -> None:
        # The assignment's own row never changes once written, since a later record of another
        # type moves its state; only the arrival that the take's judgement adds goes into the
        # second table's column (INSERT OR IGNORE, then UPDATE; C52 of D-1079).
        self._connection.execute(
            "INSERT OR IGNORE INTO assignment (id, issued_at, opened_at, time_limit, kind,"
            " last_answer_at, completed_at, state, holder, assigned_by)"
            " VALUES (?, ?, NULL, ?, ?, NULL, NULL, ?, ?, ?)",
            (
                str(taken.id),
                to_column(taken.issued_at),
                time_limit,
                taken.kind.value,
                taken.state.value,
                str(taken.holder),
                str(taken.assigned_by),
            ),
        )
        self._connection.execute(
            "INSERT OR IGNORE INTO batch_assignment (id, covered_sequences, batch)"
            " VALUES (?, ?, ?)",
            (str(taken.id), taken.column(), str(taken.batch)),
        )
        if taken.arrival is not None:
            self._connection.execute(
                "UPDATE batch_assignment SET covered_sequences = ? WHERE id = ?",
                (taken.column(), str(taken.id)),
            )

    def _forget(self, take: AssignmentId) -> None:
        self._connection.execute("DELETE FROM batch_assignment WHERE id = ?", (str(take),))
        self._connection.execute("DELETE FROM assignment WHERE id = ?", (str(take),))
        # Her own computer locked the answers that she gave in a review while the take waited.
        set_locks_of_the_assignment(self._connection, take)


def escalation_change_handler(own: OwnFile) -> AssignmentRecordHandler:
    """Make the handler of the records that open an escalation, which supersede its issuing record.

    Args:
        own: The module's own file.

    Returns:
        The handler.
    """
    return AssignmentRecordHandler(own, NoFirstVersion())


def reassignment_handler(
    own: OwnFile, limits: BatchLimits | None = None, people: RolesOnArrival | None = None
) -> ReassignmentHandler:
    """Make the handler of a reassignment's record, which issues the new assignment that waits.

    Args:
        own: The module's own file.
        limits: How many people may hold a batch, or None when no adapter gives it.
        people: Reads who held a role at an arrival, or None when no reader is wired.

    Returns:
        The handler.
    """
    return ReassignmentHandler(own, BatchAssignmentHandler(own, limits, people))


def assignment_handler(
    own: OwnFile, limits: BatchLimits | None = None, people: RolesOnArrival | None = None
) -> AssignmentRecordHandler:
    """Make the handler of a batch assignment's records: its take and its changes.

    Args:
        own: The module's own file.
        limits: How many people may hold a batch, or None when no adapter gives it.
        people: Reads who held a role at an arrival, or None when no reader is wired.

    Returns:
        The handler.
    """
    return AssignmentRecordHandler(own, BatchAssignmentHandler(own, limits, people))


def _judged_assignment_handler(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One port per outside service.
    own: OwnFile,
    *,
    limits: BatchLimits | None,
    people: RolesOnArrival | None,
    experts: ExpertsInForce | None,
    models: ModelReads | None,
    exchanges: ExchangesOfRecords | None,
) -> FieldJudge:
    # A decision may count an answer before the take of its batch arrives. The take then shows in
    # which role the answer votes, so its field is judged again (CE-7). The work of a batch gives
    # that role by itself, and only an escalation's needs the reader of the experts.
    voting = RoleOfLateAnswers(assignment_handler(own, limits, people), own, taken_answers)
    return FieldJudge(voting, own, taken_fields, experts, models=models, exchanges=exchanges)


class OrganisationSettingsHandler:
    """Keeps the organisation's settings of the version whose record arrived last (UC-07 V7.2).

    A setting counts only from its record's arrival, so a version that waits changes nothing, and
    neither does one that the arrival check refuses. The bus hands arrived records in arrival
    order, so the last arrival stays in force, and a second handing writes the same row (C52 of
    D-1079).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Replace the organisation's settings with the version that arrived.

        Args:
            record: The settings' record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is None or record.verdict is Verdict.NOT_COUNTED:
            return
        body = record.body
        organisation = str(_uuid(body, "organisation"))
        schedule = body["calibration_schedule"]
        listed = body["national_threat_list"]
        size = int(str(body["experts_check_size"]))
        check = json.dumps(body["experts_check"], sort_keys=True)
        set_by = self._set_by(organisation, check, arrival)
        self._connection.execute(
            "DELETE FROM organisation_settings WHERE organisation = ?", (organisation,)
        )
        # The two derived settings follow from other data: the Clock is on while a schedule
        # exists (D-712), and no handler reads the people, so the column of an active expert
        # keeps 0 until the task of D-273's waiver derives it.
        self._connection.execute(
            "INSERT INTO organisation_settings (id, organisation, assignment_idle_days,"
            " reminder_field_count, reminder_wait_days, national_threat_list, experts_check_size,"
            " calibration_clock_on, has_active_expert, calibration_schedule, experts_check,"
            " check_arrived_at, check_arrived_record)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)",
            (
                str(record.identifier),
                organisation,
                int(str(body["assignment_idle_days"])),
                int(str(body["reminder_field_count"])),
                int(str(body["reminder_wait_days"])),
                None if listed is None else str(listed),
                size,
                int(schedule is not None),
                None if schedule is None else json.dumps(schedule, sort_keys=True),
                check,
                *set_by,
            ),
        )

    def _set_by(
        self, organisation: str, check: str, arrival: ArrivalKey
    ) -> tuple[str | None, str | None]:
        """Give the arrival of the record that set the experts' check in force.

        Each settings record carries every setting, so a change of the idle days carries the check
        along. The draw hashes the stamp of the record that set the check, and an expert who
        joined after that record takes part, so a check that is carried along keeps its arrival
        (UC-47 V6, D-1114).

        Args:
            organisation: The organisation.
            check: The check that the record carries, whose own time tells two settings of the same
                values apart.
            arrival: The record's arrival key.

        Returns:
            The stamp and the record; None for both while the starting check stands.
        """
        before = self._connection.execute(
            "SELECT experts_check, check_arrived_at, check_arrived_record"
            " FROM organisation_settings WHERE organisation = ?",
            (organisation,),
        ).fetchone()
        if before is None:
            starting = OrganisationSettings.starting(OrganisationId(uuid.UUID(organisation)))
            before = (json.dumps(starting.experts_check.body(), sort_keys=True), None, None)
        kept_check, stamp, setter = before
        if str(kept_check) == check:
            return None if stamp is None else str(stamp), None if setter is None else str(setter)
        return str(to_column(arrival.stamp)), str(arrival.record)


def _time_limit(value: object) -> int | None:
    # A record body keeps a time limit as whole microseconds, the form of its column (D-580).
    return None if value is None else int(str(value))


def _answer_handler(
    coordinators: CoordinatorsInForce | None = None,
    people: RolesOnArrival | None = None,
    experts: ExpertsInForce | None = None,
) -> HandlerFactory[OwnFile]:
    # The answer's handler is the one that reads the coordinators, since a blanking counts only
    # from an author who was a coordinator at its arrival (UC-43 E8). The table below and the
    # composition of its entries both take the handler from here, so one edit changes both
    # (C13 of D-1066).
    return partial(
        RoleAtArrival.over,
        partial(AnswerHandler, coordinators=coordinators, experts=experts, people=people),
        experts=experts,
    )


def _decision_handler(own: OwnFile, *, experts: ExpertsInForce | None = None) -> RecordHandler:
    # A counted escalated answer votes in a role, which only the readers of the experts tell.
    return RoleOfLateAnswers(LateActsDecisionHandler(own), own, decided_answers, experts)


def ended_holding_rows(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the rows of a field whose holding ends, since its holder may have passed it on.

    Args:
        connection: The connection to Annotation's own file.
        record: The holding's record, or a later version that ends it.
        arrival: The record's arrival key, or None while it waits.

    Returns:
        Each row of the observation field in the sequence; none for a new holding, or while the
        record waits.
    """
    if arrival is None or record.superseded_record is None:
        return []
    found = connection.execute(
        "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
        (str(record.body.get("sequence")), str(record.body.get("field"))),
    )
    return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in found]


def no_rows(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give no field, for a record that only completes the escalations with nothing left.

    The mark reads who passed a field to nobody, which neither an escalation to a person nor a
    give-back changes (D-941).

    Args:
        connection: The connection to Annotation's own file.
        record: The escalation's record, or the give-back's.
        arrival: The record's arrival key, or None while it waits.

    Returns:
        No field.
    """
    del connection, record, arrival  # The completion reads the escalation's own fields.
    return []


def message_rows(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the field of a message, whose doubt may have passed the field to nobody.

    Args:
        connection: The connection to Annotation's own file.
        record: The message's record.
        arrival: The record's arrival key, or None while it waits.

    Returns:
        The message's field of a sequence, none while the record waits.
    """
    if arrival is None:
        return []
    found = connection.execute(
        "SELECT field_of_a_sequence FROM message WHERE id = ?", (str(record.identifier),)
    )
    return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in found]


def closed_escalation_rows(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields of the escalation that a closing names, which it may leave to nobody.

    A hand-back, a cancellation and a reassignment name the assignment that they close. Only an
    escalation has escalated fields, so the closing of a batch assignment names none (UC-19 E5.1,
    E10.1, D-941).

    Args:
        connection: The connection to Annotation's own file.
        record: The closing's record.
        arrival: The record's arrival key, or None while it waits.

    Returns:
        The escalated fields, none while the record waits.
    """
    if arrival is None:
        return []
    found = connection.execute(
        "SELECT field_of_a_sequence FROM escalation_escalated_fields WHERE escalation = ?",
        (str(record.body.get("assignment")),),
    )
    return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in found]


def awaited_rows(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields that wait for an expert, whom a change of the people may give or take.

    A grant of the expert role gives the right to take a doubtful field (D-941), and a grant of the
    coordinator role lets an expert see a field kept to the coordinators (D-955). A grant of any
    other role changes nobody's right, so its record names no field.

    Args:
        connection: The connection to Annotation's own file.
        record: The record of a person or of a role.
        arrival: The record's arrival key, or None while it waits.

    Returns:
        The fields with an entry that waits for an expert or listed as needing another expert,
        none while the record waits or for another role's grant.
    """
    other_role = record.type == ROLE_GRANT and record.body.get("role") not in {
        Role.EXPERT.value,
        Role.COORDINATOR.value,
    }
    if arrival is None or other_role:
        return []
    found = connection.execute(
        "SELECT id"  # noqa: S608  # nosec B608  # Fixed text, no value.
        " FROM field_of_a_sequence WHERE needs_another_expert = 1 UNION"
        " SELECT q.field_of_a_sequence FROM review_queue_entry q"
        f" WHERE {ENTRY_WAITS_FOR_AN_EXPERT}"
    )
    return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in found]


# The record types whose handling changes what the consensus rule reads, each with the handler of
# its own rows and the fields of a sequence it touches. The subscriber composes each with the
# judge of pacha.annotation.consensus.field_states, which derives those fields' states again and
# draws their sequences. A track's removal takes the track's rows out of the draw (D-1085). A
# version of the rule rules from its arrival and judges every field of its organisation again
# (D-371, D-694, D-1095). A take of a batch is judged too, but its handler needs the reader of the
# roles, so ``AnnotationSubscriber`` composes it (``_judged_assignment_handler``) and ``HANDLERS``
# holds the plain handler.
JUDGED: Final[Mapping[str, tuple[HandlerFactory[OwnFile], TouchedFields]]] = MappingProxyType(
    {
        FOUNDING_RECORD: (FoundingRecordHandler, ruled_fields),
        ConsensusRule.record_type: (ConsensusRuleHandler, versioned_fields),
        # A calibration rules from its arrival as a version does, and judges every field of its
        # organisation again with its numbers, in both directions (D-731).
        "Calibration": (CalibrationHandler, calibrated_fields),
        ANSWER: (_answer_handler(), answered_field),
        MESSAGE: (MessageHandler, flagged_field),
        FIELD_OF_A_SEQUENCE: (FieldOfASequenceHandler, recorded_field),
        RemovalRecord.record_type: (RemovalHandler, ended_fields),
        # A discard that a reassignment issued counts with the act's closing (UC-07 V1.2).
        DISCARD: (DiscardRecordHandler, discarded_fields),
        # A field that the coordinators restrict, or open again, votes by another rule from the
        # arrival of the change, so its rows are judged again (UC-18 V5, D-955).
        OBSERVATION_FIELD: (ObservationFieldHandler, field_of_the_version),
        # The agreeing answers of a restriction arrive in a record of their own, which may come
        # after the restriction's, so its arrival judges the rows of its field again (D-370,
        # D-1091).
        FIELD_CONSENSUS_SETTING: (SettingHandler, fields_of_the_setting),
        # A coordinator counts late or discarded answers, whose fields are judged again (CE-7).
        LATE_ACTS_DECISION: (LateActsDecisionHandler, decided_fields),
        # A merge, and its undoing, send the answers that name the absorbed code to the code kept
        # and back, so the individual fields they vote on are judged again (UC-49 V1.1, V5.2).
        MERGE: (MergeHandler, merged_fields),
        # A genus that joins the species list names the fields that are Final at it (D-293).
        SPECIES: (FieldValueHandler, fields_answered_with_taxon),
        # A deleted genus names them no more, and a family that arrives after its species gives
        # the vote its name (UC-43 Delete, D-1091).
        FIELD_VALUE: (FieldValueHandler, fields_final_at_removed_value),
        TaxonomicGroup.record_type: (TaxonomicGroupHandler, fields_answered_in_group),
        # A track or a box touches no field by itself. Its arrival may show that two tracks are
        # one animal, and the judge then reads their answers together (UC-37, D-366).
        TRACK: (TrackHandler, no_rows),
        BOUNDING_BOX: (BoundingBoxHandler, no_rows),
        # A model's proposal brings a track with its field and its boxes. A person may have
        # answered that field in a record that arrived first, which the judge then reads (D-1091).
        PROPOSAL: (ProposalHandler, proposed_field),
    }
)


def judged_handlers(
    experts: ExpertsInForce | None,
    coordinators: CoordinatorsInForce | None = None,
    people: RolesOnArrival | None = None,
    models: ModelReads | None = None,
    exchanges: ExchangesOfRecords | None = None,
) -> dict[str, HandlerFactory[OwnFile]]:
    """Compose each handler of ``JUDGED`` with the consensus rule.

    Args:
        experts: Reads the experts on hand when each answer arrived, which the waiver of an
            absent expert needs (D-273, D-947); None where no reader is wired.
        coordinators: Tells whether the author of a blanking of answers was a coordinator at its
            arrival (UC-43 E8); None where no reader is wired, and then no blanking counts.
        people: Reads who held a role when each record arrived, which tells whether the author of
            an answer may still answer a restricted field (UC-02 E15); None where no reader is
            wired, and then no restriction stops an answer.
        models: Reads the detectors' thresholds, which tell the boxes that a person saw and left
            as they were (UC-09 main.2, D-799); None where no reader is wired, and then nobody
            holds a box of the detector.
        exchanges: Tells which exchange brought each record, for the report of an exchange (UC-10
            main.2); None where no reader is wired, and then no report lists a field.

    Returns:
        One factory per record type of ``JUDGED``.
    """
    # The answer, the two records that make a field row, the version of a field and the decision on
    # late answers read a role at an arrival, so they get their readers here (C12 of D-1066). A
    # change of readers and a blanking of answers count from an author who was a coordinator at the
    # arrival (UC-43 V5, V7, QA-5, D-190). The arrival check refuses them from anyone else first,
    # and the handlers are a second guard. A doubt that names nobody passes its field on, and may
    # arrive after the end of its author's holding, so a message's arrival marks the field again
    # (UC-19 V4, D-941, D-1091).
    # The box of a correction counts only from an active expert (UC-18 E6). Every other entry comes
    # from the table as it is.
    factories = {kind: factory for kind, (factory, _) in JUDGED.items()}
    factories[ANSWER] = _answer_handler(coordinators, people, experts)
    factories[FIELD_OF_A_SEQUENCE] = partial(FieldOfASequenceHandler, people=people)
    factories[PROPOSAL] = partial(ProposalHandler, people=people)
    factories[OBSERVATION_FIELD] = partial(ObservationFieldHandler, coordinators=coordinators)
    factories[LATE_ACTS_DECISION] = partial(_decision_handler, experts=experts)
    factories[MESSAGE] = partial(ExpertsLeft.over, MessageHandler, message_rows, experts=experts)
    factories[BOUNDING_BOX] = partial(BoundingBoxHandler, experts=experts)
    return {
        kind: partial(
            FieldJudge.over,
            factories[kind],
            touched,
            experts=experts,
            models=models,
            exchanges=exchanges,
        )
        for kind, (_, touched) in JUDGED.items()
    }


def closing_handlers(experts: ExpertsInForce | None) -> dict[str, HandlerFactory[OwnFile]]:
    """Compose the handlers of the closings that need no reader of the batches' limits.

    A closing of an escalation returns its fields to the review queue, and one of them may then
    have nobody left to take it (UC-19 E5.1, E10.1, D-941). The reassignment's handler reads the
    limits too, so AnnotationSubscriber wires it.

    Args:
        experts: Reads the experts of an arrival; None where no reader is wired.

    Returns:
        One factory per record type of a hand-back and of a cancellation.
    """
    wired: dict[str, HandlerFactory[OwnFile]] = {
        # A cancellation is either a batch's act or one assignment's closing (UC-07 V2), and its
        # handler tells the two apart by the act's mark.
        CANCELLATION: CancellationRecordHandler,
        HAND_BACK: HandBackHandler,
    }
    return {
        kind: partial(ExpertsLeft.over, factory, closed_escalation_rows, experts=experts)
        for kind, factory in wired.items()
    }


def expert_handlers(experts: ExpertsInForce | None) -> dict[str, HandlerFactory[OwnFile]]:
    """Compose the handlers of the records that change who may still take a field.

    A holding that ends and a record of who is an expert leave every state as it is, and only the
    mark «necesita otro experto o un especialista» may move (UC-19 V4, D-941). An escalation and
    a give-back may leave an escalation with nothing to answer (UC-19 E7.1, E8.2).

    Args:
        experts: Reads the experts of an arrival; None where no reader is wired.

    Returns:
        One factory per such record type.
    """
    people = partial(ExpertsChangeHandler, experts=experts)
    wired: dict[str, tuple[HandlerFactory[OwnFile], TouchedFields]] = {
        "HeldField": (HeldFieldHandler, ended_holding_rows),
        ESCALATION: (EscalationHandler, no_rows),
        GIVE_BACK: (GiveBackHandler, no_rows),
        **dict.fromkeys((ROLE_GRANT, PERSON, PERSON_REMOVAL), (people, awaited_rows)),
    }
    return {
        kind: partial(ExpertsLeft.over, factory, rows, experts=experts)
        for kind, (factory, rows) in wired.items()
    }


# The map from record type to the maker of its handler. A new reaction is one handler class,
# one line here and its rows in REBUILT (C13 of D-1066). A version that changes what a handler
# derives writes a new handler class and names it on its line here, because the module's file
# keeps the class of each type's handler and an edit inside the earlier class would go unseen.
# At the next start, the subscriber finds the changed declaration, clears the rows of REBUILT and
# replays every record (pacha.shared_kernel.bus).
HANDLERS: Final[Mapping[str, HandlerFactory[OwnFile]]] = MappingProxyType(
    {
        PartitionLock.record_type: PartitionLockHandler,
        "Audit": AuditHandler,
        "AuditFlags": AuditFlagsHandler,
        "CalibrationPrepared": CalibrationPreparedHandler,
        "AnnotationBatch": AnnotationBatchHandler,
        "BatchMembership": BatchMembershipHandler,
        "ReviewBatch": ReviewBatchHandler,
        # The end of a holding and a change of the experts may leave a field to nobody, and an
        # escalation or a give-back may leave an escalation with nothing to answer (UC-19 V4,
        # E7, E8).
        **expert_handlers(None),
        # The consensus rule judges again the fields that an answer, a flag, a rule version, a
        # new field or a track's removal changes, after the record's own rows are written
        # (D-235, D-694, D-1085).
        **judged_handlers(None),
        BatchAssignment.record_type: assignment_handler,
        ESCALATION_CHANGE: escalation_change_handler,
        # An expert's doubt from an analysis and a released prioritised set (UC-21 V16, UC-20).
        REVIEW_QUEUE_ENTRY: ReviewQueueEntryHandler,
        PRIORITISED_SET: PrioritisedSetHandler,
        # A coordinator's acts on batches count once they arrive as the earliest (UC-06 V2, V6,
        # V8, V9; D-370). The discard is judged with the rule, among the other handlers above.
        FREEING: FreeingHandler,
        # A closing of one assignment counts when it arrives while the assignment still works
        # (UC-05 E2.1; D-370).
        **closing_handlers(None),
        OrganisationSettings.record_type: OrganisationSettingsHandler,
        # A coordinator's field whose answers she showed leaves her review work, and her answers
        # on a sequence she showed close (UC-52, UC-09 V3; D-744, D-1018).
        SHOWN_FIELD: ShownFieldHandler,
        BEHAVIOUR_SPAN: VotedSpanHandler,
        # No reader of the coordinators is wired here, so no lift counts until AnnotationSubscriber
        # hands the people view's reader to the handler (UC-11 V5, QA-5).
        NOT_PUBLIC_MARK: partial(NotPublicMarkHandler, coordinators=None),
        # A coordinator's erasure of a message's text counts when the arrival check lets it
        # (UC-45 V7; D-957).
        MESSAGE_ERASURE: MessageErasureHandler,
        INDIVIDUAL: IndividualHandler,
        REFERENCE_PHOTO: ReferencePhotoHandler,
        CHARACTERISTIC: CharacteristicHandler,
        OBSERVATION_FIELD: ObservationFieldHandler,
        NUMBER_FIELD_SETTING: SettingHandler,
        SPECIES_CONSENSUS_SETTING: SettingHandler,
        ThreatCategoryProposal.record_type: ThreatCategoryProposalHandler,
        CARD_MEDIUM: MediumRepairHandler,
        SEQUENCE: SequenceWithdrawalHandler,
    }
)

# The rows that the handlers derive from records, by table. A table that only the handlers
# write maps to EVERY_ROW; a table that also holds rows that no record gives maps to
# DerivedRows.where, with the column and the values that mark the derived rows. When a record
# lands before the checkpoint, or arrives not counted after this computer applied it while it
# waited, the subscriber clears these rows and replays every arrived record, and every other row
# stays (pacha.shared_kernel.bus).
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    {
        **dict.fromkeys(
            (
                "partition_lock",
                "removal_record",
                "bounding_box",
                # Models and datasets writes each proposal as a record (D-1056).
                "proposal",
                "batch",
                "annotation_batch",
                "annotation_batch_asked_fields",
                "annotation_batch_version",
                "batch_membership",
                "review_batch",
                "held_field",
                "consensus_rule",
                "observation_field",
                "observation_field_dependents",
                "number_field",
                "field_value",
                # A replay writes the links again with the values. It finds no row of a value that
                # lost its name, so no handler would delete the links that name that value.
                "field_value_replacing_values",
                "assignment",
                "batch_assignment",
                "escalation",
                "escalation_escalated_fields",
                "batch_act",
                "assignment_closing",
                "give_back",
                "prioritised_set",
                "cancellation",
                "hand_back",
                "reassignment",
                "freeing",
                "discard",
                "discard_discarded_answers",
                "late_answer_decision",
                "arrived_take",
                "organisation_settings",
                # Every field of a sequence comes from a record (D-1114). The judge writes the state
                # of each field again as its answers replay.
                "field_of_a_sequence",
                # Only the judge writes these values, and it writes them again as each field's
                # answers replay, so a replay may clear them (C52 of D-1079).
                "field_of_a_sequence_final_values",
                "field_of_a_sequence_final_ranks",
                "field_of_a_sequence_values_ahead",
                # The judge votes the boxes and the spans of each sequence again (D-366, D-689).
                "box_in_force",
                "span_in_force",
                # The judge notes the fields that each record took out of Final (D-943). Its other
                # notes, in field_state_change, stay through a replay: they follow the order in
                # which this computer received the files, which no replay can tell (D-1114).
                "reopened_field",
                # The consensus rule derives the review queue with each field's state (D-265).
                "review_queue_entry",
                *CATALOGUE_TABLES,
                *CALIBRATION_TABLES,
                # The experts' checks derive from arrivals, as the review queue does (UC-47 V6).
                *CHECK_TABLES,
                *FIELD_TABLES,
                *RULE_SETTING_TABLES,
                *ANSWER_TABLES,
                *CONVERSATION_TABLES,
                *MEDIA_TABLES,
                *SHOWN_TABLES,
            ),
            EVERY_ROW,
        ),
        "track": TRACK_ROWS,
    }
)


class AnnotationSubscriber:
    """Reacts to the records that Annotation subscribes to (D-1056).

    The subscriber keeps its checkpoint, the arrival position of the last record it handled, in
    the module's own file. It catches up from the record files at every start and handles a
    record twice without effect (C52 of D-1079, D-1091). It keeps one adapter per old version of
    each record type that the module owns (D-1093).

    Attributes:
        subscriber: The shared kernel's subscriber, which the bus calls.
    """

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One port per outside service.
        self,
        own: OwnFile,
        *,
        limits: BatchLimits | None = None,
        experts: ExpertsInForce | None = None,
        people: RolesOnArrival | None = None,
        coordinators: CoordinatorsInForce | None = None,
        models: ModelReads | None = None,
        exchanges: ExchangesOfRecords | None = None,
    ) -> None:
        """Read the checkpoint and make the handlers of ``HANDLERS`` over the module's file.

        Args:
            own: The module's own file, open for writing.
            limits: How many people may hold a batch, for the handler of the takes; None when no
                reader is wired, and no take then loses by the limit.
            experts: Reads the experts on hand at an answer's arrival, for the consensus rule's
                waiver of an absent expert; None when no reader is wired, and then no expert is
                waived.
            people: Reads who held a role in an organisation at a record's arrival. The handler
                of the threat category proposals counts a rejection only from a coordinator of
                its proposal's organisation (UC-37 P1). The handlers of the answers and of the
                takes count one only from a person who held the role that the work needs (UC-10
                E9), and an answer on a field restricted from its author stops counting (UC-02
                E15). None when no reader is wired: no rejection then counts at its arrival, and
                neither a role nor a restriction stops an answer or a take. The reader takes the
                organisation, so it stays apart from ``coordinators``.
            coordinators: Tells whether the author of a lift of the not-public mark was a
                coordinator of her own organisation at its arrival; None when no reader is wired,
                and then no lift counts. A lift asks only about its author (UC-11 V5), so this
                reader takes no organisation.
            models: Reads the detectors' thresholds and runs, which tell the detector's boxes that
                a person left as they were. None when no reader is wired, and then such a box
                matches no box of another person.
            exchanges: Tells which exchange of this computer brought a record, so that the report
                of an exchange lists the fields that it changed (UC-10 main.2); None when no
                reader is wired, and then no report lists a field.
        """
        # Some kinds of handler read outside services, so they get their ports here (C12 of
        # D-1066):
        # - the takes;
        # - the reassignments, which issue a take that waits for them;
        # - the consensus rule;
        # - the records that change who may still take a field, those by which an expert joins or
        #   leaves included, which may also start the experts' check;
        # - the records of FOLLOW_UPS, whose arrival may make such a check due;
        # - the threat category proposals;
        # - the lifts of the not-public mark;
        # - the answers and the field rows, which read the author's roles.
        # Every other handler comes from the table as it is.
        factories: dict[str, HandlerFactory[OwnFile]] = {
            **HANDLERS,
            **judged_handlers(experts, coordinators, people, models, exchanges),
            **expert_handlers(experts),
            **closing_handlers(experts),
            BatchAssignment.record_type: partial(
                _judged_assignment_handler,
                limits=limits,
                people=people,
                experts=experts,
                models=models,
                exchanges=exchanges,
            ),
            REASSIGNMENT: partial(
                ExpertsLeft.over,
                partial(reassignment_handler, limits=limits, people=people),
                closed_escalation_rows,
                experts=experts,
            ),
            ThreatCategoryProposal.record_type: partial(
                ThreatCategoryProposalHandler, people=people
            ),
            NOT_PUBLIC_MARK: partial(NotPublicMarkHandler, coordinators=coordinators),
        }
        factories |= {
            kind: partial(CheckFollower.over, factories[kind], follow_up, experts=experts)
            for kind, follow_up in FOLLOW_UPS.items()
        }
        self.subscriber: Final = Subscriber.over(Module.ANNOTATION, own, factories, REBUILT)

    @classmethod
    def reading_people(
        cls,
        people: PeopleView,
        models: ModelReads | None = None,
        exchanges: ExchangesOfRecords | None = None,
    ) -> Callable[[OwnFile], Self]:
        """Give the maker of the subscriber whose handlers read the other modules' views.

        The start holds the people view, so it wires the reader of the experts and of the
        coordinators here and makes the subscriber once the module's file is open (D-273, D-947,
        UC-37 P1). The consensus rule counts the places of each batch from the rows of that file,
        with the same experts, so that a take beyond the places does not count (D-370, UC-07 E7).

        Args:
            people: The read-only view of Synchronisation and membership's people.
            models: The read-only view of Models and datasets, or None where the start holds none.
            exchanges: The read-only view of the exchange log of Synchronisation and membership,
                or None where a test runs no exchange.

        Returns:
            The maker of the subscriber over the module's own file.
        """
        experts = ExpertsInForceView(people)
        return lambda own: cls(
            own,
            limits=ConsensusLimits(own, experts),
            experts=experts,
            people=people,
            coordinators=CoordinatorsInForceView(people),
            models=models,
            exchanges=exchanges,
        )

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return self.subscriber.checkpoint
