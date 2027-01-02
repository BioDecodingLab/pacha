"""The steps of UC-06 that change or end a batch: V2, V6, V8, V9 and V10.

A coordinator opens batches over cards of invented sequences, annotators take them and answer, and
the coordinator deletes, cancels, frees, splits, moves or discards. The world lands each act's
records as one file that reaches the module, as the cloud store hands a file back (D-370), and
reads each result through the queries of the use case. The steps that wait for what no merged
task builds report pending at that step, with the operation they wait for.
"""

# pylint: disable=protected-access  # The steps run over the helpers of the scenario that owns them.

import dataclasses
import datetime as dt
import re
import uuid
from collections.abc import Callable
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import (
    BatchChange,
    BatchChangeResult,
    Notice,
    PartitionScope,
    RuleEffect,
)
from pacha.shared_kernel.enumerations import (
    AnswerDisposition,
    AssignmentState,
    BatchFilter,
    BatchState,
    ChangeKind,
    FieldKind,
    FieldState,
    NotCountedReason,
    NoticeKind,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldValueId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import new_record_id
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.annotation_founding import founding_record
from tests.support.answering import Answering, chose
from tests.support.answers import given_value
from tests.support.assign_queries import give_value
from tests.support.batch_acts import batch_change
from tests.support.clock import START
from tests.support.late_desk import LateDesk
from tests.support.media_world import MediaWorld, jpeg, local
from tests.support.partition_data import field_id, hold, station
from tests.support.scenario_worlds import ShellBeside
from tests.support.take import Scene

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_06 import PartitionScenario

FLOWS: Final = frozenset({"V2", "V6", "V8", "V9", "V10"})
"""The flows that these steps run."""
_SPECIES: Final = "Especie"
_COUNT: Final = "Cuenta"
_SIZE: Final = 1_000
"""The bytes of a batch's media on the computer."""
_CLOCK_ERROR: Final = dt.timedelta(hours=2)
"""How far the camera's clock was wrong when the card was first imported (D-1036)."""


def _card_with_the_right_time(count: int) -> dict[str, bytes]:
    """Make a card of invented photos ten minutes apart, so that each one is a sequence."""
    start = local(2025, 10, 5, 8, 0)
    return {
        f"DCIM/100MEDIA/IMG_{number:04d}.JPG": jpeg(start + dt.timedelta(minutes=10 * number))
        for number in range(count)
    }


class ChangeSteps:  # pylint: disable=too-many-public-methods,too-many-instance-attributes  # One scene of five flows.
    """Performs the steps of V2, V6, V8, V9 and V10 over the world of one scenario."""

    def __init__(self, scenario: "PartitionScenario") -> None:
        """Keep the scenario whose world the steps arrange.

        Args:
            scenario: The coordinator's session of partitioning.
        """
        self._s = scenario
        self._landed = 0
        self._given_her_role = False
        self._scene = Scene(scenario.world)
        self._batches: dict[str, BatchId] = {}
        self._stations: dict[str, str] = {}
        self._sequences: dict[str, list[SequenceId]] = {}
        self._people: dict[str, PersonId] = {}
        self._assignments: dict[str, AssignmentId] = {}
        self._fields: frozenset[ObservationFieldId] = frozenset()
        self._current = ""
        self._focus: BatchId | None = None
        self._written = 0
        self._preview: list[object] = []
        self._lock: PartitionLockId | None = None
        self._lock_scope: PartitionScope | None = None
        self._change: BatchChange | None = None
        self._counter = 0
        self._parts: list[BatchId] = []
        self._freed: list[SequenceId] = []
        self._told: dict[str, list[Notice]] = {}
        self._foreseen: RuleEffect | None = None
        self._steps: list[tuple[Keyword, re.Pattern[str], Callable[[re.Match[str]], None]]] = (
            [(Keyword.GIVEN, re.compile(pattern), method) for pattern, method in self._givens()]
            + [(Keyword.WHEN, re.compile(pattern), method) for pattern, method in self._whens()]
            + [(Keyword.THEN, re.compile(pattern), method) for pattern, method in self._thens()]
        )

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Perform a step of these flows, if it is one of them.

        Args:
            keyword: Whether the step arranges, acts or reads.
            step: The step.

        Returns:
            True when this class performed it, False for a step of the background.
        """
        for kind, pattern, method in self._steps:
            if kind is keyword and (found := pattern.fullmatch(step.text)) is not None:
                self._coordinator()
                method(found)
                return True
        return False

    def _coordinator(self) -> None:
        if not self._given_her_role:
            self._world.people.give(self._alma, Role.COORDINATOR)
            # The organisation has its default consensus rule, which judges a field again when its
            # answers stop counting (D-691).
            self._world.arrive(founding_record(self._world.clock))
            self._given_her_role = True

    # -- the tables of steps -----------------------------------------------------------------

    def _givens(self) -> list[tuple[str, Callable[[re.Match[str]], None]]]:
        return [
            (
                (
                    r'Alma accepted yesterday a batch of (\d+) sequences of card "(\w+)"'
                    r"(?:, which nobody holds and which has no answers)?"
                ),
                self._accepted_yesterday,
            ),
            (r"nobody holds the batch, and it has no answers", self._nobody_holds_it),
            (
                (
                    r'nobody holds batch "([\w-]+)", it has no answers, and it asks the same fields'
                    r" as the batch of 80 and is not blind either"
                ),
                self._another_batch,
            ),
            (r'batch "([\w-]+)" has (\d+) sequences', self._batch_of),
            (
                r'annotator "(\w+)" holds the batch and has answered (\d+) of them',
                self._holds_the_batch,
            ),
            (
                (
                    r'annotator "(\w+)" holds batch "([\w-]+)" and has answered (\d+) of its (\d+)'
                    r" sequences"
                ),
                self._holds_a_batch,
            ),
            (
                (
                    r"the last answer of (\w+) is older than the days of the notice of a silent"
                    r" assignment"
                ),
                self._silent,
            ),
            (r'batch "([\w-]+)" showed the proposals of a faulty model', self._faulty),
            (
                r'annotator "(\w+)" holds the batch and has answered some of its sequences',
                self._holds_the_faulty_batch,
            ),
            (
                r"one species field of the batch is Final only with the answers of (\w+)",
                self._final_with_tobias,
            ),
            (
                (
                    r'annotators "(\w+)", "(\w+)" and "(\w+)" answered the species and the count of'
                    r' the (\d+) sequences of the complete batch "([\w-]+)"'
                ),
                self._three_answered,
            ),
            (r"those fields are Final", self._fields_are_final),
        ]

    def _whens(self) -> list[tuple[str, Callable[[re.Match[str]], None]]]:
        return [
            (
                (
                    r"Alma learns that the card was imported with the wrong time and deletes the"
                    r" batch"
                ),
                self._deletes,
            ),
            (r"Alma deletes that batch", self._deletes),
            (r'card "(\w+)" is imported again with the right time', self._imports_again),
            (
                r"Alma cancels the batch, keeps its answers and gives the reason that .*",
                self._keeps,
            ),
            (
                r"Alma cancels the batch, discards its answers and gives the reason that .*",
                self._discards_in_cancelling,
            ),
            (r"coordinator \"Bruna\" later counts the discarded answers", self._counts_again),
            (
                (
                    r"Alma frees the (\d+) sequences that nobody has answered in the batch, with"
                    r" the reason that Nora is away"
                ),
                self._frees,
            ),
            (r"Alma splits the batch into two batches of (\d+)", self._splits),
            (
                r"Alma picks (\d+) sequences of the first new batch, takes them out and gives .*",
                self._takes_out,
            ),
            (
                r'Alma moves (\d+) sequences of the second new batch into batch "([\w-]+)"',
                self._moves,
            ),
            (r"Alma confirms the change", self._confirms),
            (
                r"Alma discards the answers of the batch with the reason that .*",
                self._discards_the_answers,
            ),
            (
                (
                    r"Alma (?:asks for a partition of card \"\w+\"|partitions the (\d+) sequences"
                    r" again(?: the same day)?|partitions the (\d+) sequences again into batches of"
                    r" (\d+))"
                ),
                self._partitions_again,
            ),
        ]

    def _thens(self) -> list[tuple[str, Callable[[re.Match[str]], None]]]:
        return [
            (
                (
                    r"PACHA shows the batch removed"
                    r"(?:, and its (\d+) sequences are free for a new partition)?"
                ),
                self._removed,
            ),
            (r"(?:its|the) (\d+) sequences are free for a new partition", self._free),
            (r"PACHA proposes batches of (?:its|the) (\d+) sequences", self._proposes),
            (r"PACHA proposes two batches of (\d+)", self._proposes_two),
            (r"PACHA tells (\w+) at once, with that reason", self._told_with_reason),
            (r"the assignment of (\w+) closes as Cancelled", self._closed_as_cancelled),
            (r"PACHA keeps using the (\d+) answers of Nora", self._answers_kept),
            (
                r"the sequences that the batch still held are free for a new partition",
                self._all_free,
            ),
            (r"the batch is off the offer and marked Cancelled in the history", self._cancelled),
            (
                r"the answers of Tobias stay in the history, not counted, with that reason",
                self._tobias_not_counted,
            ),
            (
                (
                    r"PACHA applies the consensus rule again without them, so the species field"
                    r" stops being Final and shows what it still needs"
                ),
                self._reopened,
            ),
            (
                r"PACHA tells the other authors of that field and the coordinators",
                self._tell_the_others,
            ),
            (r"the answers of Tobias count again, and PACHA applies .*", self._count_again),
            (r"PACHA does not warn Alma first", self._no_warning),
            (
                (
                    r"the batch goes on with its (\d+) sequences and stays open until each of"
                    r" them is complete"
                ),
                self._goes_on,
            ),
            (r"the assignment of Nora is Complete, and PACHA tells Nora", self._nora_is_complete),
            (
                r"the history records which sequences were freed, when and why",
                self._freeing_history,
            ),
            (
                (
                    r"PACHA locks the sequences of (?:the batch|both batches) for Alma and keeps "
                    r"(?:the batch|both batches) off the offer while Alma works"
                ),
                self._locked,
            ),
            (r"PACHA shows the two batches of (\d+) as the change would leave them", self._shown),
            (r"the batch of (\d+) ends, as deleted", self._ended),
            (r"PACHA creates two new batches of (\d+) with new codes", self._created),
            (r"the first new batch keeps its code and holds (\d+) sequences", self._first_holds),
            (
                r"the history records which (\d+) sequences (?:left|moved), when and why",
                self._history,
            ),
            (r"the (\d+) sequences are free for a new partition", self._free),
            (r"both batches keep their codes", self._codes_stay),
            (r"the answers stay in the history, not counted, with that reason", self._stay),
            (
                (
                    r"the (\d+) fields they had made Final have no counted answer left, so they are"
                    r" Unannotated again"
                ),
                self._unannotated,
            ),
            (r"PACHA tells the three annotators", self._tells_three),
            (
                r"the batch stays complete in the history, with its answers discarded",
                self._stays_complete,
            ),
        ]

    # -- what the coordinator and the people do ------------------------------------------------

    @property
    def _world(self) -> PartitionWorld:
        return self._s.world

    @property
    def _alma(self) -> PersonId:
        return self._s.alma

    def _land(self) -> None:
        # A record reaches the cloud store after its act, so its stamp follows the clock that the
        # world moved forward (D-371).
        elapsed = (self._world.clock.now() - START) // dt.timedelta(minutes=1)
        self._world.minutes = max(self._world.minutes, elapsed)
        appended = self._world.outbox.appended
        for act in appended[self._landed :]:
            self._world.arrive_in_one_file(*act)
        self._landed = len(appended)

    def _cut(
        self, label: str, count: int, *, code: str | None = None, counts: bool = False
    ) -> BatchId:
        self._counter += 1
        station_code = f"S{self._counter}"
        sequences = self._s._card(label, station_code, count)  # noqa: SLF001  # The scenario's own helper.
        self._s._field(_SPECIES)  # noqa: SLF001  # The scenario's own helper.
        self._s._field(_COUNT)  # noqa: SLF001  # The scenario's own helper.
        self._fields = frozenset({field_id(_SPECIES), *([field_id(_COUNT)] if counts else [])})
        batch = hold(self._world, self._alma, tuple(sequences), self._fields, name=label)
        if code is not None:
            with self._world.own.transaction() as connection:
                connection.execute("UPDATE batch SET code = ? WHERE id = ?", (code, str(batch)))
        self._batches[label] = batch
        self._stations[label] = station_code
        self._sequences[label] = sequences
        self._current = label
        self._focus = None
        self._s.scope = station_scope(station(station_code))
        self._s.period = None
        self._land()
        return batch

    @property
    def _batch(self) -> BatchId:
        return self._focus or self._batches[self._current]

    def _person(self, name: str, *roles: Role) -> PersonId:
        if name not in self._people:
            self._people[name] = self._scene.person(name, *(roles or (Role.ANNOTATOR,)))
        return self._people[name]

    def _take(self, name: str, answered: int, *, fields: frozenset[ObservationFieldId]) -> None:
        person = self._person(name)
        self._world.media.sizes[self._batch] = _SIZE
        self._world.service.take_batch(person, self._batch)
        assignment = AssignmentId(self._scene.written()[-1].identifier)
        self._assignments[name] = assignment
        self._land()
        for sequence in self._sequences[self._current][:answered]:
            for observation_field in fields:
                made = self._scene.seed_answer(
                    person,
                    sequence,
                    observation_field,
                    assignment=assignment,
                    identifier=new_record_id(self._world.clock.now()),
                )
                # An answer counts for the batch once its record reached the cloud store.
                with self._world.own.transaction() as connection:
                    connection.execute(
                        "UPDATE observation SET arrived_at = classification_timestamp WHERE id = ?",
                        (made,),
                    )

    def _result(self, label: str | None = None) -> BatchChangeResult:
        batch = self._batches[label] if label else self._batch
        return self._world.service.get_batch_change_result(self._alma, batch)

    def _rows(self, statement: str, *parameters: str) -> list[tuple[object, ...]]:
        return self._world.rows(statement, *parameters)

    # -- the givens ----------------------------------------------------------------------------

    def _accepted_yesterday(self, found: re.Match[str]) -> None:
        count, card = int(found[1]), found[2]
        self._cut(card, count)
        self._world.clock.advance(dt.timedelta(days=1))

    def _nobody_holds_it(self, found: re.Match[str]) -> None:
        del found
        assert not self._rows("SELECT 1 FROM batch_assignment")
        assert not self._rows("SELECT 1 FROM answer")

    def _another_batch(self, found: re.Match[str]) -> None:
        first = self._current
        self._cut("KUY08_R1", 20, code=found[1])
        self._batches["target"] = self._batch
        self._current = first

    def _batch_of(self, found: re.Match[str]) -> None:
        self._cut(found[1], int(found[2]), code=found[1])

    def _holds_the_batch(self, found: re.Match[str]) -> None:
        self._take(found[1], int(found[2]), fields=self._fields)

    def _holds_a_batch(self, found: re.Match[str]) -> None:
        self._cut(found[2], int(found[4]), code=found[2])
        self._take(found[1], int(found[3]), fields=self._fields)

    def _silent(self, found: re.Match[str]) -> None:
        del found
        self._world.clock.advance(dt.timedelta(days=30))

    def _faulty(self, found: re.Match[str]) -> None:
        self._cut(found[1], 10, code=found[1])

    def _holds_the_faulty_batch(self, found: re.Match[str]) -> None:
        self._take(found[1], 5, fields=self._fields)

    def _final_with_tobias(self, found: re.Match[str]) -> None:
        del found
        (observation_field,) = self._fields
        sequence = self._sequences[self._current][0]
        # Vera answered the field outside the batch, so her answer stays when the batch's go.
        self._scene.seed_answer(self._person("Vera"), sequence, observation_field)
        self._scene.finalise(sequence, observation_field)

    def _three_answered(self, found: re.Match[str]) -> None:
        self._cut(found[5], int(found[4]), code=found[5], counts=True)
        species, count = field_id(_SPECIES), field_id(_COUNT)
        named = FieldValueId(uuid.uuid4())
        give_value(self._world, species, named, "Tapir", 0)
        with self._world.by_hand() as rows:
            rows.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?",
                (FieldKind.NUMBER.value, str(count)),
            )
        answering = Answering(self._scene)
        for name in found.groups()[:3]:
            self._take(name, 0, fields=self._fields)
            for sequence in self._sequences[self._current]:
                answering.answer(
                    self._people[name],
                    self._assignments[name],
                    sequence,
                    chose(species, named),
                    given_value(count, "1"),
                    land=False,
                )
            self._world.service.end_batch(self._people[name], self._assignments[name])
            self._land()

    def _fields_are_final(self, found: re.Match[str]) -> None:
        del found
        # The answers of the three agree, so they made the fields Final and completed the batch.
        states = self._rows("SELECT DISTINCT state FROM field_of_a_sequence")
        batches = self._rows("SELECT state FROM batch WHERE id = ?", str(self._batch))
        assert (states, batches) == ([(FieldState.FINAL.value,)], [(BatchState.COMPLETE.value,)])

    # -- the whens -----------------------------------------------------------------------------

    def _deletes(self, found: re.Match[str]) -> None:
        del found
        self._world.service.delete_batch(self._alma, self._batch)
        self._land()

    def _imports_again(self, found: re.Match[str]) -> None:
        # Annotation's world holds no Media, so Media's own module imports the card in a world of
        # its own, and this module's fake reads then report the card's sequences with the
        # identifiers that Media made, as Media's view reports them (D-1036, D-1056, D-1057).
        card = found[1]
        before = self._sequences[card]
        with MediaWorld.open(self._world.folder / "media-again") as media:
            media.source.add_card(f"/cards/{card}", _card_with_the_right_time(len(before)))
            media.import_card(f"/cards/{card}")
            files = sorted(media.card_media(), key=lambda row: row.file_name)
            after = [SequenceId(uuid.UUID(str(row.sequence))) for row in files]
        assert len(after) == len(before)
        assert not set(after) & set(before)
        self._sequences[card] = after
        reads = self._world.reads
        station_code = self._stations[card]
        for old, new in zip(before, after, strict=True):
            reads.by_station[station(station_code)].discard(old)
            reads.by_deployment[reads.facts[old].deployment].discard(old)
            reads.facts[new] = dataclasses.replace(
                reads.facts[old],
                sequence=new,
                captured_at=reads.facts[old].captured_at + _CLOCK_ERROR,
            )
            reads.by_station[station(station_code)].add(new)
            reads.by_deployment[reads.facts[new].deployment].add(new)

    def _keeps(self, found: re.Match[str]) -> None:
        del found
        self._world.service.cancel_batch(
            self._alma, self._batch, "it should have been cut by station", AnswerDisposition.KEEP
        )
        self._land()

    def _discards_in_cancelling(self, found: re.Match[str]) -> None:
        del found
        self._world.service.cancel_batch(
            self._alma,
            self._batch,
            "it showed the proposals of a faulty model",
            AnswerDisposition.DISCARD,
        )
        # The shell reads whom to tell from Annotation's file, as in PACHA (D-1056).
        with ShellBeside.beside(self._world, self._world.folder / "shell") as shell:
            shell.audience.coordinator_set = frozenset({self._alma})
            self._land()
            self._told = {
                name: [
                    notice
                    for notice in shell.notices_of(person)
                    if notice.kind is NoticeKind.FIELD_REOPENED
                ]
                for name, person in {**self._people, "Alma": self._alma}.items()
            }

    def _counts_again(self, found: re.Match[str]) -> None:
        del found
        discarded = {
            RecordId(uuid.UUID(str(answer)))
            for (answer,) in self._rows(
                "SELECT id FROM answer WHERE classified_by = ? AND not_counted_reason = ?",
                str(self._people["Tobias"]),
                NotCountedReason.DISCARDED_BY_A_COORDINATOR.value,
            )
        }
        service = self._world.service
        with LateDesk.beside(self._world) as desk:
            desk.move(*discarded)
            (group,) = desk.listed()
            assert (group.left, group.reason) == (True, NotCountedReason.DISCARDED_BY_A_COORDINATOR)
            assert {act.record for act in group.acts} == discarded
            self._foreseen = service.get_late_acts_effect(self._alma, discarded)
            desk.arrive(desk.decide(*discarded))
            assert desk.listed() == []

    def _frees(self, found: re.Match[str]) -> None:
        self._written = len(self._world.outbox.appended)
        self._freed = [
            each
            for each in self._sequences[self._current]
            if each not in self._sequences[self._current][: 88 - int(found[1])]
        ]
        self._world.service.free_unanswered_sequences(
            self._alma, self._batch, "Nora is away", warning_confirmed=False
        )
        self._land()

    def _lock_for(self, *labels: str) -> PartitionLockId:
        scope = station_scope(*(station(f"hold {label}") for label in labels))
        self._world.cover(
            scope, *(sequence for label in labels for sequence in self._sequences[label])
        )
        lock = PartitionLockId(new_record_id(self._world.clock.now()))
        self._world.service.lock_partition(self._alma, lock, scope)
        self._lock, self._lock_scope = lock, scope
        return lock

    def _ask_change(self, change: BatchChange, *labels: str) -> None:
        self._preview = list(self._world.service.list_batches_after_change(self._alma, change))
        self._lock_for(*labels)
        self._change = change

    def _splits(self, found: re.Match[str]) -> None:
        half = int(found[1])
        sequences = tuple(self._sequences[self._current])
        change = batch_change(
            ChangeKind.SPLIT, (self._batch,), parts=(sequences[:half], sequences[half:])
        )
        self._ask_change(change, self._current)
        self._parts = []

    def _takes_out(self, found: re.Match[str]) -> None:
        first = self._parts[0]
        self._focus = first
        taken = tuple(self._held_by(first))[: int(found[1])]
        change = batch_change(
            ChangeKind.TAKE_OUT, (first,), sequences=taken, reason="they belong to another card"
        )
        self._ask_change(change, self._current)

    def _moves(self, found: re.Match[str]) -> None:
        second, target = self._parts[1], self._batches["target"]
        self._focus = second
        moved = tuple(self._held_by(second))[: int(found[1])]
        change = batch_change(
            ChangeKind.MOVE, (second, target), sequences=moved, reason="they belong with those"
        )
        self._ask_change(change, self._current, "KUY08_R1")

    def _confirms(self, found: re.Match[str]) -> None:
        del found
        assert self._lock is not None
        assert self._change is not None
        self._world.service.change_batch(self._alma, self._lock, self._change)
        self._land()
        if self._change.kind is ChangeKind.SPLIT:
            self._parts = self._new_batches()

    def _discards_the_answers(self, found: re.Match[str]) -> None:
        del found
        self._world.service.discard_batch_answers(
            self._alma, self._batch, "the annotators used the box tool wrongly"
        )
        self._land()

    def _partitions_again(self, found: re.Match[str]) -> None:
        size = found.group(3) if found.lastindex and found.lastindex >= 3 else None
        self._s.size = int(size) if size else 100
        self._s.criterion = self._s.criterion
        self._s._read_the_choices()  # noqa: SLF001  # The scenario's own helper.
        if size:
            self._s.size = int(size)
        self._s._lock_and_propose()  # noqa: SLF001  # The scenario's own helper.

    # -- the thens -----------------------------------------------------------------------------

    def _removed(self, found: re.Match[str]) -> None:
        result = self._result()
        assert result.counted
        assert self._rows("SELECT deleted_at FROM batch WHERE id = ?", str(self._batch))[0][0]
        if found[1] is not None:
            assert self._free_count() == int(found[1])

    def _free(self, found: re.Match[str]) -> None:
        result = self._result()
        state = self._rows("SELECT state FROM batch WHERE id = ?", str(self._batch))[0][0]
        # Only an open batch that frees some of its sequences ends memberships. A deleted,
        # cancelled or complete batch holds none by its state (D-228).
        assert state != BatchState.OPEN.value or result.sequences_freed == int(found[1])
        assert self._free_count() == int(found[1])

    def _all_free(self, found: re.Match[str]) -> None:
        del found
        assert self._free_count() == len(self._sequences[self._current])

    def _free_count(self) -> int:
        """Count the sequences of the card that no open batch holds."""
        held = self._rows(
            "SELECT DISTINCT m.sequence FROM batch_membership m JOIN batch b ON b.id = m.batch"
            " WHERE m.held = 1 AND b.state = 'Open' AND b.deleted_at IS NULL"
        )
        taken = {str(row[0]) for row in held}
        return sum(1 for each in self._sequences[self._current] if str(each) not in taken)

    def _proposes(self, found: re.Match[str]) -> None:
        proposed = {s for each in self._s.proposal.batches for s in each.sequences}
        assert len(proposed) == int(found[1])
        # After a re-import the card's sequences are those that Media made, so a proposal of the
        # deleted batch's old sequences, which are free too, fails here, and so does a count
        # that is right by another set of sequences (UC-06 V2).
        assert proposed <= set(self._sequences[self._current])

    def _proposes_two(self, found: re.Match[str]) -> None:
        sizes = [len(each.sequences) for each in self._s.proposal.batches]
        assert sizes == [int(found[1])] * 2

    def _told_with_reason(self, found: re.Match[str]) -> None:
        notice = self._world.service.get_assignment_notice(
            self._people[found[1]], self._assignments[found[1]]
        )
        assert notice.reason

    def _closed_as_cancelled(self, found: re.Match[str]) -> None:
        closed = self._result().assignments_closed
        assert [each.state for each in closed] == [AssignmentState.CANCELLED]
        assert closed[0].holder == self._people[found[1]]

    def _answers_kept(self, found: re.Match[str]) -> None:
        counted = self._rows("SELECT COUNT(*) FROM answer WHERE counted = 1")
        assert counted == [(int(found[1]),)]
        assert self._result().answers_discarded == 0

    def _cancelled(self, found: re.Match[str]) -> None:
        del found
        states = [each.state for each in self._result().batches]
        assert states == [BatchState.CANCELLED]
        offered = self._world.service.list_offered_batches(self._person("Probe"), BatchFilter.ALL)
        assert self._batch not in {each.batch for each in offered}

    def _tobias_not_counted(self, found: re.Match[str]) -> None:
        del found
        tobias = str(self._people["Tobias"])
        counted = self._rows("SELECT DISTINCT counted FROM answer WHERE classified_by = ?", tobias)
        assert counted == [(0,)]
        assert self._result().answers_discarded > 0

    def _reopened(self, found: re.Match[str]) -> None:
        del found
        (observation_field,) = self._fields
        states = self._rows(
            "SELECT state FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(self._sequences[self._current][0]),
            str(observation_field),
        )
        assert states
        assert states[0][0] != FieldState.FINAL.value
        assert self._result().fields_reopened >= 1

    def _tell_the_others(self, found: re.Match[str]) -> None:
        del found
        ((row,),) = self._rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(self._sequences[self._current][0]),
            str(next(iter(self._fields))),
        )
        assert [str(notice.field) for notice in self._told["Vera"]] == [row]
        assert [notice.text for notice in self._told["Alma"]] == ["1"]
        # Tobias has no answer left on the field to check again; another notice told him why.
        assert self._told["Tobias"] == []

    def _count_again(self, found: re.Match[str]) -> None:
        del found
        tobias = str(self._people["Tobias"])
        assert self._rows(
            "SELECT DISTINCT counted, not_counted_reason FROM answer WHERE classified_by = ?",
            tobias,
        ) == [(1, None)]
        assert self._rows("SELECT * FROM discard_discarded_answers") == []
        # The rule judged each field anew, so its state is the one that the preview foresaw.
        assert self._foreseen is not None
        final = {(str(each.sequence), str(each.field)) for each in self._foreseen.becoming_final}
        for sequence, observation_field, state in self._rows(
            "SELECT DISTINCT f.sequence, f.field, f.state FROM field_of_a_sequence f"
            " JOIN observation o ON o.field_of_a_sequence = f.id JOIN answer a ON a.id = o.id"
            " WHERE a.classified_by = ?",
            tobias,
        ):
            foreseen = (str(sequence), str(observation_field)) in final
            assert (state == FieldState.FINAL.value) is foreseen

    def _no_warning(self, found: re.Match[str]) -> None:
        del found
        # The freeing needed no confirmation, since nobody answered within the notice's days, so
        # its records were written without one (UC-06 V8.1).
        assert len(self._world.outbox.appended) > self._written

    def _goes_on(self, found: re.Match[str]) -> None:
        rows = self._rows("SELECT state FROM batch WHERE id = ?", str(self._batch))
        held = self._rows(
            "SELECT 1 FROM batch_membership WHERE batch = ? AND held = 1", str(self._batch)
        )
        assert rows == [(BatchState.OPEN.value,)]
        assert len(held) == int(found[1])

    def _nora_is_complete(self, found: re.Match[str]) -> None:
        del found
        state = self._rows(
            "SELECT state FROM assignment WHERE id = ?", str(self._assignments["Nora"])
        )
        notice = self._world.service.get_assignment_notice(
            self._people["Nora"], self._assignments["Nora"]
        )
        assert state == [(AssignmentState.COMPLETE.value,)]
        assert notice.kind is not None

    def _freeing_history(self, found: re.Match[str]) -> None:
        del found
        freed = self._rows(
            "SELECT COUNT(*) FROM batch_membership WHERE batch = ? AND held = 0", str(self._batch)
        )
        reasons = self._rows("SELECT reason FROM freeing")
        assert freed == [(57,)]
        assert reasons == [("Nora is away",)]

    def _held_by(self, batch: BatchId) -> list[SequenceId]:
        rows = self._rows(
            "SELECT sequence FROM batch_membership WHERE batch = ? AND held = 1 ORDER BY sequence",
            str(batch),
        )
        return [SequenceId(uuid.UUID(str(row[0]))) for row in rows]

    def _new_batches(self) -> list[BatchId]:
        first = self._sequences[self._current][0]
        last = self._sequences[self._current][-1]
        found = []
        for sequence in (first, last):
            rows = self._rows(
                "SELECT m.batch FROM batch_membership m JOIN batch b ON b.id = m.batch"
                " WHERE m.sequence = ? AND m.held = 1 AND b.deleted_at IS NULL",
                str(sequence),
            )
            found.append(BatchId(uuid.UUID(str(rows[0][0]))))
        return found

    def _locked(self, found: re.Match[str]) -> None:
        del found
        # Another coordinator meets Alma's lock on the sequences, and no annotator is offered a
        # batch under it (UC-06 V9.2).
        assert self._lock_scope is not None
        conflicts = self._world.service.list_scope_locks(PersonId(uuid.uuid4()), self._lock_scope)
        assert {each.holder for each in conflicts} == {self._alma}

    def _shown(self, found: re.Match[str]) -> None:
        sizes = [getattr(each, "sequences", None) for each in self._preview]
        assert sizes == [int(found[1])] * 2

    def _ended(self, found: re.Match[str]) -> None:
        del found
        assert self._result().counted
        assert self._rows("SELECT deleted_at FROM batch WHERE id = ?", str(self._batch))[0][0]

    def _created(self, found: re.Match[str]) -> None:
        size = int(found[1])
        assert [len(self._held_by(each)) for each in self._parts] == [size, size]
        codes = {str(row[0]) for row in self._rows("SELECT code FROM batch")}
        assert len(codes) == len(self._rows("SELECT code FROM batch"))

    def _first_holds(self, found: re.Match[str]) -> None:
        assert self._result().counted
        assert len(self._held_by(self._parts[0])) == int(found[1])

    def _history(self, found: re.Match[str]) -> None:
        assert self._rows("SELECT COUNT(*) FROM batch_act")[0][0]
        del found

    def _codes_stay(self, found: re.Match[str]) -> None:
        del found
        assert self._result().counted
        codes = {
            str(row[0]) for row in self._rows("SELECT code FROM batch WHERE deleted_at IS NULL")
        }
        assert "KUY26-0601-9b2e" in codes
        assert len(codes) == 3

    def _stay(self, found: re.Match[str]) -> None:
        del found
        result = self._result()
        assert result.answers_discarded == 420
        assert self._rows("SELECT DISTINCT counted FROM answer") == [(0,)]
        assert self._rows("SELECT reason FROM discard") == [
            ("the annotators used the box tool wrongly",)
        ]

    def _unannotated(self, found: re.Match[str]) -> None:
        assert self._result().fields_reopened == int(found[1])

    def _tells_three(self, found: re.Match[str]) -> None:
        del found
        for name in ("Oscar", "Greta", "Iker"):
            notice = self._world.service.get_assignment_notice(
                self._people[name], self._assignments[name]
            )
            assert notice.answers_counted is False

    def _stays_complete(self, found: re.Match[str]) -> None:
        del found
        rows = self._rows("SELECT state FROM batch WHERE id = ?", str(self._batch))
        assert rows == [(BatchState.COMPLETE.value,)]
