"""The world of the main flow of UC-05, in which an annotator hands back a batch for lack of time.

The world wires the real service over a file of its own: an annotator takes a batch through the
commands, and the scene seeds the answers that the commands of UC-02 will record. The window's
open sequence and the sequences that she set aside come from the work store that the module
wires (``WindowWork``), since only the window knows them (D-1050).
"""

import hashlib
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NoReturn, Self

from pacha.shared_kernel.dtos import ClosingView, HandBackPreview, HandBackResult
from pacha.shared_kernel.enumerations import AssignmentState, HandBackReason
from pacha.shared_kernel.files import database_digest
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.assignment_acts import AssignmentActScene
from tests.support.window_work import WindowWork

_HOLDS: Final = re.compile(r'annotator "(?P<who>\w+)" holds batch "(?P<code>[\w-]+)"')
_ANSWERS: Final = re.compile(
    r"(?P<who>\w+) has (?P<done>\d+) answers in the batch, sequence (?P<open>\d+) open, and"
    r" sequences (?P<first>\d+) and (?P<second>\d+) set aside"
)
_ASKS: Final = re.compile(r"(?P<who>\w+) asks to hand back the batch")
_GIVES: Final = re.compile(r'(?P<who>\w+) gives the reason "no time" and confirms')
_ANSWERED: Final = re.compile(r"PACHA shows that the (?P<done>\d+) answers stay and count")
_NOT_COUNTED: Final = re.compile(
    r"PACHA shows that the work on sequence (?P<open>\d+) and on sequences (?P<first>\d+) and"
    r" (?P<second>\d+) will not count"
)
_CLOSED: Final = re.compile(
    r"the assignment of (?P<who>\w+) closes as Handed back, with that reason"
)
_UNCHANGED: Final = re.compile(r"the (?P<done>\d+) answers of (?P<who>\w+) do not change")
_ANOTHER: Final = re.compile(
    r"(?P<who>\w+) asks to hand back the batch, chooses another reason and writes no note"
)
_NOTE: Final = re.compile(r'(?P<who>\w+) writes the note "(?P<note>[^"]+)" and confirms')
_NEEDS_NOTE: Final = (
    "PACHA says that another reason needs its note and does not hand the batch back"
)
_NOTHING: Final = (
    "an organisation with the default consensus rule",
    'coordinator "Alma" is identified',
    "nobody else has answered the batch",
)
SPACE: Final = 7_340_032
"""The bytes of the batch's media that this computer holds before the hand-back."""


