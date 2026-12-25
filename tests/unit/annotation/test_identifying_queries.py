"""Tests of the rules that shape what an expert sees while she identifies an animal (UC-48).

Each test takes the expert's review batch of tests/support/identification_queries.py, whose
first animal has its species Final, in a real SQLite file, arranges the answers and the catalogue
that one query reads, and reads its result. The contract tests check the shape of each result, so
these tests check the rules that shape it: the blind rule, the points, the kind of each answer,
the views and their flanks, the candidates and the animals that wait.
"""

# pylint: disable=duplicate-code  # Related tests share the scene that the contracts call.

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import identifying
from pacha.annotation.consensus.rule import MILLIONTHS, points_of
from pacha.shared_kernel.dtos import (
    AnimalToIdentify,
    AnimalView,
    Doubt,
    IndividualAnswer,
    UnsavedWork,
    ViewFlank,
)
from pacha.shared_kernel.enumerations import (
    AnswerState,
    FieldState,
    FileState,
    Flank,
    IndividualAnswerKind,
    IndividualState,
    Role,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    IndividualId,
    MediaId,
    ModelId,
    SpeciesId,
    TrackId,
)
from tests.support.annotation import PartitionWorld
from tests.support.answers import insert_proposal
from tests.support.catalogue import RIVAL_EXPERT
from tests.support.identification import left_and_right, marked_in_turn
from tests.support.identification_queries import IdentifyingScene

