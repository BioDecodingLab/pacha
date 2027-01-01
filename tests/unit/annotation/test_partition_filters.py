"""The filters of a partition by species, observation type and field state (UC-06 main.1).

The first tests judge the pure rules by their classes and boundaries. The others arrange Final
values and proposals as rows of Annotation's file and ask the queries of UC-06, with Media's
facts and the current models from the fakes (D-1057).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import pytest

from pacha.annotation.domain import (
    FilterEvidence,
    JudgedProposal,
    NamedValues,
    best_of_each_track,
    passes_answer_filters,
)
from pacha.shared_kernel.dtos import (
    PartitionFilters,
    PartitionRequest,
    PartitionScope,
    Period,
)
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    FieldState,
    FieldStateFilter,
    LeftOutReason,
    SpeciesBasis,
    TrackKind,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.model_results import RunSettings
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.partition_data import (
    add_card,
    field_id,
    filters_of,
    give_dependency,
    give_restricted_and_open_fields,
    give_state,
    hold,
    person,
    request_of,
    station,
)
from tests.support.partition_evidence import (
    ANIMAL,
    BLANK,
    DEER,
    EARLIER_MODEL,
    PERSON,
    SPECIES,
    TAPIR,
    TYPE,
    TYPE_MODEL,
    VEHICLE,
    arrange_filter_fields,
    give_detection,
    give_proposal,
    give_row,
    join_track,
    remove_track,
)

_ALMA: PersonId = person("Alma")
_BRUNA: PersonId = person("Bruna")


class Scene(NamedTuple):
    """A card of four sequences at one station, with the fields that the filters read."""

    world: PartitionWorld
    sequences: list[SequenceId]


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[Scene]:
    with PartitionWorld.open(tmp_path / "annotation") as world:
        sequences = add_card(world, card="C1", station_code="S1", deployment_code="S1A", count=4)
        give_restricted_and_open_fields(world)
        arrange_filter_fields(world)
        yield Scene(world, sequences)


_NOTHING = NamedValues()
_A_DEER = NamedValues(species=frozenset({"deer"}), types=frozenset({TrackKind.ANIMAL}))
_A_PERSON = NamedValues(types=frozenset({TrackKind.PERSON}))


@pytest.mark.parametrize(
    ("basis", "final", "proposed", "passes"),
    [
        (SpeciesBasis.FINAL, _A_DEER, _NOTHING, True),
        (SpeciesBasis.FINAL, _NOTHING, _A_DEER, False),
        (SpeciesBasis.PROPOSED, _NOTHING, _A_DEER, True),
        (SpeciesBasis.PROPOSED, _A_DEER, _NOTHING, False),
        (None, _A_DEER, _NOTHING, True),
        (None, _NOTHING, _A_DEER, True),
        (None, _A_PERSON, _NOTHING, False),
    ],
)
def test_the_basis_says_which_source_names_the_species(
    basis: SpeciesBasis | None, final: NamedValues, proposed: NamedValues, *, passes: bool
) -> None:
    evidence = FilterEvidence(final, proposed, has_final_asked_field=False)
    filters = _filters(species="deer", species_basis=basis)

    assert passes_answer_filters(filters, evidence) is passes


def test_the_species_and_the_type_must_both_pass_and_a_basis_alone_narrows_nothing() -> None:
    evidence = FilterEvidence(_A_DEER, _A_PERSON, has_final_asked_field=False)
    both = _filters(species="deer", observation_type=TrackKind.VEHICLE)
    alone = _filters(species_basis=SpeciesBasis.FINAL)

    assert not passes_answer_filters(both, evidence)
    assert passes_answer_filters(
        alone, FilterEvidence(_NOTHING, _NOTHING, has_final_asked_field=False)
    )
    assert passes_answer_filters(None, evidence)


@pytest.mark.parametrize(
    ("state", "has_final", "passes"),
    [
        (FieldStateFilter.ALREADY_FINAL, True, True),
        (FieldStateFilter.ALREADY_FINAL, False, False),
        (FieldStateFilter.STILL_MISSING, True, False),
        (FieldStateFilter.STILL_MISSING, False, True),
    ],
)
def test_the_state_filter_reads_whether_an_asked_field_is_final(
    state: FieldStateFilter, *, has_final: bool, passes: bool
) -> None:
    evidence = FilterEvidence(_NOTHING, _NOTHING, has_final)

    assert passes_answer_filters(_filters(field_state=state), evidence) is passes


def test_equal_proposals_of_one_track_keep_the_smaller_value_in_any_order() -> None:
    sequence, field, track = SequenceId(uuid.uuid4()), field_id("Especie"), TrackId(uuid.uuid4())
    first, second = (
        JudgedProposal(sequence, field, track, 0.5, FieldValueId(uuid.UUID(int=value)), _NOTHING)
        for value in (1, 2)
    )

    assert best_of_each_track([first, second]) == best_of_each_track([second, first]) == [first]


def _scope() -> PartitionScope:
    return station_scope(station("S1"))


def _request(
    filters: PartitionFilters, fields: frozenset[ObservationFieldId] = frozenset({SPECIES})
) -> PartitionRequest:
    return request_of(_scope(), fields).model_copy(update={"filters": filters})


def _filters(**values: object) -> PartitionFilters:
    return filters_of().model_copy(update=values)


def _entering(scene: Scene, request: PartitionRequest) -> set[SequenceId]:
    service = scene.world.service
    lock = PartitionLockId(new_record_id(scene.world.clock.now()))
    service.lock_partition(_ALMA, lock, _scope())
    proposal = service.get_partition_proposal(_ALMA, lock, request)
    service.abandon_partition(_ALMA, lock)
    return {sequence for batch in proposal.batches for sequence in batch.sequences}


def _at(scene: Scene, *numbers: int) -> set[SequenceId]:
    return {scene.sequences[number] for number in numbers}


def test_a_species_passes_as_final_as_proposed_or_as_either(scene: Scene) -> None:
    """Deer is Final in sequence 0 and only proposed in sequence 1 (UC-06 main.1)."""
    world, sequences = scene
    give_row(world, sequences[0], SPECIES, final=DEER)
    give_proposal(world, sequences[1], give_row(world, sequences[1], SPECIES), DEER)
    give_row(world, sequences[2], SPECIES, final=TAPIR)

    chosen = {
        basis: _entering(scene, _request(_filters(species=str(DEER), species_basis=basis)))
        for basis in (SpeciesBasis.FINAL, SpeciesBasis.PROPOSED, None)
    }

    # A sequence whose only asked field is Final has nothing left to ask, so sequence 0 never
    # enters a batch; the counts below read it under the filter that kept it.
    assert chosen == {
        SpeciesBasis.FINAL: set(),
        SpeciesBasis.PROPOSED: _at(scene, 1),
        None: _at(scene, 1),
    }
    left = world.service.list_left_out_groups(
        _ALMA, _request(_filters(species=str(DEER), species_basis=SpeciesBasis.FINAL))
    )
    assert [(group.reason, group.count) for group in left] == [
        (LeftOutReason.FILTERS_LEAVE_OUT, 3),
        (LeftOutReason.EVERY_FIELD_FINAL_OR_WAITING_FOR_EXPERTS, 1),
    ]


def test_only_the_best_proposal_of_a_track_by_the_current_model_counts(scene: Scene) -> None:
    """A surer deer hides the tapir of its track, and an earlier model's tapir counts nothing."""
    world, sequences = scene
    track = str(uuid.uuid4())
    row = give_row(world, sequences[0], SPECIES, track=track)
    give_proposal(world, sequences[0], row, DEER, probability=0.9)
    give_proposal(world, sequences[0], row, TAPIR, probability=0.4)
    earlier = give_row(world, sequences[1], SPECIES)
    give_proposal(world, sequences[1], earlier, TAPIR, model=EARLIER_MODEL)
    # A category that no value stands for is the best of its track, and it names nothing.
    unknown = give_row(world, sequences[2], SPECIES, track=str(uuid.uuid4()))
    give_proposal(world, sequences[2], unknown, None, probability=0.8)
    give_proposal(world, sequences[2], unknown, TAPIR, probability=0.5)
    # Without a probability a proposal counts as 0, so the surer one of the track wins.
    unscored = give_row(world, sequences[3], SPECIES, track=str(uuid.uuid4()))
    give_proposal(world, sequences[3], unscored, TAPIR, probability=None)
    give_proposal(world, sequences[3], unscored, DEER, probability=0.1)

    assert _entering(scene, _request(_filters(species=str(TAPIR)))) == set()
    assert _entering(scene, _request(_filters(species=str(DEER)))) == _at(scene, 0, 3)


