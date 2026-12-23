"""The subscriber of Models and datasets, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``HANDLERS`` to its handler, first when the record
joins the outbox and again when it arrives (pacha.shared_kernel.bus).

The handlers serve the run after a card's import (D-833, pacha.models.classification):

- ``MediumImported`` keeps each medium's card, sequence and copy from Media's records, since
  this module never reads Media's file (D-1057).
- ``SequenceRecorded`` marks a sequence that this computer grouped as owed a run. Only a record
  that still waits was made here, so a sequence that another computer grouped never runs here.
  A record that withdraws a sequence from annotation marks nothing owed and takes the sequence
  out of the runs still to start (D-302).
- ``ScopedRunRecorded`` applies the module's own InferenceRun records to its rows.

The handlers of ``pacha.models.follow_records`` serve the filling model and the check of a
reference photo (UC-02 V1, V14; UC-49 main-create.2): ``BoxMirrored`` and ``BoxRemovalMirrored``
keep the boxes of each track, ``StretchRefilled`` keeps the stretch that fill_stretch asked to
fill, and ``ReferencePhotoGiven`` keeps the photo that an expert gave on this computer.

Each handler leaves the same rows after a second handing (C52 of D-1079): the first keeps the
record that ranks highest, the second writes on the record's identifiers, and the last keeps the
later of two records of one row (D-1091).

The handlers of ``pacha.models.records`` keep the models themselves (UC-27, UC-28):
``ModelHandler`` derives each model from its Model records, ``ActHandler`` keeps a removal or a
weights deletion, and ``FileGoneWithSizeHandler`` keeps a weights file gone from the cloud store.

The handlers of ``pacha.models.change_records`` keep what other modules change under this
module's work: an accepted proposal, a blanked answer, a moved medium, a deployment's station
and a sequence that a regrouping on any computer removed. ``MediumRecorded`` keeps both the copy
of a medium and its move.

The handlers of ``pacha.models.job_settings`` keep the settings of UC-26: ``SettingRecorded``
keeps a change of a job's current or comparison model or of a detector's threshold, and derives
the rows that the change gives, and ``ChoiceNoticeRecorded`` keeps the notice of an expert who is
choosing.
"""

import uuid
from collections.abc import Callable, Mapping
from functools import partial
from types import MappingProxyType
from typing import Final, Literal, Self

from pydantic import BaseModel

from pacha.models.change_records import (
    AnswerRecorded,
    DeploymentStationKept,
    MediumMoved,
    Reading,
    SequenceRemoved,
    read_keys,
)
from pacha.models.follow_records import (
    BoxMirrored,
    BoxRemovalMirrored,
    ReferencePhotoGiven,
    StretchRefilled,
)
from pacha.models.job_settings import (
    COMPARISON_MODELS,
    CURRENT_MODELS,
    THRESHOLDS,
    ChoiceNoticeRecorded,
    SettingRecorded,
)
from pacha.models.records import (
    DELETIONS,
    REMOVALS,
    ActHandler,
    FileGoneWithSizeHandler,
    ModelHandler,
    RecordType,
)
from pacha.models.run_bodies import InferenceRunBody
from pacha.models.version_records import (
    PART_TABLES,
    BegunHandler,
    BegunRemovalHandler,
    LineHandler,
    VersionHandler,
    VersionRemovalHandler,
)
from pacha.shared_kernel.bus import EVERY_ROW, DerivedRows, HandlerFactory, Subscriber
from pacha.shared_kernel.coordinators import CoordinatorsInForce, CoordinatorsInForceView
from pacha.shared_kernel.enumerations import InferenceRunState
from pacha.shared_kernel.files import Module, OwnFile, to_column
from pacha.shared_kernel.identifiers import CardId, MediaId, SequenceId
from pacha.shared_kernel.records import Record, Verdict, sequence_opened_by
from pacha.shared_kernel.values import ArrivalKey, Fingerprint, Interval
from pacha.shared_kernel.views import PeopleView


class _MediumReading(Reading):
    id: MediaId
    card: CardId
    sequence: SequenceId
    store_path: str
    fingerprint: Fingerprint


class _SequenceReading(Reading):
    id: SequenceId
    # Media writes a flag as 1 or 0 (pacha.media.records). A body without the key keeps its
    # sequence in annotation, as an import's grouping does.
    withdrawn: Literal[0, 1] = 0


