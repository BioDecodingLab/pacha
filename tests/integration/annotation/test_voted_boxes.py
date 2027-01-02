"""The boxes and the behaviour spans in force, kept over the real file (UC-37, D-366, D-689).

The unit tests of the vote check how points, people and medians decide. These tests check what the
vote reads from the file, when it runs, and that every computer keeps the same rows.
"""

import dataclasses
import datetime as dt
import itertools
import json
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Self

import pytest

from pacha.annotation import domain
from pacha.annotation.answer_records import BEHAVIOUR_SPAN
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.defaults import FieldRole
from pacha.annotation.sequence_fields import insert_field_row
from pacha.annotation.voted_boxes import VotedBoxes
from pacha.shared_kernel.dtos import BehaviourSpanView, BoxChange, PersonWeights
from pacha.shared_kernel.enumerations import BoxChangeKind, Role
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    FieldOfASequenceId,
    FieldValueId,
    MediaId,
    ObservationId,
    OrganisationId,
    PersonId,
    SequenceId,
    SpeciesId,
    TrackId,
)
from pacha.shared_kernel.records import Record, make_record
from tests.support.animals_apart import AnimalsApart, box_of, digests_of
from tests.support.annotation import KEY, PartitionWorld
from tests.support.annotation_records import another_computer
from tests.support.answers import answer_on, give_facts, given_value
from tests.support.boxes_by_hand import (
    ARRIVED,
    answers_to,
    boxes_by_hand,
    span_by_hand,
    track_by_hand,
)
from tests.support.calibration_contract import (
    CalibrationScene,
    answer_by_hand,
    foreign_field,
    one_figure,
    signed_calibration,
)
from tests.support.rule_contract import bare_parameters
from tests.support.rule_versions import COORDINATOR

FRAMES_OF_THE_DEER = 14
"""The photos of the deer in the main flow of UC-37."""
SEX_OF_THE_DEER = FieldOfASequenceId(uuid.UUID(int=1))
"""The field on the sex of a drawn deer, which nobody has answered."""


def boxes_kept(scene: AnimalsApart, computer: int = 0) -> dict[MediaId, list[float]]:
    """Read the box in force of each photo on one computer."""
    return {
        MediaId(uuid.UUID(str(medium))): json.loads(str(box))
        for medium, box in scene.computers[computer].rows("SELECT medium, box FROM box_in_force")
    }


def rectangle(share: float) -> list[float]:
    """Give the sides of the box that shares this part of the whole one."""
    box = box_of(share)
    return [box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height]


