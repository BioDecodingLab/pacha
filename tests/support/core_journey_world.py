"""The computers of the window's core journey, and the steps that its window does not take.

``window/e2e/core-journey.spec.ts`` runs ``python -m tests.support.core_journey_world <folder>``
(D-1071). The program starts one core, on the founder's computer, which belongs to no
organisation, so that the journey founds one through the window (UC-46). When the journey asks,
the program registers the fieldwork, signs up two more annotators on computers of their own,
draws boxes, gives their answers and cuts the review batch. Those steps come from
``organisation_members`` and ``main_journey``, which the main journey and the tests of several
computers also walk (D-1047, D-1119).
"""

import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final

from pacha.shared_kernel import dtos, enumerations
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    SequenceId,
    SurveyId,
    TrackId,
)
from tests.support.journey_card import write_card
from tests.support.journey_world import run_journey
from tests.support.main_journey import (
    ANIMAL,
    CARD,
    ObservationType,
    answer_sequence,
    assignment_of,
    cut_one_batch,
    observation_type,
    register_a_visit,
    track_of,
    validate_package,
)
from tests.support.organisation_members import Member, grant_roles, sign_up_members
from tests.support.running_cores import Computer, Computers

_ANNOTATORS: Final = ("iris", "nora")
"""The two annotators who answer on computers of their own, so that three answers agree."""

_SPECIES: Final = "Tapir andino"
"""The species that every annotator names, which the journey types in the window."""

_SCIENTIFIC_NAME: Final = "Tapirus pinchaque"
_TITLE: Final = "Ríos inventados"
"""The title that the journey types in the export form."""


class _CoreJourney:
    """The computers of one core journey, and what the steps taken so far have learnt.

    The window takes the steps in the order in which ``steps`` lists them, since each one reads
    what an earlier one left. A step taken too early fails on the attribute that it misses.
    """

    def __init__(self, computers: Computers, folder: Path) -> None:
        """Start the founder's computer and write the card that the founder imports.

        Args:
            computers: The computers of the journey, none of them started yet.
            folder: The journey's own folder, which receives the card.
        """
        self._computers = computers
        self._folder = folder
        computers.start("office")
        write_card(folder)
        # Each of these is set by the step that first learns it.
        self._founder: Member
        self._survey: SurveyId
        self._annotators: Mapping[str, Member]
        self._batch: BatchId
        self._boxed: Sequence[tuple[SequenceId, TrackId]]

    @property
    def _export(self) -> Path:
        return self._folder / "export"

    def description(self) -> Mapping[str, object]:
        """Give what the window needs: the founder's computer, and the two folders it types."""
        office = self._computers["office"]
        return {
            "computers": {"office": {"origin": office.origin, "key": office.key}},
            "card": str(self._folder / "cards" / CARD),
            "export": str(self._export),
        }

    def steps(self) -> Mapping[str, Callable[[], None]]:
        """Give each step of the core journey that the window does not take, by its name."""
        return {
            "register-the-fieldwork": self.register_the_fieldwork,
            "sign-up-the-annotators": self.sign_up_the_annotators,
            "box-the-founders-batch": self.box_the_founders_batch,
            "answer-for-the-others": self.answer_for_the_others,
            "cut-review-batch": self.cut_review_batch,
            "check-export": self.check_export,
        }

    def register_the_fieldwork(self) -> None:
        """Register what the import needs, and give the founder the journey's other two roles.

        The founder, who founded the organisation as its coordinator, becomes an annotator and an
        expert too, so that one window walks the whole journey.
        """
        office = self._computers["office"]
        self._founder = Member(office, _signed_in(office).person)
        # A notary stamps to the second, and a record stamped in the second of the founding
        # arrives before the founder's role begins (D-1091).
        _wait_for_the_next_second()
        _add_the_species(self._founder)
        self._survey = register_a_visit(self._founder)
        grant_roles(
            self._founder,
            self._founder.person,
            (enumerations.Role.ANNOTATOR, enumerations.Role.EXPERT),
        )
        self._founder.synchronise()

    def sign_up_the_annotators(self) -> None:
        """Upload the imported photos, then sign up each other annotator (UC-44, UC-36).

        A batch reaches another computer only once the shared folder holds its photos (D-227).
        The upload follows an exchange, so this step runs one and waits for the upload.
        """
        self._founder.synchronise()
        self._founder.computer.finished_work(
            self._founder.person, awaited=enumerations.TaskKind.UPLOAD
        )
        self._annotators = sign_up_members(
            self._computers,
            self._founder,
            self._folder,
            dict.fromkeys(_ANNOTATORS, enumerations.Role.ANNOTATOR),
            organisation=_signed_in(self._founder).organisation_name,
        )

    def box_the_founders_batch(self) -> None:
        """Let another annotator take the founder's batch and draw its boxes (UC-02 V1).

        A label always belongs to a box. The journeys of the annotation screen test the drawing
        tools, and no detector runs here, so the first of the other annotators draws the boxes
        before the founder answers in the window.
        """
        # The founder took the batch in the window, and the take counts once a notary stamps its
        # file (D-372).
        self._founder.synchronise()
        held = self._founder.call(
            "get_open_assignment",
            holder=self._founder.person,
            kind=enumerations.AssignmentKind.ANNOTATION,
        )
        assert isinstance(held, dtos.AssignmentSummary)
        self._batch = held.batch
        boxer = self._annotators[_ANNOTATORS[0]]
        self._boxed = _box(boxer, _take(boxer, self._batch))
        boxer.synchronise()
        self._founder.synchronise()

    def answer_for_the_others(self) -> None:
        """Let the two other annotators answer the founder's batch, and one of them the next.

        With the founder's answers, three people agree on each field of the first batch, so the
        consensus rule makes them Final (TC-12). In the other batch, one annotator flags the
        observation type of the first sequence, which the review then takes (UC-02 V2).
        """
        first, second = (self._annotators[name] for name in _ANNOTATORS)
        observation = observation_type(self._founder)
        species = _species_field(self._founder)
        same = (observation.chosen(ANIMAL), species.chosen(_SPECIES))
        assignment = assignment_of(first, enumerations.AssignmentKind.ANNOTATION)
        for sequence, track in self._boxed:
            answer_sequence(first, assignment, sequence, track, *same)
        _end_batch(first)
        assignment = _take(second, self._batch)
        while (shown := _next_sequence(second, assignment)) is not None:
            sequence, view = shown
            answer_sequence(second, assignment, sequence, track_of(second, sequence, view), *same)
        _end_batch(second)
        first.synchronise()
        offers = first.call(
            "list_offered_batches", annotator=first.person, filter=enumerations.BatchFilter.ALL
        )
        assert isinstance(offers, list)
        (other,) = (offer.batch for offer in offers if offer.batch != self._batch)
        assignment = _take(first, other)
        flagged = (observation.unsure(), species.chosen(_SPECIES))
        for place, (sequence, track) in enumerate(_box(first, assignment)):
            answer_sequence(first, assignment, sequence, track, *(same if place else flagged))
        _end_batch(first)

    def cut_review_batch(self) -> None:
        """Receive the answers, then cut the flagged field into a review batch (UC-06 V5)."""
        self._founder.synchronise()
        cut_one_batch(
            self._founder,
            self._survey,
            observation_type(self._founder),
            enumerations.BatchKind.REVIEW,
        )
        self._founder.synchronise()

    def check_export(self) -> None:
        """Validate the package that the window exported, and read its species (QA-7).

        The export holds Final fields only, so each species that it names proves that the
        consensus rule made a field Final: one for each sequence of the first batch.
        """
        self._founder.computer.finished_work(self._founder.person)
        (descriptor,) = self._export.rglob("datapackage.json")
        observations = validate_package(descriptor.parent, title=_TITLE)
        named = [row["scientificName"] for row in observations]
        assert named == [_SCIENTIFIC_NAME, _SCIENTIFIC_NAME], named