def _read[B: BaseModel](reading: type[B], record: Record) -> B | None:
    """Read the keys that a handler needs, or None for a record that the check refused (D-370)."""
    if record.verdict is Verdict.NOT_COUNTED:
        return None
    return read_keys(reading, record)


def _rank(sequence: str, opened: str, recorded_at: str, record: str) -> tuple[bool, str, str]:
    """Rank a record of a medium: the grouping's records first, then the later record (D-1091).

    A medium's first record names the sequence that the medium opens, and the grouping after the
    card's last file names the sequence that the medium joins. Two computers may both record one
    file, so the other computer's first record can come after the grouping and name a sequence
    that never exists. The grouping's record therefore outranks every first record, whatever
    their times (MI19 in docs/design/media.md). A record's time comes from the trusted clock
    (D-371), and its identifier breaks a tie, so every computer keeps the same record.
    """
    return (sequence != opened, recorded_at, record)


class MediumImported:
    """Keeps a medium's card, sequence and copy from its ranking CardMedium record (D-833)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the medium's row, unless a record of the medium that ranks higher already set it.

        Args:
            record: A CardMedium record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The row follows from the record's body and time alone.
        body = _read(_MediumReading, record)
        if body is None:
            return
        opened = str(sequence_opened_by(body.card, body.fingerprint))
        found = self._own.connection.execute(
            "SELECT sequence, recorded_at, record FROM imported_medium WHERE id = ?",
            (str(body.id),),
        ).fetchone()
        given = _rank(
            str(body.sequence), opened, str(to_column(record.time)), str(record.identifier)
        )
        if (
            found is not None
            and _rank(str(found[0]), opened, str(found[1]), str(found[2])) >= given
        ):
            return
        self._own.connection.execute(
            "INSERT OR REPLACE INTO imported_medium"
            " (id, card, sequence, store_path, recorded_at, record) VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(body.id),
                str(body.card),
                str(body.sequence),
                body.store_path,
                to_column(record.time),
                str(record.identifier),
            ),
        )


class MediumRecorded:
    """Keeps a CardMedium record: the medium's copy and, for a moved medium, its deployment.

    It replaces MediumImported on the line of CardMedium, which reads a move too. The class has a
    new name because the module's file names each handler's class, so the subscriber replays
    every record at the first start that finds the new name (pacha.shared_kernel.bus).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the two handlers that read the record.

        Args:
            own: The module's own file.
        """
        self._imported = MediumImported(own)
        self._moved = MediumMoved(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep what the record says of the medium's copy and of its move.

        Args:
            record: A CardMedium record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        self._imported.handle(record, arrival)
        self._moved.handle(record, arrival)


class SequenceRecorded:
    """Reacts to a Sequence record of Media: the grouping of an import, or a withdrawal.

    A grouping made on this computer marks its sequence owed the run after its import (D-833).
    The bus hands a record while it waits only on the computer that made it, so the waiting
    handing alone marks the sequence. The row stays through every replay, and its run marks it
    taken, so a restart that hands the waiting record again starts no second run.

    A record that withdraws a sequence from annotation is no signal of an import (D-302; UC-14
    E13.2). It marks nothing owed and keeps a row that ``start_owed`` reads, so an owed sequence
    that no run took yet gets none, in whichever order the two records come.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep or drop a withdrawal, or mark the sequence owed when this computer grouped it.

        Args:
            record: A Sequence record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        connection = self._own.connection
        if record.verdict is Verdict.NOT_COUNTED:
            # A refused withdrawal leaves its sequence in annotation, so a run may still take it
            # (D-370).
            connection.execute(
                "DELETE FROM withdrawn_sequence WHERE record = ?", (str(record.identifier),)
            )
            return
        body = _read(_SequenceReading, record)
        if body is None:
            return
        if body.withdrawn:
            connection.execute(
                "INSERT OR IGNORE INTO withdrawn_sequence (record, sequence) VALUES (?, ?)",
                (str(record.identifier), str(body.id)),
            )
            return
        if arrival is not None:
            return
        connection.execute(
            "INSERT OR IGNORE INTO classification_owed (sequence, grouped_by, taken)"
            " VALUES (?, ?, 0)",
            (str(body.id), str(record.author)),
        )