def test_three_people_put_the_animals_box_in_force_on_every_computer(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        tracks = [scene.box(who, share) for who, share in enumerate((1.0, 0.9, 0.8))]
        for who, track in enumerate(tracks):
            scene.answer(who, track, "Camina")
        scene.exchange()

        kept = [boxes_kept(scene, computer) for computer in range(3)]
        on_track = scene.computers[0].rows("SELECT DISTINCT track FROM box_in_force")
        photo = scene.media[scene.sequences[0]][0]
        same_rows = digests_of(scene)
        kept_rows = scene.computers[0].rows("SELECT * FROM box_in_force")
        with another_computer(tmp_path / "late", scene.computers[0]) as late:
            replayed = late.rows("SELECT * FROM box_in_force")

    assert kept == [{photo: pytest.approx(rectangle(0.9))}] * 3
    assert on_track == [(str(tracks[0]),)]
    assert len(same_rows) == 1
    assert replayed == kept_rows


def test_a_persons_boxes_vote_once_an_answer_of_hers_says_something(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        tracks = [scene.box(who) for who in range(3)]
        for who in (0, 1):
            scene.answer(who, tracks[who], "Camina")
        scene.exchange()
        # The third person's first box opened an empty answer.
        while_she_draws = len(boxes_kept(scene))
        scene.answer(2, tracks[2], "Camina")
        scene.exchange()

        once_she_answers = len(boxes_kept(scene))

    assert (while_she_draws, once_she_answers) == (0, 1)


def _box_the_detected_deer(scene: AnimalsApart) -> TrackId:
    """Let two people leave the detector's box alone and a third one move it."""
    detected = scene.detect(0.9, 0.9)
    scene.box(2, 0.3, track=detected)
    for who in range(3):
        scene.answer(who, detected, "Camina")
    scene.exchange(in_order=True)
    return detected


def test_the_detectors_box_that_two_people_left_alone_votes_with_the_one_moved(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path, people=4) as scene:
        _box_the_detected_deer(scene)

        kept = boxes_kept(scene)
        photo = scene.media[scene.sequences[0]][0]

    assert kept == {photo: pytest.approx(rectangle(0.9))}


def test_the_effect_of_the_rule_in_force_moves_no_box_of_the_detector(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=4) as scene:
        _box_the_detected_deer(scene)
        computer = scene.computers[0]
        ((organisation,),) = computer.rows("SELECT DISTINCT organisation FROM consensus_rule")
        computer.people.organisation = OrganisationId(uuid.UUID(str(organisation)))
        computer.people.give(COORDINATOR, Role.COORDINATOR)

        preview = computer.service.get_rule_preview(COORDINATOR, bare_parameters())

    assert preview.effect.boxes_changing == ()


def test_boxes_that_change_no_field_put_the_next_photos_box_in_force(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=4) as scene:
        detected = _box_the_detected_deer(scene)
        before = boxes_kept(scene).keys()
        # No other track joined the detector's, so these boxes change no field of the animal.
        for who in range(3):
            scene.box(who, photo=1, track=detected)
        scene.exchange(in_order=True)

        boxed_later = boxes_kept(scene).keys() - before

    assert boxed_later == {scene.media[scene.sequences[0]][1]}


def test_a_removed_animal_keeps_no_box_in_force(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        tracks = [scene.box(who) for who in range(3)]
        for who, track in enumerate(tracks):
            scene.answer(who, track, "Camina")
        scene.exchange()
        before = len(boxes_kept(scene))
        scene.pass_a_minute()
        scene.delete_animal(1, tracks[1])
        scene.exchange()

        kept = boxes_kept(scene)

    assert (before, kept) == (1, {})


def test_a_replay_starts_from_no_box_and_no_span_in_force(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=2) as scene:
        behind = scene.computers[1]
        with behind.own.transaction() as connection:
            stale = (str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4()))
            connection.execute("INSERT INTO box_in_force VALUES (?, ?, ?, ?, NULL, '[]')", stale)
            connection.execute("INSERT INTO span_in_force VALUES (?, ?, ?, ?, '{}')", stale)
        for who in (0, 1):
            scene.box(who)
        # The second computer receives the earlier file last, so it replays every record.
        scene.exchange()

        left = behind.rows("SELECT id FROM box_in_force UNION ALL SELECT id FROM span_in_force")

    assert left == []


def _mark(scene: AnimalsApart, who: int, track: TrackId, *seconds: tuple[int, int]) -> None:
    """Let a person say that the animal walks, between the given seconds of the clip."""
    voter, where, batch = scene.voters[who], scene.sequences[0], scene.batch
    walks = str(batch.behaviours[1]["Camina"])
    answer = answer_on(
        where,
        track,
        given_value(batch.kinds[0], str(batch.kinds[1]["Animal"])),
        given_value(batch.behaviours[0], walks),
    )
    spans = tuple(
        BehaviourSpanView(
            behaviour=walks, start=dt.timedelta(seconds=start), end=dt.timedelta(seconds=end)
        )
        for start, end in seconds
    )
    marked = answer.track_answers[0].model_copy(update={"behaviour_spans": spans})
    scene.computers[who].service.record_sequence_answers(
        voter.person,
        voter.assignment,
        where,
        answer.model_copy(update={"track_answers": (marked,)}),
    )


def _lengths(scene: AnimalsApart, computer: int = 0) -> list[dt.timedelta]:
    """Read how long each span in force lasts on one computer."""
    spans = [
        json.loads(str(span))
        for (span,) in scene.computers[computer].rows("SELECT span FROM span_in_force")
    ]
    return [
        dt.datetime.fromisoformat(each["end"]) - dt.datetime.fromisoformat(each["start"])
        for each in spans
    ]


def _box_the_deer_of_a_clip(scene: AnimalsApart) -> list[TrackId]:
    """Give every computer the clip's start and let each person box its deer."""
    give_facts(scene.computers[0], scene.sequences)
    for computer in scene.computers[1:]:
        computer.reads.facts = scene.computers[0].reads.facts
    return [scene.box(who) for who in range(len(scene.computers))]


def test_three_people_put_a_behaviour_span_in_force_and_a_later_answer_takes_hers_back(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        tracks = _box_the_deer_of_a_clip(scene)
        for who, seconds in enumerate(((0, 10), (0, 12), (0, 20))):
            _mark(scene, who, tracks[who], seconds)
        scene.exchange()
        marked, same_rows = _lengths(scene), digests_of(scene)
        scene.pass_a_minute()
        _mark(scene, 2, tracks[2])
        scene.exchange()

        without_hers = _lengths(scene)

    assert marked == [dt.timedelta(seconds=12)]
    assert len(same_rows) == 1
    assert without_hers == []


def test_a_span_votes_from_the_arrival_of_its_own_record(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, people=3) as scene:
        tracks = _box_the_deer_of_a_clip(scene)
        scene.exchange(in_order=True)
        for who, track in enumerate(tracks):
            _mark(scene, who, track, (0, 10))
        act = scene.withhold(2)[0]
        spans = [record for record in act if record.type == BEHAVIOUR_SPAN]
        scene.exchange(in_order=True)
        # Her answer arrives while her span waits, which only her own computer holds.
        scene.land([record for record in act if record.type != BEHAVIOUR_SPAN])
        waiting = [_lengths(scene, computer) for computer in range(3)]
        scene.land(spans)

        arrived = [_lengths(scene, computer) for computer in range(3)]

    assert waiting == [[]] * 3
    assert arrived == [[dt.timedelta(seconds=10)]] * 3


@dataclasses.dataclass(frozen=True)
class DrawnDeer:
    """A deer that some people drew on the same photos, each with a box and a span of her own.

    Attributes:
        scene: The organisation, whose rule asks 0.95 and three people.
        sequence: The deer's sequence.
        people: The people who drew and named it, whose answers arrived in this order.
        answers: Their answers on the species.
    """

    scene: CalibrationScene
    sequence: SequenceId
    people: tuple[PersonId, ...]
    answers: tuple[ObservationId, ...]

    @classmethod
    def drawn(  # pylint: disable=too-many-locals  # Each row that the scene writes has a name.
        cls,
        world: PartitionWorld,
        lefts: Sequence[float],
        photos: int = 1,
        last: Role = Role.ANNOTATOR,
    ) -> Self:
        """Let each person answer the deer and box it from a left side of her own.

        The spans start a second apart and end together. Everyone is an annotator but the last
        person, who holds the given role.
        """
        scene = CalibrationScene.found(world)
        deer, sequence = SpeciesId(uuid.uuid4()), SequenceId(uuid.uuid4())
        scene.rules.add_species(deer, "Mazama inventa")
        people = tuple(PersonId(uuid.uuid4()) for _ in lefts)
        voters = (*((person, Role.ANNOTATOR) for person in people[:-1]), (people[-1], last))
        for person, role in voters:
            world.people.give(person, role)
        species = scene.rules.field(FieldRole.SPECIES)
        field = scene.confirm(sequence, species, FieldValueId(deer), voters=voters)
        found = answers_to(world, field)
        answers = tuple(found[person] for person in people)
        with world.by_hand() as rows:
            track = track_by_hand(rows, sequence, field)
            boxes_by_hand(rows, track, dict(zip(answers, lefts, strict=True)), photos)
            # The sex of the deer comes first by its identifier and tells nobody's points.
            insert_field_row(
                world.own.connection,
                SEX_OF_THE_DEER,
                (sequence, scene.rules.field(FieldRole.SEX), track),
                "[]",
            )
            for place, answer in enumerate(answers):
                span_by_hand(rows, answer, FieldValueId(deer), place)
                rows.execute(
                    "UPDATE observation SET classification_timestamp = ?1, arrived_at = ?1"
                    " WHERE id = ?2",
                    (ARRIVED.format(place), str(answer)),
                )
        return cls(scene, sequence, people, answers)

    def change(self, statement: str, *parameters: object) -> None:
        """Change the rows of the scene by hand, before the act under test votes them."""
        with self.scene.world.by_hand() as rows:
            rows.execute(
                statement, tuple(None if each is None else str(each) for each in parameters)
            )

    def answer_by_hand(
        self,
        who: int,
        role: Role,
        second: int,
        *,
        field: FieldOfASequenceId | None = None,
        value: FieldValueId | None = None,
    ) -> ObservationId:
        """Let a person answer the deer's sex with «No se ve», or another field with a value."""
        place = self.sequence, field or SEX_OF_THE_DEER
        with self.scene.world.by_hand() as rows:
            return answer_by_hand(
                rows, place, (self.people[who], role), ARRIVED.format(second), value
            )

    def type_by_hand(self, who: int, term: str, second: int) -> ObservationId:
        """Let an annotator give the whole sequence a type, by the type's Camtrap DP term."""
        world, kind = self.scene.world, self.scene.rules.field(FieldRole.OBSERVATION_TYPE)
        ((value,),) = world.rows(
            "SELECT id FROM field_value WHERE field = ? AND camtrap_term = ?", str(kind), term
        )
        field = FieldOfASequenceId(uuid.uuid4())
        with world.by_hand():
            insert_field_row(world.own.connection, field, (self.sequence, kind, None), "[]")
        return self.answer_by_hand(
            who, Role.ANNOTATOR, second, field=field, value=FieldValueId(uuid.UUID(str(value)))
        )

    def calibration(
        self,
        reliabilities: Sequence[float],
        drawing: tuple[PersonWeights, ...] = (),
        averages: tuple[domain.RoleAverage, ...] = (),
        *,
        replaces: CalibrationId | None = None,
    ) -> Record:
        """Sign a calibration with each annotator's figure on the species and some weights."""
        species = self.scene.rules.field(FieldRole.SPECIES)
        figures = tuple(
            one_figure(person, value, species)
            for person, value in zip(self.people, reliabilities, strict=False)
        )
        values = domain.CalibrationValues(
            field_reliabilities=figures, drawing_weights=drawing, role_averages=averages
        )
        return signed_calibration(self.scene.rules, values, replaces)

    def lefts(self) -> list[float]:
        """Read the left side of each box in force."""
        rows = self.scene.world.rows("SELECT box FROM box_in_force")
        return [json.loads(str(box))[0] for (box,) in rows]

    def starts(self) -> list[int]:
        """Read the second at which each span in force starts."""
        rows = self.scene.world.rows("SELECT span FROM span_in_force")
        return [
            dt.datetime.fromisoformat(json.loads(str(span))["start"]).second for (span,) in rows
        ]


def test_the_effect_lists_the_deers_box_on_its_14_photos(tmp_path: Path) -> None:
    """UC-37 main: the minimum falls to two people, and the deer's box appears on 14 frames."""
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2), FRAMES_OF_THE_DEER)
        world.arrive(deer.calibration((0.84, 0.90)))
        rules = deer.scene.rules
        proposed: dict[str, object] = {"ordinary_target": 0.975, "minimum_agreeing_people": 2}

        in_force = world.service.get_rule_preview(rules.coordinator, rules.parameters())
        preview = world.service.get_rule_preview(rules.coordinator, rules.parameters(**proposed))
        only_target = world.service.get_rule_preview(
            rules.coordinator, rules.parameters(ordinary_target=0.985, minimum_agreeing_people=2)
        )
        before = deer.lefts()
        world.arrive(rules.sign(1, **proposed))

        signed = deer.lefts()

    # Her 1.66 points and his 2.20 add up to 3.86, past the 3.66 of 0.975 and short of the 4.18 of
    # 0.985.
    appears = BoxChange(
        observation=deer.answers[0], change=BoxChangeKind.APPEAR, frames=FRAMES_OF_THE_DEER
    )
    assert preview.effect.boxes_changing == (appears,)
    assert in_force.effect.boxes_changing == only_target.effect.boxes_changing == ()
    assert before == []
    assert signed == pytest.approx([0.2] * FRAMES_OF_THE_DEER)


def test_the_effect_lists_the_box_that_a_higher_overlap_takes_away(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        # The third box covers 0.6 of the other two.
        deer = DrawnDeer.drawn(world, (0.0, 0.0, 0.4))
        world.arrive(deer.calibration(()))
        rules, before = deer.scene.rules, deer.lefts()

        preview = world.service.get_rule_preview(
            rules.coordinator, rules.parameters(box_match_overlap=0.7)
        )

    assert before == [0.0]
    assert preview.effect.boxes_changing == (
        BoxChange(observation=deer.answers[0], change=BoxChangeKind.DISAPPEAR, frames=1),
    )


def test_an_animal_of_a_sensitive_species_asks_the_sensitive_target(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2))
        world.arrive(deer.calibration(()))
        rules = deer.scene.rules
        (named,) = world.rows(
            "SELECT field_value FROM observation_values WHERE observation = ?",
            str(deer.answers[0]),
        )[0]
        marked = frozenset(
            {*rules.parameters().sensitive_species, SpeciesId(uuid.UUID(str(named)))}
        )

        preview = world.service.get_rule_preview(
            rules.coordinator, rules.parameters(sensitive_species=marked)
        )

    # Three annotators bring 4.16 points, past the 2.94 of 0.95 and short of the 4.60 of 0.99.
    assert [each.change for each in preview.effect.boxes_changing] == [BoxChangeKind.DISAPPEAR]


def test_a_calibration_weighs_boxes_and_spans_by_what_it_learned_of_each_drawing(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.1, 0.2, 0.3), last=Role.SPECIALIST)
        points_only = deer.calibration(())
        world.arrive(points_only)
        by_points = deer.lefts(), deer.starts()
        drawing = (
            PersonWeights(person=deer.people[0], box_weight=11.0, span_weight=9.0),
            PersonWeights(person=deer.people[1], box_weight=2.0, span_weight=1.0),
        )
        # The specialist has no confirmed box, so she takes the experts' average: weight 10 for the
        # miss of 0.1.
        average = domain.RoleAverage(
            role=Role.EXPERT,
            average=0.97,
            easy_average=0.97,
            hard_average=0.97,
            pull_strength=20.0,
            box_miss=0.1,
            span_weight=2.0,
        )
        # Both annotators have weights of their own, so their role's average moves nothing.
        annotators = dataclasses.replace(
            average, role=Role.ANNOTATOR, box_miss=0.5, span_weight=1.0
        )
        replaced = CalibrationId(uuid.UUID(str(points_only.body["calibration"])))
        world.arrive(deer.calibration((), drawing, (average, annotators), replaces=replaced))

        by_drawing = deer.lefts(), deer.starts()

    # Her 3.48 points pass the 2.77 of the annotators. The weights 11, 2 and 10 put the middle of
    # the boxes on the second person, and 9, 1 and 2 put the middle of the spans on the first.
    assert by_points == ([0.3], [2])
    assert by_drawing == ([0.2], [0])


