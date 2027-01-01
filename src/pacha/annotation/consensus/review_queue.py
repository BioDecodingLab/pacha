"""The review queue that the consensus rule derives: which fields wait for an expert, and why.

A field enters the queue for one of the following reasons, each a case of the rule (C56):

- «flag»: a flag stands among the field's current answers (D-246), or an answer names a coarser
  rank than PACHA asks of its species group (UC-02 V3), or the field became Final because the
  expert of either was waived (D-251, D-273). While that expert is waived, an Open field enters
  once a coarser rank than PACHA asks is Final, so that its species still reaches an expert;
- «sensitive species»: as many annotators as the rule asks beside one expert agree on a
  sensitive species' species, so the field goes to the experts (D-944, D-741), or the species
  became Final because its experts were waived (D-273);
- «answers disagree»: the answers to a species field agree on a coarser rank than PACHA asks,
  such as the genus, and name several species of it, so the species goes to the experts (D-293,
  D-702);
- «random check»: the draw takes the field's sequence once every field of it is Final, and an
  expert answers every Final field of it blind (D-721, D-734);
- «blank drawn for the audit»: the same draw takes a field Final as blank for the blank sweep
  (D-277).

Two more reasons come from records of their own, and the rule only tells whether each still waits:

- «doubted in an analysis»: an expert doubts a field behind a figure (UC-21 V16, D-1014). Her
  doubt waits while the field is not Final, whoever makes it Final (D-731);
- «disagreement of the audit»: the audit prefers another value (UC-47 V3.2). It waits on a Final
  field too, until an expert or a specialist answers after the audit's arrival (D-731, D-1091).

Queues stay derived, so no record carries an entry (D-265). Every computer derives the entries
from the arrival order that every computer shares (D-1091), and a replay rebuilds the same rows
(C52 of D-1079). A flag's entry keeps waiting after an expert answers a field that stays Open.
It stops when the field becomes Final or when the flagged answer no longer stands, because its
author replaced it or a coordinator discarded it (UC-06 V5, D-731). The entry of a coarser answer
follows the same rule, whatever the other answers name, and it stops too once a version of the
rule accepts the answer's rank (D-294). A sensitive species' entry stops waiting when its field
becomes Final (D-731), when an expert or a specialist agrees on the leader (D-741) or when too few
annotators still agree (UC-06 V5). The mark of that entry decides what annotators may answer, and
the experts' reads keep the field for a second expert until it is Final
(``pacha.annotation.doubt_reads``). The entry of answers that disagree stops when the field becomes
Final or once they disagree no more (UC-06 V5). A field made Final under the waiver is the
exception: its entry waits, still Final, until an expert's or a specialist's answer arrives
(D-251, D-273).

The draw runs each time every field of a sequence is Final, at the record that made the last field
Final (D-1085). The draw reads each field from its arrival on, since a field that waits is on its
author's computer alone. A record of the field gives that arrival or, after a refusal, the first
answer to the field that counts (D-370). A record that waits draws nothing, for the same reason.

The rows of a track that a counted removal ended stay out of the draw, since nobody answers them
(UC-02 V7.4). When that removal arrives after the other fields became Final, the drawn fields enter
the queue at the removal's arrival, and the draw still hashes the stamp of the last Final arrival.

A field that a batch asks of the sequence and that nobody answered yet has no row. It is work all
the same, so the sequence stays out of the draw until the field has one (D-269). A sequence whose
animals are all Final as blank is the one exception: a blank shows no animal to describe, so nobody
answers its other fields, and the draw still takes it (D-277). When a version of a field takes the
last unanswered one out of the batch, the sequence is drawn at that version's arrival (D-904).

A drawn field waits for its expert while it stays Final, even when another field of the
sequence leaves Final, since the check asks the expert for each Final field (D-731, D-935). An
expert's or a specialist's counted answer after the draw ends the wait, and the entry stays, no
longer waiting, when that answer or any later one takes the field out of Final. A later draw of
the sequence gives a new entry only to a field that has none or that left Final since its
earlier draw, so a field that stayed Final keeps its earlier entry. Each new entry carries the
arrival of the first draw that took the field: the experts' blind answers checked what the rule
had decided at that draw, and the validation report judges the rule by it (UC-47 V2, D-740).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.annotation.consensus.draw import draw
from pacha.annotation.consensus.judgement import DiscardedAnswers, FieldJudgement
from pacha.annotation.consensus.named_individuals import NamedIndividuals
from pacha.annotation.consensus.rule import EXPERT_ROLES, arrival_order
from pacha.shared_kernel.enumerations import FieldState, ReviewReason
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationId,
    OrganisationId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.review_waits import STANDING_EXPERT_ANSWER
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import FIELD_IN_FORCE, FIELDS_ASKED

FIELD_REASONS: Final = (
    ReviewReason.FLAG,
    ReviewReason.SENSITIVE_SPECIES,
    ReviewReason.ANSWERS_DISAGREE,
)
"""The reasons that a field's own answers give."""

