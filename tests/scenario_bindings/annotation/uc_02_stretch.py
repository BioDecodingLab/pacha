"""The steps of UC-02 V13: Nora marks the stretch of a clip where the tapir eats.

The tapir walks for the whole clip and stops to eat from 0:05 to 0:09. Nora answers the behaviour
«walking» for the track and then «eating» for the stretch, so the behaviour field takes two values
and the second one carries a span. The screen draws the behaviour of the whole track outside the
span (UC-02 V13.1 and V13.2).
"""

import datetime as dt
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import BehaviourSpanView, TrackView
from tests.acceptance.steps.scenario import Step
from tests.support.answers import AnswerScene, given_value

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

_FLOW: Final = "V13"
"""The flow that these steps belong to."""
_CLIP: Final = (
    "a 15-second clip in which the tapir walks, stops to eat from 0:05 to 0:09, and walks on"
)
_WHOLE_TRACK: Final = 'Nora answers "walking" for the whole track'
_STRETCH: Final = 'Nora marks the stretch from 0:05 to 0:09 and answers "eating" for it'
_ALONG: Final = 'PACHA shows along the track "walking", "eating", "walking"'
_MEAL: Final = (dt.timedelta(seconds=5), dt.timedelta(seconds=9))
"""The stretch where the tapir eats, as offsets from the first moment of the clip."""


class StretchSteps:
    """Performs the steps of V13 over the world of one scenario."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world whose clip the steps work on.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self.shown: list[TrackView] = []

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    def given(self, step: Step) -> bool:
        """Arrange the clip of V13.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow != _FLOW or step.text != _CLIP:
            return False
        # The behaviour takes several values at once: «walking» for the track and «eating» for the
        # stretch (UC-02 V13.1).
        self._world.ask("behaviour")
        behaviour = self._world.fields["behaviour"]
        with self._world.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET several_values = 1 WHERE id = ?", (str(behaviour),)
            )
        for name in ("walking", "eating"):
            self._world.add_value(name, on=behaviour)
        return True

    def when(self, step: Step) -> bool:
        """Carry out a When step of V13.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow != _FLOW or step.text not in {_WHOLE_TRACK, _STRETCH}:
            return False
        if step.text == _WHOLE_TRACK:
            self._save("walking")
        else:
            span = BehaviourSpanView(
                behaviour=str(self._world.values["eating"]), start=_MEAL[0], end=_MEAL[1]
            )
            self._save("walking", "eating", spans=(span,))
            scene = self._scene
            self.shown = self._world.world.service.list_tracks(scene.holder, scene.sequence)
        return True

    def then(self, step: Step) -> bool | None:
        """Read a Then step of V13.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        if step.flow != _FLOW or step.text != _ALONG:
            return None
        (view,) = self.shown
        behaviour = self._world.fields["behaviour"]
        values = self._world.values
        answered = {each.value for each in view.field_answers if each.field == behaviour}
        # The span names only the stretch; the screen draws «walking» on both sides of it.
        return answered == {str(values["walking"]), str(values["eating"])} and (
            view.behaviour_spans
            == (BehaviourSpanView(behaviour=str(values["eating"]), start=_MEAL[0], end=_MEAL[1]),)
        )

    def _save(self, *names: str, spans: tuple[BehaviourSpanView, ...] = ()) -> None:
        scene = self._scene
        behaviour = self._world.fields["behaviour"]
        given = [
            scene.chose(scene.values[0]),
            *(given_value(behaviour, str(self._world.values[name])) for name in names),
        ]
        scene.record(scene.answer(*given, number="1", spans=spans))
        self._world.land_what_was_written()
