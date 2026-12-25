"""The first cut into batches ends a released set, on every computer (D-868, UC-20).

No scenario cuts a set twice, or receives the cut before the set.
"""

import uuid
from dataclasses import dataclass
from pathlib import Path

from pacha.annotation import prioritising
from pacha.shared_kernel.dtos import PartitionProposal, PartitionScope
from pacha.shared_kernel.enumerations import FieldReaders, Role, ScopeLevel
from pacha.shared_kernel.identifiers import (
    ModelId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    PrioritisedSetId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.annotation_founding import founding_record
from tests.support.partition_data import add_card, request_of, station
from tests.support.partition_views import level_scope


@dataclass(frozen=True, slots=True)
class _Released:
    """A released set of four sequences and the two batches of two that a lock on it proposes."""

    world: PartitionWorld
    coordinator: PersonId
    expert: PersonId
    asked: ObservationFieldId
    ranked: list[SequenceId]
    record: Record
    scope: PartitionScope

    def propose(self) -> tuple[PartitionLockId, PartitionProposal]:
        lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.world.service.lock_partition(self.coordinator, lock, self.scope)
        request = request_of(self.scope, frozenset({self.asked}), size=2)
        return lock, self.world.service.get_partition_proposal(self.coordinator, lock, request)

    def cut_first_batch(self) -> tuple[Record, ...]:
        lock, proposal = self.propose()
        self.world.service.accept_partition(self.coordinator, lock, [proposal.batches[0]], 2)
        return tuple(self.world.outbox.appended[-1])


def _people(world: PartitionWorld, coordinator: PersonId, expert: PersonId) -> None:
    world.arrive(founding_record(world.clock))
    world.people.give(coordinator, Role.COORDINATOR)
    world.people.give(expert, Role.EXPERT)


def _released(world: PartitionWorld) -> _Released:
    coordinator, expert = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    asked = ObservationFieldId(uuid.uuid4())
    _people(world, coordinator, expert)
    world.give_field(asked, FieldReaders.EVERY_MEMBER)
    ranked = add_card(
        world, card="KUY01_R1", station_code="KUY01", deployment_code="KUY01A", count=4
    )
    world.service.release_prioritised_set(expert, ranked, ModelId(uuid.uuid4()))
    (record,) = world.outbox.appended[-1]
    world.arrive(record)
    released = PrioritisedSetId(uuid.UUID(str(record.identifier)))
    world.reads.by_set[released] = set(ranked)
    scope = level_scope(ScopeLevel.PRIORITISED_SET, prioritised_set=released)
    return _Released(world, coordinator, expert, asked, ranked, record, scope)


def _held_by_a_set(world: PartitionWorld, sequences: list[SequenceId]) -> list[SequenceId]:
    held = prioritising.held_among(world.own.connection, sequences)
    return [each.sequence for each in held if each.in_set is not None]


def test_the_first_cut_ends_the_set_for_the_sequences_that_it_leaves_out(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        given = _released(world)

        world.arrive(*given.cut_first_batch())

        assert prioritising.latest_set(world.own.connection, given.expert) is None
        assert _held_by_a_set(world, given.ranked) == []
        assert prioritising.set_ranks(world.own.connection, given.scope.prioritised_set) == {}


def test_a_second_lock_on_a_cut_set_still_names_the_level_that_it_shares(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        given = _released(world)
        # Her window stopped with this lock held, so it holds until it lapses (D-904).
        first = PartitionLockId(new_record_id(world.clock.now()))
        world.service.lock_partition(given.coordinator, first, given.scope)
        world.arrive(*given.cut_first_batch())
        # PartitionViews refuses the level of an ended set, so the fake forgets its sequences.
        world.reads.by_set.clear()
        whole = station_scope(station("KUY01"))
        world.cover(whole, *given.ranked)
        colleague = PersonId(uuid.uuid4())

        (conflict,) = world.service.list_scope_locks(colleague, whole)

        assert world.service.get_lock_conflict(colleague, whole) == conflict
        assert (conflict.holder, conflict.shared_levels) == (given.coordinator, (given.scope,))


def test_a_cut_whose_records_do_not_count_gives_the_set_back(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        given = _released(world)

        world.arrive(*given.cut_first_batch(), verdict=Verdict.NOT_COUNTED)

        assert _held_by_a_set(world, given.ranked) == given.ranked


def test_a_computer_that_receives_the_cut_before_the_set_reads_the_set_as_cut(
    tmp_path: Path,
) -> None:
    (tmp_path / "author").mkdir()
    (tmp_path / "other").mkdir()
    with (
        PartitionWorld.open(tmp_path / "author") as author,
        PartitionWorld.open(tmp_path / "other") as other,
    ):
        given = _released(author)
        cut = given.cut_first_batch()
        _people(other, given.coordinator, given.expert)
        other.give_field(given.asked, FieldReaders.EVERY_MEMBER)

        other.arrive(*cut)
        other.arrive(given.record)

        assert prioritising.latest_set(other.own.connection, given.expert) is None
