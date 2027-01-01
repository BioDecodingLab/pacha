"""The queries of UC-06 against a module's file: what each reads and the rule that shapes it.

Each test arranges the facts of Media and the Field register in the fake reads and Annotation's
own rows through its commands or its tables, then asks one query (D-1057, C12 of D-1066).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.domain import MediumFacts
from pacha.annotation.errors import NothingCanEnterBatch
from pacha.annotation.service import FIELDS_REOPENED_BY_A_DISCARD
from pacha.shared_kernel.dtos import (
    PartitionRequest,
    PartitionScope,
    Period,
    ProposalAdjustment,
)
from pacha.shared_kernel.enumerations import (
    AdjustmentKind,
    BatchKind,
    FieldReaders,
    FieldRefusalReason,
    FieldState,
    FileState,
    LeftOutReason,
    MembershipEnd,
    NotCountedReason,
    PartitionCriterion,
    ReopenCause,
    ScopeLevel,
)
from pacha.shared_kernel.identifiers import PartitionLockId, PersonId, SequenceId
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.partition_data import (
    add_card,
    deployment,
    end_membership,
    field_id,
    give_dependency,
    give_discarded_answer,
    give_restricted_and_open_fields,
    give_state,
    hold,
    person,
    request_of,
    station,
)

_ALMA = person("Alma")
_BRUNA = person("Bruna")
_CARLA = person("Carla")
_SPECIES = field_id("Especie")


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[PartitionWorld]:
    """A module with six sequences of one card at a station, and two fields: open and restricted."""
    with PartitionWorld.open(tmp_path / "annotation") as opened:
        add_card(opened, card="C1", station_code="S1", deployment_code="S1A", count=6, per_day=2)
        give_restricted_and_open_fields(opened)
        yield opened


def _scope() -> PartitionScope:
    return station_scope(station("S1"))


def _request(**changes: object) -> PartitionRequest:
    base = request_of(_scope(), frozenset({_SPECIES}))
    return base.model_copy(update=changes)


def _lock(
    world: PartitionWorld, who: PersonId = _ALMA, scope: PartitionScope | None = None
) -> PartitionLockId:
    lock = PartitionLockId(new_record_id(world.clock.now()))
    world.service.lock_partition(who, lock, scope or _scope())
    return lock


def _deployment_scope(code: str) -> PartitionScope:
    return _scope().model_copy(
        update={
            "level": ScopeLevel.DEPLOYMENTS,
            "stations": frozenset(),
            "deployments": frozenset({deployment(code)}),
        }
    )


def _sequences(world: PartitionWorld) -> list[SequenceId]:
    return sorted(
        world.reads.by_station[station("S1")], key=lambda s: world.reads.facts[s].captured_at
    )


def test_the_size_offered_starts_at_100_for_annotation_and_30_for_review_until_she_accepts(
    world: PartitionWorld,
) -> None:
    """She gets 100 sequences or 30 doubtful fields, then the size she used, by kind (D-498)."""
    assert world.service.get_last_batch_size(_ALMA, BatchKind.ANNOTATION) == 100
    assert world.service.get_last_batch_size(_ALMA, BatchKind.REVIEW) == 30
    lock = _lock(world)
    proposal = world.service.get_partition_proposal(_ALMA, lock, _request())
    world.service.accept_partition(_ALMA, lock, list(proposal.batches), _request().batch_size)
    assert world.service.get_last_batch_size(_ALMA, BatchKind.ANNOTATION) == 4
    assert world.service.get_last_batch_size(_ALMA, BatchKind.REVIEW) == 30
    assert world.service.get_last_batch_size(_BRUNA, BatchKind.ANNOTATION) == 100


def _deployments_of_sixty(world: PartitionWorld, *cards: str) -> PartitionScope:
    """Describe a card of 60 sequences for each name, each in a deployment of its own."""
    codes = [f"{card}-D" for card in cards]
    for card, code in zip(cards, codes, strict=True):
        add_card(world, card=card, station_code="S60", deployment_code=code, count=60, per_day=20)
    return PartitionScope(
        kind=BatchKind.ANNOTATION,
        level=ScopeLevel.DEPLOYMENTS,
        survey=None,
        stations=frozenset(),
        deployments=frozenset(deployment(code) for code in codes),
        prioritised_set=None,
        batches=frozenset(),
    )


def test_a_request_of_100_over_a_deployment_of_60_sequences_offers_100_next(
    world: PartitionWorld,
) -> None:
    """She asks 100 and gets one batch of 60; the size she used last is 100, not 60 (D-498)."""
    scope = _deployments_of_sixty(world, "C60")
    request = request_of(scope, frozenset({_SPECIES}), size=100)
    lock = PartitionLockId(new_record_id(world.clock.now()))
    world.service.lock_partition(_ALMA, lock, scope)
    proposal = world.service.get_partition_proposal(_ALMA, lock, request)
    assert [len(b.sequences) for b in proposal.batches] == [60]

    world.service.accept_partition(_ALMA, lock, list(proposal.batches), request.batch_size)

    assert world.service.get_last_batch_size(_ALMA, BatchKind.ANNOTATION) == 100


def test_a_merge_of_two_batches_of_60_into_one_of_120_still_offers_the_size_she_asked(
    world: PartitionWorld,
) -> None:
    """She asks 100, merges the two cards' batches into 120 and accepts; 100 is offered next."""
    scope = _deployments_of_sixty(world, "C60A", "C60B")
    request = request_of(scope, frozenset({_SPECIES}), size=100)
    lock = PartitionLockId(new_record_id(world.clock.now()))
    world.service.lock_partition(_ALMA, lock, scope)
    proposal = world.service.get_partition_proposal(_ALMA, lock, request)
    merge = ProposalAdjustment(
        kind=AdjustmentKind.MERGE,
        batches=tuple(b.key for b in proposal.batches),
        sequences=(),
        difficulty=None,
        warning_confirmed=False,
    )
    merged = world.service.get_adjusted_proposal(_ALMA, proposal, merge)
    assert [len(b.sequences) for b in merged.batches] == [120]

    world.service.accept_partition(_ALMA, lock, list(merged.batches), request.batch_size)

    assert world.service.get_last_batch_size(_ALMA, BatchKind.ANNOTATION) == 100