def test_a_doubted_answer_still_votes_on_the_box_and_no_longer_on_the_span(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.1, 0.2, 0.3))
        with world.by_hand() as rows:
            rows.execute("UPDATE answer SET flagged = 1 WHERE id = ?", (str(deer.answers[0]),))

        world.arrive(deer.calibration(()))

        kept = deer.lefts(), deer.starts()

    assert kept == ([0.2], [])


@pytest.mark.parametrize(
    ("arrived_at", "left"), [(ARRIVED.format(0), ([], [])), (None, ([0.2], [1]))]
)
def test_an_animal_has_no_box_and_no_span_from_the_arrival_of_its_removal(
    tmp_path: Path, arrived_at: str | None, left: tuple[list[float], list[int]]
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2))
        deer.change(
            "INSERT INTO removal_record (id, removed, arrived_at) SELECT ?, id, ? FROM track",
            uuid.uuid4(),
            arrived_at,
        )

        world.arrive(deer.calibration(()))

        kept = deer.lefts(), deer.starts()

    assert kept == left


def test_a_later_answer_in_another_role_changes_no_persons_count_on_her_boxes(
    tmp_path: Path,
) -> None:
    """Her species answer gives her points and her count of people alike (D-914)."""
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2))
        # She is an expert since she named the deer, and now answers its sex.
        deer.answer_by_hand(0, Role.EXPERT, 30)

        world.arrive(deer.calibration((0.84, 0.90)))

        kept = deer.lefts()

    # The species stays Open on 3.86 points of two people, one fewer than the rule asks.
    assert kept == []