DRAWN_REASONS: Final = (ReviewReason.RANDOM_CHECK, ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT)
"""The reasons that the draw of the field's sequence gives."""

# Whether the entry q of a doubt that a record of its own raised waits, and NULL for an entry of any
# other reason. A field that becomes Final leaves the queue, unless the audit named it: the
# audit then asks one expert to answer after it, in the order that every computer shares (D-731,
# UC-47 V3.2, D-1091). The statement names the state of the entry's row as f.state, and its standing
# answers of experts as expert_answer, with their row in the column animal. A read that foresees a
# discard gives both as the discard will leave them.
RECORDED_DOUBT_WAITS: Final = (
    "CASE q.reason"  # noqa: S608  # nosec B608  # Fixed text, no value.
    f" WHEN '{ReviewReason.DOUBTED_IN_AN_ANALYSIS.value}'"
    f" THEN f.state <> '{FieldState.FINAL.value}'"
    f" WHEN '{ReviewReason.DISAGREEMENT_OF_THE_AUDIT.value}'"
    f" THEN f.state <> '{FieldState.FINAL.value}' OR NOT EXISTS (SELECT 1 FROM expert_answer e"
    "  WHERE e.animal = f.id"
    "  AND (e.arrived_at, e.id) > (q.entered_queue_at, q.entered_queue_record))"
    " END"
)

# The doubt of a model's label never waits for an expert, so its entry keeps its mark (D-943).
_MARK_RECORDED_DOUBTS: Final = (
    "WITH expert_answer AS"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " (SELECT o.field_of_a_sequence AS animal, o.arrived_at, o.id"
    " FROM observation o JOIN answer a ON a.id = o.id"
    f" WHERE o.field_of_a_sequence = :field AND {STANDING_EXPERT_ANSWER})"
    f" UPDATE review_queue_entry AS q SET waiting = {RECORDED_DOUBT_WAITS}"
    " FROM field_of_a_sequence f WHERE f.id = q.field_of_a_sequence"
    " AND q.field_of_a_sequence = :field AND q.model_label IS NULL"
    f" AND q.reason IN ('{ReviewReason.DOUBTED_IN_AN_ANALYSIS.value}',"
    f" '{ReviewReason.DISAGREEMENT_OF_THE_AUDIT.value}')"
)


@dataclass(frozen=True)
class Draws:
    """The draws that took one field for one reason.

    Attributes:
        first: The arrival of the first draw that took it.
        latest: The arrival of the draw that gave its entry, from which it waits.
    """

    first: ArrivalKey
    latest: ArrivalKey


_NO_DRAW: Final[Mapping[ReviewReason, Draws]] = MappingProxyType({})


@dataclass(frozen=True)
class QueueEntry:
    """One reason for which a field entered the review queue.

    Attributes:
        reason: Why the field entered the queue.
        entered_queue_at: The arrival stamp of the record that sent it there (D-371).
        entered_queue_record: That record, which orders it among the records of its file (D-1091).
        waiting: Whether it still waits for the expert answers that its reason needs.
        first_drawn: The arrival of the first draw that took the field for this reason, or None
            when the field's own answers sent it there.
    """

    reason: ReviewReason
    entered_queue_at: dt.datetime
    entered_queue_record: RecordId
    waiting: bool
    first_drawn: ArrivalKey | None = None


