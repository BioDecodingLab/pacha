"""The steps of UC-16 E3: Hanna's battery dies before she saves, and she opens PACHA again.

The world keeps unsaved work in a fake, which no power cut touches. These steps therefore wire the
service to the real tables of unsaved work, over a connection of their own to the world's file.
The connection closes when the battery dies, and a new one opens when Hanna opens PACHA again, so
she finds only what was committed to the disk (D-577).
"""

import datetime as dt
import re
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.service import Annotation
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.dtos import SequenceUnderReview, UnsavedWork
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId
from tests.scenario_bindings.annotation.step_tables import TabledSteps

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

FLOWS: Final = frozenset({"E3"})
"""The flows whose steps this module performs."""
_PLACE: Final = 1
"""Where the night sequence stands: second, so only her kept work can put it first."""
_BATTERY_OUT: Final = dt.timedelta(hours=2)
"""How long her laptop stayed off."""


class RecoverySteps(TabledSteps):
    """Performs the steps of E3 over the world of one scenario."""

    FLOWS = FLOWS

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the scenario's world.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._wilma: PersonId | None = None
        self._chosen: UnsavedWork | None = None
        self._opened: tuple[Annotation, SequenceUnderReview] | None = None

    @property
    def _field(self) -> FieldOfASequenceId:
        return self._world.queue_now.scene.fields[_PLACE]

    @property
    def _open_now(self) -> tuple[Annotation, SequenceUnderReview]:
        assert self._opened is not None, "Hanna opens PACHA again before the step reads her screen"
        return self._opened

    # -- Given and When -------------------------------------------------------------------------

    def _chose_margay(self) -> None:
        # An annotator answered before her, so an earlier answer exists that the screen must hide.
        scene = self._world.take_batch(3).scene
        self._wilma = scene.scene.person("Wilma", Role.ANNOTATOR)
        self._world.world.people.names[self._wilma] = "Wilma"
        scene.scene.seed_answer(self._wilma, scene.offer.sequences[_PLACE], scene.observation_field)
        self._chosen = UnsavedWork(tracks=(), track_answers=(), chosen_value=str(scene.values[0]))

    def _battery_dies(self) -> None:
        # The window keeps her work after her last change, and nothing runs between that change
        # and the cut: neither a save nor a set-aside.
        world, scene = self._world.world, self._world.queue_now.scene
        assert self._chosen is not None, "Hanna chooses margay before her battery dies"
        with open_own_file(world.folder) as own:
            self._service_over(LocalWorkTables(own)).keep_partial_work(
                scene.expert, self._field, self._chosen
            )
        world.clock.advance(_BATTERY_OUT)

    def _opens_again(self) -> None:
        stack = self._world.stack
        assert stack is not None, "the world opens with a stack that closes what a step opens"
        own = stack.enter_context(open_own_file(self._world.world.folder))
        service = self._service_over(LocalWorkTables(own))
        shown = service.get_next_doubtful_field(
            self._world.queue_now.scene.expert, None, local_media_only=False
        )
        assert shown is not None, "her batch still holds three doubtful fields"
        self._opened = (service, shown)

    def _service_over(self, work: LocalWorkTables) -> Annotation:
        return self._world.world.wired(self._world.world.media, work)

    # -- Then -----------------------------------------------------------------------------------

    def _opens_first_with_margay(self) -> bool:
        # The window writes the line that says her work was recovered from ``recovered``.
        _, shown = self._open_now
        return (
            shown.fields[0].field == self._field
            and shown.kept_work == self._chosen
            and shown.recovered
        )

    def _nothing_counts(self) -> bool:
        expert = str(self._world.queue_now.scene.expert)
        hers = self._world.world.rows("SELECT id FROM answer WHERE classified_by = ?", expert)
        written = [each.type for act in self._world.world.outbox.appended for each in act]
        return not hers and "Answer" not in written

    def _hidden_until_she_saves(self) -> bool:
        service, shown = self._open_now
        screen = str(shown.model_dump(mode="json"))
        # The read that shows the earlier answers refuses her while she has saved none.
        with pytest.raises(UnknownIdentifierError):
            service.get_answered_field(self._world.queue_now.scene.expert, self._field)
        return "Wilma" not in screen and str(self._wilma) not in screen

    _GIVEN = (
        (
            re.compile(
                r"Hanna, an expert, has chosen margay for the species of a night sequence from"
                r" CAM03"
            ),
            _chose_margay,
        ),
    )
    _WHEN = (
        (re.compile(r"Hanna's laptop battery dies before she saves"), _battery_dies),
        (re.compile(r"Hanna opens PACHA again"), _opens_again),
    )
    _THEN = (
        (
            re.compile(
                r"that field opens first, with margay chosen and a line saying her work was"
                r" recovered"
            ),
            _opens_first_with_margay,
        ),
        (re.compile(r"nothing counts as Hanna's answer until she saves it"), _nothing_counts),
        (
            re.compile(r"the earlier answers stay hidden until she saves it"),
            _hidden_until_she_saves,
        ),
    )