@pytest.mark.parametrize(
    "change",
    [
        # Her only earlier answer is on another field, and it arrives after the later one.
        (
            "UPDATE observation SET field_of_a_sequence = '00000000-0000-0000-0000-000000000001',"
            " arrived_at = '2029-12-01T00:00:40.000000+00:00' WHERE id = ?"
        ),
        # Nobody knows yet the role of her answer on the species, so it gives no vote.
        "UPDATE answer SET author_role = NULL WHERE id = ?",
    ],
    ids=["no answer on the species", "a species answer without a role"],
)
def test_a_person_votes_in_the_role_of_her_newest_answer_when_no_species_answer_votes(
    tmp_path: Path, change: str
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2))
        deer.change(change, deer.answers[1])
        deer.answer_by_hand(1, Role.EXPERT, 30)

        world.arrive(deer.calibration(()))

        kept = deer.lefts()

    # An annotator and an expert bring 4.86 points and count as three people.
    assert kept == [0.2]


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE answer SET answer_kind = 'not visible' WHERE id = ?",
        "UPDATE observation SET number_value = 2 WHERE id = ?",
    ],
    ids=["«No se ve»", "a number"],
)
def test_the_boxes_of_an_answer_without_a_listed_value_vote(tmp_path: Path, change: str) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2))
        # Her only answer leaves the species, so this answer alone gives her a vote.
        deer.change(
            "UPDATE observation SET field_of_a_sequence = ? WHERE id = ?",
            SEX_OF_THE_DEER,
            deer.answers[2],
        )
        deer.change("DELETE FROM observation_values WHERE observation = ?", deer.answers[2])
        deer.change(change, deer.answers[2])

        world.arrive(deer.calibration(()))

        kept = deer.lefts()

    assert kept == [0.2]


