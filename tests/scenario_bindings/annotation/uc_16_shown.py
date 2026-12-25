"""Steps of UC-16 E9, a coordinator who is also an expert and showed a field's answers (D-744).

Greta holds a review batch of four doubtful species, and Olga and Hanna take the same batch. The
photos come from CAM03, CAM16 and CAM07, and the fourth field stays in Greta's work. The window
shows the warning before Greta shows the answers, so no operation of the core takes part in it. The
random check draws nothing, since a drawn field would enter the review work by itself.
"""

import datetime as dt
import re
import uuid
from dataclasses import replace
from typing import TYPE_CHECKING, Final

from pacha.annotation.checked_answers import CheckedAnswers
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.dtos import FieldView
from pacha.shared_kernel.enumerations import FieldState, Role
from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId, PersonId
from tests.scenario_bindings.annotation.step_tables import TabledSteps
from tests.support.annotation_founding import ORGANISATION
from tests.support.consensus import draw_nothing
from tests.support.consult_scene import describe
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

FLOWS: Final = frozenset({"E9"})
"""The flows whose steps this module performs."""
_CAM03, _CAM16, _CAM07 = range(3)
"""The place in the batch of the field from each camera."""
_LATER: Final = dt.timedelta(minutes=1)
"""How long Greta looks at the answers. Her own answer is not blind once it follows the show."""


