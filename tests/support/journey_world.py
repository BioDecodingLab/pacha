"""The computers of the window's main journey, and the steps that no screen takes yet (D-1071).

The end-to-end journey of the window runs ``python -m tests.support.journey_world <folder>``. The
program starts one core for each computer over one shared drive, and prints one line of JSON with
the address and the launch key of each computer that the window works on: the coordinator's, one
annotator's and the expert's. The journey then writes the name of a step on each line of the
standard input, and the program answers each with one line of JSON once the step is done. The
journey goes through no screen of the people, the register or the partition, so the program takes
those steps, draws the boxes and answers for the two annotators who have no window.
``tests/support/main_journey.py`` holds the steps that the integration test of the five computers
also takes, so both suites walk one path (D-1047, D-1119). ``run_journey`` serves this program and
``core_journey_world`` alike.
"""

import json
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final, Protocol

from pacha.shared_kernel import dtos, enumerations
from pacha.shared_kernel.identifiers import SequenceId
from tests.support.main_journey import (
    ANIMAL,
    ANNOTATORS,
    CARD,
    EXPERT,
    HUMAN,
    answer_sequence,
    answer_the_batch,
    assignment_of,
    card_import_request,
    check_package,
    cut_one_batch,
    observation_type,
    register_a_visit,
    take_the_batch,
    write_card,
)
from tests.support.organisation_members import (
    NOTARY_LISTINGS,
    found_organisation,
    sign_up_members,
)
from tests.support.running_cores import Computers, playing

_WINDOW_ANNOTATOR: Final = ANNOTATORS[0]
"""The annotator who answers in the window; the program answers for the two others."""

_USAGE_ERROR: Final = 2
_ARGUMENTS: Final = 2


class _Journey:
    """The computers of one journey, and what the steps taken so far have learnt."""

    def __init__(self, computers: Computers, folder: Path) -> None:
        """Found the organisation, sign up its members and register the visit of one card.

        Args:
            computers: The computers of the journey, none of them started yet.
            folder: The journey's own folder, which receives the card.
        """
        self._folder = folder
        self.founder = found_organisation(computers)
        self.members = sign_up_members(
            computers,
            self.founder,
            folder,
            dict.fromkeys(ANNOTATORS, enumerations.Role.ANNOTATOR)
            | {EXPERT: enumerations.Role.EXPERT},
        )
        self._survey = register_a_visit(self.founder)
        self._field = observation_type(self.founder)
        write_card(self._card)
        preview = self.founder.call(
            "get_card_import_preview",
            coordinator=self.founder.person,
            request=card_import_request(self.founder, self._card),
        )
        assert isinstance(preview, dtos.CardImportPreview)
        assert preview.visit is not None
        self._visit = preview.visit.visit

    @property
    def _card(self) -> Path:
        return self._folder / "cards" / CARD

    @property
    def _export(self) -> Path:
        return self._folder / "export"

    def description(self) -> Mapping[str, object]:
        """Give what the window needs: each of its computers, and the two folders it types."""
        windows = {
            "office": self.founder,
            "annotator": self.members[_WINDOW_ANNOTATOR],
            "expert": self.members[EXPERT],
        }
        return {
            "computers": {
                name: {"origin": member.computer.origin, "key": member.computer.key}
                for name, member in windows.items()
            },
            "card": str(self._card),
            "export": str(self._export),
        }

    def steps(self) -> Mapping[str, Callable[[], None]]:
        """Give each step of the main journey that the window does not take, by its name."""
        return {
            "cut-annotation-batch": self.cut_annotation_batch,
            "place-boxes": self.place_boxes,
            "send-the-annotator-records": self.send_the_annotator_records,
            "answer-for-the-others": self.answer_for_the_others,
            "send-the-expert-records": self.send_the_expert_records,
            "cut-review-batch": self.cut_review_batch,
            "check-export": self.check_export,
        }

    def cut_annotation_batch(self) -> None:
        """Exchange, wait for the upload of the imported photos, then cut and send the batch.

        The annotator's computer fetches each photo from the shared folder, so the batch reaches
        it only once that folder holds every photo (D-227, UC-06). The upload follows an
        exchange, and an import starts none, so without this one the wait would last until the
        core's own exchange, up to five minutes later.
        """
        self.founder.synchronise()
        self.founder.computer.finished_work(
            self.founder.person, awaited=enumerations.TaskKind.UPLOAD
        )
        self._cut(enumerations.BatchKind.ANNOTATION)

    def place_boxes(self) -> None:
        """Let another annotator take the batch and place a box on each sequence (UC-02 V1.2).

        A label always belongs to a box (UC-02 V1), and the window's journey walks labelling,
        while the journeys of the annotation screen draw boxes. A box also answers the
        observation type for the person who places it, so a sequence that the window's annotator
        boxed would count as answered and would not be shown to her. Another annotator of the
        batch therefore places the boxes, before she takes it.
        """
        boxer = self.members[ANNOTATORS[1]]
        take_the_batch(boxer)
        for sequence in self._sequences():
            # An annotator sees a sequence's media only in the sequence shown, so the
            # coordinator reads the medium of each one.
            media = self.founder.call(
                "list_sequence_media", member=self.founder.person, sequence=sequence
            )
            assert isinstance(media, list)
            boxer.call(
                "place_box",
                annotator=boxer.person,
                sequence=sequence,
                placement=dtos.BoxPlacement(
                    track=None,
                    frame=dtos.FrameRef(medium=media[0].medium, instant=None),
                    box=dtos.Box(bbox_x=0.2, bbox_y=0.2, bbox_width=0.3, bbox_height=0.3),
                ),
            )
        boxer.synchronise()

    def send_the_annotator_records(self) -> None:
        """Send what the annotator's window answered, as when the connection returns (UC-10).

        A person's request within a minute of the computer's last send only receives (D-583,
        D-589), and the take of the batch sent a moment before, so the window's «Sincronizar
        ahora» would keep the answers waiting.
        """
        self.members[_WINDOW_ANNOTATOR].synchronise()

    def send_the_expert_records(self) -> None:
        """Send the expert's review, for the reason of the annotator's records (D-583, D-589)."""
        self.members[EXPERT].synchronise()

    def answer_for_the_others(self) -> None:
        """Let the two other annotators answer the batch (UC-01, UC-02).

        With the window's three answers «animal», the second sequence gets one flagged
        «Unknown» and the third a split of two against one, so the rule of TC-12 makes the
        fields Final, doubtful and Open.
        """
        animal = self._field.chosen(ANIMAL)
        boxer, last = (self.members[name] for name in ANNOTATORS[1:])
        assignment = assignment_of(boxer, enumerations.AssignmentKind.ANNOTATION)
        # Her boxes answered the observation type, so no sequence waits for her, and she changes
        # the answer of each one (UC-02 V10).
        for sequence, answer in zip(
            self._sequences(), (animal, self._field.unsure(), animal), strict=True
        ):
            tracks = boxer.call("list_tracks", annotator=boxer.person, sequence=sequence)
            assert isinstance(tracks, list)
            answer_sequence(boxer, assignment, sequence, tracks[0].track, answer)
        boxer.synchronise()
        answer_the_batch(last, (animal, animal, self._field.chosen(HUMAN)))

    def cut_review_batch(self) -> None:
        """Receive the annotators' answers, then cut and send the review batch (UC-06)."""
        self.founder.synchronise()
        self._cut(enumerations.BatchKind.REVIEW)

    def check_export(self) -> None:
        """Validate the package that the window exported, and read what it holds (QA-7)."""
        self.founder.computer.finished_work(self.founder.person)
        (descriptor,) = self._export.rglob("datapackage.json")
        # The journey types this title in the window.
        check_package(descriptor.parent, title="Ríos inventados")

    def _cut(self, kind: enumerations.BatchKind) -> None:
        cut_one_batch(self.founder, self._survey, self._field, kind)
        self.founder.synchronise()

    def _sequences(self) -> list[SequenceId]:
        imported = self.founder.call(
            "get_card_import_result",
            coordinator=self.founder.person,
            card_label=CARD,
            visit=self._visit,
        )
        assert isinstance(imported, dtos.CardImportResult)
        sequences = self.founder.call(
            "list_card_sequences", coordinator=self.founder.person, card=imported.card
        )
        assert isinstance(sequences, list)
        return [summary.sequence for summary in sequences]


