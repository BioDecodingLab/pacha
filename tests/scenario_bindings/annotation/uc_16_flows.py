"""The steps of UC-16 for the flows V1 and V9.

In V1 an expert fixes a box before she answers. In V9 a specialist answers a field that an expert
escalated to her. The world of ``uc_16.py`` takes the review batch, so this module adds only the
other people, their answers and what the screen shows after each act.
"""

import datetime as dt
import re
import uuid
from dataclasses import replace
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.errors import ConversationNotReadable
from pacha.shared_kernel.dtos import (
    BatchNaming,
    Doubt,
    HeightBand,
    NamedPerson,
    ReviewAssignmentSummary,
)
from pacha.shared_kernel.enumerations import FieldState, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldValueId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.scenario_bindings.annotation.step_tables import TabledSteps
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.annotation_founding import founding_record
from tests.support.answers import START, give_facts
from tests.support.consensus import FakeExperts
from tests.support.review_votes import seed_vote

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

FLOWS: Final = frozenset({"V1", "V9"})
"""The flows whose steps this module performs."""
_COMMENT: Final = "small and reddish all over"
_BOXES: Final = (
    "SELECT medium, box FROM bounding_box WHERE track = ? AND kind = 'detected' ORDER BY medium"
)
_PEOPLE: Final = ("Nadia", "Oskar")
_NOTE: Final = "the bird's head is hidden by a branch"
_DAYS: Final = 5