@dataclass(frozen=True)
class DrawShares:
    """The rule version in force when a sequence's last field became Final (D-1095).

    Attributes:
        version: The version's number, which the draw hashes.
        random_check: The share of Final sequences drawn for the random check, 0.10 by default.
        blank_audit: The share of Final blanks drawn for the blank sweep, 0.10 by default.
    """

    version: int
    random_check: float
    blank_audit: float


@dataclass(frozen=True)
class SequenceDraw:
    """The draw of a sequence whose fields are all Final (D-1085).

    Attributes:
        last_final: The arrival of the record that made the sequence's last field Final, whose
            stamp the draw hashes.
        shares: The rule version in force at that arrival.
        last_ended: The arrival of the latest record that took away a field that nobody answers:
            the removal of its track, or the version of a field that its batch then stops asking.
            None when no such record arrived.
    """

    last_final: ArrivalKey
    shares: DrawShares
    last_ended: ArrivalKey | None = None

    @property
    def entered(self) -> ArrivalKey:
        """The arrival at which the drawn fields enter the queue.

        The sequence is Final once its last field is Final and no field waits without an answer, so
        the later of the two arrivals counts. An expert's answer before that arrival saw no
        draw, so it checks nothing (D-731).
        """
        ended = self.last_ended
        if ended is None or arrival_order(ended) < arrival_order(self.last_final):
            return self.last_final
        return ended


@dataclass(frozen=True)
class DrawnField:
    """One field of a sequence, as the draws of the sequence read it.

    Attributes:
        field: The field of the sequence.
        final_since: The arrival at which it last became Final, or None while it is not Final.
        blank: Whether it is Final as blank.
        checked: The latest arrival of an expert's or a specialist's counted answer on it, or None.
        earlier: For each drawn reason it holds an entry of, the draws that took it.
    """

    field: FieldOfASequenceId
    final_since: ArrivalKey | None
    blank: bool = False
    checked: ArrivalKey | None = None
    earlier: Mapping[ReviewReason, Draws] = _NO_DRAW

    def final_through(self, arrival: ArrivalKey) -> bool:
        """Tell whether the field has stayed Final from an arrival until now.

        Args:
            arrival: The arrival, such as a draw's.

        Returns:
            True when the field is Final and last became Final at or before the arrival.
        """
        return self.final_since is not None and (
            arrival_order(self.final_since) <= arrival_order(arrival)
        )

    def checked_after(self, arrival: ArrivalKey) -> bool:
        """Tell whether an expert's or a specialist's counted answer arrived after an arrival.

        Args:
            arrival: The arrival, such as a draw's.

        Returns:
            True when such an answer arrived later, in the order every computer shares (D-1091).
        """
        return self.checked is not None and arrival_order(self.checked) > arrival_order(arrival)


def field_entries(judgement: FieldJudgement) -> tuple[QueueEntry, ...]:
    """Give the entries that a field's own answers give it.

    Args:
        judgement: The field's judgement, with its history.

    Returns:
        One entry per reason for which the field ever waited, from the start of its latest
        spell; the judge decides when a Final field still waits (D-731, D-273).
    """
    history = judgement.history
    spells = (history.flag, history.sensitive, history.disagreement)
    return tuple(
        QueueEntry(reason, spell.since.stamp, spell.since.record, waiting=spell.holds)
        for reason, spell in zip(FIELD_REASONS, spells, strict=True)
        if spell is not None
    )