def _answer(line: Mapping[str, object]) -> None:
    sys.stdout.write(f"{json.dumps(line)}\n")
    sys.stdout.flush()


class WindowJourney(Protocol):
    """The computers of a journey of the window, as ``run_journey`` serves them."""

    def description(self) -> Mapping[str, object]:
        """Give the computers and folders that the window needs."""

    def steps(self) -> Mapping[str, Callable[[], None]]:
        """Give each step that the window does not take, by its name."""


def run_journey(
    arguments: Sequence[str],
    module: str,
    journey_of: Callable[[Computers, Path], WindowJourney],
) -> int:
    """Run the computers of one journey until the standard input closes.

    The first line of JSON that the program prints describes the computers. Each line of the
    input then names a step, which the program takes and answers with one more line.

    Args:
        arguments: The program's name and the journey's folder.
        module: The module that a person runs, which the usage message names.
        journey_of: Makes the journey from its computers, none of them started yet, and folder.

    Returns:
        0 once every core stopped, or 2 when the call names no folder.
    """
    if len(arguments) != _ARGUMENTS:
        sys.stderr.write(f"usage: python -m {module} <folder>\n")
        return _USAGE_ERROR
    folder = Path(arguments[1])
    folder.mkdir(parents=True, exist_ok=True)
    with playing(folder, listings=NOTARY_LISTINGS) as computers:
        journey = journey_of(computers, folder)
        steps = journey.steps()
        _answer(journey.description())
        for line in sys.stdin:
            step = line.strip()
            steps[step]()
            _answer({"done": step})
    return 0


def main(arguments: Sequence[str]) -> int:
    """Run the computers of the main journey, as ``run_journey`` does.

    Args:
        arguments: The program's name and the journey's folder.

    Returns:
        The program's exit status.
    """
    return run_journey(arguments, "tests.support.journey_world", _Journey)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