_ANNOTATOR_POINTS = points_of(0.80) / MILLIONTHS
_EXPERT_POINTS = points_of(0.97) / MILLIONTHS
_TARGET = points_of(0.95) / MILLIONTHS
_SENSITIVE_TARGET = points_of(0.985) / MILLIONTHS
_DETECTOR = ModelId(uuid.UUID(int=26))


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[IdentifyingScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield IdentifyingScene.take(world)


def _bear(scene: IdentifyingScene, code: str = "Bear 1") -> IndividualId:
    bear = scene.scene.individual(code, flanks=left_and_right())
    scene.list_reference_photos()
    return bear


def _mark_sensitive(scene: IdentifyingScene, species: SpeciesId) -> None:
    with scene.scene.world.own.transaction() as connection:
        connection.execute("UPDATE species SET sensitive = 1 WHERE id = ?", (str(species),))


def test_the_outcome_gives_her_answer_and_the_answers_of_the_others_with_their_comments(
    scene: IdentifyingScene,
) -> None:
    first, second = _bear(scene), _bear(scene, "Bear 2")
    scene.vote(
        scene.person("Ana", Role.ANNOTATOR), first, role=Role.ANNOTATOR, comment="a pale band"
    )
    scene.vote(scene.person("Cleo", Role.ANNOTATOR), second, role=Role.ANNOTATOR)
    scene.answer_as_expert(first)

    outcome = scene.scene.world.service.get_individual_outcome(
        scene.scene.expert, scene.scene.track
    )

    assert outcome.answer.individual == first
    assert outcome.answer.kind is IndividualAnswerKind.CATALOGUE_INDIVIDUAL
    heard = [
        (each.author, each.answer.individual, each.comment) for each in outcome.earlier_answers
    ]
    assert heard == [("Ana", first, "a pale band"), ("Cleo", second, None)]


def test_the_outcome_gives_back_the_flanks_that_she_marked_on_views_she_did_not_pick(
    scene: IdentifyingScene,
) -> None:
    # An answer that names an individual of the catalogue picks no view, and she may still mark the
    # flank of each view that she compares with it (UC-48 main.2, main.3).
    given = IndividualAnswer(
        kind=IndividualAnswerKind.CATALOGUE_INDIVIDUAL,
        individual=_bear(scene),
        views=frozenset(),
        flanks=marked_in_turn(scene.scene.views),
    )
    service, expert, track = scene.scene.world.service, scene.scene.expert, scene.scene.track

    service.record_individual_answer(expert, track, given)
    scene.land()

    assert service.get_individual_outcome(expert, track).answer == given


def test_the_standing_gives_the_points_of_each_option_the_lead_and_the_lead_asked(
    scene: IdentifyingScene,
) -> None:
    first, second = _bear(scene), _bear(scene, "Bear 2")
    scene.vote(scene.person("Ana", Role.ANNOTATOR), first, role=Role.ANNOTATOR)
    scene.vote(scene.person("Cleo", Role.ANNOTATOR), second, role=Role.ANNOTATOR)
    scene.answer_as_expert(first)

    standing = scene.scene.world.service.get_field_standing(scene.scene.expert, scene.scene.track)

    assert [each.option.individual for each in standing.options] == [first, second]
    assert [each.points for each in standing.options] == [
        pytest.approx(_ANNOTATOR_POINTS + _EXPERT_POINTS),
        pytest.approx(_ANNOTATOR_POINTS),
    ]
    assert standing.lead == pytest.approx(_EXPERT_POINTS)
    assert standing.lead_needed == pytest.approx(_TARGET)


def test_an_open_field_still_needs_answers_and_a_final_field_needs_none(
    scene: IdentifyingScene,
) -> None:
    first = _bear(scene)
    scene.answer_as_expert(first)
    service, expert, track = scene.scene.world.service, scene.scene.expert, scene.scene.track
    open_standing = service.get_field_standing(expert, track)

    scene.vote(scene.person("Ana", Role.ANNOTATOR), first, role=Role.ANNOTATOR)
    final_standing = service.get_field_standing(expert, track)

    assert open_standing.state is FieldState.OPEN
    assert open_standing.still_needs is not None
    assert open_standing.still_needs.field == scene.scene.review.observation_field
    assert open_standing.still_needs.state is FieldState.OPEN
    assert open_standing.still_needs.answers_still_needed == 1
    assert (final_standing.state, final_standing.still_needs) == (FieldState.FINAL, None)


def test_a_proposal_keeps_its_views_and_not_identifiable_names_no_individual(
    scene: IdentifyingScene,
) -> None:
    scene.vote(scene.person("Dana", Role.EXPERT), None, role=Role.EXPERT)
    scene.scene.world.service.record_individual_answer(
        scene.scene.expert,
        scene.scene.track,
        scene.scene.name(IndividualAnswerKind.NEW_INDIVIDUAL, None, scene.scene.views),
    )
    scene.scene.world.arrive(*scene.scene.world.outbox.appended[-1])

    outcome = scene.scene.world.service.get_individual_outcome(
        scene.scene.expert, scene.scene.track
    )

    assert outcome.answer.kind is IndividualAnswerKind.NEW_INDIVIDUAL
    assert outcome.answer.views == set(scene.scene.views)
    assert outcome.answer.individual is not None
    assert [each.answer.kind for each in outcome.earlier_answers] == [
        IndividualAnswerKind.NOT_IDENTIFIABLE
    ]
    assert {each.option.kind: each.option.views for each in outcome.standing.options} == {
        IndividualAnswerKind.NOT_IDENTIFIABLE: frozenset(),
        IndividualAnswerKind.NEW_INDIVIDUAL: frozenset(scene.scene.views),
    }


def test_an_answer_that_a_coordinator_discarded_is_no_earlier_answer(
    scene: IdentifyingScene,
) -> None:
    first = _bear(scene)
    scene.vote(scene.person("Ana", Role.ANNOTATOR), first, role=Role.ANNOTATOR, discarded=True)
    scene.answer_as_expert(first)

    outcome = scene.scene.world.service.get_individual_outcome(
        scene.scene.expert, scene.scene.track
    )

    assert outcome.earlier_answers == ()


@pytest.mark.parametrize("query", ["get_individual_outcome", "get_field_standing"])
def test_a_person_who_has_not_answered_sees_neither_the_vote_nor_the_earlier_answers(
    scene: IdentifyingScene, query: str
) -> None:
    scene.vote(scene.person("Ana", Role.ANNOTATOR), _bear(scene), role=Role.ANNOTATOR)

    with pytest.raises(UnknownIdentifierError):
        getattr(scene.scene.world.service, query)(scene.scene.expert, scene.scene.track)


@pytest.mark.parametrize("query", ["get_individual_outcome", "get_field_standing"])
def test_a_track_with_no_individual_field_has_no_outcome_or_standing(
    scene: IdentifyingScene, query: str
) -> None:
    with pytest.raises(UnknownIdentifierError):
        getattr(scene.scene.world.service, query)(scene.scene.expert, TrackId(uuid.uuid4()))


def test_an_individual_that_stays_in_the_catalogue_that_was_merged_or_deleted_says_so(
    scene: IdentifyingScene,
) -> None:
    kept, absorbed, deleted = _bear(scene), _bear(scene, "Bear 2"), _bear(scene, "Bear 3")
    scene.scene.merge(kept, absorbed)
    scene.scene.world.service.delete_individual(RIVAL_EXPERT, deleted)
    service, expert = scene.scene.world.service, scene.scene.expert

    found = [service.get_individual_status(expert, each) for each in (kept, absorbed, deleted)]

    assert [(each.state, each.merged_into) for each in found] == [
        (IndividualState.CONFIRMED, None),
        (IndividualState.MERGED, kept),
        (IndividualState.DELETED, None),
    ]


def test_the_status_of_an_individual_that_the_catalogue_lacks_is_refused(
    scene: IdentifyingScene,
) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.scene.world.service.get_individual_status(
            scene.scene.expert, IndividualId(uuid.uuid4())
        )


def test_the_other_track_that_her_own_answer_names_the_individual_on_is_given(
    scene: IdentifyingScene,
) -> None:
    first = _bear(scene)
    scene.answer_as_expert(first)
    service, expert = scene.scene.world.service, scene.scene.expert

    on_the_second = service.get_track_answered_with_individual(
        expert, scene.scene.second_track, first
    )
    on_the_same = service.get_track_answered_with_individual(expert, scene.scene.track, first)

    assert (on_the_second, on_the_same) == (scene.scene.track, None)


def test_the_answers_of_other_people_name_no_other_track(scene: IdentifyingScene) -> None:
    first = _bear(scene)
    scene.vote(scene.person("Ana", Role.ANNOTATOR), first, role=Role.ANNOTATOR)

    found = scene.scene.world.service.get_track_answered_with_individual(
        scene.scene.expert, scene.scene.second_track, first
    )

    assert found is None


def test_the_other_track_of_a_track_that_the_file_lacks_is_refused(
    scene: IdentifyingScene,
) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.scene.world.service.get_track_answered_with_individual(
            scene.scene.expert, TrackId(uuid.uuid4()), _bear(scene)
        )


def test_the_candidates_carry_every_characteristic_that_she_narrows_by(
    scene: IdentifyingScene,
) -> None:
    catalogue = scene.scene.catalogue
    scar, ear = catalogue.characteristic("a scar"), catalogue.characteristic("a torn ear")
    both = catalogue.individual(catalogue.draft("Bear 1", characteristics=frozenset({scar, ear})))
    only_scar = catalogue.individual(catalogue.draft("Bear 2", characteristics=frozenset({scar})))
    none = catalogue.individual(catalogue.draft("Bear 3"))
    service, expert, track = scene.scene.world.service, scene.scene.expert, scene.scene.track

    def listed(wanted: set[CharacteristicId]) -> list[IndividualId]:
        found = service.list_candidate_individuals(expert, track, wanted)
        return [each.individual for each in found]

    assert listed(set()) == [both, only_scar, none]
    assert listed({scar}) == [both, only_scar]
    assert listed({scar, ear}) == [both]


def test_an_animal_whose_species_is_open_has_no_candidate(scene: IdentifyingScene) -> None:
    _bear(scene)
    scene.scene.reopen_species(scene.scene.track)

    found = scene.scene.world.service.list_candidate_individuals(
        scene.scene.expert, scene.scene.track, set()
    )

    assert found == []


def test_an_animal_of_a_species_with_no_individual_yet_has_no_candidate(
    scene: IdentifyingScene,
) -> None:
    _bear(scene)
    scene.scene.settle_species(scene.scene.track, species=scene.scene.another_species())

    found = scene.scene.world.service.list_candidate_individuals(
        scene.scene.expert, scene.scene.track, set()
    )

    assert found == []


def test_a_reference_photo_that_was_erased_shows_its_file_state(scene: IdentifyingScene) -> None:
    _bear(scene)
    media = {
        flank: MediaId(uuid.UUID(str(scene.scene.world.rows(statement)[0][0])))
        for flank, statement in (
            ("left", "SELECT medium FROM reference_photo WHERE flank = 'left'"),
            ("right", "SELECT medium FROM reference_photo WHERE flank = 'right'"),
        )
    }
    scene.scene.world.media.states[media["left"]] = FileState.ERASED

    (candidate,) = scene.scene.world.service.list_candidate_individuals(
        scene.scene.expert, scene.scene.track, set()
    )

    assert {each.medium: each.file_state for each in candidate.reference_photos} == {
        media["left"]: FileState.ERASED,
        media["right"]: FileState.AVAILABLE,
    }


def test_the_candidates_of_a_track_that_the_file_lacks_are_refused(
    scene: IdentifyingScene,
) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.scene.world.service.list_candidate_individuals(
            scene.scene.expert, TrackId(uuid.uuid4()), set()
        )


def test_an_expert_who_holds_no_batch_has_no_animal_to_identify(scene: IdentifyingScene) -> None:
    other = scene.person("Dana", Role.EXPERT)

    assert scene.scene.world.service.get_next_animal_to_identify(other) is None


def test_an_animal_that_she_answered_is_not_offered_again(scene: IdentifyingScene) -> None:
    _bear(scene)
    service, expert = scene.scene.world.service, scene.scene.expert
    scene.wait_for_the_second_animal()
    seen: list[TrackId] = []

    for _ in range(2):
        animal = service.get_next_animal_to_identify(expert)
        assert animal is not None
        seen.append(animal.animal)
        scene.scene.answer(
            scene.scene.catalogue.individual(scene.scene.catalogue.draft(f"Bear {len(seen) + 8}")),
            track=animal.animal,
        )
        scene.scene.world.arrive(*scene.scene.world.outbox.appended[-1])

    assert set(seen) == {scene.scene.track, scene.scene.second_track}
    assert service.get_next_animal_to_identify(expert) is None


@pytest.mark.parametrize(
    ("beside", "offered"),
    [(Role.EXPERT, False), (Role.SPECIALIST, True)],
    ids=["another expert is active", "she is the only expert"],
)
def test_an_animal_whose_answers_she_showed_is_offered_only_while_no_other_expert_is_active(
    scene: IdentifyingScene, beside: Role, *, offered: bool
) -> None:
    scene.person("Dana", beside)
    service, expert = scene.scene.world.service, scene.scene.expert
    first = service.get_next_animal_to_identify(expert)
    assert first is not None
    service.open_field_answers(expert, {first.field})

    found = service.get_next_animal_to_identify(expert)

    assert (found is not None) is offered


def test_an_animal_whose_species_is_open_is_not_offered(scene: IdentifyingScene) -> None:
    scene.scene.reopen_species(scene.scene.track)

    assert scene.scene.world.service.get_next_animal_to_identify(scene.scene.expert) is None


def test_a_doubtful_field_that_is_no_individual_field_is_not_offered(
    scene: IdentifyingScene,
) -> None:
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET kind = 'species' WHERE id = ?",
            (str(scene.scene.review.observation_field),),
        )

    assert scene.scene.world.service.get_next_animal_to_identify(scene.scene.expert) is None