def drawn_entries(
    sequence: SequenceId, fields: Iterable[DrawnField], now: SequenceDraw | None
) -> dict[FieldOfASequenceId, tuple[QueueEntry, ...]]:
    """Give each field's entries from the draws of its sequence.

    Args:
        sequence: The sequence.
        fields: Every field of the sequence, with the entries that its earlier draws gave.
        now: The draw of the sequence, or None while a field is not Final.

    Returns:
        The drawn entries of each field that holds any. A drawn field waits while it stays
        Final and no expert or specialist has answered it since its draw (D-731, D-935).
    """
    value = None if now is None else draw(sequence, now.shares.version, now.last_final.stamp)
    found: dict[FieldOfASequenceId, tuple[QueueEntry, ...]] = {}
    for drawn in fields:
        taken = _taken(drawn, now, value)
        entries = tuple(
            QueueEntry(
                reason,
                draws.latest.stamp,
                draws.latest.record,
                waiting=drawn.final_through(draws.latest) and not drawn.checked_after(draws.latest),
                first_drawn=draws.first,
            )
            for reason in DRAWN_REASONS
            if (draws := _draws(drawn, reason, now, taken)) is not None
        )
        if entries:
            found[drawn.field] = entries
    return found


def _taken(
    drawn: DrawnField, now: SequenceDraw | None, value: float | None
) -> frozenset[ReviewReason]:
    if now is None or value is None:
        return frozenset()
    reasons = (
        (ReviewReason.RANDOM_CHECK, value < now.shares.random_check),
        (ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT, drawn.blank and value < now.shares.blank_audit),
    )
    return frozenset(reason for reason, chosen in reasons if chosen)


def _draws(
    drawn: DrawnField,
    reason: ReviewReason,
    now: SequenceDraw | None,
    taken: frozenset[ReviewReason],
) -> Draws | None:
    kept = drawn.earlier.get(reason)
    if now is not None and kept is not None and kept.latest == now.entered:
        # The draw at that arrival decides its own entry afresh, so drawing again changes nothing.
        # An earlier draw of the field stands, whatever this one decides.
        kept = None if kept.first == now.entered else Draws(first=kept.first, latest=kept.first)
    first = None if kept is None else kept.first
    if kept is not None and drawn.final_through(kept.latest):
        # The check asks the expert for every field that was Final at the draw, so a field that
        # stayed Final keeps its entry while another field of the sequence leaves Final and a
        # later draw passes (D-731, D-935).
        return kept
    if reason in taken and now is not None:
        return Draws(first=now.entered if first is None else first, latest=now.entered)
    # A field that left Final since its draw keeps the entry, which waits no more (D-731).
    return kept