def test_a_sequence_with_two_animals_passes_for_the_value_of_either(scene: Scene) -> None:
    """Each track keeps a best proposal for each of its fields (UC-06 main.1)."""
    world, sequences = scene
    for species, probability in ((DEER, 0.6), (TAPIR, 0.5)):
        track = str(uuid.uuid4())
        row = give_row(world, sequences[0], SPECIES, track=track)
        give_proposal(world, sequences[0], row, species, probability=probability)
        seen = give_row(world, sequences[0], TYPE, track=track)
        give_proposal(world, sequences[0], seen, ANIMAL, probability=0.95, model=TYPE_MODEL)
        give_row(world, sequences[1], SPECIES, final=species, track=str(uuid.uuid4()))

    for species in (DEER, TAPIR):
        proposed = _filters(species=str(species), observation_type=TrackKind.ANIMAL)
        final = _filters(species=str(species), species_basis=SpeciesBasis.FINAL)

        assert _entering(scene, _request(proposed)) == _at(scene, 0)
        # Sequence 1 has nothing left to ask for the species, so the request asks the type.
        assert _entering(scene, _request(final, frozenset({TYPE}))) == _at(scene, 1)


def test_an_animal_that_joined_another_or_was_removed_names_nothing(scene: Scene) -> None:
    """The sequence no longer holds it, as no screen shows it (UC-37)."""
    world, sequences = scene
    for number, leave in enumerate((join_track, remove_track)):
        gone = str(uuid.uuid4())
        row = give_row(world, sequences[number], SPECIES, track=gone)
        give_proposal(world, sequences[number], row, TAPIR, probability=0.5)
        stays = give_row(world, sequences[number], SPECIES, track=str(uuid.uuid4()))
        give_proposal(world, sequences[number], stays, DEER)
        leave(world, gone)
    removed = str(uuid.uuid4())
    give_row(world, sequences[2], SPECIES, final=TAPIR, track=removed)
    remove_track(world, removed)

    tapir = _filters(species=str(TAPIR))

    assert _entering(scene, _request(tapir)) == set()
    assert _entering(scene, _request(tapir, frozenset({TYPE}))) == set()


