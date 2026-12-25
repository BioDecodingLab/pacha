"""The priority of a proposed batch that a coordinator adjusts while she cuts a released set.

A proposal carries no rank, so the module reads the ranks from a set that a lock of hers holds
(UC-06 main.2, V3.2). No scenario adjusts a proposal of a released set.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from pathlib import Path

from pacha.shared_kernel.dtos import PartitionProposal, PartitionScope, ProposalAdjustment
from pacha.shared_kernel.enumerations import AdjustmentKind, FieldReaders, Role, ScopeLevel
from pacha.shared_kernel.identifiers import (
    ModelId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    PrioritisedSetId,
    SequenceId,
)
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.annotation_founding import founding_record
from tests.support.partition_data import add_card, request_of, station
from tests.support.partition_views import level_scope


@dataclass(frozen=True, slots=True)
class _Ranked:
    """A released set of the four sequences of one station, and two coordinators."""

    world: PartitionWorld
    coordinator: PersonId
    colleague: PersonId
    asked: ObservationFieldId
    released: PartitionScope
    station: PartitionScope
    sequences: list[SequenceId]

    def lock(self, holder: PersonId, scope: PartitionScope) -> PartitionLockId:
        lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.world.service.lock_partition(holder, lock, scope)
        return lock

    def proposal(self, lock: PartitionLockId, scope: PartitionScope) -> PartitionProposal:
        request = request_of(scope, frozenset({self.asked}), size=2)
        return self.world.service.get_partition_proposal(self.coordinator, lock, request)

    def merged_priority(self, proposal: PartitionProposal) -> int | None:
        merge = ProposalAdjustment(
            kind=AdjustmentKind.MERGE,
            batches=tuple(batch.key for batch in proposal.batches),
            sequences=(),
            difficulty=None,
            warning_confirmed=True,
        )
        adjusted = self.world.service.get_adjusted_proposal(self.coordinator, proposal, merge)
        (merged,) = adjusted.batches
        return merged.priority


def _ranked(world: PartitionWorld) -> _Ranked:
    coordinator, colleague = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    expert = PersonId(uuid.uuid4())
    asked = ObservationFieldId(uuid.uuid4())
    world.arrive(founding_record(world.clock))
    world.people.give(coordinator, Role.COORDINATOR)
    world.people.give(colleague, Role.COORDINATOR)
    world.people.give(expert, Role.EXPERT)
    world.give_field(asked, FieldReaders.EVERY_MEMBER)
    sequences = add_card(
        world, card="KUY01_R1", station_code="KUY01", deployment_code="KUY01A", count=4
    )
    world.service.release_prioritised_set(expert, sequences, ModelId(uuid.uuid4()))
    world.arrive(*world.outbox.appended[-1])
    ((identifier,),) = world.rows("SELECT id FROM prioritised_set")
    released = PrioritisedSetId(uuid.UUID(str(identifier)))
    world.reads.by_set[released] = set(sequences)
    whole = station_scope(station("KUY01"))
    world.cover(whole, *sequences)
    scope = level_scope(ScopeLevel.PRIORITISED_SET, prioritised_set=released)
    return _Ranked(world, coordinator, colleague, asked, scope, whole, sequences)


def test_a_merged_batch_of_a_released_set_keeps_the_best_rank_of_its_sequences(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        given = _ranked(world)
        lock = given.lock(given.coordinator, given.released)

        assert given.merged_priority(given.proposal(lock, given.released)) == 1


def test_a_lock_on_a_set_that_lapsed_gives_no_rank(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        given = _ranked(world)
        proposal = given.proposal(given.lock(given.coordinator, given.released), given.released)

        world.clock.advance(dt.timedelta(days=1))

        assert given.merged_priority(proposal) is None


def test_a_lock_on_a_set_that_her_computer_keeps_marking_still_gives_the_ranks(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        given = _ranked(world)
        lock = given.lock(given.coordinator, given.released)
        proposal = given.proposal(lock, given.released)
        world.clock.advance(dt.timedelta(minutes=8))
        world.heartbeats.mark_alive(lock, world.clock.now())

        world.clock.advance(dt.timedelta(minutes=8))

        assert given.merged_priority(proposal) == 1


def test_a_lock_on_a_set_that_its_holder_ended_gives_no_rank(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        given = _ranked(world)
        lock = given.lock(given.coordinator, given.released)
        proposal = given.proposal(lock, given.released)

        # The removal waits, so the lock's row is still in the file.
        world.service.abandon_partition(given.coordinator, lock)

        assert given.merged_priority(proposal) is None


def test_another_coordinators_lock_on_a_set_gives_her_no_rank(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        given = _ranked(world)
        lock = given.lock(given.coordinator, given.released)
        proposal = given.proposal(lock, given.released)
        world.service.abandon_partition(given.coordinator, lock)

        given.lock(given.colleague, given.released)

        assert given.merged_priority(proposal) is None


def test_a_stations_proposal_takes_no_rank_from_a_set_that_she_locks_beside_it(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        given = _ranked(world)
        # A card that no set ranks gives the station a batch with no ranked sequence.
        unranked = add_card(
            world, card="KUY01_R2", station_code="KUY01", deployment_code="KUY01B", count=2
        )
        world.cover(given.station, *given.sequences, *unranked)
        given.lock(given.coordinator, given.released)
        lock = given.lock(given.coordinator, given.station)

        assert given.merged_priority(given.proposal(lock, given.station)) is None
