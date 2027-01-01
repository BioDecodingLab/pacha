"""What an annotator's save keeps and refuses of the individuals that she names (UC-02 V15)."""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.errors import (
    FieldNoLongerAsked,
    FieldWithoutAnswer,
    IndividualMergedOrDeleted,
    IndividualOnTwoTracks,
)
from pacha.shared_kernel.dtos import FieldAnswer, IndividualAnswer, SequenceAnswer
from pacha.shared_kernel.enumerations import IndividualAnswerKind
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import MediaId, ObservationFieldId, PersonId, SpeciesId
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene, flagged, unseen
from tests.support.catalogue import EXPERT, Catalogue
from tests.support.identification import marked_in_turn
from tests.support.named_tapirs import UNSURE, TapirScene, known
from tests.support.species_votes import SpeciesVotes

_DOUBT = "No se ve la oreja"


def _flag(field: ObservationFieldId) -> FieldAnswer:
    return flagged(field, _DOUBT)


_NO_VOTE = pytest.mark.parametrize("no_vote", [_flag, unseen], ids=["a flag", "not visible"])
"""The two answers on an individual field that are no vote for any individual (UC-02 V4.2)."""


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[TapirScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield TapirScene.over(AnswerScene.take(world))


def _named(scene: TapirScene) -> list[tuple[object, ...]]:
    """Read the individual that each answer on an individual field names, by its track."""
    return scene.answers.world.rows(
        "SELECT f.track, o.named_individual FROM observation o"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?",
        str(scene.answers.number),
    )


def _read_back(scene: TapirScene) -> list[IndividualAnswer | None]:
    """Read her saved answer on the individual of each track, the scene's own track first."""
    answers = scene.answers
    saved = answers.world.service.get_current_answer(answers.holder, answers.sequence)
    assert saved is not None
    given = {each.track: each.individual for each in saved.track_answers}
    return [given[answers.track], given[scene.second_track]]


def test_a_saved_answer_opens_again_with_the_individual_of_each_track(scene: TapirScene) -> None:
    tapir, proposal = known(scene.tapir("T-07")), scene.proposal()
    answer = scene.naming({scene.answers.track: tapir, scene.second_track: proposal})

    scene.answers.record(answer.model_copy(update={"comment": "la oreja rota"}))

    first, second = _read_back(scene)
    assert first == tapir
    assert second is not None
    assert (second.kind, second.views, second.flanks) == (
        IndividualAnswerKind.NEW_INDIVIDUAL,
        proposal.views,
        proposal.flanks,
    )
    on_individuals = scene.answers.world.rows(
        "SELECT a.comment, a.time_taken FROM answer a JOIN observation o ON o.id = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?",
        str(scene.answers.number),
    )
    assert on_individuals == [("la oreja rota", to_column(dt.timedelta(seconds=7)))] * 2


def test_a_saved_answer_opens_again_once_its_individual_left_the_catalogue(
    scene: TapirScene,
) -> None:
    tapir = known(scene.tapir("T-07"))
    scene.answers.record(scene.naming({scene.answers.track: tapir, scene.second_track: UNSURE}))
    # A rival creation with the same code arrived first, so this one hides (UC-49 E1).
    with scene.answers.world.by_hand() as rows:
        rows.execute("DELETE FROM individual WHERE id = ?", (str(tapir.individual),))

    assert _read_back(scene) == [tapir, UNSURE]


def _without_a_vote(
    scene: TapirScene, answer: SequenceAnswer, given: Callable[[ObservationFieldId], FieldAnswer]
) -> SequenceAnswer:
    """Answer the individual of the scene's own track with a flag or with «not visible»."""
    tracks = tuple(
        each.model_copy(
            update={
                "individual": None,
                "field_answers": (*each.field_answers, given(scene.answers.number)),
            }
        )
        if each.track == scene.answers.track
        else each
        for each in answer.track_answers
    )
    return answer.model_copy(update={"track_answers": tracks})


@_NO_VOTE
def test_an_answer_that_names_no_individual_opens_again_as_she_gave_it(
    scene: TapirScene, no_vote: Callable[[ObservationFieldId], FieldAnswer]
) -> None:
    answers = scene.answers
    answer = scene.naming({answers.track: None, scene.second_track: UNSURE})
    answers.record(_without_a_vote(scene, answer, no_vote))

    saved = answers.world.service.get_current_answer(answers.holder, answers.sequence)

    # «Not identifiable» is a vote, and a screen saves again what it read here.
    assert saved is not None
    (read,) = (each for each in saved.track_answers if each.track == answers.track)
    assert read.individual is None
    assert no_vote(answers.number) in read.field_answers


def test_each_annotator_opens_again_the_individual_that_she_named(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        votes = SpeciesVotes.take(world)
        named = {votes.expert(): votes.scene.individual(code) for code in ("Bear 1", "Bear 2")}
        votes.land(*(votes.individual_answer(each, bear) for each, bear in named.items()))

        def read_back(person: PersonId) -> list[IndividualAnswer | None]:
            saved = world.service.get_current_answer(person, votes.scene.sequence)
            assert saved is not None
            return [each.individual for each in saved.track_answers]

        assert {each: read_back(each) for each in named} == {
            each: [known(bear)] for each, bear in named.items()
        }


def test_one_save_gives_no_individual_to_two_tracks(scene: TapirScene) -> None:
    tapir = known(scene.tapir("T-07"))

    with pytest.raises(IndividualOnTwoTracks):
        scene.answers.record(scene.naming({scene.answers.track: tapir, scene.second_track: tapir}))

    assert _named(scene) == []


def test_a_later_save_gives_no_second_track_the_individual_of_an_earlier_one(
    scene: TapirScene,
) -> None:
    tapir = scene.tapir("T-07")
    scene.answers.record(
        scene.naming({scene.answers.track: known(tapir), scene.second_track: UNSURE})
    )

    with pytest.raises(IndividualOnTwoTracks):
        scene.answers.record(scene.naming({scene.second_track: known(tapir)}))

    assert set(_named(scene)) == {
        (str(scene.answers.track), str(tapir)),
        (str(scene.second_track), None),
    }


def test_a_save_that_moves_an_individual_to_the_other_track_keeps_it(scene: TapirScene) -> None:
    tapir = known(scene.tapir("T-07"))
    first, second = scene.answers.track, scene.second_track
    scene.answers.record(scene.naming({first: tapir, second: UNSURE}))

    scene.answers.record(scene.naming({first: UNSURE, second: tapir}))

    assert (str(second), str(tapir.individual)) in _named(scene)


@_NO_VOTE
def test_a_save_that_takes_an_individual_off_its_track_gives_it_to_the_other_one(
    scene: TapirScene, no_vote: Callable[[ObservationFieldId], FieldAnswer]
) -> None:
    tapir = known(scene.tapir("T-07"))
    first, second = scene.answers.track, scene.second_track
    scene.answers.record(scene.naming({first: tapir, second: UNSURE}))
    scene.answers.world.clock.advance(dt.timedelta(minutes=1))

    scene.answers.record(
        _without_a_vote(scene, scene.naming({first: None, second: tapir}), no_vote)
    )

    assert _read_back(scene) == [None, tapir]


def test_an_individual_that_left_the_catalogue_is_refused(scene: TapirScene) -> None:
    tapir = scene.tapir("T-07")
    scene.answers.world.service.delete_individual(EXPERT, tapir)

    with pytest.raises(IndividualMergedOrDeleted):
        scene.answers.record(
            scene.naming({scene.answers.track: known(tapir), scene.second_track: UNSURE})
        )

    assert _named(scene) == []


def test_an_individual_of_another_species_than_the_one_she_answers_is_refused(
    scene: TapirScene,
) -> None:
    pumas = Catalogue(scene.answers.world, SpeciesId(scene.answers.values[1]))
    puma = known(pumas.individual(pumas.draft("P-01")))

    with pytest.raises(InvalidInputError, match="another species"):
        scene.answers.record(scene.naming({scene.answers.track: puma, scene.second_track: UNSURE}))

    assert _named(scene) == []


@pytest.mark.parametrize("unsure", [True, False], ids=["unsure", "known"])
def test_an_individual_on_a_track_without_a_species_is_refused(
    scene: TapirScene, *, unsure: bool
) -> None:
    individual = UNSURE if unsure else known(scene.tapir("T-07"))
    answer = scene.naming({scene.answers.track: individual})
    no_species = tuple(
        each.model_copy(update={"field_answers": (unseen(scene.answers.listed),)})
        for each in answer.track_answers
    )

    with pytest.raises(InvalidInputError, match="no species"):
        scene.answers.record(answer.model_copy(update={"track_answers": no_species}))

    assert _named(scene) == []


def test_a_new_individual_with_a_view_of_another_sequence_is_refused(scene: TapirScene) -> None:
    elsewhere = frozenset({MediaId(uuid.uuid4())})
    proposal = scene.proposal().model_copy(
        update={"views": elsewhere, "flanks": marked_in_turn(elsewhere)}
    )

    with pytest.raises(InvalidInputError, match="no medium of sequence"):
        scene.answers.record(scene.naming({scene.answers.track: proposal}))

    assert _named(scene) == []


def test_a_batch_that_no_longer_asks_the_individual_refuses_her_answer_on_it(
    scene: TapirScene,
) -> None:
    with scene.answers.world.by_hand() as rows:
        rows.execute(
            "DELETE FROM annotation_batch_asked_fields WHERE observation_field = ?",
            (str(scene.answers.number),),
        )

    with pytest.raises(FieldNoLongerAsked):
        scene.answers.record(
            scene.naming({scene.answers.track: UNSURE, scene.second_track: UNSURE})
        )


def test_an_individual_that_she_leaves_without_an_answer_is_refused_and_an_unsure_one_is_saved(
    scene: TapirScene,
) -> None:
    with pytest.raises(FieldWithoutAnswer):
        scene.answers.record(scene.naming({scene.answers.track: None, scene.second_track: UNSURE}))

    scene.answers.record(scene.naming({scene.answers.track: UNSURE, scene.second_track: UNSURE}))

    assert len(_named(scene)) == 2