def _animals_in_turn(scene: IdentifyingScene, count: int) -> list[AnimalToIdentify]:
    """Give the animals that the screen offers in turn, each set aside before the next one."""
    service, expert = scene.scene.world.service, scene.scene.expert
    shown: list[AnimalToIdentify] = []
    for _ in range(count):
        animal = service.get_next_animal_to_identify(expert)
        assert animal is not None
        service.set_aside_field(
            expert, animal.field, UnsavedWork(tracks=(), track_answers=(), chosen_value=None)
        )
        shown.append(animal)
    return shown


def _views_shown(scene: IdentifyingScene) -> tuple[AnimalView, ...]:
    animal = scene.scene.world.service.get_next_animal_to_identify(scene.scene.expert)
    assert animal is not None
    return animal.views


def _flank_shown(scene: IdentifyingScene) -> Flank | None:
    """Give the flank that the screen shows on the first view of the animal."""
    return _views_shown(scene)[0].flank


def _mark(scene: IdentifyingScene, flank: Flank) -> frozenset[ViewFlank]:
    return frozenset({ViewFlank(medium=scene.scene.views[0], flank=flank)})


def test_a_view_that_nobody_marked_shows_no_flank(scene: IdentifyingScene) -> None:
    scene.vote(scene.person("Ana", Role.ANNOTATOR), _bear(scene), role=Role.ANNOTATOR)

    assert [view.flank for view in _views_shown(scene)] == [None, None]


