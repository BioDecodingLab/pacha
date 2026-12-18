"""The steps of UC-02 V5: Nora accepts the right proposals and removes a leaf taken for an animal.

The detector found two animals in a clip. The species model proposes «mountain tapir» for the
first and «deer» for the second, and the behaviour model proposes «walking» for the first. Nora
previews the second, removes it, accepts the tapir and the behaviour, and answers the sex and the
life stage herself, since the models of both are off (UC-02 V5.1 to V5.5).
"""

import uuid
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.dtos import AnimalPreview, BoxDeletion, ProposalAcceptance, TrackView
from pacha.shared_kernel.enumerations import AcceptanceScope, BoxKind, BoxOrigin, DeletionReach
from pacha.shared_kernel.identifiers import ModelId, ObservationFieldId, TrackId
from tests.acceptance.steps.scenario import Step
from tests.support.answers import AnswerScene, accepted_value, given_value, unseen
from tests.support.track_queries import seed_box

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

_FLOW: Final = "V5"
"""The flow that these steps belong to."""
_TWO_ANIMALS: Final = "the detector found two animals in a clip"
_SPECIES_MODEL: Final = (
    'the species model proposes "mountain tapir" at 92 per cent for "Animal 1"'
    ' and "deer" at 31 per cent for "Animal 2"'
)
_BEHAVIOUR_MODEL: Final = (
    'a coordinator turned on the behaviour model, which proposes "walking" for "Animal 1"'
)
_MODELS_OFF: Final = "the models of the sex and the life stage are off"
_PREVIEW: Final = 'Nora previews "Animal 2"'
_REMOVES: Final = 'Nora removes "Animal 2", a leaf, with its track'
_ACCEPTS_TAPIR: Final = 'Nora accepts "mountain tapir" for "Animal 1"'
_ACCEPTS_WALKING: Final = 'Nora accepts the behaviour "walking"'
_ANSWERS_THE_REST: Final = "Nora answers the sex and the life stage without a proposal"
_PLAYS_ONLY: Final = (
    'PACHA plays only the frames where the detector found "Animal 2", with its boxes,'
    " and hides the other animals"
)
_COUNTS: Final = 'PACHA counts 1 from the track of "Animal 1"'
_JOINS: Final = '"walking" joins the behaviours that Nora marked, as an answer of Nora'
_NO_PROPOSAL: Final = "the sex and the life stage have no proposal"
_RECORDS: Final = "the answer of Nora records which values Nora accepted, and from which model"