# The version in force at an arrival is the latest that had arrived by then; a version is in
# force from its arrival until the next version's arrival (C12, D-1095). Records of one file
# share a stamp, so a version and an answer in one file are ordered by their records'
# identifiers, as every computer orders arrivals (D-1091).
_VERSION_AT: Final = (
    "SELECT number, random_check_share, blank_audit_share FROM consensus_rule"
    " WHERE organisation = ? AND (arrived_at, arrived_record) <= (?, ?)"
    " ORDER BY arrived_at DESC, arrived_record DESC LIMIT 1"
)
# A field whose record waits is on its author's computer alone, and a refused record creates none
# (D-370), so the draw reads a field from its arrival on, as the experts' check does. Every
# computer then draws the same sequences (D-1085).
# A row names the track whose counted removal ended it, so the draw leaves the row out from that
# removal's arrival on (UC-02 V7.4, D-1085). A row of a field answered once per sequence names no
# track, and a waiting removal has no arrival yet, so neither one leaves the draw.
# The observation type is the field whose list has a blank, as the places of a batch read it.
_FIELDS_OF: Final = (
    "SELECT f.id, f.state, f.final_stamp, f.final_record, f.final_blank, o.organisation,"
    " EXISTS (SELECT 1 FROM removal_record r WHERE r.removed = f.track"
    "  AND r.arrived_at IS NOT NULL),"
    " EXISTS (SELECT 1 FROM field_value v WHERE v.field = f.field AND v.camtrap_term = 'blank')"
    " FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
    " WHERE f.sequence = ? AND f.arrived_at IS NOT NULL ORDER BY f.id"
)
# A field with no row that the draw reads, because nobody answered it or because every animal that
# had it was removed.
_ASKED_WITHOUT_AN_ANSWER: Final = (
    f"SELECT 1 FROM {FIELDS_ASKED}"  # noqa: S608  # nosec B608  # Joins constants only.
    " WHERE m.sequence = ? AND NOT EXISTS (SELECT 1 FROM field_of_a_sequence f"
    f"  WHERE f.sequence = m.sequence AND f.field = q.observation_field AND {FIELD_IN_FORCE})"
    " LIMIT 1"
)
_SEQUENCES_OF_BATCH: Final = (
    "SELECT DISTINCT sequence FROM batch_membership WHERE batch = ? ORDER BY sequence"
)
_TRACKS_ENDED: Final = (
    "SELECT r.arrived_at, r.id FROM removal_record r JOIN track t ON t.id = r.removed"
    " WHERE t.sequence = ? AND r.arrived_at IS NOT NULL"
)
# The start of an entry, or the newest arrival on its field while no entry exists.
_WAIT_BEGAN: Final = (
    "SELECT entered_queue_at, entered_queue_record FROM review_queue_entry WHERE id = ?1"
    " UNION ALL SELECT * FROM (SELECT arrived_at, id FROM observation"
    "  WHERE field_of_a_sequence = ?2 AND arrived_at IS NOT NULL"
    "  ORDER BY arrived_at DESC, id DESC LIMIT 1) LIMIT 1"
)
# Only an expert's or a specialist's counted answer checks a drawn field (D-731).
_EXPERT_ANSWERS: Final = (
    "SELECT b.field_of_a_sequence, b.arrived_at, b.id FROM observation b"
    " JOIN answer a ON a.id = b.id JOIN field_of_a_sequence f ON f.id = b.field_of_a_sequence"
    " WHERE f.sequence = ? AND a.counted = 1 AND b.arrived_at IS NOT NULL"
    " AND a.author_role IN (SELECT value FROM json_each(?))"
)
_DRAWN_BEFORE: Final = (
    "SELECT q.field_of_a_sequence, q.reason, q.first_drawn_at, q.first_drawn_record,"
    " q.entered_queue_at, q.entered_queue_record"
    " FROM review_queue_entry q JOIN field_of_a_sequence f ON f.id = q.field_of_a_sequence"
    " WHERE f.sequence = ? AND q.first_drawn_record IS NOT NULL"
    " AND q.reason IN (SELECT value FROM json_each(?))"
)