def test_a_figure_on_another_field_gives_a_box_no_points(tmp_path: Path) -> None:
    """Without a species field each person brings her role's starting points (D-1114)."""
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2))
        rules, sex = deer.scene.rules, deer.scene.rules.field(FieldRole.SEX)
        deer.change("DELETE FROM field_of_a_sequence WHERE id = ?", SEX_OF_THE_DEER)
        deer.change("UPDATE field_of_a_sequence SET field = ? WHERE track IS NOT NULL", sex)
        figures = tuple(one_figure(person, 0.99, sex) for person in deer.people)
        values = domain.CalibrationValues(
            field_reliabilities=figures, drawing_weights=(), role_averages=()
        )
        world.arrive(signed_calibration(rules, values, None))

        world.arrive(rules.sign(1, minimum_agreeing_people=2))

        kept = deer.lefts()

    # Two starting values give 2.77 points of the 2.94 that the rule asks; two figures of 0.99
    # would give 9.19.
    assert kept == []


def test_a_replaced_species_answer_asks_no_sensitive_target(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2))
        rules, cat = deer.scene.rules, SpeciesId(uuid.uuid4())
        rules.add_species(cat, "Felis inventa")
        ((species,),) = world.rows(
            "SELECT field_of_a_sequence FROM observation WHERE id = ?", str(deer.answers[0])
        )
        named_first = deer.answer_by_hand(
            0,
            Role.ANNOTATOR,
            0,
            field=FieldOfASequenceId(uuid.UUID(str(species))),
            value=FieldValueId(cat),
        )
        deer.change(
            "UPDATE observation SET classification_timestamp = '2020-01-01T00:00:00.000000+00:00'"
            " WHERE id = ?",
            named_first,
        )
        world.arrive(deer.calibration(()))

        world.arrive(rules.sign(1, sensitive_species={*rules.parameters().sensitive_species, cat}))

        kept = deer.lefts()

    # Three annotators bring 4.16 points, past the 2.94 of a deer and short of a cat's 4.60.
    assert kept == [0.2]