class ScopedRunRecorded:
    """Applies an InferenceRun record of this module to its run, model uses and sequences.

    It replaces RunRecorded, which kept every run as one over the usual settings and the media as
    taken, with no batch, deployment or survey. The class has a new name because the module's
    file names each handler's class, so the subscriber replays every record into the file at the
    first start that finds the new name (pacha.shared_kernel.bus).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the run's row from the later of its two records, its links and its arrival.

        Args:
            record: An InferenceRun record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = _read(InferenceRunBody, record)
        if body is None:
            return
        connection = self._own.connection
        run = str(body.id)
        for use in body.model_uses:
            connection.execute(
                "INSERT OR REPLACE INTO model_use"
                " (id, role, untested_when_run, detection_threshold, inference_run, model)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    # One use per run and model, so the identifier follows from the two.
                    str(uuid.uuid5(body.id, str(use.model))),
                    use.role.value,
                    int(use.untested_when_run),
                    use.detection_threshold,
                    run,
                    str(use.model),
                ),
            )
        connection.executemany(
            "INSERT OR IGNORE INTO run_sequence (inference_run, sequence) VALUES (?, ?)",
            [(run, str(sequence)) for sequence in body.sent_sequences],
        )
        if not self._holds_later(run, record, body):
            self._write_row(run, record, body)
        if arrival is not None:
            # Only the arrival of the record that the row holds counts, since the record that
            # started a run can arrive after the one that finished it (D-926, D-1091).
            connection.execute(
                "UPDATE inference_run SET arrived_at = ? WHERE id = ? AND record = ?",
                (to_column(arrival.stamp), run, str(record.identifier)),
            )

    def _write_row(self, run: str, record: Record, body: InferenceRunBody) -> None:
        self._own.connection.execute(
            "INSERT OR REPLACE INTO inference_run (id, state, period, stop_reason,"
            " uses_usual_settings, uses_brighter_copy, media_not_read, batch, deployments,"
            " survey, cards, covered_sequences, started_by, recorded_at, record)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                run,
                body.state.value,
                None
                if body.started_at is None
                else to_column(Interval(body.started_at, body.ended_at)),
                None if body.stop_reason is None else body.stop_reason.value,
                int(body.uses_usual_settings),
                int(body.uses_brighter_copy),
                body.media_not_read,
                None if body.batch is None else str(body.batch),
                to_column(frozenset(body.deployments)),
                None if body.survey is None else str(body.survey),
                to_column(frozenset(body.cards)),
                to_column(frozenset(body.covered_sequences)),
                None if body.started_by is None else str(body.started_by),
                to_column(record.time),
                str(record.identifier),
            ),
        )

    def _holds_later(self, run: str, record: Record, body: InferenceRunBody) -> bool:
        """Tell whether the run's row already holds a later record than this one.

        The later trusted time decides (D-371). Two records of one run may share a millisecond,
        such as the start and the end of a small run, and the order of their identifiers is then
        random (D-1091), so the later step of the run's life decides before the identifier. A
        retried run goes from Interrupted back to Running or Queued, and its new record is the
        later by its time (D-815, D-856).
        """
        found = self._own.connection.execute(
            "SELECT state, recorded_at, record FROM inference_run WHERE id = ?", (run,)
        ).fetchone()
        if found is None:
            return False
        held = (str(found[1]), _STEP[InferenceRunState(str(found[0]))], str(found[2]))
        offered = (str(to_column(record.time)), _STEP[body.state], str(record.identifier))
        return held >= offered


_STEP: Final = MappingProxyType(
    {
        InferenceRunState.QUEUED: 0,
        InferenceRunState.RUNNING: 1,
        InferenceRunState.WAITING_FOR_ROOM: 1,
        InferenceRunState.OUT_ON_AN_HPC: 1,
        InferenceRunState.INTERRUPTED: 1,
        InferenceRunState.FINISHED: 2,
        InferenceRunState.FAILED: 2,
    }
)
"""The step of a run's life that each state of its records marks, in the order they follow.