class ReviewQueue:
    """Derives the review queue's entries of the fields that the rule judged again."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection to Annotation's own file. The methods that write entries need
                the subscriber's transaction open on it.
        """
        self._connection = connection

    def entries_without(
        self, discarded: DiscardedAnswers
    ) -> dict[FieldOfASequenceId, tuple[QueueEntry, ...]]:
        """Give the entries that a discard will leave, before its record arrives (UC-07 V1.2).

        A discard may also start the draw of a sequence anew. These entries leave that draw out,
        since it runs once the discard arrives.

        Args:
            discarded: The answers that the act discards, with the judgements that it leaves.

        Returns:
            For each field judged again, the entries that its answers and its earlier draws give. An
            entry that a record of its own raised is not among them.
        """
        judged = discarded.judged
        found = {
            field: field_entries(judgement) + self._to_confirm_without(field, judgement, discarded)
            for field, judgement in judged.items()
        }
        for field, entries in self._drawn_already(judged, without=discarded.answers).items():
            found[field] += entries
        return found

    def _to_confirm_without(
        self, field: FieldOfASequenceId, judgement: FieldJudgement, discarded: DiscardedAnswers
    ) -> tuple[QueueEntry, ...]:
        # The two causes of CorrectionQueue, read as the discard leaves them (D-286, D-865).
        spell = judgement.history.to_confirm
        if spell is not None and spell.holds:
            since = spell.since
        elif NamedIndividuals(self._connection).asks_another(
            field, judgement.state, discarded.answers
        ):
            # A wait that the discard itself begins has no start before the discard arrives, so the
            # entry carries the newest arrival on the field meanwhile.
            entry = str(entry_identifier(field, ReviewReason.INDIVIDUAL_TO_CONFIRM))
            since = _key(*self._connection.execute(_WAIT_BEGAN, (entry, str(field))).fetchone())
        else:
            return ()
        reason = ReviewReason.INDIVIDUAL_TO_CONFIRM
        return (QueueEntry(reason, since.stamp, since.record, waiting=True),)

    def keep(self, field: FieldOfASequenceId, judgement: FieldJudgement) -> None:
        """Write the entries that a field's own answers give it, in place of the earlier ones.

        The doubts that records of their own raised keep their entries, and only their marks follow
        the judgement.

        Args:
            field: The field of the sequence.
            judgement: The judgement just written for it.
        """
        self._replace(field, FIELD_REASONS, field_entries(judgement))
        mark_recorded_doubts(self._connection, field)

    def keep_without_a_draw(self, judged: Mapping[FieldOfASequenceId, FieldJudgement]) -> None:
        """Write the entries that some judgements give, before the record behind them arrives.

        The preview of late answers judges the fields as a coordinator's decision would leave them
        (CE-7). A draw reads the arrival stamp of the record that made the last field Final, and the
        decision has none yet (D-1085). No sequence is therefore drawn here, and only the entries of
        earlier draws follow the judgements.

        Args:
            judged: Each field of a sequence with its judgement.
        """
        for field, judgement in judged.items():
            self.keep(field, judgement)
        for field, entries in self._drawn_already(judged).items():
            self._replace(field, DRAWN_REASONS, entries)

    def _drawn_already(
        self,
        judged: Mapping[FieldOfASequenceId, FieldJudgement],
        *,
        without: frozenset[ObservationId] = frozenset(),
    ) -> dict[FieldOfASequenceId, tuple[QueueEntry, ...]]:
        """Give the entries of the earlier draws, as some judgements leave them.

        Args:
            judged: Each field judged again, with its judgement.
            without: The answers that a discard takes away, which end no wait.

        Returns:
            The entries of each of the fields that an earlier draw took.
        """
        found: dict[FieldOfASequenceId, tuple[QueueEntry, ...]] = {}
        for sequence in sequences_of(self._connection, judged):
            checked = self._expert_answers(sequence, without)
            fields = [
                DrawnField(
                    field,
                    judged[field].history.final_since,
                    checked=checked.get(field),
                    earlier=MappingProxyType(earlier),
                )
                for field, earlier in self._drawn_before(sequence).items()
                if field in judged
            ]
            found.update(drawn_entries(sequence, fields, now=None))
        return found

    def draw_sequences_of(self, fields: Iterable[FieldOfASequenceId]) -> None:
        """Draw again the sequence of each field, since a field's change may start or end a draw.

        Args:
            fields: The fields judged again at the arrival of a record.
        """
        for sequence in sequences_of(self._connection, fields):
            self._draw(sequence)

    def draw_sequences_in(self, batch: BatchId, arrival: ArrivalKey) -> None:
        """Draw again the sequences of a batch that asks other fields than before (D-904).

        Example: the batch stops asking the sex, which nobody had answered on a sequence whose
        other fields are Final. Nothing is left to answer there, so the draw takes the sequence or
        leaves it out at this arrival.

        Args:
            batch: The annotation batch whose asked fields changed.
            arrival: The arrival of the field's version that changed them.
        """
        for (sequence,) in self._connection.execute(_SEQUENCES_OF_BATCH, (str(batch),)).fetchall():
            self._draw(SequenceId(uuid.UUID(str(sequence))), arrival)

    def _draw(self, sequence: SequenceId, asks_changed: ArrivalKey | None = None) -> None:
        rows = [
            _FieldRow.read(row) for row in self._connection.execute(_FIELDS_OF, (str(sequence),))
        ]
        kept = [row for row in rows if not row.ended]
        checked = self._expert_answers(sequence)
        earlier = self._drawn_before(sequence)
        fields = [
            DrawnField(
                row.field,
                row.final_since,
                row.final_blank,
                checked.get(row.field),
                earlier=MappingProxyType(earlier.get(row.field, {})),
            )
            for row in kept
        ]
        last = None if self._waits_for_an_answer(sequence, kept) else _last_final(fields)
        shares = None if last is None else self._shares_at(kept[0].organisation, last)
        now = (
            None
            if last is None or shares is None
            else SequenceDraw(last, shares, self._last_ended(sequence, asks_changed))
        )
        drawn = drawn_entries(sequence, fields, now)
        for final in fields:
            self._replace(final.field, DRAWN_REASONS, drawn.get(final.field, ()))
        for row in rows:
            if row.ended:
                # Nobody answers an ended track's rows, so no expert could end a drawn wait
                # there, and the rows leave the draw with their entries (UC-02 V7.4).
                self._replace(row.field, DRAWN_REASONS, ())

    def _waits_for_an_answer(self, sequence: SequenceId, kept: Sequence["_FieldRow"]) -> bool:
        types = [row.final_blank for row in kept if row.is_type]
        if types and all(types):
            return False
        asked = self._connection.execute(_ASKED_WITHOUT_AN_ANSWER, (str(sequence),)).fetchone()
        return asked is not None

    def _last_ended(
        self, sequence: SequenceId, asks_changed: ArrivalKey | None
    ) -> ArrivalKey | None:
        ended = [
            *([] if asks_changed is None else [asks_changed]),
            *(
                _key(stamp, record)
                for stamp, record in self._connection.execute(_TRACKS_ENDED, (str(sequence),))
            ),
        ]
        return max(ended, key=arrival_order, default=None)

    def _expert_answers(
        self, sequence: SequenceId, without: frozenset[ObservationId] = frozenset()
    ) -> dict[FieldOfASequenceId, ArrivalKey]:
        roles = json.dumps(sorted(role.value for role in EXPERT_ROLES))
        latest: dict[FieldOfASequenceId, ArrivalKey] = {}
        for field, stamp, record in self._connection.execute(
            _EXPERT_ANSWERS, (str(sequence), roles)
        ):
            key = _key(stamp, record)
            if key.record in without:
                continue
            known = latest.get(_field_of(field))
            if known is None or arrival_order(key) > arrival_order(known):
                latest[_field_of(field)] = key
        return latest

    def _drawn_before(
        self, sequence: SequenceId
    ) -> dict[FieldOfASequenceId, dict[ReviewReason, Draws]]:
        reasons = json.dumps([reason.value for reason in DRAWN_REASONS])
        earlier: dict[FieldOfASequenceId, dict[ReviewReason, Draws]] = {}
        for field, reason, first_stamp, first_record, stamp, record in self._connection.execute(
            _DRAWN_BEFORE, (str(sequence), reasons)
        ):
            earlier.setdefault(_field_of(field), {})[ReviewReason(reason)] = Draws(
                first=_key(first_stamp, first_record), latest=_key(stamp, record)
            )
        return earlier

    def _shares_at(self, organisation: OrganisationId, last: ArrivalKey) -> DrawShares | None:
        found = self._connection.execute(
            _VERSION_AT, (str(organisation), to_column(last.stamp), str(last.record))
        ).fetchone()
        if found is None:
            # No version had arrived by then, so no rule decides the draw and the sequence
            # stays out; the founding's version arrives with an organisation's first records.
            return None
        number, random_check, blank_audit = found
        return DrawShares(int(number), float(random_check), float(blank_audit))

    def _replace(
        self,
        field: FieldOfASequenceId,
        reasons: Iterable[ReviewReason],
        entries: Iterable[QueueEntry],
    ) -> None:
        # The rule owns only the entries of its own reasons. An expert's doubt from an analysis and
        # a disagreement of the audit come from records of their own, so their rows stay, and
        # mark_recorded_doubts alone changes whether they wait (A105, D-1014, UC-47 V3.2).
        self._connection.execute(
            "DELETE FROM review_queue_entry WHERE field_of_a_sequence = ?"
            " AND reason IN (SELECT value FROM json_each(?))",
            (str(field), json.dumps([reason.value for reason in reasons])),
        )
        self._connection.executemany(
            "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
            " field_of_a_sequence, entered_queue_record, first_drawn_at, first_drawn_record)"
            " VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?)",
            [
                (
                    str(entry_identifier(field, entry.reason)),
                    entry.reason.value,
                    to_column(entry.entered_queue_at),
                    entry.waiting,
                    str(field),
                    str(entry.entered_queue_record),
                    None if entry.first_drawn is None else to_column(entry.first_drawn.stamp),
                    None if entry.first_drawn is None else str(entry.first_drawn.record),
                )
                for entry in entries
            ],
        )