@pytest.mark.parametrize(("score", "kept"), [(0.19, False), (0.2, True)])
def test_an_animal_under_the_threshold_is_in_no_filter(
    scene: Scene, score: float, *, kept: bool
) -> None:
    """With a track or without one, its species goes with it (UC-26 V3, D-965)."""
    world, sequences = scene
    track = str(uuid.uuid4())
    seen = give_row(world, sequences[0], TYPE, track=track)
    give_detection(world, sequences[0], seen, track, score=score)
    of_track = give_row(world, sequences[0], SPECIES, track=track)
    give_proposal(world, sequences[0], of_track, DEER)
    loose = give_row(world, sequences[1], TYPE)
    give_proposal(world, sequences[1], loose, ANIMAL, probability=score, model=TYPE_MODEL)
    give_proposal(world, sequences[1], give_row(world, sequences[1], SPECIES), DEER)

    expected = _at(scene, 0, 1) if kept else set()

    assert _entering(scene, _request(_filters(observation_type=TrackKind.ANIMAL))) == expected
    assert _entering(scene, _request(_filters(species=str(DEER)))) == expected


def test_only_a_hidden_animal_takes_a_species_with_it(scene: Scene) -> None:
    """A species probability is no detector score, and a hidden person holds no species."""
    world, sequences = scene
    seen = give_row(world, sequences[0], TYPE)
    give_proposal(world, sequences[0], seen, ANIMAL, model=TYPE_MODEL)
    unsure = give_row(world, sequences[0], SPECIES)
    give_proposal(world, sequences[0], unsure, DEER, probability=0.1)
    person_seen = give_row(world, sequences[1], TYPE)
    give_proposal(world, sequences[1], person_seen, PERSON, probability=0.1, model=TYPE_MODEL)
    give_proposal(world, sequences[1], give_row(world, sequences[1], SPECIES), DEER)

    assert _entering(scene, _request(_filters(species=str(DEER)))) == _at(scene, 0, 1)
    assert _entering(scene, _request(_filters(observation_type=TrackKind.PERSON))) == set()