@pytest.mark.parametrize(
    ("people", "whole", "seconds", "first"),
    [  # When she answered the deer and then the whole sequence, and whose box stands.
        # Two people remain after her blank, and the rule asks three.
        (3, "blank", (0, 9), None),
        (3, "animal", (0, 9), 0),
        # Her answer on the deer came after the blank, and it holds as the last of the three.
        (3, "blank", (9, 0), 1),
        # Three people remain, and the box in force names the first of them, not her.
        (4, "blank", (0, 9), 1),
    ],
)
def test_a_person_whose_newest_answer_is_a_blank_votes_on_no_box(
    tmp_path: Path, people: int, whole: str, seconds: tuple[int, int], first: int | None
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2,) * people)
        deer.change(
            "UPDATE observation SET classification_timestamp = ?1, arrived_at = ?1 WHERE id = ?2",
            ARRIVED.format(seconds[0]),
            deer.answers[0],
        )
        deer.type_by_hand(0, whole, seconds[1])

        world.arrive(deer.calibration(()))

        rules = deer.scene.rules
        asked = rules.parameters(ordinary_target=0.99, sensitive_target=0.995)
        preview = world.service.get_rule_preview(rules.coordinator, asked)
        assert deer.lefts() == ([] if first is None else [0.2])
        # The effect of a stricter rule names the first answer behind each box that it takes away.
        named = [each.observation for each in preview.effect.boxes_changing]
        assert named == ([] if first is None else [deer.answers[first]])


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE answer SET counted = 0 WHERE id = ?",
        "UPDATE observation SET arrived_at = NULL WHERE id = ?",
        (
            "UPDATE observation SET classification_timestamp = '2029-11-30T00:00:00.000000+00:00'"
            " WHERE id = ?"
        ),
        # Another track of the sequence shows nothing, and the deer still stands on its own.
        (
            "UPDATE field_of_a_sequence SET track = (SELECT id FROM track WHERE number = 2)"
            " WHERE id = (SELECT field_of_a_sequence FROM observation WHERE id = ?)"
        ),
    ],
    ids=["does not count", "waits for its arrival", "older, though it arrived last", "one track"],
)
def test_only_a_newer_blank_in_force_of_the_whole_sequence_ends_her_boxes(
    tmp_path: Path, change: str
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2))
        deer.change(
            "INSERT INTO track (id, number, kind, origin, sequence, arrived_at)"
            " VALUES (?, 2, 'animal', 'drawn', ?, ?)",
            uuid.uuid4(),
            deer.sequence,
            ARRIVED.format(0),
        )
        blank = deer.type_by_hand(0, "blank", 9)
        deer.change(change, blank)

        world.arrive(deer.calibration(()))

        kept = deer.lefts()

    # The rule asks three people, so the box stands only while the three hold it.
    assert kept == [0.2]


