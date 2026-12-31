"""The review of an animal from a screen that opened before two tracks became one (UC-16, UC-19).

The track J, which the second person drew, joins the track S, which the first person drew before. A
specialist holds the two fields of J. Her screen may still name them after the match, and the work
that she had not saved was kept on them. Both follow the animal to the fields of S.
"""

import contextlib
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.service import Annotation
from pacha.shared_kernel.dtos import Doubt, UnsavedWork
from pacha.shared_kernel.enumerations import AssignmentState, Direction, ReviewReason, Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    PersonId,
    TrackId,
)
from tests.support.animals_apart import (
    AnimalsApart,
    digests_of,
    draw_apart,
    land_escalation,
    new_person,
    redraw_to_match,
    sign_overlap,
    value_of,
)
from tests.support.answers import give_facts

DOUBT = "una sombra"


@dataclass(frozen=True)
class _Review:
    """A specialist who holds the observation type and the behaviour of J."""

    scene: AnimalsApart
    service: Annotation
    tracks: Mapping[str, TrackId]
    expert: PersonId
    coordinator: PersonId
    specialist: PersonId
    escalation: AssignmentId

    def shown(self, screen: str, *, behaviour: bool = False) -> FieldOfASequenceId:
        """Name the animal's field as a screen shows it: the one of S, or still the one of J."""
        return self.scene.field(self.tracks[screen], behaviour=behaviour)

    def match(self) -> None:
        """Let J join S, on every computer."""
        redraw_to_match(self.scene, self.tracks["S"])

    def state(self) -> object:
        """Read the state of the specialist's escalation."""
        ((state,),) = self.scene.computers[0].rows(
            "SELECT state FROM assignment WHERE id = ?", str(self.escalation)
        )
        return state

    def next_work(self) -> tuple[FieldOfASequenceId, UnsavedWork | None, bool]:
        """Read the field that comes next, her work on it, and whether PACHA recovered it."""
        asked = self.service.get_next_doubtful_field(
            self.specialist, self.escalation, local_media_only=False
        )
        assert asked is not None
        return asked.fields[0].field, asked.kept_work, asked.recovered


@pytest.fixture(name="review")
def _review(tmp_path: Path) -> Iterator[_Review]:
    with AnimalsApart.open(tmp_path, people=2) as scene:
        stays, joined = draw_apart(scene)
        scene.answer(1, joined, "Olfatea", doubt=DOUBT)
        scene.exchange()
        expert, coordinator = (new_person(scene, role) for role in (Role.EXPERT, Role.COORDINATOR))
        world = scene.computers[0]
        behaviour = scene.field(joined, behaviour=True)
        in_an_analysis = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
        world.service.doubt_field(expert, behaviour, in_an_analysis)
        world.service.open_field_answers(coordinator, {scene.field(joined)})
        scene.exchange()
        held = land_escalation(scene, scene.field(joined), behaviour, sender=expert)
        give_facts(world, scene.sequences)
        world.reads.codes.update({each.deployment: "INV01" for each in world.reads.facts.values()})
        # The support's own store of unsaved work is a fake, and the match shows in the real one.
        service = world.wired(world.media, LocalWorkTables(world.own))
        yield _Review(scene, service, {"S": stays, "J": joined}, expert, coordinator, *held)


def _adjacent_field(review: _Review, screen: str) -> object:
    neighbours: list[object] = []
    # The animal has two fields, so one of the two directions leads to no field.
    for direction in Direction:
        with contextlib.suppress(UnknownIdentifierError):
            neighbours.append(
                review.service.get_adjacent_doubtful_field(
                    review.specialist, review.shown(screen), direction
                )
            )
    assert len(neighbours) == 1
    return neighbours


def _answer_lock(review: _Review, screen: str) -> object:
    service = review.service
    lock = service.get_answer_lock(review.specialist, review.shown(screen))
    assert lock.locked
    return lock


def _answer_place(review: _Review, screen: str) -> object:
    service = review.service
    return service.get_answer_place(review.expert, review.shown(screen, behaviour=True))


def _answered_field(review: _Review, screen: str) -> object:
    service = review.service
    found = service.get_answered_field(review.specialist, review.shown(screen))
    assert len(found.earlier_answers) == 2
    return found


def _field_outcome(review: _Review, screen: str) -> object:
    service = review.service
    return service.get_field_outcome(review.specialist, review.shown(screen))


def _answers_on_field(review: _Review, screen: str) -> object:
    service = review.service
    found = service.list_answers_on_field(review.expert, review.shown(screen))
    assert len(found) == 3
    return found


def _messages(review: _Review, screen: str) -> object:
    service = review.service
    found = service.list_conversation_messages(review.coordinator, review.shown(screen))
    assert [each.text for each in found] == [DOUBT]
    return found


def _holding(review: _Review, screen: str) -> object:
    service = review.service
    found = service.get_field_holding(review.expert, review.shown(screen, behaviour=True))
    assert found.holder is not None
    return found