def test_a_weak_animal_box_without_a_track_takes_no_person_and_no_tracked_animal(
    scene: Scene,
) -> None:
    """It takes only the species that have no track, as the shown person here does not keep."""
    world, sequences = scene
    person = give_row(world, sequences[0], TYPE)
    give_proposal(world, sequences[0], person, PERSON, model=TYPE_MODEL)
    give_proposal(world, sequences[0], person, ANIMAL, probability=0.06, model=TYPE_MODEL)
    give_proposal(world, sequences[0], give_row(world, sequences[0], SPECIES), TAPIR)
    track = str(uuid.uuid4())
    seen = give_row(world, sequences[1], TYPE, track=track)
    give_detection(world, sequences[1], seen, track, score=0.9)
    give_proposal(world, sequences[1], give_row(world, sequences[1], SPECIES, track=track), DEER)
    weak = give_row(world, sequences[1], TYPE)
    give_proposal(world, sequences[1], weak, ANIMAL, probability=0.1, model=TYPE_MODEL)

    people = _entering(scene, _request(_filters(observation_type=TrackKind.PERSON)))

    assert people == _at(scene, 0)
    assert _entering(scene, _request(_filters(species=str(DEER)))) == _at(scene, 1)
    assert _entering(scene, _request(_filters(species=str(TAPIR)))) == set()


def test_the_species_stays_when_her_own_recompute_shows_the_animal(scene: Scene) -> None:
    """The usual 0.15 stays hidden, and her 0.15 at a threshold of 0.1 is shown (UC-02 V16)."""
    world, sequences = scene
    seen = give_row(world, sequences[0], TYPE)
    give_proposal(world, sequences[0], seen, ANIMAL, probability=0.15, model=TYPE_MODEL)
    hers = give_proposal(world, sequences[0], seen, ANIMAL, probability=0.15, model=TYPE_MODEL)
    world.models.runs[hers] = RunSettings(
        finished=True, usual_settings=False, started_by=_ALMA, detection_threshold=0.1
    )
    give_proposal(world, sequences[0], give_row(world, sequences[0], SPECIES), DEER)

    assert _entering(scene, _request(_filters(species=str(DEER)))) == _at(scene, 0)


def test_the_threshold_is_the_detectors_or_that_of_her_own_recompute(scene: Scene) -> None:
    """An expert's 0.5 hides a 0.4, and her recompute at 0.1 shows its 0.15 (D-835, D-965)."""
    world, sequences = scene
    world.models.detector_thresholds = {TYPE_MODEL: 0.5}
    usual = give_row(world, sequences[0], TYPE)
    give_proposal(world, sequences[0], usual, ANIMAL, probability=0.4, model=TYPE_MODEL)
    loose = give_row(world, sequences[1], TYPE)
    without_track = give_proposal(
        world, sequences[1], loose, ANIMAL, probability=0.15, model=TYPE_MODEL
    )
    track = str(uuid.uuid4())
    seen = give_row(world, sequences[2], TYPE, track=track)
    on_track = give_detection(world, sequences[2], seen, track, score=0.15)
    for run in (without_track, on_track):
        world.models.runs[run] = RunSettings(
            finished=True, usual_settings=False, started_by=_ALMA, detection_threshold=0.1
        )

    animals = _filters(observation_type=TrackKind.ANIMAL)

    assert _entering(scene, _request(animals)) == _at(scene, 1, 2)


def test_another_persons_recompute_does_not_name_a_species(scene: Scene) -> None:
    """Bruna's own recompute reaches her screens only (D-835)."""
    world, sequences = scene
    hers = give_proposal(world, sequences[0], give_row(world, sequences[0], SPECIES), DEER)
    mine = give_proposal(world, sequences[1], give_row(world, sequences[1], SPECIES), DEER)
    for run, asker in ((hers, _BRUNA), (mine, _ALMA)):
        world.models.runs[run] = RunSettings(
            finished=True, usual_settings=False, started_by=asker, detection_threshold=0.1
        )

    # Her surer recompute leaves before the best of the track is picked, so the usual run counts.
    track = str(uuid.uuid4())
    row = give_row(world, sequences[2], SPECIES, track=track)
    surer = give_proposal(world, sequences[2], row, DEER, probability=0.9)
    give_proposal(world, sequences[2], row, TAPIR, probability=0.5)
    world.models.runs[surer] = world.models.runs[hers]

    assert _entering(scene, _request(_filters(species=str(DEER)))) == _at(scene, 1)
    assert _entering(scene, _request(_filters(species=str(TAPIR)))) == _at(scene, 2)


