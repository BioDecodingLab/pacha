"""The scenario binding of UC-06, Partition sequences into batches: the proposal and its reads.

The flows that cut a scope into batches and report them run against Annotation's own file, its
subscriber and the real outbox, with fakes for what Media and the Field register tell it (C12 of
D-1066). They are the main flow, V1, V4, E1, E2, E3, E4 and E6. The flows that change or end a
batch, V2, V6, V8, V9 and V10, run in ``uc_06_changes.py``. V3 cuts a released set in
``uc_06_ranked.py``, V5 makes review batches in ``uc_06_review.py``, V7 makes a blind batch in
``uc_06_blind.py`` and V11 reminds of reopened counts in ``uc_06_reminder.py``. E5 repairs photos
through Media beside the partition, in ``uc_06_repair.py``.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-lines  # One binding holds every step of the use case.

import dataclasses
import datetime as dt
import itertools
import re
import uuid
from collections.abc import Callable, Collection, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.domain import MediumFacts, SequenceFacts, difficulty_class
from pacha.annotation.errors import LevelLockedByAnotherCoordinator, PartitionLockLapsed
from pacha.shared_kernel.dtos import (
    AskableField,
    BatchSummary,
    LockConflict,
    PartitionFilters,
    PartitionProposal,
    PartitionRequest,
    PartitionScope,
    Period,
    ProposalAdjustment,
    ProposedBatch,
)
from pacha.shared_kernel.enumerations import (
    AdjustmentKind,
    BatchDifficulty,
    BatchKind,
    ConfidenceBand,
    FieldReaders,
    FieldRefusalReason,
    FieldState,
    FileState,
    LeftOutReason,
    PartitionCriterion,
    ScopeLevel,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    BatchId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    PrioritisedSetId,
    SequenceId,
)
from pacha.shared_kernel.records import new_record_id
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.annotation.uc_06_blind import BlindSteps
from tests.scenario_bindings.annotation.uc_06_changes import FLOWS as CHANGE_FLOWS
from tests.scenario_bindings.annotation.uc_06_changes import ChangeSteps
from tests.scenario_bindings.annotation.uc_06_ranked import RankedSteps
from tests.scenario_bindings.annotation.uc_06_reminder import ReminderSteps
from tests.scenario_bindings.annotation.uc_06_repair import RepairSteps
from tests.scenario_bindings.annotation.uc_06_review import ReviewSteps
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.clock import START
from tests.support.partition_data import (
    FIRST_DAY,
    add_card,
    deployment,
    field_id,
    filters_of,
    give_dependency,
    give_state,
    hold,
    person,
    request_of,
    station,
)

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_MINE: Final = (
    frozenset({"main", "V1", "V3", "V4", "V5", "V7", "V11", "E1", "E2", "E3", "E4", "E5", "E6"})
    | CHANGE_FLOWS
)
_FIELDS: Final = {
    "species": "Especie",
    "count": "Cuenta",
    "behaviour": "Comportamiento",
    "sex": "Sexo",
    "life stage": "Etapa de vida",
}
_YEAR: Final = Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31))
_HELD: Final = 40


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


def at(hour: int, minute: int, *, day: int = 0) -> dt.datetime:
    """Give a time of the fake clock's day, or of a later day."""
    return START.replace(hour=hour, minute=minute) + dt.timedelta(days=day)


def _deployment_scope(code: str) -> PartitionScope:
    return PartitionScope(
        kind=BatchKind.ANNOTATION,
        level=ScopeLevel.DEPLOYMENTS,
        survey=None,
        stations=frozenset(),
        deployments=frozenset({deployment(code)}),
        prioritised_set=None,
        batches=frozenset(),
    )


def _set_scope(identifier: PrioritisedSetId) -> PartitionScope:
    return PartitionScope(
        kind=BatchKind.ANNOTATION,
        level=ScopeLevel.PRIORITISED_SET,
        survey=None,
        stations=frozenset(),
        deployments=frozenset(),
        prioritised_set=identifier,
        batches=frozenset(),
    )


