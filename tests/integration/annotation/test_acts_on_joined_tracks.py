"""The acts of a person on an animal that another person boxed too (UC-37 main.1, UC-02 V17).

The track J, which the second person drew, counts on the track S, which the first person drew. Her
screen shows S, or still shows J when she opened it before the match. Her records name J either
way, since a record of hers that named S would say that she told two animals apart.
"""

import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.sequence_fields import field_identifier, insert_field_row
from pacha.shared_kernel.dtos import (
    Answer,
    FrameRef,
    IndividualAnswer,
    ProposalAcceptance,
    TrackEdit,
    TrackStretch,
)
from pacha.shared_kernel.enumerations import (
    AcceptanceScope,
    AnswerKind,
    FieldKind,
    IndividualAnswerKind,
    Role,
    TrackKind,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.support.animals_apart import AnimalsApart, digests_of, land_escalation
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene, answer_on, give_facts, given_value
from tests.support.discards import discard_record
from tests.support.drawn_boxes import placed_box
from tests.support.identification import IdentificationScene
from tests.support.review_votes import seed_vote
from tests.support.rule_versions import COORDINATOR

HER = 1
"""The place of the person who drew J."""


def _frame(scene: AnimalsApart, photo: int) -> FrameRef:
    return FrameRef(medium=scene.media[scene.sequences[0]][photo], instant=None)


def _give(scene: AnimalsApart, shown: TrackId, photo: int, to: TrackId | None) -> None:
    frame = _frame(scene, photo)
    stretch = TrackStretch(track=shown, first=frame, last=frame)
    her = scene.voters[HER].person
    scene.computers[HER].service.give_stretch(her, scene.sequences[0], stretch, to)


def _join(scene: AnimalsApart, first: TrackId, second: TrackId) -> None:
    her = scene.voters[HER].person
    scene.computers[HER].service.join_tracks(her, scene.sequences[0], first, second)


def _place_a_box(scene: AnimalsApart, shown: TrackId) -> None:
    scene.box(HER, 0.95, track=shown)


def _save_the_answers(scene: AnimalsApart, shown: TrackId) -> None:
    scene.answer(HER, shown, "Olfatea")


def _give_it_a_photo_of_another_animal(scene: AnimalsApart, shown: TrackId) -> None:
    _give(scene, scene.box(HER, 0.1, photo=1), 1, shown)


def _join_another_animal(scene: AnimalsApart, shown: TrackId) -> None:
    _join(scene, shown, scene.box(HER, 0.1, photo=1))


def _join_to_another_animal(scene: AnimalsApart, shown: TrackId) -> None:
    _join(scene, scene.box(HER, 0.1, photo=1), shown)


def _answer_a_review(scene: AnimalsApart, shown: TrackId) -> None:
    her = scene.computers[0].people.give(scene.voters[HER].person, Role.ANNOTATOR, Role.EXPERT)
    (stays,) = scene.animals()
    scene.answer(0, stays, "Camina", doubt="una sombra")
    scene.exchange()
    land_escalation(scene, scene.field(stays), holder=her)
    # She fixes a box of the track that her screen shows (UC-16 V1.1).
    fixed = placed_box(scene.media[scene.sequences[0]][0])
    answer = Answer(
        kind=AnswerKind.VALUE,
        value=str(scene.batch.kinds[1]["Animal"]),
        rank=None,
        count=None,
        comment=None,
        tracks=(TrackEdit(track=shown, kind=TrackKind.ANIMAL, boxes=(fixed,)),),
    )
    scene.computers[HER].service.record_answer(her, scene.field(shown), answer)


def _named_tracks(scene: AnimalsApart) -> set[object]:
    act = scene.computers[HER].outbox.appended[-1]
    return {each.body.get("track") for each in act} | {
        each.body["removed"] for each in act if each.body.get("removes") == "Track"
    }


@pytest.fixture(name="matched")
def _matched(tmp_path: Path) -> Iterator[tuple[AnimalsApart, TrackId, TrackId]]:
    """Give the scene in which J counts on S on both computers, with the two tracks."""
    with AnimalsApart.open(tmp_path, people=3) as scene:
        stays, joined, _ = scene.box(0), scene.box(HER, 0.9), scene.box(2, 0.8)
        # The first person boxed both photos, so S holds more boxes than J.
        scene.box(0, track=stays, photo=1)
        scene.exchange()
        scene.pass_a_minute()
        yield scene, stays, joined


@pytest.mark.parametrize("shown", ["S", "J", "T"])
@pytest.mark.parametrize(
    "act",
    [
        _place_a_box,
        _save_the_answers,
        _give_it_a_photo_of_another_animal,
        _join_another_animal,
        _answer_a_review,
    ],
)
def test_an_act_on_the_animal_names_her_own_track_whichever_track_her_screen_shows(
    matched: tuple[AnimalsApart, TrackId, TrackId],
    act: Callable[[AnimalsApart, TrackId], None],
    shown: str,
) -> None:
    scene, stays, joined = matched
    # T is the track of a third person, which also counts on S.
    ((third,),) = scene.computers[0].rows(
        "SELECT removed FROM removal_record WHERE counts_on = ? AND removed <> ?",
        str(stays),
        str(joined),
    )

    act(scene, {"S": stays, "J": joined, "T": TrackId(uuid.UUID(str(third)))}[shown])
    named = _named_tracks(scene)
    scene.exchange()

    assert str(joined) in named
    assert not {str(stays), str(third)} & named
    # The match stands, so nobody sees two animals where the two people saw one.
    assert stays in scene.animals()
    assert joined not in scene.animals()
    assert len(digests_of(scene)) == 1


def _give_every_photo(scene: AnimalsApart, shown: TrackId) -> None:
    _give(scene, shown, 0, scene.box(HER, 0.1, photo=1))


def _clear_the_proposals(scene: AnimalsApart, shown: TrackId) -> None:
    del shown  # The act covers every track of the sequence.
    scene.computers[HER].service.clear_proposals(scene.voters[HER].person, scene.sequences[0])


@pytest.mark.parametrize("shown", ["S", "J"])
@pytest.mark.parametrize("act", [_give_every_photo, _join_to_another_animal, _clear_the_proposals])
def test_an_act_that_takes_her_last_box_ends_her_track_and_leaves_the_other_persons(
    matched: tuple[AnimalsApart, TrackId, TrackId],
    act: Callable[[AnimalsApart, TrackId], None],
    shown: str,
) -> None:
    scene, stays, joined = matched

    act(scene, stays if shown == "S" else joined)
    ended = {
        each.body["removed"]
        for each in scene.computers[HER].outbox.appended[-1]
        if each.body.get("removes") == "Track"
    }
    scene.exchange()

    assert ended == {str(joined)}
    assert stays in scene.animals()
    boxes = scene.computers[0].rows(
        "SELECT a.classified_by FROM bounding_box b JOIN answer a ON a.id = b.observation"
        " WHERE COALESCE(b.drawn_track, b.track) = ?",
        str(stays),
    )
    assert boxes == [(str(scene.voters[0].person),)] * 2


@pytest.mark.parametrize("other_track", ["S", "J"])
def test_the_two_tracks_of_one_animal_are_neither_joined_nor_given_to_each_other(
    matched: tuple[AnimalsApart, TrackId, TrackId], other_track: str
) -> None:
    scene, stays, joined = matched
    pair = (stays, joined) if other_track == "J" else (joined, stays)

    with pytest.raises(InvalidInputError):
        _join(scene, *pair)
    with pytest.raises(InvalidInputError):
        _give(scene, pair[0], 0, pair[1])


@pytest.mark.parametrize("lost", ["she deletes her animal", "a coordinator discards her answers"])
def test_a_person_who_has_no_answer_left_on_her_track_starts_again_on_the_one_she_sees(
    tmp_path: Path, lost: str
) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        stays, joined = scene.box(0), scene.box(HER, 0.3)
        scene.exchange()
        # The box of a third person on J keeps J beside S once the author of J has none there.
        scene.box(2, 0.9, track=joined)
        scene.exchange()
        shown = scene.animals(HER)

        if lost == "she deletes her animal":
            scene.delete_animal(HER, stays)
        else:
            world, her = scene.computers[0], str(scene.voters[HER].person)
            given = world.rows("SELECT id FROM answer WHERE classified_by = ?", her)
            scene.land_everywhere(discard_record(world, COORDINATOR, *(row[0] for row in given)))

        assert shown == scene.animals(HER) == [stays]
        assert scene.box(HER, 0.95, track=stays) == stays


def test_an_act_names_the_track_that_she_answered_while_that_answer_still_waits(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        stays, joined = scene.box(0), scene.box(HER, 0.3)
        scene.exchange()
        scene.answer(2, joined, "Camina")
        scene.pass_a_minute()
        scene.box(HER, 0.9, track=joined)

        # Her computer receives the box that matched the tracks, and her own answer on J waits.
        scene.land_act_of(HER)

        assert scene.animals(2) == [stays]
        assert scene.box(2, 0.95, track=stays) == joined


def test_the_work_that_she_kept_on_her_track_shows_on_the_animal_after_the_match(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        stays, joined = scene.box(0), scene.box(HER, 0.9)
        voter, sequence, world = scene.voters[HER], scene.sequences[0], scene.computers[HER]
        kept = given_value(scene.batch.kinds[0], str(scene.batch.kinds[1]["Animal"]))
        world.service.keep_partial_answer(
            voter.person, voter.assignment, sequence, answer_on(sequence, joined, kept)
        )

        scene.exchange()
        give_facts(world, scene.batch.offer.sequences)
        shown = world.service.get_next_sequence(voter.person, voter.assignment)

        assert shown is not None
        assert shown.sequence == sequence
        assert [(track.track, track.field_answers) for track in shown.tracks] == [(stays, (kept,))]


def _seed_joined_track(
    world: PartitionWorld,
    person: PersonId,
    stays: TrackId,
    *,
    unanswered: ObservationFieldId | None = None,
) -> TrackId:
    """Seed a track that a person drew and answered, and that counts on another one.

    Her answer arrives before every row that a test seeds by hand, so a proposal on the field that
    she answered would stay off her screen (UC-33 E6). The unanswered field keeps its proposal.
    """
    ((sequence, asked, counted_on),) = world.rows(
        "SELECT sequence, field, id FROM field_of_a_sequence WHERE track = ? AND field NOT IN"
        " (SELECT id FROM observation_field WHERE kind = ?) AND field <> ?"
        " ORDER BY id LIMIT 1",
        str(stays),
        FieldKind.INDIVIDUAL.value,
        "" if unanswered is None else str(unanswered),
    )
    where, field = SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(asked)))
    joined = TrackId(uuid.uuid4())
    named = field_identifier(where, field, joined)
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 9, 'animal', 'drawn', ?, NULL)",
            (str(joined), str(where)),
        )
        # No record that counts made the field, so an annotator's next answer writes one.
        insert_field_row(connection, named, (where, field, joined), "[]", refused=True)
        connection.execute(
            "INSERT INTO removal_record (id, removed, arrived_at, counts_on)"
            " VALUES (?, ?, NULL, ?)",
            (str(uuid.uuid4()), str(joined), str(stays)),
        )
    answer = seed_vote(
        world,
        person,
        None,
        role=Role.ANNOTATOR,
        row=FieldOfASequenceId(uuid.UUID(str(counted_on))),
    )
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation SET named_field = ? WHERE id = ?", (str(named), str(answer))
        )
        connection.execute(
            "UPDATE answer SET assignment = (SELECT id FROM assignment WHERE holder = ?)"
            " WHERE id = ?",
            (str(person), str(answer)),
        )
    return joined