def test_a_type_is_judged_by_its_term_final_or_proposed(scene: Scene) -> None:
    """The detector's person and a Final animal pass their own filter; a blank passes neither."""
    world, sequences = scene
    give_row(world, sequences[0], TYPE, final=ANIMAL)
    seen = give_row(world, sequences[1], TYPE)
    give_proposal(world, sequences[1], seen, PERSON, model=TYPE_MODEL)
    give_proposal(world, sequences[1], seen, ANIMAL, probability=0.4, model=TYPE_MODEL)
    give_row(world, sequences[2], TYPE, final=BLANK)
    car = give_row(world, sequences[3], TYPE)
    give_proposal(world, sequences[3], car, VEHICLE, model=TYPE_MODEL)

    people = _entering(scene, _request(_filters(observation_type=TrackKind.PERSON)))
    animals = _entering(scene, _request(_filters(observation_type=TrackKind.ANIMAL)))

    # With no track each category may be another animal, so the animal under the person counts.
    assert people == _at(scene, 1)
    assert animals == _at(scene, 0, 1)
    assert _entering(scene, _request(_filters(observation_type=TrackKind.VEHICLE))) == _at(scene, 3)


def test_the_value_of_a_track_that_joined_another_is_not_final(scene: Scene) -> None:
    """The answers of a joined track count on the track that stays."""
    world, sequences = scene
    gone = str(uuid.uuid4())
    give_row(world, sequences[0], SPECIES, final=DEER, track=gone)
    join_track(world, gone)

    final_deer = _filters(species=str(DEER), species_basis=SpeciesBasis.FINAL)

    assert _entering(scene, _request(final_deer)) == set()
    left = world.service.list_left_out_groups(_ALMA, _request(final_deer))
    assert [(group.reason, group.count) for group in left] == [(LeftOutReason.FILTERS_LEAVE_OUT, 4)]


def test_the_state_filter_judges_the_asked_fields_and_those_they_bring(scene: Scene) -> None:
    """The count brings the species, so a Final species makes a sequence «already Final»."""
    world, sequences = scene
    count = field_id("Cantidad")
    world.give_field(count, FieldReaders.EVERY_MEMBER)
    give_dependency(world, SPECIES, count)
    give_row(world, sequences[0], SPECIES, final=DEER)
    give_row(world, sequences[1], count)
    # One animal of sequence 2 is Final and the other is not, so its species is not Final.
    give_row(world, sequences[2], SPECIES, final=DEER, track=str(uuid.uuid4()))
    give_row(world, sequences[2], SPECIES, track=str(uuid.uuid4()))
    # A species that waits for the experts asks nobody else, and it is not Final either.
    give_state(world, sequences[3], SPECIES, FieldState.OPEN, waiting=True)
    asked = frozenset({count})

    already = _filters(field_state=FieldStateFilter.ALREADY_FINAL)
    missing = _filters(field_state=FieldStateFilter.STILL_MISSING)

    assert _entering(scene, _request(already, asked)) == _at(scene, 0)
    assert _entering(scene, _request(missing, asked)) == _at(scene, 1, 2, 3)
    hold(world, _BRUNA, tuple(sequences[:2]), asked, name="two")
    assert world.service.get_held_sequences(_ALMA, _request(already, asked)).count == 1


def test_a_held_sequence_counts_when_the_filters_and_the_period_keep_it(scene: Scene) -> None:
    """A held sequence outside the filter stays out under the filter, not as held (UC-06 E2)."""
    world, sequences = scene
    batch = hold(world, _BRUNA, tuple(sequences[:2]), frozenset({SPECIES}), name="two")
    give_proposal(world, sequences[0], give_row(world, sequences[0], SPECIES), DEER)
    deer = _request(_filters(species=str(DEER)))
    later = deer.model_copy(
        update={"period": Period(start=dt.date(2027, 1, 1), end=dt.date(2027, 1, 2))}
    )

    held = world.service.get_held_sequences(_ALMA, deer)
    outside = world.service.get_held_sequences(_ALMA, later)

    assert (held.count, [summary.batch for summary in held.batches]) == (1, [batch])
    assert (outside.count, outside.batches) == (0, ())
    with pytest.raises(InvalidInputError):
        world.service.get_held_sequences(_ALMA, _request(_filters(difficulty=1.5)))
    groups = world.service.list_left_out_groups(_ALMA, deer)
    assert [(group.reason, group.count) for group in groups] == [
        (LeftOutReason.FILTERS_LEAVE_OUT, 3),
        (LeftOutReason.HELD_BY_OPEN_BATCH, 1),
    ]