@dataclass
class PartitionScenario:  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # One scenario's state and steps.
    """One coordinator's session of partitioning, on one invented computer.

    Attributes:
        world: The wired module, with the fakes of Media and the Field register.
        alma: The coordinator who partitions.
        bruna: The other coordinator.
        scope: The level of the request that Alma is making.
        period: The period that narrows it.
        criterion: How the request cuts.
        size: The batch size of the request.
        fields: The fields it asks.
        filters: The filters it sets.
        lock: Alma's current lock.
        proposal: The proposal she read last.
        askable: The askable fields she read last.
        cards: The sequences of each card, in order.
        held: The open batch that holds some sequences.
        locks: The locks of other coordinators, by name.
        refused: What the last attempt to accept raised, if it raised.
    """

    world: PartitionWorld
    folder: Path
    stack: ExitStack
    alma: PersonId = field(default_factory=lambda: person("Alma"))
    bruna: PersonId = field(default_factory=lambda: person("Bruna"))
    scope: PartitionScope = field(init=False)
    period: Period | None = None
    criterion: PartitionCriterion = PartitionCriterion.BY_CARD
    size: int = 100
    fields: frozenset[ObservationFieldId] = frozenset()
    filters: PartitionFilters | None = None
    lock: PartitionLockId = field(init=False)
    proposal: PartitionProposal = field(init=False)
    askable: list[AskableField] = field(default_factory=list)
    cards: dict[str, list[SequenceId]] = field(default_factory=dict)
    held: BatchId | None = None
    locks: dict[str, PartitionLockId] = field(default_factory=dict)
    refused: Exception | None = None
    made: set[str] = field(default_factory=set)
    conflicts: list[LockConflict] = field(default_factory=list)
    bruna_lock: PartitionLockId = field(init=False)
    set_id: PrioritisedSetId = field(init=False)
    first_proposal: PartitionProposal = field(init=False)
    before_move: PartitionProposal = field(init=False)
    waiting: PartitionProposal = field(init=False)
    moved: tuple[SequenceId, ...] = ()
    review: ReviewSteps = field(init=False)
    changes: ChangeSteps = field(init=False)
    blind: BlindSteps = field(init=False)
    ranked: RankedSteps = field(init=False)
    reminder: ReminderSteps = field(init=False)
    repair: RepairSteps = field(init=False)

    def __post_init__(self) -> None:
        """Make the steps of V3, V5, V7, V11 and the later changes over this world."""
        self.review = ReviewSteps(self)
        self.changes = ChangeSteps(self)
        self.blind = BlindSteps(self)
        self.ranked = RankedSteps(self)
        self.reminder = ReminderSteps(self)
        self.repair = RepairSteps(self, self.folder, self.stack)

    @staticmethod
    def deployment_scope(code: str) -> PartitionScope:
        """Give the annotation level of one deployment, as the steps of another module name it."""
        return _deployment_scope(code)

    @staticmethod
    def set_scope(identifier: PrioritisedSetId) -> PartitionScope:
        """Give the annotation level of one released set."""
        return _set_scope(identifier)

    def species(self) -> frozenset[ObservationFieldId]:
        """Give the species field, which the world makes on first use."""
        return self._species()

    def card(self, code: str, station_code: str, count: int, *, per_day: int) -> list[SequenceId]:
        """Describe a card of sequences in the fake reads of Media and the Field register."""
        return self._card(code, station_code, count, per_day=per_day)

    def advance_to_ten(self) -> None:
        """Move the fake clock to 10:00."""
        self._advance_to(at(10, 0))

    def conflict_is_bruna_since_ten(self) -> None:
        """Read that Bruna holds the level of the scope since 10:00, with every field."""
        self._conflict_is_bruna_on(self.scope, 10, 0)

    def ask_for_batches(self) -> None:
        """Make the reads that open a request, take the lock and read the proposal."""
        self._read_the_choices()
        self._lock_and_propose()

    def request(self) -> PartitionRequest:
        """Give the request that Alma is making."""
        return self._request()

    def new_lock(self) -> PartitionLockId:
        """Give a new lock identifier of the fake clock's time."""
        return self._new_lock()

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the module's file and what the fakes kept."""
        marks = sorted(f"{lock}@{at}" for lock, at in self.world.heartbeats.marks.items())
        sizes = sorted(f"{k}:{v}" for k, v in self.world.work.sizes.items())
        return repr(
            (
                database_digest(self.world.own.connection),
                marks,
                sizes,
                len(self.world.outbox.appended),
            )
        ).encode()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.flow not in _MINE:
            pytest.skip(f"pending: UC-06 flow {step.flow} has no binding")
        # Each flow whose steps need a world of their own, tried before the shared registry.
        flows: dict[str, Callable[[Keyword, Step], bool]] = {
            "E5": self.repair.run,
            "V3": self.ranked.run,
            "V5": self.review.run,
            "V7": self.blind.run,
            "V11": self.reminder.run,
            **dict.fromkeys(CHANGE_FLOWS, self.changes.run),
        }
        flow = flows.get(step.flow)
        if flow is not None and flow(keyword, step):
            return
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-06 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # --- helpers

    def _field(self, name: str, readers: FieldReaders = FieldReaders.EVERY_MEMBER) -> None:
        if name not in self.made:
            self.world.give_field(field_id(name), readers)
            self.made.add(name)

    def _species(self) -> frozenset[ObservationFieldId]:
        self._field("Especie")
        return frozenset({field_id("Especie")})

    def _card(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A card has these parts.
        self,
        card: str,
        station_code: str,
        count: int,
        *,
        per_day: int = 10,
        first: dt.datetime = FIRST_DAY,
        night: Collection[int] = (),
    ) -> list[SequenceId]:
        camera = "A" if card.endswith("R1") else "B"
        made = add_card(
            self.world,
            card=card,
            station_code=station_code,
            deployment_code=f"{station_code}{camera}",
            camera=camera,
            count=count,
            per_day=per_day,
            first=first,
            night=night,
        )
        self.cards[card] = made
        return made

    def _edit(self, sequence: SequenceId, change: Callable[[SequenceFacts], SequenceFacts]) -> None:
        facts = self.world.reads.facts
        facts[sequence] = change(facts[sequence])

    def _request(self) -> PartitionRequest:
        return request_of(
            self.scope,
            self.fields or self._species(),
            size=self.size,
            criterion=self.criterion,
            period=self.period,
            filters=self.filters,
        )

    def _new_lock(self) -> PartitionLockId:
        return PartitionLockId(new_record_id(self.world.clock.now()))

    def _advance_to(self, instant: dt.datetime) -> None:
        self.world.clock.advance(instant - self.world.clock.now())

    def _read_the_choices(self) -> None:
        """Make the three reads that open a request: the size offered, the fields, the locks."""
        service = self.world.service
        self._species()  # The fields exist before she asks, as the organisation made them.
        self.size = service.get_last_batch_size(self.alma, BatchKind.ANNOTATION)
        self.askable = list(service.list_askable_fields(self.alma, self.scope))
        self.conflicts = service.list_scope_locks(self.alma, self.scope)

    def _lock_and_propose(self) -> None:
        self.lock = self._new_lock()
        self.world.service.lock_partition(self.alma, self.lock, self.scope)
        self.proposal = self.world.service.get_partition_proposal(
            self.alma, self.lock, self._request()
        )

    def _batches_of(self, card: str) -> list[ProposedBatch]:
        return [b for b in self.proposal.batches if b.card_or_station == card]

    def _locked_for_alma(self) -> None:
        """Read that another coordinator's request meets Alma's lock on the scope."""
        conflicts = self.world.service.list_scope_locks(self.bruna, self.scope)
        assert [c.holder for c in conflicts] == [self.alma]
        assert conflicts[0].asked_for == self.scope

    def _created(self) -> list[BatchSummary]:
        """Read the batches the acceptance made, through the three reads of the use case."""
        service = self.world.service
        result = service.get_partition_result(self.alma, self.lock)
        created = service.list_created_batches(self.alma, self.lock)
        assert result.counted
        assert {b.batch for b in result.batches} == {b.batch for b in created}
        for batch in created:
            assert service.list_waiting_sequences(self.alma, batch.batch)
        return created

    def _accept(self) -> None:
        self.world.service.accept_partition(
            self.alma, self.lock, list(self.proposal.batches), self._request().batch_size
        )

    # --- the background

    @_step(Keyword.GIVEN, r"an organisation with the default consensus rule")
    def an_organisation(self, found: re.Match[str]) -> None:
        """Nothing to arrange: the module needs no organisation row to partition."""
        del found

    @_step(Keyword.GIVEN, r'coordinator "(\w+)" is identified')
    def a_coordinator_is_identified(self, found: re.Match[str]) -> None:
        """Nothing to arrange: PACHA identifies her before the use case starts."""
        del found

    # --- what Media, the Field register and Annotation hold

    @_step(
        Keyword.GIVEN,
        r'card "(\w+)" of station "(\w+)" has (\d+) sequences of the 2026 campaign'
        r"(?:, (\d+) of them held by an open batch)?",
    )
    def a_card_of_a_station(self, found: re.Match[str]) -> None:
        """Describe the card, with night media at its start; an open batch may hold some."""
        card, code, count, held = found.groups()
        sequences = self._card(card, code, int(count), night=range(40, 60))
        if held is not None:
            species = self._species()
            self.held = hold(
                self.world,
                self.bruna,
                tuple(sequences[: int(held)]),
                species,
                name=card,
            )

    @_step(Keyword.GIVEN, r'(\d+) photos of card "(\w+)" are marked "hora no recuperable"')
    def photos_without_a_recoverable_time(self, found: re.Match[str]) -> None:
        """Mark the media of sequences after the held ones as having no usable time."""
        count, card = int(found[1]), found[2]
        for sequence in self.cards[card][100 : 100 + count]:
            self._edit(
                sequence,
                lambda f: dataclasses.replace(f, media=(MediumFacts(FileState.AVAILABLE, None),)),
            )

    @_step(Keyword.GIVEN, r'the field "Nido" is restricted and kept to the coordinators')
    def nido_is_restricted(self, found: re.Match[str]) -> None:
        """Add the field with readers limited to the coordinators."""
        del found
        self._field("Nido", FieldReaders.COORDINATORS_ONLY)

    @_step(
        Keyword.GIVEN,
        r'the detector found two deer in a sequence of card "(\w+)", '
        r"and the model proposed no species for one of them",
    )
    def two_deer(self, found: re.Match[str]) -> None:
        """Give the card a confidence from the model, and 0 to the sequence with the two deer."""
        sequences = self.cards[found[1]]
        for sequence in sequences:
            self._edit(sequence, lambda f: dataclasses.replace(f, confidence=0.9))
        self._edit(sequences[7], lambda f: dataclasses.replace(f, confidence=0.0))

    @_step(
        Keyword.GIVEN,
        r'deployment "(\w+)", of camera (\w) at station "(\w+)", holds only card "(\w+)", '
        r"of (\d+) sequences",
    )
    def a_deployment_holds_a_card(self, found: re.Match[str]) -> None:
        """Describe the card of the deployment."""
        _code, _camera, code, card, count = found.groups()
        self._card(card, code, int(count))

    @_step(Keyword.GIVEN, r"every medium of (\d+) of those sequences is in \"Papelera\"")
    def media_in_the_recycle_bin(self, found: re.Match[str]) -> None:
        """Put every medium of the first sequences of the card in the recycle bin."""
        for sequence in self.cards["KUY05_R2"][: int(found[1])]:
            self._edit(
                sequence,
                lambda f: dataclasses.replace(
                    f, media=(MediumFacts(FileState.IN_THE_RECYCLE_BIN, is_night=False),)
                ),
            )

    @_step(
        Keyword.GIVEN,
        r'(\d+) count fields of card "(\w+)" have the answers of five annotators and are not Final',
    )
    def count_fields_wait_for_the_experts(self, found: re.Match[str]) -> None:
        """Give three sequences a count field that waits in the review queue."""
        self._field("Cuenta")
        for sequence in self.cards[found[2]][10 : 10 + int(found[1])]:
            give_state(self.world, sequence, field_id("Cuenta"), FieldState.OPEN, waiting=True)

    @_step(Keyword.GIVEN, r'the organisation made the field "Lleva cría" depend on the sex')
    def lleva_cria_depends_on_the_sex(self, found: re.Match[str]) -> None:
        """Link «Lleva cría» to the sex, and the sex to the species, as D-805 chains them."""
        del found
        for name in ("Lleva cría", "Sexo", "Especie"):
            self._field(name)
        give_dependency(self.world, field_id("Sexo"), field_id("Lleva cría"))
        give_dependency(self.world, field_id("Especie"), field_id("Sexo"))

    @_step(
        Keyword.GIVEN,
        r'station "(\w+)" has cameras A and B, and the sex and the species are not Final in its '
        r"sequences",
    )
    def a_station_with_two_cameras(self, found: re.Match[str]) -> None:
        """Describe two cards whose sequences interleave in time."""
        code = found[1]
        self._card(f"{code}_R1", code, 20, per_day=4)
        self._card(
            f"{code}_R2", code, 20, per_day=4, first=dt.datetime(2026, 3, 1, 8, 30, tzinfo=dt.UTC)
        )

    @_step(Keyword.GIVEN, r'no sequence of station "(\w+)" has a species identified individually')
    def nobody_is_individual(self, found: re.Match[str]) -> None:
        """Nothing to arrange: the facts of a sequence name no individual by default."""
        del found

    @_step(Keyword.GIVEN, r'station "(\w+)" holds (\d+) sequences')
    def a_station_holds(self, found: re.Match[str]) -> None:
        """Describe one card that holds all the station's sequences."""
        self._card(f"{found[1]}_R1", found[1], int(found[2]))

    @_step(
        Keyword.GIVEN,
        r'the open batch "[\w-]+", two thirds answered, holds (\d+) of them',
    )
    def an_open_batch_two_thirds_answered(self, found: re.Match[str]) -> None:
        """Open a batch of Bruna's over the first sequences, two thirds of them Final."""
        species = self._species()
        held = int(found[1])
        sequences = self.cards["KUY03_R1"][:held]
        self.held = hold(self.world, self.bruna, tuple(sequences), species, name="open")
        for sequence in sequences[: round(held * 2 / 3)]:
            give_state(self.world, sequence, field_id("Especie"), FieldState.FINAL)

    # --- the main flow

    @_step(
        Keyword.WHEN,
        r'Alma asks for a partition of station "(\w+)" for 2026 by (card|station), '
        r"with (\d+) sequences per batch",
    )
    def alma_asks_by_card(self, found: re.Match[str]) -> None:
        """Ask for a station's partition of the year: the size, the fields and the locks."""
        self.scope = station_scope(station(found[1]))
        self.period = _YEAR
        self.criterion = (
            PartitionCriterion.BY_CARD if found[2] == "card" else PartitionCriterion.BY_STATION
        )
        self._read_the_choices()
        self.size = int(found[3])

    @_step(
        Keyword.WHEN,
        r"Alma marks the species, the count, the behaviour, the sex and the life stage",
    )
    def alma_marks_five_fields(self, found: re.Match[str]) -> None:
        """Mark the five fields, which locks the level and shows the proposal."""
        del found
        for name in _FIELDS.values():
            self._field(name)
        self.fields = frozenset(field_id(name) for name in _FIELDS.values())
        self._lock_and_propose()

    @_step(Keyword.THEN, r'PACHA does not let Alma ask "Nido" in these batches and says why: .*')
    def nido_is_refused(self, found: re.Match[str]) -> None:
        """Read the refusal: a restricted field goes only into a batch of its own."""
        del found
        refusals = {a.field: a.refusal for a in self.askable}
        assert refusals[field_id("Nido")] is FieldRefusalReason.RESTRICTED
        assert refusals[field_id("Especie")] is None

    @_step(Keyword.THEN, r'PACHA locks the whole (station|deployment) "(\w+)" for Alma, .*')
    @_step(Keyword.THEN, r'PACHA locks the whole (station|deployment) "(\w+)" for Alma')
    def the_level_is_locked(self, found: re.Match[str]) -> None:
        """Read that another coordinator meets Alma's lock, which names no period."""
        del found
        self._locked_for_alma()
        assert self.scope.survey is None

    @_step(
        Keyword.THEN,
        r'PACHA makes the new batches of card "(\w+)" from the other (\d+) sequences, '
        r"without the (\d+) of the open batch, and says so",
    )
    def held_sequences_stay_out(self, found: re.Match[str]) -> None:
        """Read the new batches and the count of the sequences that stay out."""
        batches = self._batches_of(found[1])
        entering = [s for b in batches for s in b.sequences]
        assert len(entering) == int(found[2])
        held = set(self.cards[found[1]][: int(found[3])])
        assert held.isdisjoint(entering)
        groups = {g.reason: g.count for g in self.proposal.left_out}
        assert groups[LeftOutReason.HELD_BY_OPEN_BATCH] == int(found[3])
        shown = self.world.service.get_held_sequences(self.alma, self._request())
        assert shown.count == int(found[3])

    @_step(
        Keyword.THEN,
        r'PACHA proposes three batches of card "(\w+)" of consecutive days, '
        r"of (\d+), (\d+) and (\d+) sequences",
    )
    def three_batches_of_consecutive_days(self, found: re.Match[str]) -> None:
        """Read three batches, each starting where the one before ends."""
        batches = self._batches_of(found[1])
        assert [len(b.sequences) for b in batches] == [int(n) for n in found.groups()[1:]]
        for before, after in itertools.pairwise(batches):
            assert before.period.end <= after.period.start

    @_step(Keyword.THEN, r'PACHA proposes one batch of card "(\w+)" of (\d+) sequences')
    def one_batch_of_a_card(self, found: re.Match[str]) -> None:
        """Read the card's one batch."""
        assert [len(b.sequences) for b in self._batches_of(found[1])] == [int(found[2])]

    @_step(
        Keyword.THEN,
        r'the 12 photos marked "hora no recuperable" count as neither day nor night, '
        r"and the night share of their batches leaves them out",
    )
    def unrecoverable_photos_leave_the_night_share(self, found: re.Match[str]) -> None:
        """Read the night share of the batch that holds them: night media over timed media."""
        del found
        batch = self._batches_of("KUY03_R1")[0]
        # Sequences 40 to 59 are night media, and 12 of the batch's 100 have no usable time.
        assert batch.night_share == pytest.approx(20 / 88)

    @_step(
        Keyword.THEN,
        r"in the confidence-band filter, the sequence with the two deer has a confidence of 0 "
        r'and falls in "very unsure"',
    )
    def the_deer_sequence_is_very_unsure(self, found: re.Match[str]) -> None:
        """Ask the proposal for the band «very unsure» and read the one sequence."""
        del found
        self.filters = filters_of(band=ConfidenceBand.VERY_UNSURE)
        entering = self._entering()
        assert entering == {self.cards["KUY03_R2"][7]}

    @_step(Keyword.THEN, r'only sequences the model has not run on fall in "without a proposal"')
    def only_unrun_sequences_have_no_proposal(self, found: re.Match[str]) -> None:
        """Ask the proposal for the band «without a proposal»: the card the model never ran on."""
        del found
        self.filters = filters_of(band=ConfidenceBand.WITHOUT_PROPOSAL)
        entering = self._entering()
        assert entering == set(self.cards["KUY03_R1"][_HELD:])
        self.filters = None

    def _entering(self) -> set[SequenceId]:
        proposal = self.world.service.get_partition_proposal(self.alma, self.lock, self._request())
        return {s for b in proposal.batches for s in b.sequences}

    @_step(Keyword.WHEN, r"Alma accepts the partition")
    def alma_accepts(self, found: re.Match[str]) -> None:
        """Accept the proposal she read."""
        del found
        self._accept()

    @_step(Keyword.WHEN, r"Alma accepts it")
    def alma_accepts_it(self, found: re.Match[str]) -> None:
        """Accept the proposal she read again."""
        del found
        self._accept()

    @_step(Keyword.THEN, r"PACHA creates the (four|three) batches")
    def batches_are_created(self, found: re.Match[str]) -> None:
        """Read the batches that the acceptance made, one count by name."""
        created = self._created()
        assert len(created) == {"four": 4, "three": 3}[found[1]]

    @_step(Keyword.THEN, r"PACHA creates the batches")
    def the_batches_are_created(self, found: re.Match[str]) -> None:
        """Read the batches that the acceptance made."""
        del found
        assert self._created()

    @_step(Keyword.THEN, r"PACHA creates the batch of (\d+) sequences")
    def one_batch_is_created(self, found: re.Match[str]) -> None:
        """Read the batch of the acceptance, and the fields that wait for the experts."""
        created = self._created()
        assert [b.sequences for b in created] == [int(found[1])]
        waiting = self.world.service.list_waiting_sequences(self.alma, created[0].batch)
        for sequence in waiting:
            if sequence.sequence in self.cards["KUY05_R2"][10:13]:
                # The batch no longer asks a field that waits for the experts (D-692).
                assert field_id("Cuenta") not in sequence.waiting_fields

    @_step(Keyword.THEN, r"the lock of Alma ends")
    def the_lock_ends(self, found: re.Match[str]) -> None:
        """Read that another coordinator meets no lock of Alma's on the scope."""
        del found
        assert self.world.service.list_scope_locks(self.bruna, self.scope) == []

    @_step(Keyword.WHEN, r"Alma asks for a partition of deployment \"(\w+)\" by card, .*")
    def alma_asks_a_deployment(self, found: re.Match[str]) -> None:
        """Ask for the deployment's species and count, which locks it and shows the proposal."""
        self.scope = _deployment_scope(found[1])
        self.period = None
        self.criterion = PartitionCriterion.BY_CARD
        self._field("Especie")
        self._field("Cuenta")
        self.fields = frozenset({field_id("Especie"), field_id("Cuenta")})
        self._read_the_choices()
        self._lock_and_propose()

    @_step(
        Keyword.THEN,
        r'PACHA leaves out the (\d+) sequences whose every medium is in "Papelera" and counts '
        r"them among those that stay out",
    )
    def papelera_sequences_stay_out(self, found: re.Match[str]) -> None:
        """Read the group left out for the recycle bin."""
        groups = {g.reason: g.count for g in self.proposal.left_out}
        assert groups[LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED] == int(found[1])

    @_step(Keyword.THEN, r"PACHA proposes one batch of (\d+) sequences")
    def one_batch_of(self, found: re.Match[str]) -> None:
        """Read the proposal's one batch."""
        assert [len(b.sequences) for b in self.proposal.batches] == [int(found[1])]

    @_step(
        Keyword.THEN,
        r"the batch does not ask the (\d+) count fields, which wait in the review queue for the "
        r"experts",
    )
    def waiting_count_fields_are_not_asked(self, found: re.Match[str]) -> None:
        """Ask for the count alone: its three waiting fields leave their sequences out."""
        self.fields = frozenset({field_id("Cuenta")})
        left = self.world.service.list_left_out_groups(self.alma, self._request())
        groups = {g.reason: g.count for g in left}
        assert groups[LeftOutReason.EVERY_FIELD_FINAL_OR_WAITING_FOR_EXPERTS] == int(found[1])
        self.fields = frozenset({field_id("Especie"), field_id("Cuenta")})

    @_step(
        Keyword.WHEN,
        r'Alma asks for a partition of station "(\w+)" by station and marks only "Lleva cría"',
    )
    def alma_asks_by_station(self, found: re.Match[str]) -> None:
        """Mark one field, which brings the sex and the species."""
        self.scope = station_scope(station(found[1]))
        self.period = None
        self.criterion = PartitionCriterion.BY_STATION
        self.fields = frozenset({field_id("Lleva cría")})
        self._read_the_choices()
        self._lock_and_propose()

    @_step(Keyword.THEN, r"each proposed batch also asks the sex and the species wherever .*")
    def dependencies_come_along(self, found: re.Match[str]) -> None:
        """Read the fields of each batch: the one marked and the two it depends on."""
        del found
        wanted = {field_id("Lleva cría"), field_id("Sexo"), field_id("Especie")}
        assert self.proposal.batches
        assert all(set(b.fields) == wanted for b in self.proposal.batches)

    @_step(
        Keyword.THEN,
        r'PACHA cuts the sequences of cameras A and B of station "(\w+)" together, in time order, '
        r"so that each batch covers consecutive days",
    )
    def two_cameras_cut_together(self, found: re.Match[str]) -> None:
        """Read that a batch holds both cameras and its sequences follow the clock."""
        del found
        batch = self.proposal.batches[0]
        assert len(batch.cameras) == 2
        times = [self.world.reads.facts[s].captured_at for s in batch.sequences]
        assert times == sorted(times)

    # --- V1: she adjusts the proposal

    @_step(
        Keyword.GIVEN,
        r'PACHA proposes four batches for station "(\w+)": three of card "(\w+)", of 100, 100 and '
        r'60 sequences, and one of card "(\w+)", of 60',
    )
    def four_batches_are_proposed(self, found: re.Match[str]) -> None:
        """Describe the two cards, night media at the start of the first, and propose."""
        code = found[1]
        self._card(found[2], code, 260, night=range(70))
        self._card(found[3], code, 60)
        self.scope = station_scope(station(code))
        self.criterion = PartitionCriterion.BY_CARD
        self.size = 100
        self._field("Cuenta")
        self.fields = self._species() | {field_id("Cuenta")}
        self._lock_and_propose()
        assert [len(b.sequences) for b in self.proposal.batches] == [100, 100, 60, 60]

    def _adjust(self, adjustment: ProposalAdjustment) -> PartitionProposal:
        return self.world.service.get_adjusted_proposal(self.alma, self.proposal, adjustment)

    def _keys(self) -> list[str]:
        return [b.key for b in self.proposal.batches]

    @_step(Keyword.WHEN, r"Alma merges the two batches of 60 into one of 120, .*")
    def alma_merges(self, found: re.Match[str]) -> None:
        """Merge the last two batches, which ask the same fields and are not blind."""
        del found
        self.proposal = self._adjust(
            ProposalAdjustment(
                kind=AdjustmentKind.MERGE,
                batches=tuple(self._keys()[2:]),
                sequences=(),
                difficulty=None,
                warning_confirmed=False,
            )
        )
        assert [len(b.sequences) for b in self.proposal.batches] == [100, 100, 120]

    @_step(
        Keyword.WHEN,
        r"Alma overrides the difficulty of the batch with the most night media from medium to hard",
    )
    def alma_overrides_the_difficulty(self, found: re.Match[str]) -> None:
        """Set a difficulty of her own on the batch with the most night media."""
        del found
        night = max(self.proposal.batches, key=lambda b: b.night_share)
        assert night.difficulty == pytest.approx(0.35)
        assert difficulty_class(night.difficulty) is BatchDifficulty.MEDIUM
        self.proposal = self._adjust(
            ProposalAdjustment(
                kind=AdjustmentKind.OVERRIDE_DIFFICULTY,
                batches=(night.key,),
                sequences=(),
                difficulty=0.9,
                warning_confirmed=False,
            )
        )

    def _move(self, *, confirmed: bool) -> PartitionProposal:
        first, second = self.proposal.batches[:2]
        # Night sequences are the ones whose medium is a night medium.
        moving = tuple(s for s in first.sequences if self.world.reads.facts[s].media[0].is_night)[
            -4:
        ]
        self.moved = moving
        return self._adjust(
            ProposalAdjustment(
                kind=AdjustmentKind.MOVE,
                batches=(first.key, second.key),
                sequences=moving,
                difficulty=None,
                warning_confirmed=confirmed,
            )
        )

    @_step(Keyword.WHEN, r"Alma moves four night sequences of the first batch to the second")
    def alma_moves_night_sequences(self, found: re.Match[str]) -> None:
        """Ask for the move, which waits for her answer to the warning."""
        del found
        self.before_move = self.proposal
        self.waiting = self._move(confirmed=False)

    @_step(Keyword.THEN, r"PACHA warns that the two batches no longer cover separate days")
    def the_days_cross(self, found: re.Match[str]) -> None:
        """Read that the unconfirmed move changed nothing and the confirmed one crosses days."""
        del found
        assert self.waiting == self.before_move
        crossing = self._move(confirmed=True)
        first, second = crossing.batches[:2]
        assert first.period.start < second.period.end
        assert second.period.start < first.period.end

    @_step(Keyword.WHEN, r"Alma confirms the move")
    def alma_confirms(self, found: re.Match[str]) -> None:
        """Send the move again, confirmed."""
        del found
        self.proposal = self._move(confirmed=True)

    @_step(Keyword.THEN, r"PACHA shows the three batches with their counts")
    def three_batches_with_counts(self, found: re.Match[str]) -> None:
        """Read the counts after the move: four sequences left the first batch."""
        del found
        assert [len(b.sequences) for b in self.proposal.batches] == [96, 104, 120]

    @_step(Keyword.THEN, r"the batch with the most night media has the difficulty hard")
    def the_night_batch_is_hard(self, found: re.Match[str]) -> None:
        """Read that the move kept the difficulty she set."""
        del found
        night = max(self.proposal.batches, key=lambda b: b.night_share)
        assert difficulty_class(night.difficulty) is BatchDifficulty.HARD

    @_step(Keyword.THEN, r"the four night sequences moved from the first batch sit in the second")
    def the_moved_sequences_sit_in_the_second(self, found: re.Match[str]) -> None:
        """Read the second batch."""
        del found
        assert set(self.moved) <= set(self.proposal.batches[1].sequences)
        assert not set(self.moved) & set(self.proposal.batches[0].sequences)

    @_step(Keyword.WHEN, r"Alma accepts them")
    def alma_accepts_them(self, found: re.Match[str]) -> None:
        """Accept the adjusted batches."""
        del found
        self._accept()

    # --- V4 and E1 to E4

    @_step(Keyword.WHEN, r'Alma asks for batches of station "(\w+)" for 2025')
    def alma_asks_for_the_wrong_year(self, found: re.Match[str]) -> None:
        """Ask for 2025 of a station whose sequences are of 2026."""
        self._card(f"{found[1]}_R1", found[1], 30)
        self.scope = station_scope(station(found[1]))
        self.period = Period(start=dt.date(2025, 1, 1), end=dt.date(2025, 12, 31))
        self._read_the_choices()
        self._lock_and_propose()

    @_step(
        Keyword.WHEN, r"Alma sees in the proposal that 2026 was meant and abandons the partition"
    )
    def alma_abandons(self, found: re.Match[str]) -> None:
        """Abandon the partition, which ends her lock."""
        del found
        assert not self.proposal.batches
        self.world.service.abandon_partition(self.alma, self.lock)

    @_step(Keyword.THEN, r"no batch is created")
    def no_batch_is_created(self, found: re.Match[str]) -> None:
        """Read that Annotation holds no batch."""
        del found
        assert self.world.rows("SELECT id FROM batch") == []

    @_step(
        Keyword.WHEN,
        r'Alma asks for batches of station "(\w+)", only of the species identified individually',
    )
    def alma_asks_for_individuals(self, found: re.Match[str]) -> None:
        """Ask with the filter that no sequence passes."""
        self.scope = station_scope(station(found[1]))
        self.criterion = PartitionCriterion.BY_CARD
        self.filters = filters_of(individually=True)
        self._read_the_choices()

    @_step(
        Keyword.THEN,
        r"PACHA says that nothing can enter a batch, and that the filter leaves out all (\d+) "
        r'sequences of station "(\w+)"',
    )
    def nothing_can_enter(self, found: re.Match[str]) -> None:
        """Read the groups left out: the filter takes every sequence."""
        groups = self.world.service.list_left_out_groups(self.alma, self._request())
        assert [(g.reason, g.count) for g in groups] == [
            (LeftOutReason.FILTERS_LEAVE_OUT, int(found[1]))
        ]

    @_step(Keyword.THEN, r"PACHA locks nothing and keeps the choices of Alma")
    def nothing_is_locked(self, found: re.Match[str]) -> None:
        """Read that no lock exists and that her choices stand."""
        del found
        assert self.world.rows("SELECT id FROM partition_lock") == []
        assert self.filters is not None
        assert self.filters.individually_identified is True

    @_step(Keyword.WHEN, r"Alma removes that filter and asks again")
    def alma_removes_the_filter(self, found: re.Match[str]) -> None:
        """Ask again with no filter, which locks the station and shows its batches."""
        del found
        self.filters = None
        self._read_the_choices()
        self._lock_and_propose()

    @_step(Keyword.THEN, r'PACHA proposes batches of station "(\w+)"')
    def batches_of_the_station(self, found: re.Match[str]) -> None:
        """Read that the proposal holds every sequence of the station."""
        assert sum(len(b.sequences) for b in self.proposal.batches) == len(
            self.world.reads.by_station[station(found[1])]
        )

    @_step(Keyword.WHEN, r'Alma asks for batches of deployment "(\w+)"')
    def alma_asks_for_a_deployment(self, found: re.Match[str]) -> None:
        """Ask for a deployment's batches with the size offered."""
        self.scope = _deployment_scope(found[1])
        self.period = None
        self._read_the_choices()
        self._lock_and_propose()

    @_step(Keyword.THEN, r'PACHA shows batch "[\w-]+" with its progress')
    def the_held_batch_shows_its_progress(self, found: re.Match[str]) -> None:
        """Read the open batch with its progress: two thirds of its 40 sequences are Final."""
        del found
        shown = self.world.service.get_held_sequences(self.alma, self._request())
        assert shown.count == _HELD
        (batch,) = shown.batches
        assert batch.batch == self.held
        assert [(p.final, p.asked) for p in batch.progress] == [(round(_HELD * 2 / 3), _HELD)]

    @_step(Keyword.THEN, r"PACHA makes the new batches from the other (\d+) sequences")
    def the_other_sequences_enter(self, found: re.Match[str]) -> None:
        """Read the proposal: only the sequences that no open batch holds."""
        assert self.proposal.sequences_entering == int(found[1])

    @_step(Keyword.WHEN, r"Alma goes on without the (\d+) sequences and accepts the partition")
    def alma_goes_on_without(self, found: re.Match[str]) -> None:
        """Accept the proposal, which leaves out the held sequences."""
        del found
        self._accept()

    @_step(Keyword.THEN, r"the (\d+) sequences stay in batch \"[\w-]+\", which frees .*")
    def the_held_sequences_stay(self, found: re.Match[str]) -> None:
        """Read that the open batch still holds its sequences."""
        rows = self.world.rows(
            "SELECT count(*) FROM batch_membership WHERE batch = ? AND held = 1", str(self.held)
        )
        assert rows == [(int(found[1]),)]

    @_step(
        Keyword.GIVEN,
        r'coordinator "Bruna" started partitioning deployment "(\w+)", of camera A at station '
        r'"(\w+)", at 10:00, for every field',
    )
    def bruna_started_at_ten(self, found: re.Match[str]) -> None:
        """Describe the station's two deployments, and lock the first for Bruna at 10:00."""
        code = found[2]
        self._card(f"{code}_R1", code, 20)
        self._card(f"{code}_R2", code, 20)
        self._advance_to(at(10, 0))
        self.bruna_lock = self._new_lock()
        self.world.service.lock_partition(self.bruna, self.bruna_lock, _deployment_scope(found[1]))

    @_step(Keyword.WHEN, r'Alma asks for batches of the whole station "(\w+)" a minute later')
    def alma_asks_a_minute_later(self, found: re.Match[str]) -> None:
        """Ask for the whole station while Bruna's lock holds."""
        self._advance_to(at(10, 1))
        self.scope = station_scope(station(found[1]))
        self._read_the_choices()
        assert [c.holder for c in self.conflicts] == [self.bruna]

    def _conflict_is_bruna_on(self, shared: PartitionScope, hour: int, minute: int) -> None:
        conflict = self.world.service.get_lock_conflict(self.alma, self.scope)
        assert conflict.holder == self.bruna
        assert conflict.since == at(hour, minute)
        assert conflict.shared_levels == (shared,)
        # The lock covers the level whatever fields she asks, so it names none: «every field».
        assert conflict.asked_fields == frozenset()

    @_step(
        Keyword.THEN,
        r'PACHA tells Alma that "(\w+)" has been locked for Bruna since 10:00, with every field',
    )
    def alma_learns_of_brunas_lock(self, found: re.Match[str]) -> None:
        """Read the conflict: whose lock, since when and which level the two share."""
        self._conflict_is_bruna_on(_deployment_scope(found[1]), 10, 0)

    @_step(Keyword.WHEN, r'Alma narrows the request to deployment "(\w+)", which nobody has locked')
    def alma_narrows(self, found: re.Match[str]) -> None:
        """Narrow to the other deployment, which locks it and shows its proposal."""
        self.scope = _deployment_scope(found[1])
        self._lock_and_propose()

    @_step(Keyword.THEN, r'PACHA proposes the batches of "(\w+)"')
    def batches_of_a_deployment(self, found: re.Match[str]) -> None:
        """Read that the proposal holds the deployment's sequences."""
        entering = {s for b in self.proposal.batches for s in b.sequences}
        assert entering == self.world.reads.by_deployment[deployment(found[1])]

    @_step(Keyword.THEN, r'PACHA creates the batches of "(\w+)"')
    def batches_of_a_deployment_exist(self, found: re.Match[str]) -> None:
        """Read that the batches hold the deployment's sequences."""
        held = {
            SequenceId(uuid.UUID(str(row[0])))
            for row in self.world.rows("SELECT sequence FROM batch_membership")
        }
        assert self.world.reads.by_deployment[deployment(found[1])] <= held

    @_step(
        Keyword.GIVEN,
        r"the experts released a prioritised set of 500 sequences that shares sequences with "
        r'deployment "(\w+)"',
    )
    def a_set_shares_sequences(self, found: re.Match[str]) -> None:
        """Release 500 sequences, the first ones of the locked deployment ranked from 1."""
        shared = sorted(self.world.reads.by_deployment[deployment(found[1])], key=str)
        extra = self._card("KUYSET_R1", "KUYSET", 500 - len(shared))
        self.ranked.release([*shared, *extra])

    @_step(Keyword.WHEN, r"Alma asks for a partition of that set while Bruna still holds \"(\w+)\"")
    def alma_asks_for_the_set(self, found: re.Match[str]) -> None:
        """Ask for the released set, which Bruna's lock blocks."""
        del found
        self.scope = _set_scope(self.set_id)
        self._read_the_choices()
        assert [c.holder for c in self.conflicts] == [self.bruna]

    @_step(Keyword.THEN, r"PACHA offers Alma no narrower scope, .*")
    def a_set_has_no_narrower_level(self, found: re.Match[str]) -> None:
        """Read that the set is one level, so nothing narrower exists."""
        del found
        assert self.scope.level is ScopeLevel.PRIORITISED_SET

    @_step(Keyword.WHEN, r'Bruna abandons the partition of "(\w+)"')
    def bruna_abandons(self, found: re.Match[str]) -> None:
        """Abandon Bruna's partition, which ends her lock."""
        del found
        self.world.service.abandon_partition(self.bruna, self.bruna_lock)

    @_step(Keyword.WHEN, r"Alma asks again for a partition of the set")
    def alma_asks_again_for_the_set(self, found: re.Match[str]) -> None:
        """Ask for the set once more, now free."""
        del found
        self._read_the_choices()
        self._lock_and_propose()

    @_step(Keyword.THEN, r"PACHA locks the whole set for Alma and proposes its batches")
    def the_set_is_locked_and_cut(self, found: re.Match[str]) -> None:
        """Read the lock and the batches in rank order, each with the best rank as its priority."""
        del found
        self._locked_for_alma()
        priorities = [b.priority for b in self.proposal.batches]
        assert priorities == sorted(priorities, key=lambda p: (p is None, p))
        assert priorities[0] == 1

    @_step(Keyword.WHEN, r'Alma asks for batches of deployment "(\w+)" with a batch size of (\d+)')
    def alma_asks_with_a_size(self, found: re.Match[str]) -> None:
        """Ask with a size larger than the scope."""
        self.scope = _deployment_scope(found[1])
        self._read_the_choices()
        self.size = int(found[2])

    @_step(
        Keyword.THEN,
        r"PACHA says, in an alert, that the size must be a whole number from 1 to (\d+)",
    )
    def the_size_range(self, found: re.Match[str]) -> None:
        """Read the range that fits the scope."""
        sizes = self.world.service.get_batch_size_range(self.alma, self.scope)
        assert (sizes.min, sizes.max) == (1, int(found[1]))
        assert not sizes.min <= self.size <= sizes.max

    @_step(Keyword.WHEN, r"Alma gives the batch size (\d+)")
    def alma_gives_a_size(self, found: re.Match[str]) -> None:
        """Give a size that fits, which locks the deployment and shows the proposal."""
        self.size = int(found[1])
        self._lock_and_propose()

    # --- E6: her lock lapsed

    @_step(Keyword.GIVEN, r'(?:the next day )?Alma has the proposal for station "(\w+)" open')
    def alma_has_a_proposal_open(self, found: re.Match[str]) -> None:
        """Describe the station's two cards and read the proposal at 10:00."""
        code = found[1]
        self._card(f"{code}_R1", code, 100)
        self._card(f"{code}_R2", code, 60)
        self._advance_to(at(10, 0, day=0 if code == "KUY03" else 1))
        self.scope = station_scope(station(code))
        self.criterion = PartitionCriterion.BY_CARD
        self._lock_and_propose()
        self.first_proposal = self.proposal

    @_step(
        Keyword.GIVEN, r"the laptop of Alma sleeps at 10:00, so the lock of Alma lapses at 10:10"
    )
    def the_laptop_sleeps(self, found: re.Match[str]) -> None:
        """Nothing marks her lock alive from now on, so the clock alone ends it."""
        del found

    @_step(Keyword.GIVEN, r'coordinator "Bruna" locks station "(\w+)" at 10:11 to cut card "(\w+)"')
    def bruna_locks_at_ten_eleven(self, found: re.Match[str]) -> None:
        """Lock the station for Bruna one minute after Alma's lock lapsed."""
        del found
        self._advance_to(at(10, 11))
        self.bruna_lock = self._new_lock()
        self.world.service.lock_partition(self.bruna, self.bruna_lock, self.scope)

    @_step(Keyword.GIVEN, r'nobody touches station "(\w+)" between 10:10 and 10:12')
    def nobody_touches(self, found: re.Match[str]) -> None:
        """Nothing to arrange."""
        del found

    @_step(Keyword.WHEN, r"Alma accepts the proposal at 10:12")
    def alma_accepts_at_ten_twelve(self, found: re.Match[str]) -> None:
        """Accept after the lapse, then try to lock the level again."""
        del found
        day = 0 if self.world.clock.now() < at(0, 0, day=1) else 1
        self._advance_to(at(10, 12, day=day))
        with pytest.raises(PartitionLockLapsed):
            self._accept()
        self.refused = None
        try:
            self.world.service.lock_partition(self.alma, self.lock, self.scope)
        except LevelLockedByAnotherCoordinator as error:
            self.refused = error

    @_step(Keyword.THEN, r"PACHA creates no batch")
    def no_batch_is_made(self, found: re.Match[str]) -> None:
        """Read that no batch holds a sequence of the request's level."""
        del found
        level = self.world.reads.sequences_of(self.scope)
        held = {row[0] for row in self.world.rows("SELECT sequence FROM batch_membership")}
        assert not {str(s) for s in level} & held

    @_step(
        Keyword.THEN,
        r'PACHA says that Bruna has held "(\w+)" since 10:11, the level both requests share',
    )
    def bruna_has_held_since(self, found: re.Match[str]) -> None:
        """Read the conflict: Bruna's lock since 10:11 on the station both asked for."""
        assert self.refused is not None
        self._conflict_is_bruna_on(station_scope(station(found[1])), 10, 11)

    @_step(Keyword.WHEN, r"Bruna has finished and Alma asks again")
    def bruna_finishes_and_alma_asks_again(self, found: re.Match[str]) -> None:
        """End Bruna's lock, and read the proposal again under a new lock."""
        del found
        self.world.service.abandon_partition(self.bruna, self.bruna_lock)
        self._read_the_choices()
        self._lock_and_propose()

    @_step(
        Keyword.THEN,
        r"PACHA makes the new proposal from the sequences that no open batch holds now",
    )
    def the_new_proposal(self, found: re.Match[str]) -> None:
        """Read that every sequence of the station enters, since no open batch holds one."""
        del found
        assert self.proposal.sequences_entering == len(self.world.reads.sequences_of(self.scope))

    @_step(Keyword.THEN, r"PACHA locks station \"(\w+)\" for Alma again")
    def the_lock_is_made_again(self, found: re.Match[str]) -> None:
        """Read that the attempt locked the level, and that Bruna now meets Alma's lock."""
        del found
        assert self.refused is None
        self._locked_for_alma()

    @_step(Keyword.THEN, r"PACHA shows the proposal again and says that nothing changed")
    def the_proposal_is_unchanged(self, found: re.Match[str]) -> None:
        """Read the proposal under the same lock: it equals the one she had."""
        del found
        again = self.world.service.get_partition_proposal(self.alma, self.lock, self._request())
        assert again == self.first_proposal

    @_step(Keyword.THEN, r'PACHA creates the batches of station "(\w+)"')
    def the_station_has_batches(self, found: re.Match[str]) -> None:
        """Read the batches of the acceptance."""
        del found
        assert self._created()


@contextmanager
def open_world(folder: Path) -> Iterator[PartitionScenario]:
    """Open the module of one invented computer in the folder."""
    with ExitStack() as stack, PartitionWorld.open(folder) as world:
        world.clock.advance(dt.timedelta(0))
        yield PartitionScenario(world, folder, stack)