class ProposalSteps:
    """Performs the steps of V5 over the world of one scenario."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world whose clip the steps work on.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._second: TrackId | None = None
        self._species_model = ModelId(uuid.uuid4())
        self._behaviour_model = ModelId(uuid.uuid4())
        self._preview: AnimalPreview | None = None
        self._tracks: tuple[TrackView, ...] = ()

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    @property
    def _animal_two(self) -> TrackId:
        assert self._second is not None, "the first Given step makes the second animal"
        return self._second

    def given(self, step: Step) -> bool:
        """Build the state of a Given step of V5.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow != _FLOW:
            return False
        if step.text == _MODELS_OFF:
            return True  # No proposal exists on the sex or the life stage.
        arrange = {
            _TWO_ANIMALS: self._two_animals,
            _SPECIES_MODEL: self._species_proposals,
            _BEHAVIOUR_MODEL: self._behaviour_proposal,
        }.get(step.text)
        if arrange is None:
            return False
        arrange()
        return True

    def when(self, step: Step) -> bool:
        """Carry out a When step of V5, through the service layer.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow != _FLOW:
            return False
        service, scene = self._world.world.service, self._scene
        if step.text == _PREVIEW:
            self._preview = service.get_animal_preview(
                scene.holder, scene.sequence, self._animal_two
            )
        elif step.text == _REMOVES:
            whole = BoxDeletion(
                reach=DeletionReach.WHOLE_ANIMAL,
                track=self._animal_two,
                from_frame=None,
                stretch=None,
            )
            service.delete_boxes(scene.holder, scene.sequence, whole)
            self._tracks = tuple(service.list_tracks(scene.holder, scene.sequence))
        elif step.text == _ACCEPTS_TAPIR:
            self._accept(scene.listed, "mountain tapir")
        elif step.text == _ACCEPTS_WALKING:
            self._accept(self._world.fields["behaviour"], "walking")
        elif step.text == _ANSWERS_THE_REST:
            self._answer_the_rest()
        else:
            return False
        self._world.land_what_was_written()
        return True

    def then(self, step: Step) -> bool | None:
        """Read a Then step of V5.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        if step.flow != _FLOW:
            return None
        reads = {
            _PLAYS_ONLY: self._plays_only,
            _COUNTS: self._counts_one,
            _JOINS: self._joins,
            _NO_PROPOSAL: self._no_proposal,
            _RECORDS: self._records,
        }
        read = reads.get(step.text)
        return None if read is None else read()

    def _two_animals(self) -> None:
        scene = self._scene
        self._world.ask("behaviour", "sex", "life stage")
        self._second = scene.add_track(kind="animal", fields=tuple(self._world.fields.values()))
        first, second = scene.media
        seed_box(scene, BoxKind.DETECTED, medium=first)
        seed_box(scene, BoxKind.DETECTED, track=self._animal_two, medium=first)
        seed_box(scene, BoxKind.DETECTED, track=self._animal_two, medium=second)
        seed_box(scene, BoxKind.FILLED, track=self._animal_two, medium=first)

    def _species_proposals(self) -> None:
        scene = self._scene
        scene.propose(self._world.named_value("mountain tapir"), 0.92, self._species_model)
        scene.propose(
            self._world.named_value("deer"), 0.31, self._species_model, track=self._animal_two
        )

    def _behaviour_proposal(self) -> None:
        behaviour = self._world.fields["behaviour"]
        walking = self._world.add_value("walking", on=behaviour)
        self._scene.propose(walking, 0.9, self._behaviour_model, on=behaviour)

    def _accept(self, observation_field: ObservationFieldId, name: str) -> None:
        scene = self._scene
        acceptance = ProposalAcceptance(
            scope=AcceptanceScope.ONE_VALUE,
            track=scene.track,
            field=observation_field,
            value=str(self._world.values[name]),
            model=None,
        )
        self._world.world.service.accept_proposals(scene.holder, scene.sequence, acceptance)

    def _answer_the_rest(self) -> None:
        # The window sends her accepted values as accepted, and the rest as her own choice.
        scene, fields, values = self._scene, self._world.fields, self._world.values
        given = (
            accepted_value(scene.listed, str(values["mountain tapir"]), self._species_model),
            given_value(scene.number, "1"),
            accepted_value(fields["behaviour"], str(values["walking"]), self._behaviour_model),
            unseen(fields["sex"]),
            given_value(fields["life stage"], str(values["adult"])),
        )
        scene.record(scene.answer_tracks({scene.track: given}))

    def _plays_only(self) -> bool:
        preview, scene = self._preview, self._scene
        assert preview is not None, "the preview step comes first"
        # Two frames of the second animal hold a detected box. The first animal's box and the
        # filled box of the second are no frame of the preview.
        return (
            preview.track == self._animal_two
            and [frame.medium for frame in preview.frames] == list(scene.media)
            and {frame.origin for frame in preview.frames} == {BoxOrigin.PROPOSED_BY_DETECTOR}
        )

    def _answers_of_nora(self, observation_field: ObservationFieldId) -> list[tuple[object, ...]]:
        scene = self._scene
        return self._world.world.rows(
            "SELECT s.track, group_concat(v.field_value) FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " LEFT JOIN observation_values v ON v.observation = a.id"
            " WHERE a.classified_by = ? AND s.field = ? GROUP BY a.id",
            str(scene.holder),
            str(observation_field),
        )

    def _counts_one(self) -> bool:
        # The window counts one track for each species she named: the tapir's track alone.
        scene = self._scene
        named = self._answers_of_nora(scene.listed)
        removed = [each for each in self._tracks if each.track == self._animal_two]
        return named == [(str(scene.track), str(self._world.values["mountain tapir"]))] and all(
            not each.boxes and not each.field_answers for each in removed
        )

    def _joins(self) -> bool:
        walking = self._world.values["walking"]
        return self._answers_of_nora(self._world.fields["behaviour"]) == [
            (str(self._scene.track), str(walking))
        ]

    def _no_proposal(self) -> bool:
        fields = self._world.fields
        asked = [str(fields["sex"]), str(fields["life stage"])]
        found = self._world.world.rows(
            "SELECT COUNT(*) FROM proposal p JOIN observation o ON o.id = p.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE s.field IN (?, ?)",
            *asked,
        )
        return found == [(0,)]

    def _records(self) -> bool:
        # The tapir and the walking come from the proposals of their models, and her sex and
        # life stage from nobody's.
        scene, values = self._scene, self._world.values
        accepted = self._world.world.rows(
            "SELECT DISTINCT p.proposed_by, v.field_value FROM answer a"
            " JOIN answer_accepted_proposals x ON x.answer = a.id"
            " JOIN proposal p ON p.id = x.proposal"
            " JOIN observation_values v ON v.observation = p.id WHERE a.classified_by = ?",
            str(scene.holder),
        )
        return set(accepted) == {
            (str(self._species_model), str(values["mountain tapir"])),
            (str(self._behaviour_model), str(values["walking"])),
        }