def _escalation_outcome(review: _Review, screen: str) -> object:
    shown = review.shown(screen, behaviour=True)
    found = review.service.get_escalation_outcome(review.expert, {shown})
    # The screen finds the field's name by the identifier that it sent.
    assert [each.field for each in found.escalated] == [shown]
    assert found.holder is not None
    return found.assignment, found.holder, [each.waits_for for each in found.escalated]


def _candidates(review: _Review, screen: str) -> object:
    found = review.service.list_escalation_candidates(review.expert, {review.shown(screen)})
    # The specialist answered the animal, so the dialog offers the other person alone (UC-19 E1.1).
    assert len(found) == 1
    assert review.specialist not in {each.person for each in found}
    return found


def _refusals(review: _Review, screen: str) -> object:
    shown, both = review.shown(screen), {review.shown("S"), review.shown("J")}
    found = review.service.list_refused_fields(review.expert, {shown}, review.specialist)
    of_both = review.service.list_refused_fields(review.expert, both, review.specialist)
    # The screen finds each field's name by the identifier that it sent. One that opened before the
    # match may send both fields of the animal, and a field that the list left out would look free.
    assert [each.field for each in found] == [shown]
    assert [each.field for each in of_both] == sorted(both, key=str)
    (reason,) = {each.reason for each in (*found, *of_both)}
    return reason


_BEFORE_HER_ANSWER = (_adjacent_field, _answer_place, _messages, _holding, _escalation_outcome)
_AFTER_HER_ANSWER = (
    _answer_lock,
    _answered_field,
    _field_outcome,
    _answers_on_field,
    _candidates,
    _refusals,
)


@pytest.mark.parametrize("ask", _BEFORE_HER_ANSWER + _AFTER_HER_ANSWER)
def test_a_screen_that_still_names_the_joined_track_reads_the_animal(
    review: _Review, ask: Callable[[_Review, str], object]
) -> None:
    review.match()
    new_person(review.scene, Role.EXPERT)
    if ask in _AFTER_HER_ANSWER:
        answer = value_of(review.scene, "Animal")
        review.service.record_answer(review.specialist, review.shown("S"), answer)
        review.scene.exchange()

    assert ask(review, "J") == ask(review, "S")


def _work(value: str) -> UnsavedWork:
    return UnsavedWork(tracks=(), track_answers=(), chosen_value=value)


def _keep(review: _Review, screen: str, how: str, value: str) -> UnsavedWork:
    """Keep the specialist's work on the observation type, set aside or left open."""
    service = review.service
    work = _work(value)
    keep = service.set_aside_field if how == "set aside" else service.keep_partial_work
    keep(review.specialist, review.shown(screen), work)
    return work


@pytest.mark.parametrize("how", ["set aside", "left open"])
@pytest.mark.parametrize("screen", ["J before the match", "J", "S"])
def test_the_work_that_she_did_not_save_comes_back_on_the_animal_until_she_answers_it(
    review: _Review, how: str, screen: str
) -> None:
    service = review.service
    if screen == "J before the match":
        kept = _keep(review, "J", how, "Persona")
        review.match()
    else:
        review.match()
        kept = _keep(review, screen, how, "Persona")
    review.scene.exchange()
    if how == "set aside":
        # The field that she set aside comes back after the one that she has not opened.
        service.record_answer(
            review.specialist, review.shown("S", behaviour=True), value_of(review.scene, "Olfatea")
        )
        review.scene.exchange()

    shown = review.next_work()
    service.record_answer(review.specialist, review.shown("S"), value_of(review.scene, "Animal"))

    assert shown == (review.shown("S"), kept, how == "left open")
    rows = review.scene.computers[0].rows("SELECT field_of_a_sequence FROM unsaved_field_work")
    assert rows == []


@pytest.mark.parametrize("screen", ["J before the match", "J"])
def test_the_work_that_she_did_not_save_goes_back_with_her_track_when_the_tracks_part(
    review: _Review, screen: str
) -> None:
    if screen == "J":
        review.match()
    kept = _keep(review, "J", "left open", "Persona")
    if screen == "J before the match":
        review.match()

    sign_overlap(review.scene, 0.95)

    assert review.next_work() == (review.shown("J"), kept, True)


@pytest.mark.parametrize("screen", ["S", "J"])
@pytest.mark.parametrize("act", ["gives back", "escalates on"])
def test_a_specialist_lets_the_animal_go_from_either_screen(
    review: _Review, act: str, screen: str
) -> None:
    review.match()
    service = review.service
    fields = {review.shown(screen), review.shown(screen, behaviour=True)}

    if act == "gives back":
        for field in fields:
            service.give_back_field(review.specialist, field, "unsure")
    else:
        receiver = new_person(review.scene, Role.EXPERT)
        service.escalate_fields(
            review.specialist, fields, Doubt(reason=None, text="otra"), receiver
        )
    review.scene.exchange()

    handed_back = AssignmentState.HANDED_BACK.value
    complete = AssignmentState.COMPLETE.value
    assert review.state() == (handed_back if act == "gives back" else complete)
    assert len(digests_of(review.scene)) == 1