def test_two_animals_on_one_photo_show_each_its_own_flank(scene: IdentifyingScene) -> None:
    # The second mark comes later, so it would replace the first one if the two animals shared
    # their marks.
    photo = scene.scene.views[0]
    second = scene.wait_for_the_second_animal()
    scene.scene.film([photo], track=scene.scene.second_track)
    marks = (("Ana", None, Flank.LEFT), ("Cleo", second, Flank.RIGHT))
    for name, row, flank in marks:
        scene.vote(
            scene.person(name, Role.ANNOTATOR),
            _bear(scene, f"Bear of {name}"),
            role=Role.ANNOTATOR,
            flanks=_mark(scene, flank),
            row=row,
        )

    shown = _animals_in_turn(scene, 2)

    assert {
        (animal.animal, view.flank)
        for animal in shown
        for view in animal.views
        if view.medium == photo
    } == {(scene.scene.track, Flank.LEFT), (scene.scene.second_track, Flank.RIGHT)}


@pytest.mark.parametrize("last", list(Flank))
def test_a_view_that_two_people_mark_differently_shows_the_later_mark(
    scene: IdentifyingScene, last: Flank
) -> None:
    (first,) = set(Flank) - {last}
    bear = _bear(scene)
    for name, flank in (("Ana", first), ("Cleo", last)):
        scene.vote(
            scene.person(name, Role.ANNOTATOR),
            bear,
            role=Role.ANNOTATOR,
            flanks=_mark(scene, flank),
        )

    assert _flank_shown(scene) == last