class ShownSteps(TabledSteps):
    """Performs the steps of E9 over the world of one scenario."""

    FLOWS = FLOWS

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the scenario's world.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._annotators: dict[str, PersonId] = {}
        self._experts: dict[str, PersonId] = {}

    @property
    def _queue(self) -> ReviewQueue:
        return self._world.queue_now

    @property
    def _greta(self) -> PersonId:
        return self._queue.scene.expert

    def _name(self, person: PersonId, name: str) -> PersonId:
        self._world.world.people.names[person] = name
        return person

    # -- Given and When -------------------------------------------------------------------------

    def _greta_holds_a_batch(self) -> None:
        queue, world = self._world.take_batch(4), self._world.world
        draw_nothing(world)
        scene = queue.scene
        self._name(self._greta, "Greta")
        world.people.give(self._greta, Role.EXPERT, Role.COORDINATOR)
        for place, sequence in enumerate(scene.offer.sequences, start=1):
            world.consult.descriptions[sequence] = describe(sequence, place)
        for place, camera in ((_CAM03, "CAM03"), (_CAM16, "CAM16"), (_CAM07, "CAM07")):
            facts, sequence = world.reads.facts, scene.offer.sequences[place]
            facts[sequence] = replace(facts[sequence], station_code=camera)
        votes = ReviewVotes(queue)
        votes.make_species(sensitive=(), plain=scene.values)
        # The calibration learns from a species answer only when the species has a group (D-715).
        with world.own.transaction() as connection:
            cats = str(uuid.uuid4())
            connection.execute(
                "INSERT INTO species_group (id, name, organisation) VALUES (?, ?, ?)",
                (cats, "cats", str(ORGANISATION)),
            )
            connection.execute('UPDATE species SET "group" = ?', (cats,))
        for name in ("Nadia", "Wilma", "Oskar V."):
            person = scene.scene.person(name.lower(), Role.ANNOTATOR)
            self._annotators[name] = self._name(person, name)
        ocelot, margay = scene.values
        for place in (_CAM03, _CAM07):
            self._cast(place, {"Nadia": ocelot, "Wilma": margay})

    def _cast(self, place: int, said: dict[str, FieldValueId]) -> None:
        votes, row = ReviewVotes(self._queue), self._row(place)
        for name, value in said.items():
            votes.cast(self._annotators[name], value, role=Role.ANNOTATOR, row=row)

    def _olga_and_hanna(self) -> None:
        for name in ("Olga", "Hanna"):
            expert = self._name(self._queue.scene.another_expert(), name)
            self._experts[name] = expert
            ReviewVotes(self._queue).hold_as_expert(expert)

    def _consult(self) -> None:
        assert self._species_in_the_view(_CAM03).answer_count == 2

    def _species_in_the_view(self, place: int) -> FieldView:
        scene = self._queue.scene
        view = self._world.world.service.get_sequence_view(
            self._greta, scene.offer.sequences[place]
        )
        (found,) = [each for each in view.fields if self._row(place) in each.fields_of_a_sequence]
        return found

    def _show(self, place: int) -> None:
        self._world.world.service.open_field_answers(self._greta, {self._row(place)})
        self._queue.land()
        self._world.world.clock.advance(_LATER)

    def _show_the_night_sequence(self) -> None:
        self._show(_CAM03)

    def _olga_reopens(self) -> None:
        ocelot, margay = self._queue.scene.values
        # A Then step may not write, so the answer that the step before names enters here.
        self._answer(self._experts["Olga"], _CAM03, ocelot)
        self._cast(_CAM16, dict.fromkeys(self._annotators, ocelot))
        ReviewVotes(self._queue).settle(self._row(_CAM16))
        assert self._state(_CAM16) is FieldState.FINAL
        self._show(_CAM16)
        self._answer(self._experts["Olga"], _CAM16, margay)
        assert self._state(_CAM16) is FieldState.OPEN

    def _greta_is_alone(self) -> None:
        for expert in self._experts.values():
            self._world.world.people.give(expert)

    def _show_from_cam07(self) -> None:
        assert self._species_in_the_view(_CAM07).answers is None
        self._show(_CAM07)
        # The least certain field comes next, and the scenario looks at this one.
        self._queue.set_lead(self._row(_CAM07), 0.0)

    def _greta_answers_ocelot(self) -> None:
        # Olga's blind answer confirmed the species from CAM03, so each annotator has one check.
        assert self._checks() == {"Nadia": 1, "Wilma": 1}
        self._answer(self._greta, _CAM07, self._queue.scene.values[0])

    # -- Then -----------------------------------------------------------------------------------

    def _hidden(self) -> bool:
        return self._species_in_the_view(_CAM03).answers is None

    def _left_her_work(self) -> bool:
        shown = self._species_in_the_view(_CAM03).answers
        left = self._left_for(self._greta)
        return shown is not None and len(shown) == 2 and left == self._places(1, 2, 3)

    def _olga_answers_it(self) -> bool:
        return self._places(_CAM03) <= self._left_for(self._experts["Olga"])

    def _hanna_gets_it(self) -> bool:
        reopened = self._places(_CAM16)
        return reopened <= self._left_for(self._experts["Hanna"]) and not (
            reopened & self._left_for(self._greta)
        )

    def _offered_not_blind(self) -> bool:
        shown = self._world.next_field()
        return (
            shown is not None
            and shown.batch == self._queue.scene.offer.batch
            and [(each.field, each.not_blind) for each in shown.fields]
            == [(self._row(_CAM07), True)]
        )

    def _marked_not_blind(self) -> bool:
        service = self._world.world.service
        return service.get_field_outcome(self._greta, self._row(_CAM07)).answer.not_blind

    def _earlier_answers(self) -> bool:
        shown = self._world.world.service.get_answered_field(self._greta, self._row(_CAM07))
        return {each.author for each in shown.earlier_answers} == {"Nadia", "Wilma"}

    def _learns_nothing(self) -> bool:
        # Her answer made the field Final, so a blind one would have checked both annotators.
        final = self._state(_CAM07) is FieldState.FINAL
        return final and self._checks() == {"Nadia": 1, "Wilma": 1}

    # -- What the steps read --------------------------------------------------------------------

    def _row(self, place: int) -> FieldOfASequenceId:
        return self._queue.scene.fields[place]

    def _places(self, *places: int) -> frozenset[object]:
        return frozenset(self._queue.scene.offer.sequences[place] for place in places)

    def _left_for(self, person: PersonId) -> frozenset[object]:
        shown = self._world.world.service.get_next_doubtful_field(
            person, None, local_media_only=False
        )
        return frozenset() if shown is None else frozenset({shown.sequence, *shown.sequences_left})

    def _answer(self, person: PersonId, place: int, value: FieldValueId) -> None:
        answer = self._queue.scene.value_answer(value=value)
        self._world.world.service.record_answer(person, self._row(place), answer)
        self._queue.land()

    def _state(self, place: int) -> FieldState:
        ((state,),) = self._world.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(self._row(place))
        )
        return FieldState(str(state))

    def _checks(self) -> dict[str, int]:
        # The answers of each annotator that the calibration checked against an expert's.
        reader = CheckedAnswers(self._world.world.own.connection)
        learned = reader.learn(ORGANISATION, DEFAULT_RULE)
        names = {person: name for name, person in self._annotators.items()}
        return {
            names[person]: record.total.checked for (person, _), record in learned.records.items()
        }

    # The tables stand after the methods that they name.
    _GIVEN = (
        (re.compile(r"Greta is a coordinator and an expert"), _greta_holds_a_batch),
        (re.compile(r"Olga and Hanna are active experts"), _olga_and_hanna),
        (re.compile(r"in a test set-up Greta is the only active expert"), _greta_is_alone),
    )
    _WHEN = (
        (re.compile(r"Greta consults a night sequence from CAM03"), _consult),
        (
            re.compile(
                r"Greta shows the answers after PACHA warns her that the field will leave her"
                r" review work"
            ),
            _show_the_night_sequence,
        ),
        (
            re.compile(
                r"Olga's answer reopens a Final field from CAM16 whose answers Greta had opened as"
                r" coordinator"
            ),
            _olga_reopens,
        ),
        (
            re.compile(
                r"Greta shows the answers on the species of a sequence from CAM07 after the warning"
            ),
            _show_from_cam07,
        ),
        (re.compile(r"Greta answers ocelot"), _greta_answers_ocelot),
    )
    _THEN = (
        (
            re.compile(
                r"PACHA hides the answers on its species from Greta, since she is also an expert"
            ),
            _hidden,
        ),
        (
            re.compile(r"that field is no longer among those left for Greta in her review batch"),
            _left_her_work,
        ),
        (re.compile(r"Olga answers that field in her own review"), _olga_answers_it),
        (re.compile(r"PACHA sends that field to Hanna and never to Greta"), _hanna_gets_it),
        (
            re.compile(r"PACHA offers Greta that field in her review batch marked not blind"),
            _offered_not_blind,
        ),
        (re.compile(r"Greta's answer shows marked not blind"), _marked_not_blind),
        (re.compile(r"PACHA shows the earlier answers"), _earlier_answers),
        (re.compile(r"the calibration does not learn from Greta's answer"), _learns_nothing),
    )