class ReviewFlowSteps(TabledSteps):
    """Performs the steps of UC-16 V1 and V9 over one scenario's world."""

    FLOWS = FLOWS

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the world.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._others: dict[str, PersonId] = {}
        self._brocket = FieldValueId(uuid.uuid4())
        self._detected: list[tuple[object, ...]] = []
        self._freya: PersonId = PersonId(uuid.uuid4())
        self._batch: BatchId | None = None
        self._listed: list[ReviewAssignmentSummary] = []

    # -- V9 -------------------------------------------------------------------------------------

    def _specialist(self) -> None:
        # An escalated answer takes its role from the holder's grant, so this flow opens a world
        # that reads the grants, and the grants of its three experts land before any answer.
        experts = FakeExperts()
        folder, stack = self._world.folder, self._world.stack
        assert folder is not None
        assert stack is not None, "the world opens with a folder and a stack"
        (folder / "escalated").mkdir()
        self._world.world = stack.enter_context(
            PartitionWorld.open(folder / "escalated", experts=experts)
        )
        world = self._world.world
        experts.organisation = world.people.organisation
        world.arrive(founding_record(world.clock, organisation=world.people.organisation))
        queue = self._world.take_batch(1)
        scene = queue.scene
        world.people.names[scene.expert] = "Hanna"
        # The consensus rule judges the fields of its own organisation.
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET organisation = ?", (str(world.people.organisation),)
            )
        give_facts(world, scene.offer.sequences)
        sequence = scene.sequence
        facts = replace(world.reads.facts[sequence], station_code="CAM13")
        world.reads.facts[sequence] = facts
        world.reads.bands[facts.deployment] = HeightBand(from_metres=3000, to_metres=3500)
        freya = self._freya = scene.another_expert(Role.SPECIALIST)
        greta = self._others["Greta"] = scene.another_expert(Role.COORDINATOR, Role.EXPERT)
        since = START - dt.timedelta(days=1)
        landed = ArrivalKey(since, RecordId(uuid.UUID(int=0)))
        experts.grants += [
            (scene.expert, Role.EXPERT, since, landed),
            (greta, Role.EXPERT, since, landed),
            (freya, Role.SPECIALIST, since, landed),
        ]
        world.people.names[freya] = "Freya"
        world.time_limits.days[freya] = _DAYS

    def _escalated_with_note(self) -> None:
        world, scene = self._world.world, self._world.queue_now.scene
        world.service.escalate_fields(
            scene.expert, {scene.field}, Doubt(reason=None, text=_NOTE), self._freya
        )
        world.arrive(*world.outbox.appended[-1])

    def _named_on_batch(self) -> None:
        world, scene = self._world.world, self._world.queue_now.scene
        greta = self._others["Greta"]
        world.people.names[greta] = "Greta"
        offer = scene.scene.review_batch(doubts=1)
        world.media.sizes[offer.batch] = 1_000
        give_facts(world, offer.sequences)
        named = NamedPerson(person=self._freya, time_limit=dt.timedelta(days=_DAYS))
        world.service.assign_batch(
            greta, {BatchNaming(batch=offer.batch, people=frozenset({named}))}
        )
        world.arrive(*world.outbox.appended[-1])
        self._batch = offer.batch

    def _others_answered(self) -> None:
        world, scene = self._world.world, self._world.queue_now.scene
        iker = scene.scene.person("Iker", Role.ANNOTATOR)
        world.people.names[iker] = "Iker"
        andean, sickle = scene.values
        seed_vote(world, iker, andean, role=Role.ANNOTATOR, row=scene.field)
        seed_vote(world, self._others["Greta"], sickle, role=Role.EXPERT, row=scene.field)

    def _not_sensitive(self) -> None:
        """Mark nothing: no version of the rule lists the guan as sensitive."""

    def _opens(self) -> None:
        self._listed = self._world.world.service.list_review_assignments(self._freya)

    def _answers_sickle(self) -> None:
        world, scene = self._world.world, self._world.queue_now.scene
        before = len(world.outbox.appended)
        world.service.record_answer(
            self._freya, scene.field, scene.value_answer(value=scene.values[1])
        )
        world.arrive(*(record for batch in world.outbox.appended[before:] for record in batch))

    def _only_two(self) -> bool:
        field_ = self._world.queue_now.scene.field
        shown = sorted(
            (each.field == field_, each.batch == self._batch, each.time_limit is not None)
            for each in self._listed
        )
        return shown == [(False, True, True), (True, False, True)]

    def _escalation(self) -> AssignmentId:
        field_ = self._world.queue_now.scene.field
        return next(each.assignment for each in self._listed if each.field == field_)

    def _place_without_locality(self) -> bool:
        under = self._world.world.service.get_next_doubtful_field(
            self._freya, self._escalation(), local_media_only=False
        )
        assert under is not None
        facts = self._world.world.reads.facts[under.sequence]
        return (
            under.place.station == "CAM13"
            and (under.place.date, under.place.time)
            == (facts.captured_at.date(), facts.captured_at.time())
            and under.place.height_band == HeightBand(from_metres=3000, to_metres=3500)
        )

    def _hidden(self) -> bool:
        # A specialist who has answered nothing may read no message, so the query refuses her
        # (UC-45 E1); only a coordinator learns how many stay hidden.
        scene = self._world.queue_now.scene
        with pytest.raises(ConversationNotReadable):
            self._world.world.service.get_conversation(self._freya, scene.sequence)
        return True

    def _shows_note_and_answers(self) -> bool:
        scene = self._world.queue_now.scene
        answered = self._world.world.service.get_answered_field(self._freya, scene.field)
        andean, sickle = (str(each) for each in scene.values)
        return [each.text for each in answered.conversation] == [_NOTE] and sorted(
            each.value or "" for each in answered.earlier_answers
        ) == sorted([andean, sickle])

    def _as_an_expert(self) -> bool:
        scene = self._world.queue_now.scene
        outcome = self._world.world.service.get_field_outcome(self._freya, scene.field)
        return outcome.answer.author_role is Role.SPECIALIST and outcome.answer.counted_as_vote

    def _points(self) -> bool:
        # The points are whole millionths (D-1044), so 6.95 reads as 6952198 and 1.39 as 1386294.
        scene = self._world.queue_now.scene
        outcome = self._world.world.service.get_field_outcome(self._freya, scene.field)
        points = {each.value: each.points for each in outcome.standing.options}
        andean, sickle = (str(each) for each in scene.values)
        return (round(points[sickle] / 1_000_000, 2), round(points[andean] / 1_000_000, 2)) == (
            6.95,
            1.39,
        )

    def _lead(self) -> bool:
        scene = self._world.queue_now.scene
        standing = self._world.world.service.get_field_outcome(self._freya, scene.field).standing
        first, second = sorted((each.points for each in standing.options), reverse=True)
        return (
            round((first - second) / 1_000_000, 2) == 5.57
            and round(standing.retirement_threshold / 1_000_000, 2) == 2.94
            and standing.agreeing_people == 4
        )

    def _is_final(self) -> bool:
        scene = self._world.queue_now.scene
        outcome = self._world.world.service.get_field_outcome(self._freya, scene.field)
        return outcome.state is FieldState.FINAL

    # -- V1 -------------------------------------------------------------------------------------

    def _disagreeing_sequence(self) -> None:
        queue = self._world.take_batch(1)
        self._world.world.people.names[queue.scene.expert] = "Olga"
        with self._world.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position)"
                " VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 3)",
                (
                    str(self._brocket),
                    to_column(wording_of("little red brocket")),
                    START.isoformat(),
                    str(queue.scene.observation_field),
                ),
            )

    def _other_answers(self) -> None:
        scene = self._world.queue_now.scene
        for name, value in zip(_PEOPLE, scene.values, strict=True):
            person = scene.scene.person(name, Role.ANNOTATOR)
            self._world.world.people.names[person] = name
            self._others[name] = person
            seed_vote(self._world.world, person, value, role=Role.ANNOTATOR, row=scene.field)

    def _box_too_small(self) -> None:
        # The scene's detector box sits on each photo; keeping it lets the last step compare.
        track = str(self._world.queue_now.scene.track)
        self._detected = self._world.world.rows(_BOXES, track)

    def _moves_edge(self) -> None:
        """Move the box's edge: the screen keeps the edit until she answers."""

    def _answers_brocket(self) -> None:
        scene = self._world.queue_now.scene
        answer = scene.value_answer(
            value=self._brocket,
            comment=_COMMENT,
            tracks=(scene.drawn(media=(scene.media[0],)),),
        )
        self._world.world.service.record_answer(scene.expert, scene.field, answer)
        self._world.world.arrive(*self._world.world.outbox.appended[-1])

    def _shows_her_box(self) -> bool:
        scene = self._world.queue_now.scene
        outcome = self._world.world.service.get_field_outcome(scene.expert, scene.field)
        (track,) = outcome.answer.tracks
        return (
            outcome.answer.value == str(self._brocket)
            and outcome.answer.comment == _COMMENT
            and [(box.media, box.bbox_width) for box in track.boxes] == [(scene.media[0], 0.4)]
        )

    def _others_unchanged(self) -> bool:
        scene = self._world.queue_now.scene
        answered = self._world.world.service.get_answered_field(scene.expert, scene.field)
        said = {each.author: each.value for each in answered.earlier_answers}
        return (
            said.get("Nadia") == str(scene.values[0])
            and said.get("Oskar") == str(scene.values[1])
            and self._world.world.rows(_BOXES, str(scene.track)) == self._detected
        )

    # The tables stand after the methods that they name.
    _GIVEN = (
        (
            re.compile(
                r"Olga, an expert, reviews the species of a sequence from station CAM16 whose"
                r" answers disagree"
            ),
            _disagreeing_sequence,
        ),
        (
            re.compile(
                r"Nadia, an annotator, answered pudú and Oskar V\., an annotator, answered"
                r" white-tailed deer"
            ),
            _other_answers,
        ),
        (
            re.compile(r"on photo 3 the detector's box leaves out the deer's head"),
            _box_too_small,
        ),
        (re.compile(r"Freya is a specialist in birds"), _specialist),
        (
            re.compile(
                r"Hanna, an expert, escalated a guan's species from station CAM13 to Freya, with a"
                r" note and a time limit"
            ),
            _escalated_with_note,
        ),
        (
            re.compile(
                r"Greta, a coordinator and an expert, named Freya on a review batch with a time"
                r" limit"
            ),
            _named_on_batch,
        ),
        (
            re.compile(
                r"Greta, as an expert, answered sickle-winged guan on the guan's species, and Iker,"
                r" an annotator, answered Andean guan"
            ),
            _others_answered,
        ),
        (
            re.compile(r"the guan is not on the organisation's sensitive list"),
            _not_sensitive,
        ),
    )
    _WHEN = (
        (
            re.compile(
                r"Olga switches to editing mode and moves the box's edge to take the head in"
            ),
            _moves_edge,
        ),
        (
            re.compile(
                r"Olga answers little red brocket, count 1, with the comment «small and reddish all"
                r" over»"
            ),
            _answers_brocket,
        ),
        (re.compile(r"Freya opens PACHA"), _opens),
        (re.compile(r"Freya answers sickle-winged guan"), _answers_sickle),
    )
    _THEN = (
        (re.compile(r"PACHA shows Olga's answer with her box"), _shows_her_box),
        (
            re.compile(
                r"PACHA then shows Nadia's pudú and Oskar V\.'s white-tailed deer with their boxes"
                r" as they were"
            ),
            _others_unchanged,
        ),
        (
            re.compile(
                r"PACHA shows Freya only the escalated field and the review batch, each with its"
                r" time limit"
            ),
            _only_two,
        ),
        (
            re.compile(
                r"PACHA shows station CAM13, its date, time and height in a band of 500 m, but not"
                r" the locality's name"
            ),
            _place_without_locality,
        ),
        (re.compile(r"Hanna's note and the earlier answers stay hidden"), _hidden),
        (
            re.compile(r"PACHA shows Freya Hanna's note and the earlier answers"),
            _shows_note_and_answers,
        ),
        (re.compile(r"Freya's answer counts as an expert's"), _as_an_expert),
        (
            re.compile(r"sickle-winged guan has 6\.95 points against Iker's Andean guan at 1\.39"),
            _points,
        ),
        (
            re.compile(
                r"the lead of 5\.57 is above the 2\.94 the rule asks, with four agreeing people,"
                r" each expert counting as two"
            ),
            _lead,
        ),
        (re.compile(r"the field becomes Final"), _is_final),
    )