def test_a_later_answer_that_leaves_a_view_unmarked_keeps_the_earlier_mark(
    scene: IdentifyingScene,
) -> None:
    bear = _bear(scene)
    ana, cleo = (scene.person(name, Role.ANNOTATOR) for name in ("Ana", "Cleo"))
    scene.vote(ana, bear, role=Role.ANNOTATOR, flanks=_mark(scene, Flank.RIGHT))
    scene.vote(cleo, bear, role=Role.ANNOTATOR)

    assert _flank_shown(scene) == Flank.RIGHT


def test_a_mark_of_a_discarded_answer_does_not_show(scene: IdentifyingScene) -> None:
    bear = _bear(scene)
    ana, cleo = (scene.person(name, Role.ANNOTATOR) for name in ("Ana", "Cleo"))
    scene.vote(ana, bear, role=Role.ANNOTATOR, flanks=_mark(scene, Flank.LEFT))
    scene.vote(cleo, bear, role=Role.ANNOTATOR, flanks=_mark(scene, Flank.RIGHT), discarded=True)

    assert _flank_shown(scene) == Flank.LEFT


def test_a_mark_of_an_answer_that_its_author_replaced_does_not_show(
    scene: IdentifyingScene,
) -> None:
    earlier = scene.vote(
        scene.person("Ana", Role.ANNOTATOR),
        _bear(scene),
        role=Role.ANNOTATOR,
        flanks=_mark(scene, Flank.LEFT),
    )
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET state = ? WHERE id = ?",
            (AnswerState.SUPERSEDED.value, str(earlier)),
        )

    assert _flank_shown(scene) is None


