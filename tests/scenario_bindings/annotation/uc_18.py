"""The scenario binding of UC-18, Correct a final record, for the flow whose operations have bodies.

Flow E1 asks where an expert's answer on a field that is not Final belongs: a field that waits in
the review queue points to a review batch, and a field that nobody answered points to Annotate
sequence. Both steps call ``get_answer_place`` and change nothing. Flow E4 reads the photos that the
expert's computer lacks and fetches them again, and its steps live in ``uc_18_media``. Every other
flow reports pending, with its reason, until the task that builds its operations binds its steps.
"""

import re
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.shared_kernel.enumerations import AnswerPlace
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.scenario_bindings.annotation.uc_18_media import MissingMediaFlow
from tests.support.annotation import PartitionWorld
from tests.support.media_world import MediaWorld
from tests.support.review_queries import ReviewQueue
from tests.support.scenario_worlds import digest_of, unknown_step

_MINE: Final = frozenset({"E1"})
"""The flows whose steps this binding performs; binding another flow's steps adds it here."""
_WAITING: Final = {
    "main": (
        "showing the sequence after the correction calls get_sequence_listing, which has no body"
        " yet (task Q-A12, #206)"
    ),
}
_STEPS_WAIT: Final = "its steps wait for the task that builds the rest of UC-18's operations"
_SEX_WAITS: Final = re.compile(
    r"two answers disagree on the sex of a puma from the station \"ST07\", so the sex waits in"
    r" the review queue"
)
_NOBODY_ANSWERED: Final = "nobody has answered the puma's behaviour"
# The background gives the weights of the default rule, which the founding writes (D-1098), so
# these steps arrange nothing.
_BACKGROUND: Final = (
    "an expert's answer weighs 3.48 points",
    (
        "the consensus rule asks a lead of 2.94 points for a field of an ordinary species and 4.18"
        " for a field of a sensitive species"
    ),
    "the tapir and the Andean bear are sensitive species",
)
_ASKS: Final = re.compile(r'(?:the expert )?"Greta" asks to correct the (?P<field>sex|behaviour)')
_PLACES: Final = {
    "PACHA says the answer belongs in a review batch": AnswerPlace.REVIEW_BATCH,
    "PACHA says the answer belongs in Annotate sequence": AnswerPlace.ANNOTATE_SEQUENCE,
}


@dataclass
class CorrectionWorld:
    """An expert's review batch whose first field waits in the queue and whose second does not.

    Attributes:
        queue: The review queue of tests/support/review_queries.py; its first field is the sex.
        asked: The field whose place Greta asked, once she asked.
        before: The digest of the module's file when she asked.
        open_media: Opens Media's world for flow E4, in a folder of the scenario's own.
        missing: The steps of flow E4, once one of them ran.
    """

    queue: ReviewQueue
    asked: FieldOfASequenceId | None = None
    before: bytes = b""
    open_media: Callable[[], MediaWorld] | None = None
    missing: MissingMediaFlow | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with the review batch, and close its files at the end of the block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with ExitStack() as stack, PartitionWorld.open(folder / "annotation") as world:

            def open_media() -> MediaWorld:
                return stack.enter_context(MediaWorld.open(folder / "media"))

            yield cls(ReviewQueue.take(world), open_media=open_media)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.queue.world

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        if step.text in _BACKGROUND:
            return
        if step.flow == "E4" and self._missing().run(Keyword.GIVEN, step):
            return
        _refuse_other_flows(step)
        if _SEX_WAITS.fullmatch(step.text):
            return  # The first field waits in the review queue, as the review queue's scene has it.
        if step.text == _NOBODY_ANSWERED:
            # The second field leaves the queue: nobody answered it, so no expert awaits it.
            with self.world.own.transaction() as connection:
                connection.execute(
                    "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?",
                    (str(self.queue.scene.fields[1]),),
                )
            return
        self._unknown(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        if step.flow == "E4" and self._missing().run(Keyword.WHEN, step):
            return
        _refuse_other_flows(step)
        if (asks := _ASKS.fullmatch(step.text)) is None:
            self._unknown(step)
        fields = self.queue.scene.fields
        self.asked = fields[0] if asks["field"] == "sex" else fields[1]
        self.before = self.snapshot()
        self._place()

    def _place(self) -> AnswerPlace:
        assert self.asked is not None
        return self.world.service.get_answer_place(self.queue.scene.expert, self.asked)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        if step.flow == "E4" and self._missing().run(Keyword.THEN, step):
            return True
        _refuse_other_flows(step)
        if step.text in _PLACES:
            return self._place() is _PLACES[step.text]
        if step.text == "PACHA changes nothing":
            self._place()
            return self.snapshot() == self.before
        return self._unknown(step)

    def _missing(self) -> MissingMediaFlow:
        if self.missing is None:
            assert self.open_media is not None, "the world was opened with Media's opener"
            scene = self.queue.scene
            self.missing = MissingMediaFlow(scene.expert, scene.fields[0], self.open_media)
        return self.missing

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept, and Media's once opened."""
        media = b"" if self.missing is None else self.missing.snapshot()
        return digest_of(self.world) + media

    def _unknown(self, step: Step) -> NoReturn:
        unknown_step("UC-18", step)


def _refuse_other_flows(step: Step) -> None:
    """Report a flow pending, with its reason, unless this binding performs its steps.

    Raises:
        pytest.skip.Exception: The flow is not one of this binding's.
    """
    if step.flow not in _MINE:
        pytest.skip(f"{PENDING} UC-18 flow {step.flow}: {_WAITING.get(step.flow, _STEPS_WAIT)}")


open_world = CorrectionWorld.open
__all__ = ["CorrectionWorld", "open_world"]
