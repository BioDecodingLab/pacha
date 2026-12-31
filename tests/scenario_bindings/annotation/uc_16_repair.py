"""The steps of UC-16 E1 and E10, where a photo of a sequence is damaged or out of use.

A photo does not open in E1, and in E10 a coordinator sent it to «Papelera». Each flow crosses
Annotation, Media and the Desktop shell. Media's real world runs beside the review world under the
same identifiers (tests/support/media_beside.py): the window's calls ``get_medium`` and
``send_sequence_to_repair`` reach Media's service, each record that Media writes reaches
Annotation's bus and the coordinator's shell, and Media keeps the expert's unsaved work in
Annotation's own tables, where the review reads it back (D-1056, RP5 in docs/design/media.md).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.annotation.local_work import LocalWorkTables
from pacha.shared_kernel.dtos import (
    BoxSummary,
    MediaFile,
    MediaSelection,
    SequenceUnderReview,
    TrackEdit,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    BoxOrigin,
    FileState,
    LostMediumSequenceDecision,
    NoticeKind,
    Role,
    TrackKind,
)
from tests.acceptance.steps.scenario import Step
from tests.support.consensus import land_waiting
from tests.support.desktop_shell import person_named
from tests.support.media_beside import FIRST, SECOND, MediaBeside
from tests.support.media_world import burst, local
from tests.support.review_queries import ReviewQueue

if TYPE_CHECKING:
    from collections.abc import Callable

    from pacha.shared_kernel.identifiers import PersonId
    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

FLOWS: Final = frozenset({"E1", "E10"})
"""The flows of UC-16 that this module's steps run."""
GRETA: Final = person_named("Greta")
"""The coordinator whom the repair tells, an invented person."""
_THIRD: Final = "IMG_0003.JPG"
"""The photo with the ranger's face, the last of the three of its sequence in E10."""
_ROW_ONE: Final = "Greta restores photo 2 while Olga's batch is open"
_ROW_TWO: Final = "Greta does not restore photo 2 before Olga ends her batch"


@dataclass(frozen=True, slots=True)
class _Returned:
    """What Olga met when the sequence came back to her, before she answered it.

    Attributes:
        shown_before: The field that PACHA showed her while another one was left.
        shown: The field that PACHA showed her after she had answered every other one.
        work: The work of hers that waited beside it.
    """

    shown_before: SequenceUnderReview | None
    shown: SequenceUnderReview | None
    work: UnsavedWork | None