def test_the_views_are_the_media_with_a_box_of_the_animal_in_the_camera_s_order(
    scene: IdentifyingScene,
) -> None:
    # The scene boxes the animal on both photos. The camera took the second one first, a photo
    # between them shows only another animal, and the first one's file is in the recycle bin. The
    # camera's order is never the order of the identifiers, which are drawn at random.
    media, sequence = scene.scene.world.media, scene.scene.sequence
    first, second = sorted(scene.scene.views, key=str)
    beside = MediaId(uuid.uuid4())
    media.orders[sequence] = (second, beside, first)
    media.states[first] = FileState.IN_THE_RECYCLE_BIN
    scene.scene.film([beside], track=scene.scene.second_track)

    shown = _views_shown(scene)

    assert [(view.medium, view.file_state) for view in shown] == [
        (second, FileState.AVAILABLE),
        (first, FileState.IN_THE_RECYCLE_BIN),
    ]


def _score_below_the_threshold(scene: IdentifyingScene, *views: MediaId) -> None:
    """Let the detector's threshold hide the animal's box on each view.

    A detector that no expert set a threshold for shows its boxes from 0.2 (UC-26 V3, D-965).
    """
    review, world = scene.scene.review, scene.scene.world
    proposal = insert_proposal(
        world, scene.scene.sequence, str(review.field), (review.values[0], 0.8, _DETECTOR)
    )
    with world.own.transaction() as connection:
        connection.executemany(
            "UPDATE bounding_box SET score = 0.15, observation = ? WHERE track = ? AND medium = ?",
            [(proposal, str(scene.scene.track), str(view)) for view in views],
        )


def test_a_box_that_the_detector_s_threshold_hides_makes_no_view(scene: IdentifyingScene) -> None:
    first, second = scene.scene.views
    _score_below_the_threshold(scene, second)

    assert [view.medium for view in _views_shown(scene)] == [first]


def test_an_animal_keeps_its_views_when_the_detector_s_threshold_hides_every_box_of_it(
    scene: IdentifyingScene,
) -> None:
    # Without a box, the expert could not tell which animal the field means (UC-26 V3, UC-48 main).
    _score_below_the_threshold(scene, *scene.scene.views)

    assert [view.medium for view in _views_shown(scene)] == list(scene.scene.views)


def test_an_animal_that_she_set_aside_comes_back_after_the_others(scene: IdentifyingScene) -> None:
    scene.wait_for_the_second_animal()
    service, expert = scene.scene.world.service, scene.scene.expert
    first = service.get_next_animal_to_identify(expert)
    assert first is not None

    service.set_aside_field(
        expert,
        first.field,
        UnsavedWork(tracks=(), track_answers=(), chosen_value=str(scene.scene.review.values[0])),
    )
    next_one = service.get_next_animal_to_identify(expert)
    assert next_one is not None
    scene.scene.answer(_bear(scene), track=next_one.animal)
    scene.scene.world.arrive(*scene.scene.world.outbox.appended[-1])
    back = service.get_next_animal_to_identify(expert)

    assert next_one.field != first.field
    assert back is not None
    assert back.field == first.field


def test_an_answer_that_a_newer_answer_replaced_is_no_earlier_answer(
    scene: IdentifyingScene,
) -> None:
    first = _bear(scene)
    ana = scene.person("Ana", Role.ANNOTATOR)
    scene.vote(ana, first, role=Role.ANNOTATOR)
    scene.answer_as_expert(first)
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET state = ? WHERE classified_by = ?",
            (AnswerState.SUPERSEDED.value, str(ana)),
        )

    outcome = scene.scene.world.service.get_individual_outcome(
        scene.scene.expert, scene.scene.track
    )

    assert outcome.earlier_answers == ()


def test_her_own_answer_that_a_newer_one_replaced_names_no_other_track(
    scene: IdentifyingScene,
) -> None:
    first = _bear(scene)
    scene.answer_as_expert(first)
    with scene.scene.world.own.transaction() as connection:
        connection.execute("UPDATE answer SET state = ?", (AnswerState.SUPERSEDED.value,))

    found = scene.scene.world.service.get_track_answered_with_individual(
        scene.scene.expert, scene.scene.second_track, first
    )

    assert found is None


def test_the_earlier_answers_come_in_the_order_that_their_authors_wrote_them(
    scene: IdentifyingScene,
) -> None:
    first = _bear(scene)
    for name in ("Ana", "Cleo", "Dora"):
        scene.vote(scene.person(name, Role.ANNOTATOR), first, role=Role.ANNOTATOR)
    scene.answer_as_expert(first)

    outcome = scene.scene.world.service.get_individual_outcome(
        scene.scene.expert, scene.scene.track
    )

    assert [each.author for each in outcome.earlier_answers] == ["Ana", "Cleo", "Dora"]