def _signed_in(computer: Computer | Member) -> dtos.SignedInPerson:
    """Read who is signed in on a computer, and the organisation that they belong to."""
    person = computer.call("get_signed_in_person")
    assert isinstance(person, dtos.SignedInPerson)
    return person


def _wait_for_the_next_second() -> None:
    """Wait until the clock shows another second than now."""
    now = int(time.time())
    while int(time.time()) == now:
        time.sleep(0.05)


def _add_the_species(founder: Member) -> None:
    """Add the species that the annotators name to the organisation's list (UC-43 V2.1)."""
    founder.call(
        "add_field_values",
        member=founder.person,
        field=_species_field(founder).field,
        table=dtos.ValueTable(
            column_names=("Nombre", "Nombre científico"),
            rows=(dtos.ValueRow(cells=(_SPECIES, _SCIENTIFIC_NAME)),),
        ),
    )


def _species_field(founder: Member) -> ObservationType:
    """Read the default field «Especie», with its values by each species' common name."""
    page = founder.call("get_observation_field_by_name", member=founder.person, name="Especie")
    assert isinstance(page, dtos.ObservationFieldView)
    return ObservationType(page.field, {each.name: str(each.value) for each in page.values})


def _take(annotator: Member, batch: BatchId) -> AssignmentId:
    """Receive the offers, take one batch and send the take, which then counts (UC-01, D-372)."""
    annotator.synchronise()
    annotator.call("take_batch", holder=annotator.person, batch=batch)
    annotator.synchronise()
    return assignment_of(annotator, enumerations.AssignmentKind.ANNOTATION)


def _next_sequence(
    annotator: Member, assignment: AssignmentId
) -> tuple[SequenceId, dtos.SequenceToAnswer] | None:
    """Give the sequence that a taken batch shows next, or None when none is left."""
    shown = annotator.call("get_next_sequence", annotator=annotator.person, assignment=assignment)
    if not isinstance(shown, dtos.SequenceToAnswer) or shown.sequence is None:
        return None
    return shown.sequence, shown


def _box(annotator: Member, assignment: AssignmentId) -> Sequence[tuple[SequenceId, TrackId]]:
    """Draw one box on each sequence of a taken batch, and give each with its new animal.

    A box answers the observation type for the person who draws it, so the core then shows the
    next sequence without a box (UC-02 V1).
    """
    boxed = []
    while (shown := _next_sequence(annotator, assignment)) is not None:
        sequence, view = shown
        boxed.append((sequence, track_of(annotator, sequence, view)))
    return boxed


def _end_batch(annotator: Member) -> None:
    """End the batch that an annotator has answered, and send the answers (UC-02 V12)."""
    annotator.call(
        "end_batch",
        holder=annotator.person,
        assignment=assignment_of(annotator, enumerations.AssignmentKind.ANNOTATION),
    )
    annotator.synchronise()


def main(arguments: Sequence[str]) -> int:
    """Run the computers of the core journey, as ``run_journey`` does.

    Args:
        arguments: The program's name and the journey's folder.

    Returns:
        The program's exit status.
    """
    return run_journey(arguments, "tests.support.core_journey_world", _CoreJourney)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