def test_the_size_range_runs_from_one_to_the_sequences_of_the_scope(world: PartitionWorld) -> None:
    """A scope of six sequences gives sizes from 1 to 6; a scope of review counts waiting fields."""
    assert world.service.get_batch_size_range(_ALMA, _scope()).max == 6
    waiting = give_state(world, _sequences(world)[0], _SPECIES, FieldState.OPEN, waiting=True)
    assert waiting
    review = _scope().model_copy(update={"kind": BatchKind.REVIEW})
    assert world.service.get_batch_size_range(_ALMA, review).max == 1


def test_a_review_size_range_counts_only_the_fields_that_still_wait(world: PartitionWorld) -> None:
    """A field that left the queue stays out of the maximum, because only waiting entries count."""
    sequences = _sequences(world)
    give_state(world, sequences[0], _SPECIES, FieldState.OPEN, waiting=True)
    left = give_state(world, sequences[1], _SPECIES, FieldState.OPEN, waiting=True)
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?", (left,)
        )
    review = _scope().model_copy(update={"kind": BatchKind.REVIEW})

    assert world.service.get_batch_size_range(_ALMA, review).max == 1


def test_a_review_scope_counts_the_waiting_fields_of_its_own_stations_only(
    world: PartitionWorld,
) -> None:
    """One field waits at station S1, so a review of S2 has none and is refused (UC-06 E1)."""
    add_card(world, card="C2", station_code="S2", deployment_code="S2A", count=2)
    give_state(world, _sequences(world)[0], _SPECIES, FieldState.OPEN, waiting=True)
    review = station_scope(station("S2"), kind=BatchKind.REVIEW)

    assert world.service.get_batch_size_range(_ALMA, review).max == 0
    with pytest.raises(NothingCanEnterBatch):
        world.service.list_askable_fields(_ALMA, review)


def test_a_batch_size_above_the_scope_gives_one_batch_and_a_size_below_one_is_refused(
    world: PartitionWorld,
) -> None:
    """The alert of UC-06 E4 belongs to the window, which reads the range; the cut still works."""
    lock = _lock(world)
    one = world.service.get_partition_proposal(_ALMA, lock, _request(batch_size=150))
    assert [len(b.sequences) for b in one.batches] == [6]
    with pytest.raises(ValueError, match="one or more"):
        world.service.get_partition_proposal(_ALMA, lock, _request(batch_size=0))


def test_a_restricted_field_is_refused_and_a_field_that_is_final_everywhere_too(
    world: PartitionWorld,
) -> None:
    """Final in all six sequences, the species cannot be asked; the nest is kept to coordinators."""
    for sequence in _sequences(world):
        give_state(world, sequence, _SPECIES, FieldState.FINAL)
    askable = {a.field: a for a in world.service.list_askable_fields(_ALMA, _scope())}
    assert askable[_SPECIES].refusal is FieldRefusalReason.FINAL_EVERYWHERE
    assert askable[_SPECIES].final_in == 6
    assert askable[field_id("Nido")].refusal is FieldRefusalReason.RESTRICTED