def mark_recorded_doubts(connection: sqlite3.Connection, field: FieldOfASequenceId) -> None:
    """Write whether each doubt that a record of its own raised on a field still waits.

    The judge calls it after each judgement of the field. The handler of an expert's doubt calls it
    too, once the entry is in the queue, since a doubt that arrives on a Final field never waits.
    Every order of receiving the records therefore leaves the same marks (C52 of D-1079).

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        field: The field of the sequence. An entry whose field has no row yet stays as it is, and
            the judge marks it once the row arrives.
    """
    connection.execute(_MARK_RECORDED_DOUBTS, {"field": str(field)})


def sequences_of(
    connection: sqlite3.Connection, fields: Iterable[FieldOfASequenceId]
) -> list[SequenceId]:
    """Give the sequences that hold the given fields of a sequence.

    Args:
        connection: The connection to Annotation's own file.
        fields: The fields of a sequence that a judge wrote.

    Returns:
        Each sequence once, in the order of their identifiers.
    """
    found = connection.execute(
        "SELECT DISTINCT sequence FROM field_of_a_sequence"
        " WHERE id IN (SELECT value FROM json_each(?)) ORDER BY sequence",
        (json.dumps(sorted(str(field) for field in fields)),),
    ).fetchall()
    return [SequenceId(uuid.UUID(str(row[0]))) for row in found]