A run moves between its working states in both directions, such as from Interrupted back to
Running (D-815, D-856), so those states share one step and their trusted times order them.
"""


# The map from record type to the maker of its handler. A new reaction is one handler class,
# one line here and its rows in REBUILT (C13 of D-1066). A version that changes what a handler
# derives writes a new handler class and names it on its line here, because the module's file
# keeps the class of each type's handler and an edit inside the earlier class would go unseen.
# At the next start, the subscriber finds the changed declaration, clears the rows of REBUILT and
# replays every record (pacha.shared_kernel.bus).
HANDLERS: Final[Mapping[str, HandlerFactory[OwnFile]]] = MappingProxyType(
    {
        RecordType.MODEL: ModelHandler,
        RecordType.MODEL_REMOVAL: lambda own: ActHandler(own, REMOVALS),
        RecordType.WEIGHTS_DELETION: lambda own: ActHandler(own, DELETIONS),
        RecordType.FILE_DELETED_FOR_GOOD: FileGoneWithSizeHandler,
        RecordType.LINE_OF_VERSIONS: LineHandler,
        RecordType.DATASET_VERSION: VersionHandler,
        RecordType.DATASET_VERSION_REMOVAL: VersionRemovalHandler,
        RecordType.BEGUN_VERSION: BegunHandler,
        RecordType.BEGUN_VERSION_REMOVAL: BegunRemovalHandler,
        "CardMedium": MediumRecorded,
        "Sequence": SequenceRecorded,
        "SequenceRemoval": SequenceRemoved,
        "Deployment": DeploymentStationKept,
        "Answer": AnswerRecorded,
        "InferenceRun": ScopedRunRecorded,
        "BoundingBox": BoxMirrored,
        "RemovalRecord": BoxRemovalMirrored,
        "StretchRefill": StretchRefilled,
        "ReferencePhoto": ReferencePhotoGiven,
        RecordType.CURRENT_MODEL: lambda own: SettingRecorded(own, CURRENT_MODELS),
        RecordType.COMPARISON_MODEL: lambda own: SettingRecorded(own, COMPARISON_MODELS),
        RecordType.DETECTOR_THRESHOLD: lambda own: SettingRecorded(own, THRESHOLDS),
        RecordType.CHOICE_NOTICE: ChoiceNoticeRecorded,
    }
)

# The rows that the handlers derive from records, by table. A table that only the handlers
# write maps to EVERY_ROW; a table that also holds rows that no record gives maps to
# DerivedRows.where, with the column and the values that mark the derived rows. When a record
# lands before the checkpoint, the subscriber clears these rows and replays every arrived
# record, and every other row stays (pacha.shared_kernel.bus).
# The owed sequences, boxes and photos stay out: their job marks them taken, a change that no
# record gives.
_DERIVED_TABLES: Final = (
    "model_record",
    "model",
    "detector",
    "classifier",
    "model_removal",
    "weights_deletion",
    "file_deleted_for_good",
    "imported_medium",
    "moved_medium",
    "deployment_station",
    "accepted_proposal",
    "blanked_answer",
    "removed_sequence",
    "withdrawn_sequence",
    "inference_run",
    "model_use",
    "run_sequence",
    "track_box",
    "removed_box",
    "line_of_versions",
    "dataset_version",
    *PART_TABLES,
    "begun_version",
    "begun_removal",
    "version_removal",
    "setting_record",
    "job_setting",
    "choice_notice",
)
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    dict.fromkeys(_DERIVED_TABLES, EVERY_ROW)
)


class ModelsSubscriber:
    """Reacts to the records that Models and datasets subscribes to (D-1056).

    The subscriber keeps its checkpoint, the arrival position of the last record it handled, in
    the module's own file. It catches up from the record files at every start and handles a
    record twice without effect (C52 of D-1079, D-1091). It keeps one adapter per old version of
    each record type that the module owns (D-1093).

    Attributes:
        subscriber: The shared kernel's subscriber, which the bus calls.
    """

    def __init__(self, own: OwnFile, coordinators: CoordinatorsInForce | None = None) -> None:
        """Read the checkpoint and make the handlers of ``HANDLERS`` over the module's file.

        Args:
            own: The module's own file, open for writing.
            coordinators: Tells whether the author of a blanking was a coordinator at its
                arrival, which the handler of an Answer reads.
        """
        factories: dict[str, HandlerFactory[OwnFile]] = {
            **HANDLERS,
            "Answer": partial(AnswerRecorded, coordinators=coordinators),
        }
        self.subscriber: Final = Subscriber.over(Module.MODELS, own, factories, REBUILT)

    @classmethod
    def reading_people(cls, people: PeopleView) -> Callable[[OwnFile], Self]:
        """Give the maker of the subscriber whose handlers read the people view.

        The start holds the people view, so it wires the reader of the coordinators here and
        makes the subscriber once the module's file is open (D-190).

        Args:
            people: The read-only view of Synchronisation and membership's people.

        Returns:
            The maker of the subscriber over the module's own file.
        """
        return partial(cls, coordinators=CoordinatorsInForceView(people))

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return self.subscriber.checkpoint