def test_a_field_that_experts_may_see_is_restricted_too_and_never_enters_an_annotation_batch(
    world: PartitionWorld,
) -> None:
    """The coordinators share «Hembra» with experts and specialists: PACHA says why it is no use."""
    shared = field_id("Hembra")
    world.give_field(shared, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
    askable = {a.field: a for a in world.service.list_askable_fields(_ALMA, _scope())}
    assert askable[shared].refusal is FieldRefusalReason.RESTRICTED
    assert askable[_SPECIES].refusal is None
    lock = _lock(world)
    with pytest.raises(ValueError, match="never asks a field that experts may see"):
        world.service.get_partition_proposal(_ALMA, lock, _request(fields=frozenset({shared})))
    with pytest.raises(ValueError, match="never asks a field that experts may see"):
        world.service.get_partition_proposal(
            _ALMA, lock, _request(fields=frozenset({shared, _SPECIES}))
        )
    with pytest.raises(ValueError, match="never asks a field that experts may see"):
        world.service.list_left_out_groups(_ALMA, _request(fields=frozenset({shared})))


def test_a_field_kept_to_coordinators_alone_still_goes_alone_into_a_batch_of_its_own(
    world: PartitionWorld,
) -> None:
    """D-1021 keeps one exception: the nest is restricted, yet it may be asked by itself."""
    nest = field_id("Nido")
    askable = {a.field: a for a in world.service.list_askable_fields(_ALMA, _scope())}
    assert askable[nest].refusal is FieldRefusalReason.RESTRICTED
    proposal = world.service.get_partition_proposal(
        _ALMA, _lock(world), _request(fields=frozenset({nest}))
    )
    assert [b.fields for b in proposal.batches] == [frozenset({nest}), frozenset({nest})]


def test_a_field_that_depends_on_a_restricted_field_is_restricted_too(
    world: PartitionWorld,
) -> None:
    """The count depends on the nest and the age on the count, so both would tell what it hides."""
    nest, count, age = field_id("Nido"), field_id("Cuenta"), field_id("Edad")
    for field in (count, age):
        world.give_field(field, FieldReaders.EVERY_MEMBER)
    give_dependency(world, nest, count)
    give_dependency(world, count, age)

    askable = {a.field: a.refusal for a in world.service.list_askable_fields(_ALMA, _scope())}

    assert askable[count] is FieldRefusalReason.RESTRICTED
    assert askable[age] is FieldRefusalReason.RESTRICTED
    assert askable[_SPECIES] is None


def test_a_request_never_asks_a_field_that_depends_on_a_restricted_field(
    world: PartitionWorld,
) -> None:
    """Directly or in turn, a dependency on the shared field «Hembra» refuses the request (QA-0)."""
    shared, count, age = field_id("Hembra"), field_id("Cuenta"), field_id("Edad")
    world.give_field(shared, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
    for field in (count, age):
        world.give_field(field, FieldReaders.EVERY_MEMBER)
    give_dependency(world, shared, count)
    give_dependency(world, count, age)
    lock = _lock(world)

    for asked in (count, age):
        with pytest.raises(ValueError, match="depends on a restricted field"):
            world.service.get_partition_proposal(_ALMA, lock, _request(fields=frozenset({asked})))
    with pytest.raises(ValueError, match="depends on a restricted field"):
        world.service.list_left_out_groups(_ALMA, _request(fields=frozenset({age, _SPECIES})))
    assert world.service.get_partition_proposal(_ALMA, lock, _request()).sequences_entering == 6


def test_a_field_that_depends_on_a_retired_restricted_field_stays_restricted(
    world: PartitionWorld,
) -> None:
    """Retiring «Hembra» keeps its old answers, which still tell what they hide (QA-0, D-955)."""
    shared, count = field_id("Hembra"), field_id("Cuenta")
    world.give_field(shared, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
    world.give_field(count, FieldReaders.EVERY_MEMBER)
    give_dependency(world, shared, count)
    with world.own.transaction() as connection:
        connection.execute("UPDATE observation_field SET retired = 1 WHERE id = ?", (str(shared),))
    lock = _lock(world)

    askable = {a.field: a.refusal for a in world.service.list_askable_fields(_ALMA, _scope())}

    assert shared not in askable
    assert askable[count] is FieldRefusalReason.RESTRICTED
    with pytest.raises(ValueError, match="depends on a restricted field"):
        world.service.get_partition_proposal(_ALMA, lock, _request(fields=frozenset({count})))


def test_a_batch_of_a_field_kept_to_coordinators_brings_its_restricted_dependency(
    world: PartitionWorld,
) -> None:
    """The nest depends on «Hembra», a shared restricted field: it comes along where it is open."""
    nest, shared = field_id("Nido"), field_id("Hembra")
    world.give_field(shared, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)
    give_dependency(world, shared, nest)
    for sequence in _sequences(world)[4:]:
        give_state(world, sequence, shared, FieldState.FINAL)
    lock = _lock(world)

    proposal = world.service.get_partition_proposal(_ALMA, lock, _request(fields=frozenset({nest})))

    assert [(len(b.sequences), b.fields) for b in proposal.batches] == [
        (4, frozenset({nest, shared})),
        (2, frozenset({nest})),
    ]
    world.service.accept_partition(_ALMA, lock, list(proposal.batches), 4)
    assert world.rows("SELECT coordinators_only FROM batch") == [(1,), (1,)]


def test_a_retired_field_is_not_offered(world: PartitionWorld) -> None:
    """A retired field leaves the list, since no batch asks it (UC-43)."""
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET retired = 1 WHERE id = ?", (str(_SPECIES),)
        )
    assert [a.field for a in world.service.list_askable_fields(_ALMA, _scope())] == [
        field_id("Nido")
    ]


def test_nothing_can_enter_when_an_open_batch_holds_every_sequence(world: PartitionWorld) -> None:
    """The asking of fields stops with NothingCanEnterBatch, which locks nothing (UC-06 E1)."""
    hold(world, _BRUNA, tuple(_sequences(world)), frozenset({_SPECIES}), name="all")
    with pytest.raises(NothingCanEnterBatch):
        world.service.list_askable_fields(_ALMA, _scope())


def test_a_field_kept_to_coordinators_goes_alone_and_a_retired_one_not_at_all(
    world: PartitionWorld,
) -> None:
    """A request that mixes the nest with the species is refused; the nest alone is allowed."""
    lock = _lock(world)
    nest, species = field_id("Nido"), _SPECIES
    with pytest.raises(ValueError, match="batch of its own"):
        world.service.get_partition_proposal(
            _ALMA, lock, _request(fields=frozenset({nest, species}))
        )
    alone = world.service.get_partition_proposal(_ALMA, lock, _request(fields=frozenset({nest})))
    assert alone.sequences_entering == 6
    with pytest.raises(ValueError, match="at least one"):
        world.service.get_partition_proposal(_ALMA, lock, _request(fields=frozenset()))


def test_a_field_brings_the_fields_it_depends_on_wherever_they_are_not_final(
    world: PartitionWorld,
) -> None:
    """The count depends on the species: it comes along, except where the species is Final."""
    count = field_id("Cuenta")
    world.give_field(count, FieldReaders.EVERY_MEMBER)
    give_dependency(world, _SPECIES, count)
    sequences = _sequences(world)
    lock = _lock(world)
    both = world.service.get_partition_proposal(
        _ALMA, lock, _request(fields=frozenset({count}), batch_size=6)
    )
    assert set(both.batches[0].fields) == {count, _SPECIES}
    for sequence in sequences:
        give_state(world, sequence, _SPECIES, FieldState.FINAL)
    alone = world.service.get_partition_proposal(
        _ALMA, lock, _request(fields=frozenset({count}), batch_size=6)
    )
    assert set(alone.batches[0].fields) == {count}


def test_a_sequence_whose_asked_field_is_final_stays_out_though_a_dependency_is_not(
    world: PartitionWorld,
) -> None:
    """The count is Final in one sequence and the species is not: every field she asked is Final."""
    count = field_id("Cuenta")
    world.give_field(count, FieldReaders.EVERY_MEMBER)
    give_dependency(world, _SPECIES, count)
    done = _sequences(world)[0]
    give_state(world, done, count, FieldState.FINAL)
    proposal = world.service.get_partition_proposal(
        _ALMA, _lock(world), _request(fields=frozenset({count}), batch_size=6)
    )
    assert proposal.sequences_entering == 5
    assert done not in [s for b in proposal.batches for s in b.sequences]
    assert {g.reason: g.count for g in proposal.left_out} == {
        LeftOutReason.EVERY_FIELD_FINAL_OR_WAITING_FOR_EXPERTS: 1
    }


def test_the_proposal_counts_what_it_leaves_out_under_each_cause(world: PartitionWorld) -> None:
    """Held, unverified, withdrawn and finished sequences each stay out under their cause."""
    sequences = _sequences(world)
    hold(world, _BRUNA, (sequences[0],), frozenset({_SPECIES}), name="one")
    facts = world.reads.facts
    facts[sequences[1]] = dataclasses.replace(
        facts[sequences[1]], media=(MediumFacts(FileState.UNVERIFIED, is_night=False),)
    )
    facts[sequences[2]] = dataclasses.replace(facts[sequences[2]], withdrawn=True)
    give_state(world, sequences[3], _SPECIES, FieldState.FINAL)
    lock = _lock(world)
    proposal = world.service.get_partition_proposal(_ALMA, lock, _request())
    assert proposal.sequences_entering == 2
    assert {g.reason: g.count for g in proposal.left_out} == {
        LeftOutReason.HELD_BY_OPEN_BATCH: 1,
        LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE: 1,
        LeftOutReason.WITHDRAWN: 1,
        LeftOutReason.EVERY_FIELD_FINAL_OR_WAITING_FOR_EXPERTS: 1,
    }
    assert world.service.list_left_out_groups(_ALMA, _request()) == list(proposal.left_out)


def test_a_field_that_waits_for_the_experts_is_not_asked_of_its_sequence(
    world: PartitionWorld,
) -> None:
    """The sequence with its one field waiting has nothing left for annotators."""
    give_state(world, _sequences(world)[0], _SPECIES, FieldState.OPEN, waiting=True)
    lock = _lock(world)
    proposal = world.service.get_partition_proposal(_ALMA, lock, _request())
    assert proposal.sequences_entering == 5
    assert LeftOutReason.EVERY_FIELD_FINAL_OR_WAITING_FOR_EXPERTS in {
        g.reason for g in proposal.left_out
    }


def test_an_empty_scope_says_that_the_scope_holds_none(world: PartitionWorld) -> None:
    """With no sequence at all, the one group says so with a count of zero (UC-06 E1.1)."""
    empty = station_scope(station("S9"))
    world.cover(empty)
    request = _request(scope=empty)
    groups = world.service.list_left_out_groups(_ALMA, request)
    assert [(g.reason, g.count) for g in groups] == [(LeftOutReason.SCOPE_HOLDS_NONE, 0)]


def test_the_period_narrows_the_scope_and_the_model_mark_reaches_the_proposal(
    world: PartitionWorld,
) -> None:
    """A period of another year leaves every sequence out; an untested model is reported."""
    world.reads.untested = True
    lock = _lock(world)
    other_year = Period(start=dt.date(2025, 1, 1), end=dt.date(2025, 12, 31))
    proposal = world.service.get_partition_proposal(_ALMA, lock, _request(period=other_year))
    assert proposal.sequences_entering == 0
    assert {g.reason: g.count for g in proposal.left_out} == {LeftOutReason.FILTERS_LEAVE_OUT: 6}
    assert proposal.model_unproven is True


def test_the_held_sequences_show_their_batch_with_its_progress(world: PartitionWorld) -> None:
    """Four sequences held by one open batch, one of them Final, give 4 and a progress of 1 of 4."""
    sequences = _sequences(world)[:4]
    batch = hold(world, _BRUNA, tuple(sequences), frozenset({_SPECIES}), name="four")
    give_state(world, sequences[0], _SPECIES, FieldState.FINAL)
    held = world.service.get_held_sequences(_ALMA, _request())
    assert held.count == 4
    (summary,) = held.batches
    assert summary.batch == batch
    assert [(p.final, p.asked) for p in summary.progress] == [(1, 4)]
    assert summary.share_complete == pytest.approx(0.25)
    assert summary.sequences == 4


def test_a_batch_counts_the_sequences_it_freed_as_complete_in_its_progress(
    world: PartitionWorld,
) -> None:
    """Four sequences, two Final and freed as complete: 2 of 4 are done, and 0.5 is complete."""
    sequences = _sequences(world)[:4]
    batch = hold(world, _BRUNA, tuple(sequences), frozenset({_SPECIES}), name="four")
    for done in sequences[:2]:
        give_state(world, done, _SPECIES, FieldState.FINAL)
        end_membership(world, batch, done, MembershipEnd.COMPLETE)
    held = world.service.get_held_sequences(_ALMA, _request())
    assert held.count == 2
    (summary,) = held.batches
    assert [(p.final, p.asked) for p in summary.progress] == [(2, 4)]
    assert summary.share_complete == pytest.approx(0.5)
    assert summary.sequences == 2
    # The period covers the two complete sequences of the first day as well as the two held ones.
    assert summary.period == Period(
        start=world.reads.facts[sequences[0]].captured_at.date(),
        end=world.reads.facts[sequences[3]].captured_at.date(),
    )
    assert summary.period.start != summary.period.end


def test_a_sequence_a_coordinator_moved_out_leaves_the_progress_of_the_batch(
    world: PartitionWorld,
) -> None:
    """Of four sequences, two complete and one moved out, the batch counts three: 2 of 3."""
    sequences = _sequences(world)[:4]
    batch = hold(world, _BRUNA, tuple(sequences), frozenset({_SPECIES}), name="four")
    for done in sequences[:2]:
        give_state(world, done, _SPECIES, FieldState.FINAL)
        end_membership(world, batch, done, MembershipEnd.COMPLETE)
    end_membership(world, batch, sequences[2], MembershipEnd.MOVED_OUT_BY_A_COORDINATOR)
    (summary,) = world.service.get_held_sequences(_ALMA, _request()).batches
    assert [(p.final, p.asked) for p in summary.progress] == [(2, 3)]
    assert summary.share_complete == pytest.approx(2 / 3)


def test_a_batch_whose_every_sequence_is_complete_shows_everything_done(
    world: PartitionWorld,
) -> None:
    """When each membership ended as complete, the share is 1 and the days stay on the summary."""
    sequences = _sequences(world)[:2]
    batch = hold(world, _BRUNA, tuple(sequences), frozenset({_SPECIES}), name="two")
    for done in sequences:
        give_state(world, done, _SPECIES, FieldState.FINAL)
        end_membership(world, batch, done, MembershipEnd.COMPLETE)
    ((lock,),) = world.rows("SELECT removed FROM removal_record")
    (summary,) = world.service.list_created_batches(_ALMA, PartitionLockId(uuid.UUID(str(lock))))
    assert summary.share_complete == 1.0
    assert summary.period.start == world.reads.facts[sequences[0]].captured_at.date()


def test_a_lock_that_came_first_heads_the_list_and_a_lapsed_lock_blocks_nobody(
    world: PartitionWorld,
) -> None:
    """Alma asks a station whose two deployments Carla and then Bruna locked; Carla's comes first.

    Bruna's identifier sorts before Carla's, so a list ordered by holder differs from a list ordered
    by time. Ten minutes after Bruna's lock, both have lapsed and the conflict names nobody (D-488,
    D-904).
    """
    add_card(world, card="C2", station_code="S1", deployment_code="S1B", count=2)
    with pytest.raises(LookupError, match="no lock"):
        world.service.get_lock_conflict(_ALMA, _scope())
    _lock(world, _CARLA, _deployment_scope("S1A"))
    alone = world.service.get_lock_conflict(_ALMA, _scope())
    assert alone.holder == _CARLA
    assert alone.shared_levels == (_deployment_scope("S1A"),)
    world.clock.advance(dt.timedelta(minutes=1))
    _lock(world, _BRUNA, _deployment_scope("S1B"))

    conflict = world.service.get_lock_conflict(_ALMA, _scope())
    listed = world.service.list_scope_locks(_ALMA, _scope())

    assert conflict.holder == _CARLA
    assert conflict.asked_for == _deployment_scope("S1A")
    assert [c.holder for c in listed] == [_CARLA, _BRUNA]
    world.clock.advance(dt.timedelta(minutes=10))
    assert world.service.list_scope_locks(_ALMA, _scope()) == []


def test_a_lock_names_only_the_levels_that_share_a_sequence(world: PartitionWorld) -> None:
    """Bruna holds two deployments; Alma asks for one of them, so one level is shared."""
    add_card(world, card="C2", station_code="S1", deployment_code="S1B", count=2)
    lock = PartitionLockId(new_record_id(world.clock.now()))
    both = PartitionScope(
        kind=BatchKind.ANNOTATION,
        level=_scope().level.__class__.DEPLOYMENTS,
        survey=None,
        stations=frozenset(),
        deployments=frozenset(world.reads.by_deployment),
        prioritised_set=None,
        batches=frozenset(),
    )
    world.service.lock_partition(_BRUNA, lock, both)
    hers = both.model_copy(update={"deployments": frozenset(list(both.deployments)[:1])})
    (conflict,) = world.service.list_scope_locks(_ALMA, hers)
    assert conflict.asked_for == both
    assert conflict.asked_fields == frozenset()
    assert len(conflict.shared_levels) == 1
    assert conflict.shared_levels[0].deployments == hers.deployments


def test_a_partition_result_names_the_batches_only_once_its_lock_ended(
    world: PartitionWorld,
) -> None:
    """Before the acceptance no batch exists and the result does not count; after, both appear."""
    lock = _lock(world)
    before = world.service.get_partition_result(_ALMA, lock)
    assert before.batches == ()
    assert not before.counted
    proposal = world.service.get_partition_proposal(_ALMA, lock, _request())
    world.service.accept_partition(_ALMA, lock, list(proposal.batches), _request().batch_size)
    after = world.service.get_partition_result(_ALMA, lock)
    assert after.counted
    assert sorted(b.sequences for b in after.batches) == [2, 4]
    assert world.service.list_created_batches(_ALMA, lock) == list(after.batches)
    assert (after.sequences_freed, after.answers_discarded, after.fields_reopened) == (0, 0, 0)


def test_two_acceptances_in_one_millisecond_each_list_only_their_own_batches(
    world: PartitionWorld,
) -> None:
    """Alma accepts two batches and Bruna one, at the same instant; no list mixes them."""
    made: dict[PersonId, PartitionLockId] = {}
    for who, code, count, size in ((_ALMA, "S2", 4, 2), (_BRUNA, "S3", 3, 3)):
        add_card(world, card=code, station_code=code, deployment_code=f"{code}A", count=count)
        scope = station_scope(station(code))
        lock = PartitionLockId(new_record_id(world.clock.now()))
        world.service.lock_partition(who, lock, scope)
        request = request_of(scope, frozenset({_SPECIES}), size=size)
        proposal = world.service.get_partition_proposal(who, lock, request)
        world.service.accept_partition(who, lock, list(proposal.batches), request.batch_size)
        made[who] = lock
    # The clock never moved, so the identifiers of the three batches start with one instant.
    assert len({str(row[0])[:13] for row in world.rows("SELECT id FROM batch")}) == 1

    hers = world.service.list_created_batches(_ALMA, made[_ALMA])
    his = world.service.list_created_batches(_BRUNA, made[_BRUNA])

    assert [b.sequences for b in hers] == [2, 2]
    assert [b.sequences for b in his] == [3]
    assert [b.batch for b in world.service.get_partition_result(_ALMA, made[_ALMA]).batches] == [
        b.batch for b in hers
    ]
    assert [b.batch for b in world.service.get_partition_result(_BRUNA, made[_BRUNA]).batches] == [
        b.batch for b in his
    ]


def test_the_batches_of_a_lock_come_in_the_order_of_their_codes_not_of_their_identifiers(
    world: PartitionWorld,
) -> None:
    """Three batches whose codes fall as «b», «c», «a» in the order of their identifiers."""
    lock = _lock(world)
    request = _request(batch_size=2)
    proposal = world.service.get_partition_proposal(_ALMA, lock, request)
    world.service.accept_partition(_ALMA, lock, list(proposal.batches), request.batch_size)
    identifiers = [str(row[0]) for row in world.rows("SELECT id FROM batch ORDER BY id")]
    assert len(identifiers) == 3
    # A code ends in four characters of its identifier, so the test writes codes that sort apart
    # from the identifiers; a list ordered by identifier, in either direction, then fails.
    with world.own.transaction() as connection:
        for identifier, code in zip(
            identifiers, ("S26-1002-b", "S26-1002-c", "S26-1002-a"), strict=True
        ):
            connection.execute("UPDATE batch SET code = ? WHERE id = ?", (code, identifier))
    codes = ["S26-1002-a", "S26-1002-b", "S26-1002-c"]

    listed = world.service.list_created_batches(_ALMA, lock)

    assert [b.code for b in listed] == codes
    assert [b.code for b in world.service.get_partition_result(_ALMA, lock).batches] == codes


def test_the_waiting_sequences_leave_out_the_fields_that_are_final_or_wait_for_experts(
    world: PartitionWorld,
) -> None:
    """Of four sequences, one Final and one waiting, two still wait for annotators."""
    sequences = _sequences(world)[:4]
    batch = hold(world, _BRUNA, tuple(sequences), frozenset({_SPECIES}), name="four")
    give_state(world, sequences[0], _SPECIES, FieldState.FINAL)
    give_state(world, sequences[1], _SPECIES, FieldState.OPEN, waiting=True)
    waiting = world.service.list_waiting_sequences(_ALMA, batch)
    assert {w.sequence for w in waiting} == set(sequences[2:])
    assert all(w.waiting_fields == {_SPECIES} for w in waiting)


def test_a_sequence_a_coordinator_moved_out_leaves_the_waiting_list_of_the_batch(
    world: PartitionWorld,
) -> None:
    """Of four sequences with an open field, one moved out, so the other three still wait."""
    sequences = _sequences(world)[:4]
    batch = hold(world, _BRUNA, tuple(sequences), frozenset({_SPECIES}), name="four")
    end_membership(world, batch, sequences[3], MembershipEnd.MOVED_OUT_BY_A_COORDINATOR)

    waiting = world.service.list_waiting_sequences(_ALMA, batch)

    assert {w.sequence for w in waiting} == set(sequences[:3])


def test_a_batch_summary_carries_its_figures_and_its_code(world: PartitionWorld) -> None:
    """A created batch shows its cameras, its period, its night share and its readable code."""
    lock = _lock(world)
    proposal = world.service.get_partition_proposal(_ALMA, lock, _request(batch_size=6))
    world.service.accept_partition(_ALMA, lock, list(proposal.batches), 6)
    (summary,) = world.service.list_created_batches(_ALMA, lock)
    assert summary.code.startswith("S26-")
    assert summary.card_or_station == "C1"
    assert summary.period == proposal.batches[0].period
    assert summary.night_share == proposal.batches[0].night_share
    assert summary.difficulty == pytest.approx(1 / 6)
    assert summary.fields == frozenset({_SPECIES})
    assert not summary.carries_proposals


def test_a_batch_cut_by_station_over_two_cards_names_the_station(world: PartitionWorld) -> None:
    """Six sequences of one card and two of another make one batch, labelled with the station."""
    add_card(world, card="C2", station_code="S1", deployment_code="S1B", count=2)
    lock = _lock(world)
    request = _request(criterion=PartitionCriterion.BY_STATION, batch_size=8)
    proposal = world.service.get_partition_proposal(_ALMA, lock, request)
    world.service.accept_partition(_ALMA, lock, list(proposal.batches), request.batch_size)

    (summary,) = world.service.list_created_batches(_ALMA, lock)

    assert summary.sequences == 8
    assert summary.card_or_station == "S1"


def test_a_batch_over_two_stations_has_no_label(world: PartitionWorld) -> None:
    """Six sequences at station S1 and two at S2 make one batch that no card or station names."""
    add_card(world, card="C2", station_code="S2", deployment_code="S2A", count=2)
    scope = station_scope(station("S1"), station("S2"))
    lock = _lock(world, scope=scope)
    request = _request(scope=scope, criterion=PartitionCriterion.AT_RANDOM, batch_size=8)
    proposal = world.service.get_partition_proposal(_ALMA, lock, request)
    world.service.accept_partition(_ALMA, lock, list(proposal.batches), request.batch_size)

    (summary,) = world.service.list_created_batches(_ALMA, lock)

    assert summary.sequences == 8
    assert summary.card_or_station is None


def test_a_blind_batch_shows_no_proposals_though_its_sequences_have_a_confidence(
    world: PartitionWorld,
) -> None:
    """The model ran on both stations; the open batch carries proposals and the blind one not."""
    summaries = {}
    for who, code, blind in ((_ALMA, "S2", False), (_BRUNA, "S3", True)):
        add_card(
            world,
            card=code,
            station_code=code,
            deployment_code=f"{code}A",
            count=2,
            confidence=0.9,
        )
        scope = station_scope(station(code))
        lock = _lock(world, who, scope)
        request = _request(scope=scope, blind=blind)
        proposal = world.service.get_partition_proposal(who, lock, request)
        world.service.accept_partition(who, lock, list(proposal.batches), request.batch_size)
        (summaries[blind],) = world.service.list_created_batches(who, lock)

    assert summaries[False].carries_proposals
    assert not summaries[True].carries_proposals


def test_the_review_reminder_is_due_above_fifty_fields_or_after_three_days(
    world: PartitionWorld,
) -> None:
    """Fifty fields waiting for a moment give no reminder; 51, or an old one, give it."""
    assert world.service.get_review_reminder(_ALMA) is None
    for number in range(50):
        give_state(
            world,
            SequenceId(uuid.UUID(int=900 + number)),
            _SPECIES,
            FieldState.OPEN,
            waiting=True,
            entered=world.clock.now(),
        )
    assert world.service.get_review_reminder(_ALMA) is None
    give_state(
        world,
        SequenceId(uuid.UUID(int=999)),
        _SPECIES,
        FieldState.OPEN,
        waiting=True,
        entered=world.clock.now(),
    )
    reminder = world.service.get_review_reminder(_ALMA)
    assert reminder is not None
    assert (reminder.fields_waiting, reminder.longest_wait) == (51, dt.timedelta(0))
    world.clock.advance(dt.timedelta(days=4))
    again = world.service.get_review_reminder(_ALMA)
    assert again is not None
    assert again.longest_wait == dt.timedelta(days=4)


def test_one_old_waiting_field_is_enough_for_the_review_reminder(world: PartitionWorld) -> None:
    """A single field that waited more than three days makes the reminder due."""
    give_state(
        world,
        _sequences(world)[0],
        _SPECIES,
        FieldState.OPEN,
        waiting=True,
        entered=world.clock.now() - dt.timedelta(days=3, minutes=1),
    )
    reminder = world.service.get_review_reminder(_ALMA)
    assert reminder is not None
    assert reminder.fields_waiting == 1


def test_a_field_that_waited_exactly_three_days_gives_no_reminder_until_a_minute_more(
    world: PartitionWorld,
) -> None:
    """The reminder is due after more than three days (UC-06 V5.1), so three days exactly is not."""
    give_state(
        world,
        _sequences(world)[0],
        _SPECIES,
        FieldState.OPEN,
        waiting=True,
        entered=world.clock.now() - dt.timedelta(days=3),
    )
    assert world.service.get_review_reminder(_ALMA) is None
    world.clock.advance(dt.timedelta(minutes=1))
    reminder = world.service.get_review_reminder(_ALMA)
    assert reminder is not None
    assert reminder.longest_wait == dt.timedelta(days=3, minutes=1)


def test_a_reopened_field_with_a_discarded_answer_makes_a_reminder_until_a_batch_holds_it(
    world: PartitionWorld,
) -> None:
    """The field that a discard reopened shows its survey and card; an open batch ends it.

    A field that lost two answers counts once. A field that stays Final does not count, though a
    coordinator discarded one of its answers.
    """
    assert world.service.get_reopened_fields_reminder(_ALMA) is None
    sequences = _sequences(world)
    for sequence in sequences[:2]:
        row = give_state(world, sequence, _SPECIES, FieldState.OPEN)
        give_discarded_answer(world, sequence, row)
        give_discarded_answer(world, sequence, row)
    give_discarded_answer(
        world, sequences[2], give_state(world, sequences[2], _SPECIES, FieldState.FINAL)
    )
    reminder = world.service.get_reopened_fields_reminder(_ALMA)
    assert reminder is not None
    assert reminder.fields_waiting == 2
    assert reminder.cause is ReopenCause.ANSWERS_DISCARDED
    assert len(reminder.cards) == 1
    assert len(reminder.surveys) == 1
    hold(world, _BRUNA, tuple(sequences[:2]), frozenset({_SPECIES}), name="again")
    assert world.service.get_reopened_fields_reminder(_ALMA) is None


def test_a_reopened_field_stays_in_the_reminder_once_its_queue_entry_ended(
    world: PartitionWorld,
) -> None:
    sequence = _sequences(world)[0]
    row = give_state(world, sequence, _SPECIES, FieldState.OPEN, waiting=True)
    give_discarded_answer(world, sequence, row)
    with world.own.transaction() as connection:
        connection.execute("UPDATE review_queue_entry SET waiting = 0")

    reminder = world.service.get_reopened_fields_reminder(_ALMA)

    assert reminder is not None
    assert reminder.fields_waiting == 1


def test_a_reopened_field_of_a_removed_animal_makes_no_reminder(world: PartitionWorld) -> None:
    sequence = _sequences(world)[0]
    row = give_state(world, sequence, _SPECIES, FieldState.OPEN)
    give_discarded_answer(world, sequence, row)
    removed = str(uuid.uuid4())
    with world.own.transaction() as connection:
        connection.execute("UPDATE field_of_a_sequence SET track = ?", (removed,))
        connection.execute(
            "INSERT INTO removal_record (id, removed) VALUES (?, ?)", (str(uuid.uuid4()), removed)
        )

    assert world.service.get_reopened_fields_reminder(_ALMA) is None


def test_the_reminder_names_the_sequences_and_fields_that_no_open_batch_holds(
    world: PartitionWorld,
) -> None:
    free, held = _sequences(world)[:2]
    other = field_id("Cuenta")
    for sequence, field in ((free, _SPECIES), (held, other)):
        row = give_state(world, sequence, field, FieldState.OPEN)
        give_discarded_answer(world, sequence, row)
    hold(world, _BRUNA, (held,), frozenset({_SPECIES}), name="again")

    reminder = world.service.get_reopened_fields_reminder(_ALMA)

    assert reminder is not None
    assert (reminder.sequences, reminder.fields) == (frozenset({free}), frozenset({_SPECIES}))


def test_a_narrowed_request_names_only_the_batches_that_hold_its_sequences(
    world: PartitionWorld,
) -> None:
    free, held = _sequences(world)[:2]
    hold(world, _BRUNA, (held,), frozenset({_SPECIES}), name="again")

    narrowed = world.service.get_held_sequences(_ALMA, _request(narrowed_to=frozenset({free})))

    assert narrowed.count == 0


def test_a_narrowed_partition_takes_no_sequence_from_outside_its_scope(
    world: PartitionWorld,
) -> None:
    inside = _sequences(world)[0]
    outside = add_card(world, card="C2", station_code="S2", deployment_code="S2A", count=1)[0]
    request = _request(narrowed_to=frozenset({inside, outside}))

    proposal = world.service.get_partition_proposal(_ALMA, _lock(world), request)

    assert [s for batch in proposal.batches for s in batch.sequences] == [inside]


def test_an_answer_that_came_too_late_makes_no_reminder_of_reopened_fields(
    world: PartitionWorld,
) -> None:
    """An answer that never counted reopened no field, so the reminder leaves its field out."""
    sequence = _sequences(world)[0]
    row = give_state(world, sequence, _SPECIES, FieldState.OPEN)
    give_discarded_answer(world, sequence, row)
    with world.own.transaction() as connection:
        late = NotCountedReason.ASSIGNMENT_CLOSED.value
        connection.execute("UPDATE answer SET not_counted_reason = ?", (late,))
    assert world.service.get_reopened_fields_reminder(_ALMA) is None


def test_the_reminder_of_reopened_fields_reads_the_discarded_answers_alone(
    world: PartitionWorld,
) -> None:
    """The screen «Lotes» waits for the reminder, so its read must stay short (QA-6).

    A scan of the fields would read every discarded answer again for each field that is not Final.
    """
    parameters = (NotCountedReason.DISCARDED_BY_A_COORDINATOR.value, FieldState.FINAL.value)
    plan = world.rows(f"EXPLAIN QUERY PLAN {FIELDS_REOPENED_BY_A_DISCARD}", *parameters)
    steps = [str(detail) for *_, detail in plan]
    assert steps[0].startswith("SEARCH a USING INDEX answer_by_not_counted_reason"), steps
    assert not [step for step in steps if step.startswith("SCAN")], steps


def test_a_query_changes_neither_the_file_nor_the_fakes(world: PartitionWorld) -> None:
    """The proposal, the reads of locks and the lists leave the module's file as it was."""
    lock = _lock(world)
    before = world.own.connection.total_changes
    world.service.get_partition_proposal(_ALMA, lock, _request())
    world.service.list_askable_fields(_ALMA, _scope())
    world.service.list_scope_locks(_BRUNA, _scope())
    world.service.get_review_reminder(_ALMA)
    assert world.own.connection.total_changes == before
