"""The scenario binding of UC-18, Correct a final record.

Flow E1 asks where an expert's answer on a field that is not Final belongs: a field that waits in
the review queue points to a review batch, and a field that nobody answered points to Annotate
sequence. Both steps call ``get_answer_place`` and change nothing. Flow E4 reads the photos that the
expert's computer lacks and fetches them again, and its steps live in ``uc_18_media``. The other
flows correct a Final field over the scene of ``uc_18_flows``, and the main flow, V4, V5 and E7
have steps of their own beside it.
"""

import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NoReturn, Self

from pacha.shared_kernel.enumerations import AnswerPlace
from pacha.shared_kernel.identifiers import FieldOfASequenceId, OrganisationId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.annotation.uc_18_computers import Beside
from tests.scenario_bindings.annotation.uc_18_damaged import DamagedPhotoSteps
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.scenario_bindings.annotation.uc_18_main import MainFlowSteps
from tests.scenario_bindings.annotation.uc_18_media import MissingMediaFlow
from tests.scenario_bindings.annotation.uc_18_restricted import RestrictedFieldSteps
from tests.scenario_bindings.annotation.uc_18_species import SpeciesCorrectionSteps
from tests.support.annotation import PartitionWorld
from tests.support.consensus import FakeExperts
from tests.support.exchange_world import Computer, world_in
from tests.support.founding import DETAILS, PLACE, access, founding_world
from tests.support.media_beside import MediaBeside
from tests.support.media_world import MediaWorld
from tests.support.notice_audience import FakeKeptActs
from tests.support.people import founder_of
from tests.support.people_beside import PeopleBeside
from tests.support.review_queries import ReviewQueue
from tests.support.scenario_worlds import ShellBeside, digest_of, unknown_step

_SCENE_FLOWS: Final = frozenset(
    {"main", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8", "E2", "E3", "E5", "E6", "E7"}
)
"""The flows that correct a field over ``uc_18_flows``."""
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


FlowSteps = (
    CorrectionScene
    | DamagedPhotoSteps
    | MainFlowSteps
    | RestrictedFieldSteps
    | SpeciesCorrectionSteps
)


@dataclass
class CorrectionWorld:  # pylint: disable=too-many-instance-attributes  # The steps of a scenario share these parts.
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
    scene: CorrectionScene | None = None
    open_beside: Callable[[CorrectionScene], MediaBeside] | None = None
    damaged: DamagedPhotoSteps | None = None
    species: SpeciesCorrectionSteps | None = None
    main: MainFlowSteps | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with the review batch, and close its files at the end of the block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        experts = FakeExperts(organisation=OrganisationId(uuid.UUID(int=3)))
        kept = FakeKeptActs()
        with (
            ExitStack() as stack,
            PartitionWorld.open(folder / "annotation", experts=experts) as world,
            ShellBeside.beside(world, folder / "shell", kept=kept) as shell,
        ):

            def open_media() -> MediaWorld:
                return stack.enter_context(MediaWorld.open(folder / "media"))

            def open_computer() -> PeopleBeside:
                (folder / "sync").mkdir()
                sync = stack.enter_context(founding_world(folder / "sync", locale="es_EC"))
                sync.service.found_organisation(access(), PLACE, DETAILS)
                return PeopleBeside.over(sync, world, founder_of(sync))

            def open_exchange() -> Computer:
                (folder / "exchange").mkdir()
                return stack.enter_context(world_in(folder / "exchange")).computer("nadia")

            def open_beside(scene: CorrectionScene) -> MediaBeside:
                (folder / "beside").mkdir()
                return MediaBeside.open(
                    world, folder / "beside", stack, coordinator=scene.people["Nadia"]
                )

            queue = ReviewQueue.take(world)
            scene = CorrectionScene(
                queue, experts, shell, Beside(open_computer, open_exchange, kept)
            )
            yield cls(queue, open_media=open_media, scene=scene, open_beside=open_beside)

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
        if step.flow in _SCENE_FLOWS:
            act = self._known(step, self._steps_of(step.flow).given_step(step.text))
            act()
            return
        if step.flow == "E4" and self._missing().run(Keyword.GIVEN, step):
            return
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
        if step.flow in _SCENE_FLOWS:
            act = self._known(step, self._steps_of(step.flow).when_step(step.text))
            act()
            return
        if step.flow == "E4" and self._missing().run(Keyword.WHEN, step):
            return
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
        if step.flow in _SCENE_FLOWS:
            read = self._known(step, self._steps_of(step.flow).then_step(step.text))
            return read()
        if step.flow == "E4" and self._missing().run(Keyword.THEN, step):
            return True
        if step.text in _PLACES:
            return self._place() is _PLACES[step.text]
        if step.text == "PACHA changes nothing":
            self._place()
            return self.snapshot() == self.before
        return self._unknown(step)

    def _steps_of(self, flow: str) -> "FlowSteps":
        assert self.scene is not None, "the world was opened with a scene"
        if flow == "main":
            self.main = self.main or MainFlowSteps(self.scene)
            return self.main
        if flow == "V4":
            self.species = self.species or SpeciesCorrectionSteps(self.scene)
            return self.species
        if flow == "V5":
            return RestrictedFieldSteps(self.scene)
        if flow != "E7":
            return self.scene
        if self.damaged is None:
            assert self.open_beside is not None, "the world was opened with Media's opener"
            self.damaged = DamagedPhotoSteps(self.scene, self.open_beside)
        return self.damaged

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

    def _known[Found](self, step: Step, found: Found | None) -> Found:
        # A flow's steps give None for a text that they do not know.
        if found is None:
            self._unknown(step)
        return found

    def _unknown(self, step: Step) -> NoReturn:
        unknown_step("UC-18", step)


open_world = CorrectionWorld.open
__all__ = ["CorrectionWorld", "open_world"]