@pytest.mark.parametrize("shown", ["S", "J"])
def test_an_accepted_proposal_names_her_own_track(tmp_path: Path, shown: str) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world)
        scene.propose(scene.values[0], 0.92, ModelId(uuid.UUID(int=101)))
        joined = _seed_joined_track(world, scene.holder, scene.track, unanswered=scene.listed)
        acceptance = ProposalAcceptance(
            scope=AcceptanceScope.ONE_VALUE,
            track=scene.track if shown == "S" else joined,
            field=scene.listed,
            value=str(scene.values[0]),
            model=None,
        )

        world.service.accept_proposals(scene.holder, scene.sequence, acceptance)

        named = {each.body.get("track") for each in world.outbox.appended[-1]}

    assert named - {None} == {str(joined)}


@pytest.mark.parametrize("shown", ["S", "J"])
def test_an_identified_animal_names_the_experts_own_track(tmp_path: Path, shown: str) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = IdentificationScene.take(world)
        bear = scene.individual("Bear 1")
        joined = _seed_joined_track(world, scene.expert, scene.track)
        answer = IndividualAnswer(
            kind=IndividualAnswerKind.CATALOGUE_INDIVIDUAL,
            individual=bear,
            views=frozenset(),
            flanks=frozenset(),
        )

        world.service.record_individual_answer(
            scene.expert, scene.track if shown == "S" else joined, answer
        )

        act = world.outbox.appended[-1]

    assert {each.body.get("track") for each in act} - {None} == {str(joined)}
    # An act of the review writes no record of a field (the contract of record_individual_answer).
    assert "FieldOfASequence" not in {each.type for each in act}