def test_an_animal_of_a_species_that_the_organisation_does_not_tell_apart_has_no_candidate(
    scene: IdentifyingScene,
) -> None:
    _bear(scene)
    with scene.scene.world.own.transaction() as connection:
        connection.execute("UPDATE species SET identified_individually = 0")
    service, expert = scene.scene.world.service, scene.scene.expert

    candidates = service.list_candidate_individuals(expert, scene.scene.track, set())

    assert (candidates, service.get_next_animal_to_identify(expert)) == ([], None)


def test_an_individual_seen_at_the_station_comes_before_one_seen_elsewhere_more_recently(
    scene: IdentifyingScene,
) -> None:
    elsewhere, here = _bear(scene), _bear(scene, "Bear 2")
    scene.sighted(elsewhere, here=False, days=2)
    scene.sighted(here, here=True, days=20)

    found = scene.scene.world.service.list_candidate_individuals(
        scene.scene.expert, scene.scene.track, set()
    )

    assert [each.individual for each in found] == [here, elsewhere]


def test_of_two_individuals_seen_on_one_day_the_later_comes_first_and_one_never_seen_last(
    scene: IdentifyingScene,
) -> None:
    never, earlier = _bear(scene, "Bear 0"), _bear(scene)
    later = _bear(scene, "Bear 2")
    scene.sighted(earlier, here=True, days=3 + 1 / 24)
    scene.sighted(later, here=True, days=3)

    found = scene.scene.world.service.list_candidate_individuals(
        scene.scene.expert, scene.scene.track, set()
    )

    assert [each.individual for each in found] == [later, earlier, never]


def test_a_candidate_shows_its_characteristics_and_when_it_was_last_seen(
    scene: IdentifyingScene,
) -> None:
    catalogue = scene.scene.catalogue
    scar = catalogue.characteristic("a scar")
    bear = catalogue.individual(catalogue.draft("Bear 1", characteristics=frozenset({scar})))
    scene.sighted(bear, here=False, days=3)
    filmed = scene.scene.world.reads.facts[scene.scene.sequence].captured_at

    (candidate,) = scene.scene.world.service.list_candidate_individuals(
        scene.scene.expert, scene.scene.track, set()
    )

    assert candidate.characteristics == {scar}
    assert candidate.last_seen == filmed - dt.timedelta(days=3)


@pytest.mark.parametrize(
    ("marked_the_animal", "state", "lead_needed"),
    [(True, FieldState.OPEN, _SENSITIVE_TARGET), (False, FieldState.FINAL, _TARGET)],
)
def test_only_the_animal_of_a_sensitive_species_asks_the_sensitive_lead(
    scene: IdentifyingScene, *, marked_the_animal: bool, state: FieldState, lead_needed: float
) -> None:
    first, second = _bear(scene), _bear(scene, "Bear 2")
    species = scene.scene.catalogue.species if marked_the_animal else scene.scene.another_species()
    _mark_sensitive(scene, species)
    # The second animal of the file has that species, which the first animal's lead must not read.
    scene.scene.settle_species(scene.scene.second_track, species=species)
    scene.vote(scene.person("Ana", Role.ANNOTATOR), first, role=Role.ANNOTATOR)
    scene.vote(scene.person("Cleo", Role.ANNOTATOR), second, role=Role.ANNOTATOR)
    scene.answer_as_expert(first)

    standing = scene.scene.world.service.get_field_standing(scene.scene.expert, scene.scene.track)

    assert standing.state is state
    assert standing.lead_needed == pytest.approx(lead_needed)


def test_of_two_answers_of_hers_that_wait_to_arrive_the_outcome_gives_the_later(
    scene: IdentifyingScene,
) -> None:
    first, second = _bear(scene), _bear(scene, "Bear 2")
    scene.scene.answer(first)
    scene.scene.world.clock.advance(dt.timedelta(minutes=1))
    scene.scene.answer(second)

    outcome = scene.scene.world.service.get_individual_outcome(
        scene.scene.expert, scene.scene.track
    )

    assert outcome.answer.individual == second