def test_the_effect_names_the_first_answer_that_counts(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2, 0.2))
        deer.change("UPDATE answer SET counted = 0 WHERE id = ?", deer.answers[0])
        world.arrive(deer.calibration(()))
        rules = deer.scene.rules

        preview = world.service.get_rule_preview(
            rules.coordinator, rules.parameters(minimum_agreeing_people=4)
        )

    assert [each.observation for each in preview.effect.boxes_changing] == [deer.answers[1]]


def test_an_animal_whose_box_appears_and_moves_gives_a_row_for_each(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2), photos=3)
        world.arrive(deer.calibration(()))
        deer.change("DELETE FROM box_in_force WHERE id = (SELECT MIN(id) FROM box_in_force)")
        deer.change("UPDATE box_in_force SET box = '[0.5, 0.0, 0.5, 1.0]'")
        rules = deer.scene.rules

        preview = world.service.get_rule_preview(rules.coordinator, rules.parameters())

    assert preview.effect.boxes_changing == (
        BoxChange(observation=deer.answers[0], change=BoxChangeKind.APPEAR, frames=1),
        BoxChange(observation=deer.answers[0], change=BoxChangeKind.MOVE, frames=2),
    )


def test_the_preview_reads_the_sequences_of_its_own_organisation(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2))
        elsewhere = SequenceId(uuid.uuid4())
        foreign = foreign_field(world, deer.scene.rules.field(FieldRole.SPECIES))
        field = deer.scene.confirm(elsewhere, foreign, deer.scene.other_sex)
        with world.by_hand() as rows:
            track = track_by_hand(rows, elsewhere, field)
            boxes_by_hand(rows, track, dict.fromkeys(answers_to(world, field).values(), 0.2))

        boxed = VotedBoxes(world.own.connection, None).boxed_sequences(world.people.organisation)

    assert boxed == [deer.sequence]