class RepairSteps:
    """Performs the steps of UC-16 E1 and E10 over the world of one scenario."""

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the world whose review batch the steps work on.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self.beside: MediaBeside | None = None
        self.work: UnsavedWork | None = None
        self.next_expert: PersonId | None = None
        self.shown: MediaFile | None = None
        self.returned: _Returned | None = None

    @property
    def _beside(self) -> MediaBeside:
        if self.beside is None:
            message = "the Given step opens Media before any other step"
            raise AssertionError(message)
        return self.beside

    # --- Given

    def given(self, step: Step, folder: Path) -> bool:
        """Arrange the Given step of E1 or of E10.

        Args:
            step: The step.
            folder: The scenario's folder, which holds Media's world beside the review world.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow not in FLOWS:
            return False
        if step.text == "Olga, an expert, has moved a box on photo 1 of a sequence from CAM07":
            self._open_the_batch(folder, files=None)
            return True
        if step.text == (
            "Greta, a coordinator, sent photo 3 of a sequence from CAM07 to «Papelera» because it"
            " shows a ranger's face"
        ):
            self._open_the_batch(folder, files=burst(local(2025, 10, 5, 10, 0), [2, 2]))
            self._send_to_the_bin()
            return True
        return False

    def _open_the_batch(self, folder: Path, *, files: dict[str, bytes] | None) -> None:
        """Let Olga take a batch of a card that Media imported, with a box moved on photo 1."""
        world = self._world
        stack = world.stack
        assert stack is not None, "the world opens an exit stack for the flows that cross Media"
        self.beside = MediaBeside.open(world.world, folder, stack, files=files, coordinator=GRETA)
        beside = self.beside
        photos = (beside.medium_of(FIRST), beside.medium_of(SECOND))
        queue = ReviewQueue.take(
            world.world, doubts=2, held=(beside.sequence_of(FIRST),), media=photos
        )
        world.queue = queue
        scene = queue.scene
        world.world.people.names[scene.expert] = "Olga"
        beside.media.people.give(scene.expert, Role.EXPERT)
        beside.media.people.give(GRETA, Role.COORDINATOR)
        box = BoxSummary(
            media=photos[0],
            bbox_x=0.2,
            bbox_y=0.3,
            bbox_width=0.2,
            bbox_height=0.2,
            origin=BoxOrigin.PLACED_BY_PERSON,
        )
        edit = TrackEdit(track=scene.track, kind=TrackKind.ANIMAL, boxes=(box,))
        self.work = UnsavedWork(tracks=(edit,), track_answers=(), chosen_value=None)

    def _send_to_the_bin(self) -> None:
        beside = self._beside
        photo = MediaSelection(
            media=frozenset({beside.medium_of(_THIRD)}), card=None, deployment=None
        )
        beside.media.service.change_file_state(
            GRETA, photo, FileState.IN_THE_RECYCLE_BIN, "muestra la cara de una guardaparque"
        )
        beside.media.shell.later()
        beside.carry()

    # --- When

    def when(self, step: Step) -> bool:
        """Carry out a When step of E1 or of E10.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow not in FLOWS:
            return False
        acts: dict[str, Callable[[], None]] = {
            "photo 2 does not open for Olga, even after PACHA fetches it again from the cloud"
            " store": self._photo_will_not_open,
            _ROW_ONE: self._restore,
            _ROW_TWO: self._end_the_batch_unrepaired,
            "Olga, an expert, opens that sequence in her review batch": self._meet_the_mark,
            "Greta chooses, while Olga's batch is open, to have the sequence answered from its two"
            " remaining photos, marked incomplete": self._answer_from_the_rest,
        }
        if step.text not in acts:
            return False
        acts[step.text]()
        return True

    def _photo_will_not_open(self) -> None:
        # Fetching photo 2 again does not help, so the window sends the sequence to repair with
        # the box that she moved (UC-16 E1.1, E1.2).
        beside = self._beside
        scene = self._world.queue_now.scene
        beside.break_photo(SECOND)
        file = beside.media.service.get_medium(scene.expert, beside.medium_of(SECOND))
        if not file.opens:
            beside.media.service.send_sequence_to_repair(scene.expert, scene.sequence, self.work)
            beside.carry()

    def _meet_the_mark(self) -> None:
        # The window asks for the field that waits first, which lies in that sequence. It shows the
        # mark, since Media gives no file, and sends the sequence to repair with the box that she
        # moved (UC-16 E10.1, E10.2).
        beside = self._beside
        scene = self._world.queue_now.scene
        opened = self._world.next_field()
        assert opened is not None, "her batch holds the sequence"
        assert opened.sequence == scene.sequence, "the sequence waits first in her batch"
        self.shown = beside.media.service.get_medium(scene.expert, beside.medium_of(_THIRD))
        if not self.shown.opens:
            beside.media.service.send_sequence_to_repair(scene.expert, scene.sequence, self.work)
            beside.media.shell.later()
            beside.carry()

    def _answer_from_the_rest(self) -> None:
        beside = self._beside
        beside.media.service.mark_medium_lost(
            GRETA,
            beside.medium_of(_THIRD),
            "muestra la cara de una guardaparque",
            LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA,
        )
        beside.media.shell.later()
        beside.carry()
        self._answer_what_is_left()

    def _answer_what_is_left(self) -> None:
        # Olga goes on with her open batch: PACHA shows her the other field first, she answers it,
        # meets the sequence again and answers it too. The Then steps read what she met and what
        # her answer carries.
        queue = self._world.queue_now
        scene = queue.scene
        shown_before = self._world.next_field()
        queue.answer(row=scene.fields[1])
        self.returned = _Returned(shown_before, self._world.next_field(), self._kept())
        queue.answer(row=scene.fields[0])

    def _restore(self) -> None:
        self._beside.restore()

    def _end_the_batch_unrepaired(self) -> None:
        # Olga answers the other field and ends her batch while the photo stays broken. Greta then
        # restores the photo, and a second expert takes the batch, as whoever reviews it next does
        # (UC-16 E1.2, D-788).
        queue = self._world.queue_now
        scene = queue.scene
        queue.answer(row=scene.fields[1])
        self._world.world.service.end_batch(scene.expert, scene.assignment)
        self._beside.restore()
        self.next_expert = scene.another_expert()
        self._world.world.service.take_batch(self.next_expert, scene.offer.batch)
        land_waiting(self._world.world)

    # --- Then

    def then(self, step: Step) -> bool | None:
        """Read a Then step of E1 or of E10.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        if step.flow not in FLOWS:
            return None
        reads: dict[str, Callable[[], bool]] = {
            "PACHA sets the sequence aside with Olga's box kept on her computer": self._set_aside,
            "PACHA tells Greta, the coordinator, to restore the file from the verified backup": (
                self._greta_is_told
            ),
            "PACHA shows Olga the next doubtful field": self._next_field,
            "the sequence no longer counts among those left for Olga": self._not_counted,
            "the sequence comes back at the end of Olga's batch with her box": self._comes_back,
            "Olga ends her batch without the sequence, and once repaired the sequence goes to the"
            " next expert who reviews it": self._left_for_the_next_expert,
            "Olga sees a mark in place of photo 3, never the photo": self._mark_shown,
            "PACHA fetches nothing again and asks for no restore from the backup": (
                self._nothing_fetched
            ),
            "PACHA sets the sequence aside in repair, with Olga's work kept": self._kept_in_repair,
            "PACHA tells Greta and shows Olga the next doubtful field": self._told_and_next,
            "the sequence comes back at the end of Olga's batch with her work": self._came_back,
            "Olga's answer carries the mark incomplete": self._answer_is_incomplete,
            "photo 3 stays in «Papelera», hidden from Olga": self._stays_hidden,
        }
        read = reads.get(step.text)
        return None if read is None else read()

    def _kept(self) -> UnsavedWork | None:
        scene = self._world.queue_now.scene
        tables = LocalWorkTables(self._world.world.own)
        return tables.open_work(scene.assignment).fields.get(scene.field)

    def _in_repair(self) -> bool:
        scene = self._world.queue_now.scene
        rows = self._world.world.rows(
            "SELECT in_repair FROM sequence_repair WHERE sequence = ?", str(scene.sequence)
        )
        return rows == [(1,)]

    def _set_aside(self) -> bool:
        beside = self._beside
        unreadable = beside.scene.row(SECOND).file_state == FileState.UNREADABLE.value
        return unreadable and self._in_repair() and self._kept() == self.work

    def _greta_is_told(self) -> bool:
        told = [n for n in self._beside.notices() if n.kind is NoticeKind.MEDIUM_MISSING_OR_ALTERED]
        return len(told) == 1

    def _mark_shown(self) -> bool:
        return self.shown is not None and self.shown.content is None and not self.shown.opens

    def _nothing_fetched(self) -> bool:
        # A restore would make the file available, and the repair keeps the state that Greta gave.
        kept = self._beside.scene.row(_THIRD).file_state == FileState.IN_THE_RECYCLE_BIN.value
        return kept and not self._beside.media.cloud.fetched

    def _kept_in_repair(self) -> bool:
        return self._in_repair() and self._kept() == self.work

    def _told_and_next(self) -> bool:
        return self._greta_is_told() and self._next_field()

    def _answer_is_incomplete(self) -> bool:
        # Every reader of her answer finds the mark on the sequence that it answers (D-302, UC-14
        # E13.2).
        scene = self._world.queue_now.scene
        answered = self._world.world.rows(
            "SELECT answer.id FROM answer JOIN observation ON observation.id = answer.id"
            " WHERE answer.classified_by = ? AND observation.field_of_a_sequence = ?",
            str(scene.expert),
            str(scene.fields[0]),
        )
        return len(answered) == 1 and bool(self._beside.scene.sequence_of(_THIRD).incomplete)

    def _stays_hidden(self) -> bool:
        beside = self._beside
        expert = self._world.queue_now.scene.expert
        shown = beside.media.service.get_medium(expert, beside.medium_of(_THIRD))
        return self._nothing_fetched() and shown.content is None

    def _next_shown(self) -> SequenceUnderReview | None:
        return self._world.next_field()

    def _next_field(self) -> bool:
        shown = self._next_shown()
        scene = self._world.queue_now.scene
        return shown is not None and shown.sequence == scene.offer.sequences[1]

    def _not_counted(self) -> bool:
        shown = self._next_shown()
        scene = self._world.queue_now.scene
        return shown is not None and scene.sequence not in shown.sequences_left

    def _comes_back(self) -> bool:
        # The walk answers each field that she meets, which the next read leaves out, and puts the
        # queue back afterwards. The sequence that was in repair is the last one that comes, and
        # her box waits beside it (UC-16 E1.2).
        scene = self._world.queue_now.scene
        last: SequenceUnderReview | None = None
        resolved: list[str] = []
        while (shown := self._next_shown()) is not None:
            last = shown
            rows = self._world.world.rows(
                "SELECT id FROM review_queue_entry WHERE waiting = 1 AND field_of_a_sequence IN"
                " (SELECT id FROM field_of_a_sequence WHERE sequence = ?)",
                str(shown.sequence),
            )
            resolved.extend(str(row[0]) for row in rows)
            self._world.set_waiting(resolved, waiting=0)
        self._world.set_waiting(resolved, waiting=1)
        return last is not None and last.sequence == scene.sequence and self._kept() == self.work

    def _came_back(self) -> bool:
        returned = self.returned
        assert returned is not None, "the When step lets Olga go on with her batch"
        scene = self._world.queue_now.scene
        met = [
            None if shown is None else shown.sequence
            for shown in (returned.shown_before, returned.shown)
        ]
        # The sequence waited first in her batch before the repair, so its place behind the other
        # one shows that it came back at the end (UC-16 E1.2).
        return met == [scene.offer.sequences[1], scene.sequence] and returned.work == self.work

    def _left_for_the_next_expert(self) -> bool:
        queue = self._world.queue_now
        scene = queue.scene
        world = self._world.world
        assert self.next_expert is not None, "the When step of the second row takes the batch"
        (state,) = world.rows("SELECT state FROM assignment WHERE id = ?", str(scene.assignment))
        answered = world.rows("SELECT id FROM answer WHERE classified_by = ?", str(scene.expert))
        # The next expert's fields hold the repaired sequence again: it is the one shown or one of
        # those left, whichever the leads of the two fields put first.
        shown = world.service.get_next_doubtful_field(
            self.next_expert, None, local_media_only=False
        )
        return (
            state[0] == AssignmentState.COMPLETE.value
            and len(answered) == 1
            and not self._in_repair()
            and shown is not None
            and scene.sequence in {shown.sequence, *shown.sequences_left}
        )