@dataclass
class HandBackMain:  # pylint: disable=too-many-instance-attributes  # One world of the flow.
    """A world with an annotator who holds a batch of 34 sequences.

    Attributes:
        scene: The annotator, her assignment and the records landed.
        preview: What the last preview showed, or None.
        result: What the last result showed, or None.
        closing: How the assignment closed, or None.
        written: How many records the outbox held when the hand-back began.
        refusal: The refusal of the last hand-back that the world tried, or None.
    """

    scene: AssignmentActScene
    preview: HandBackPreview | None = None
    result: HandBackResult | None = None
    closing: ClosingView | None = None
    written: int = 0
    refusal: ValueError | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(AssignmentActScene.open(world, sequences=34, answered=False))

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        text = step.text
        if text in _NOTHING:
            return
        if (holds := _HOLDS.fullmatch(text)) is not None:
            self.world.people.names[self.scene.holder] = holds["who"]
            with self.world.own.transaction() as connection:
                connection.execute("UPDATE batch SET code = ?", (holds["code"],))
            self.world.media.local[self.scene.act.offer.batch] = SPACE
        elif (answers := _ANSWERS.fullmatch(text)) is not None:
            self.answer_and_set_aside(
                int(answers["open"]) - 1, int(answers["first"]) - 1, int(answers["second"]) - 1
            )
        else:
            self._unknown(step)

    def answer_and_set_aside(self, window: int, *aside: int) -> None:
        """Seed an answer on every sequence but the open one and those that she set aside.

        Args:
            window: The place of the sequence open in her window, from 0.
            *aside: The places of the sequences that she set aside, from 0.
        """
        sequences = self.scene.act.offer.sequences
        for place, sequence in enumerate(sequences):
            if place not in {window, *aside}:
                self.scene.act.scene.seed_answer(
                    self.scene.holder,
                    sequence,
                    self.scene.listed,
                    assignment=self.scene.assignment,
                    waits=True,
                )
        work = WindowWork(open_sequence=sequences[window])
        work.set_aside(self.scene.holder, *(sequences[place] for place in aside))
        self.world.work = work
        self.world.service = self.world.wired(self.world.media)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        service, holder, assignment = self.world.service, self.scene.holder, self.scene.assignment
        if _ASKS.fullmatch(step.text) is not None:
            self.ask()
        elif _ANOTHER.fullmatch(step.text) is not None:
            self.preview = service.get_hand_back_preview(holder, assignment)
            self.written = len(self.world.outbox.appended)
            try:
                service.hand_back_assignment(
                    holder, assignment, HandBackReason.ANOTHER_REASON, None
                )
            except ValueError as refusal:
                self.refusal = refusal
        elif (noted := _NOTE.fullmatch(step.text)) is not None:
            service.hand_back_assignment(
                holder, assignment, HandBackReason.ANOTHER_REASON, noted["note"]
            )
            self.scene.act.land()
        elif _GIVES.fullmatch(step.text) is not None:
            self.hand_back()
        else:
            self._unknown(step)

    def ask(self) -> None:
        """Let her ask to hand back the batch, which shows her the preview."""
        self.preview = self.world.service.get_hand_back_preview(
            self.scene.holder, self.scene.assignment
        )

    def hand_back(self) -> None:
        """Let her hand the batch back for lack of time, and land her record."""
        self.written = len(self.world.outbox.appended)
        self.world.service.hand_back_assignment(
            self.scene.holder, self.scene.assignment, HandBackReason.NO_TIME, None
        )
        self.scene.act.land()

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        checks: list[tuple[re.Pattern[str], Callable[[re.Match[str]], bool]]] = [
            (_ANSWERED, lambda m: self._preview().answered == int(m["done"])),
            (_NOT_COUNTED, self._work_does_not_count),
            (_CLOSED, lambda _: self.closed_as_handed_back()),
            (_UNCHANGED, lambda m: self._answers_kept(int(m["done"]))),
        ]
        for pattern, check in checks:
            if (found := pattern.fullmatch(step.text)) is not None:
                return check(found)
        return self._other(step)

    def _other(self, step: Step) -> bool:
        text = step.text
        exact: dict[str, Callable[[], bool]] = {
            _NEEDS_NOTE: lambda: (
                self.refusal is not None and len(self.world.outbox.appended) == self.written
            ),
            "PACHA tells nobody": lambda: len(self.world.outbox.appended) == self.written + 1,
        }
        if text in exact:
            return exact[text]()
        started: dict[str, Callable[[], bool]] = {
            "PACHA warns that answers still waiting in the outbox": (
                lambda: self._preview().outbox_warning
            ),
            "PACHA shows the reasons": self._reasons_offered,
            "the batch is back on offer": lambda: self._result().batch_on_offer,
            "the media of the batch leave the computer": (
                lambda: self._result().space_freed == SPACE
            ),
            "the assignment of Nora closes as Handed back with that reason and note": (
                self._handed_back_with_note
            ),
        }
        for start, check in started.items():
            if text.startswith(start):
                return check()
        return self._unknown(step)

    def _reasons_offered(self) -> bool:
        offered = set(HandBackReason) - {HandBackReason.HER_TIME_RAN_OUT}
        return set(self._preview().reasons) == offered and len(offered) == 6

    def _preview(self) -> HandBackPreview:
        assert self.preview is not None, "the preview comes before the hand-back"
        return self.preview

    def _result(self) -> HandBackResult:
        return self.world.service.get_hand_back_result(self.scene.holder, self.scene.assignment)

    def _work_does_not_count(self, shown: re.Match[str]) -> bool:
        sequences = self.scene.act.offer.sequences
        preview = self._preview()
        return preview.open_sequence == sequences[int(shown["open"]) - 1] and preview.set_aside == (
            sequences[int(shown["first"]) - 1],
            sequences[int(shown["second"]) - 1],
        )

    def closed_as_handed_back(self) -> bool:
        """Tell whether the hand-back closed her assignment with the reason she gave."""
        result = self._result()
        closing = self.world.service.get_assignment_closing(
            self.scene.holder, self.scene.assignment
        )
        return result.state is AssignmentState.HANDED_BACK and closing.reason == "no time"

    def _handed_back_with_note(self) -> bool:
        stored = self.world.rows("SELECT reason, note FROM hand_back")
        return self._result().state is AssignmentState.HANDED_BACK and stored == [
            (HandBackReason.ANOTHER_REASON.value, "my computer is being repaired")
        ]

    def _answers_kept(self, count: int) -> bool:
        counted = self.world.rows(
            "SELECT COUNT(*) FROM answer WHERE assignment = ? AND counted = 1",
            str(self.scene.assignment),
        )
        return self._result().answers_kept == count and counted == [(count,)]

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        kept = (database_digest(self.world.own.connection), len(self.world.outbox.appended))
        return hashlib.sha256(repr(kept).encode()).digest()

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-05 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)