def test_an_individual_merged_twice_over_gives_the_one_that_its_own_merge_kept(
    scene: IdentifyingScene,
) -> None:
    last, middle, merged = _bear(scene), _bear(scene, "Bear 2"), _bear(scene, "Bear 3")
    scene.scene.merge(middle, merged)
    scene.land()
    scene.scene.merge(last, middle)
    scene.land()

    status = scene.scene.world.service.get_individual_status(scene.scene.expert, merged)

    assert status.merged_into == middle


def test_an_escalated_animal_goes_to_the_specialist_and_leaves_the_expert(
    scene: IdentifyingScene,
) -> None:
    service, expert = scene.scene.world.service, scene.scene.expert
    specialist = scene.scene.review.another_expert(Role.SPECIALIST)
    scene.scene.world.time_limits.days[specialist] = 7
    service.escalate_fields(
        expert, {scene.scene.review.field}, Doubt(reason=None, text="the flank"), specialist
    )
    scene.land()

    offered = service.get_next_animal_to_identify(specialist)

    assert offered is not None
    assert offered.animal == scene.scene.track
    assert service.get_next_animal_to_identify(expert) is None


@pytest.mark.parametrize(
    ("state", "kind", "shows_views"),
    [
        (None, IndividualAnswerKind.NOT_IDENTIFIABLE, False),
        (IndividualState.PROPOSED, IndividualAnswerKind.NEW_INDIVIDUAL, True),
        (IndividualState.CONFIRMED, IndividualAnswerKind.CATALOGUE_INDIVIDUAL, False),
    ],
)
def test_an_answer_of_any_kind_shows_its_flanks_and_only_a_proposal_shows_its_views(
    state: IndividualState | None, kind: IndividualAnswerKind, *, shows_views: bool
) -> None:
    picked = (MediaId(uuid.uuid4()), MediaId(uuid.uuid4()))
    marks = marked_in_turn(picked)
    named = None if state is None else IndividualId(uuid.uuid4())

    answer = identifying.answer_of(named, state, picked, marks)

    assert answer == IndividualAnswer(
        kind=kind,
        individual=named,
        views=frozenset(picked if shows_views else ()),
        flanks=marks,
    )


def test_her_answer_on_an_animal_of_another_sequence_names_no_other_track(
    scene: IdentifyingScene,
) -> None:
    first = _bear(scene)
    scene.scene.answered_elsewhere(first)

    found = scene.scene.world.service.get_track_answered_with_individual(
        scene.scene.expert, scene.scene.second_track, first
    )

    assert found is None


def test_the_option_of_a_proposal_holds_the_views_that_every_proposer_picked(
    scene: IdentifyingScene,
) -> None:
    proposed = IndividualId(uuid.uuid4())
    with scene.scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO individual (id, code, description, confirmed, deleted_at, state,"
            " last_seen, sighting_count, species, version, record)"
            " VALUES (?, NULL, NULL, 0, NULL, 'Proposed', NULL, 0, ?, 1, ?)",
            (str(proposed), str(scene.scene.catalogue.species), str(uuid.uuid4())),
        )
    one, other = scene.scene.views
    scene.vote(scene.person("Ana", Role.EXPERT), proposed, role=Role.EXPERT, views=(one,))
    scene.vote(scene.scene.expert, proposed, role=Role.EXPERT, views=(other,))

    standing = scene.scene.world.service.get_field_standing(scene.scene.expert, scene.scene.track)

    (option,) = standing.options
    assert option.option.views == {one, other}


def test_an_individual_takes_the_day_of_its_latest_sighting(scene: IdentifyingScene) -> None:
    once, twice = _bear(scene), _bear(scene, "Bear 2")
    scene.sighted(once, here=False, days=10)
    scene.sighted(twice, here=False, days=20)
    scene.sighted(twice, here=False, days=2)

    found = scene.scene.world.service.list_candidate_individuals(
        scene.scene.expert, scene.scene.track, set()
    )

    assert [each.individual for each in found] == [twice, once]