def _steps_of_a_vote(world: PartitionWorld, sequence: SequenceId) -> int:
    """Count the steps that SQLite takes to vote a sequence, which no other load changes."""
    steps = itertools.count()
    connection = world.own.connection
    # A handler that returns a value other than 0 would stop the statement.
    connection.set_progress_handler(lambda: next(steps) * 0, 1)
    with world.own.transaction():
        VotedBoxes(connection, None).keep([sequence], FieldStates(connection, None))
    connection.set_progress_handler(None, 1)
    return next(steps)


def test_the_vote_on_a_sequence_costs_the_same_in_a_larger_file(tmp_path: Path) -> None:
    """A read of a whole table would make a new version of the rule miss its hour (QA-8)."""
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2), photos=3)
        alone = _steps_of_a_vote(world, deer.sequence)
        species, value = deer.scene.rules.field(FieldRole.SPECIES), deer.scene.rules.species
        for _ in range(20):
            sequence = SequenceId(uuid.uuid4())
            field = deer.scene.confirm(sequence, species, FieldValueId(value))
            with world.by_hand() as rows:
                track = track_by_hand(rows, sequence, field)
                others = answers_to(world, field).values()
                boxes_by_hand(rows, track, dict.fromkeys(others, 0.2), photos=3)
                for answer in others:
                    span_by_hand(rows, answer, FieldValueId(value), 0)

        among_others = _steps_of_a_vote(world, deer.sequence)

    assert among_others <= 1.1 * alone


def test_spans_of_two_behaviours_never_become_one(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2))
        deer.change(
            "UPDATE behaviour_span SET value = ? WHERE observation = ?",
            uuid.uuid4(),
            deer.answers[0],
        )

        world.arrive(deer.calibration(()))

        kept = deer.starts()

    assert kept == []


def test_a_span_without_an_end_marks_nothing(tmp_path: Path) -> None:
    """A person marks both ends of a span (UC-02 V13.1), so no reader meets one without an end."""
    with PartitionWorld.open(tmp_path) as world:
        deer = DrawnDeer.drawn(world, (0.2, 0.2, 0.2))
        ((behaviour,),) = world.rows("SELECT DISTINCT value FROM behaviour_span")
        open_ended = make_record(
            world.clock,
            record_type=BEHAVIOUR_SPAN,
            version=1,
            author=deer.people[0],
            key=KEY,
            body={
                "start": ARRIVED.format(0),
                "end": None,
                "observation": str(deer.answers[0]),
                "value": str(behaviour),
            },
        )

        world.arrive(open_ended)

        kept = len(world.rows("SELECT 1 FROM behaviour_span")), deer.starts()

    assert kept == (3, [1])