def entry_identifier(field: FieldOfASequenceId, reason: ReviewReason) -> uuid.UUID:
    """Give the identifier of a field's entry for one reason, the same on every computer.

    Args:
        field: The field of the sequence.
        reason: The reason of the entry.

    Returns:
        The identifier, derived from the field and the reason (C52 of D-1079).
    """
    return uuid.uuid5(field, f"annotation: review queue: {reason.value}")


def _last_final(fields: Sequence[DrawnField]) -> ArrivalKey | None:
    # A sequence is Final when every field of it is Final, and the record that made its last
    # field Final is the latest of their arrivals (D-1085).
    known = [final.final_since for final in fields if final.final_since is not None]
    if not fields or len(known) < len(fields):
        return None
    return max(known, key=arrival_order)


@dataclass(frozen=True)
class _FieldRow:
    """One field of a sequence, as the draw reads it from Annotation's own file."""

    field: FieldOfASequenceId
    final_since: ArrivalKey | None
    final_blank: bool
    organisation: OrganisationId
    ended: bool
    is_type: bool

    @classmethod
    def read(cls, row: Sequence[object]) -> "_FieldRow":
        """Name each column of a row that `_FIELDS_OF` returns.

        Args:
            row: The row, in the column order of `_FIELDS_OF`.

        Returns:
            The row with each column named; a field that is not Final has no arrival.
        """
        field, state, stamp, record, blank, organisation, ended, is_type = row
        final = state == FieldState.FINAL.value and stamp is not None and record is not None
        return cls(
            _field_of(field),
            _key(stamp, record) if final else None,
            bool(blank),
            OrganisationId(uuid.UUID(str(organisation))),
            bool(ended),
            bool(is_type),
        )


def _key(stamp: object, record: object) -> ArrivalKey:
    return ArrivalKey(dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record))))


def _field_of(text: object) -> FieldOfASequenceId:
    return FieldOfASequenceId(uuid.UUID(str(text)))
