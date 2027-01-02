"""The steps of UC-02 V6: Nora answers blank where the detector proposed an animal."""

import uuid
from typing import TYPE_CHECKING, Final

from pacha.annotation.consensus.field_states import FieldStates
from pacha.shared_kernel.dtos import SequenceAnswer
from pacha.shared_kernel.enumerations import (
    AnswerState,
    BoxKind,
    ClassificationMethod,
    ReviewReason,
    TrackOrigin,
)
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from tests.acceptance.steps.scenario import Step
from tests.support.answers import AnswerScene, given_value, unseen
from tests.support.clock import START
from tests.support.consensus import take_batch

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

_FLOW: Final = "V6"
_NIGHT: Final = "a night sequence shows grass moving in the wind"
_DETECTED: Final = "the detector proposed one animal in it"
_ANSWERS_BLANK: Final = "Nora clears the proposals and answers blank"
_TOBIAS: Final = (
    'annotator "Tobias" answers "deer" on the same sequence, with its sex and its life stage'
    ' "No se ve"'
)
_SAVED: Final = "PACHA saves the blank answer without asking Nora to confirm it"
_RECORDED: Final = "the proposals stay recorded"
_DISPUTED: Final = "the blank is disputed, because the detector found something there"
_SWEEP: Final = "the blank goes to the blank sweep, whatever the other annotators answer"
_REPORTS: Final = (
    "the answer of Tobias reports an animal, although some of its values are not visible"
)
_STAYS: Final = "the blank stays disputed"


class BlankSteps:
    """Performs the steps of V6 on the world's one sequence."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world of the scenario.

        Args:
            world: The world of the scenario.
        """
        self._world = world

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    def given(self, step: Step) -> bool:
        """Arrange a Given step of V6.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow != _FLOW or step.text not in {_NIGHT, _DETECTED}:
            return False
        if step.text == _NIGHT:
            self._world.ask("sex", "life stage")
        else:
            self._detect()
        return True

    def when(self, step: Step) -> bool:
        """Carry out a When step of V6, through the service layer.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow != _FLOW or step.text not in {_ANSWERS_BLANK, _TOBIAS}:
            return False
        if step.text == _ANSWERS_BLANK:
            scene = self._scene
            scene.world.service.clear_proposals(scene.holder, scene.sequence)
            scene.record(self._answer(blank=True))
        else:
            self._tobias_answers()
        self._world.land_what_was_written()
        return True

    def then(self, step: Step) -> bool | None:
        """Check a Then step of V6.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        checks = {
            _SAVED: self._saved,
            _RECORDED: self._recorded,
            _DISPUTED: lambda: self._saved() and self._waits_for_the_sweep(),
            _SWEEP: self._waits_for_the_sweep,
            _REPORTS: self._tobias_reports_an_animal,
            _STAYS: self._waits_for_the_sweep,
        }
        return checks[step.text]() if step.flow == _FLOW and step.text in checks else None

    def _answer(self, *, blank: bool) -> SequenceAnswer:
        scene, fields = self._scene, self._world.fields
        if blank:
            return scene.answer().model_copy(update={"track_answers": (), "blank": True})
        deer = scene.chose(self._world.named_value("deer"))
        hidden = (unseen(fields["sex"]), unseen(fields["life stage"]))
        return scene.answer_tracks({scene.track: (deer, given_value(scene.number, "1"), *hidden)})

    def _detect(self) -> None:
        # The detector's track, its proposal and its box came with the analysis of the batch.
        scene, proposal = self._scene, str(uuid.uuid4())
        with scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE track SET origin = ? WHERE id = ?",
                (TrackOrigin.DETECTED.value, str(scene.track)),
            )
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, ?, ?, ?, NULL, ?, ?, NULL)",
                (
                    proposal,
                    ClassificationMethod.MACHINE.value,
                    START.isoformat(),
                    START.isoformat(),
                    str(scene.sequence),
                    scene.row_of(scene.listed),
                ),
            )
            connection.execute(
                "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                " track) VALUES (?, '[0.1,0.1,0.2,0.2]', ?, 0.41, NULL, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    BoxKind.DETECTED.value,
                    str(scene.media[0]),
                    proposal,
                    str(scene.track),
                ),
            )

    def _tobias_answers(self) -> None:
        scene = self._scene
        tobias = take_batch(scene.world, scene.offer)
        service, deer = scene.world.service, self._answer(blank=False)
        broken = service.list_rule_violations(tobias.person, scene.sequence, deer)
        assert not broken, broken
        service.record_sequence_answers(tobias.person, tobias.assignment, scene.sequence, deer)

    def _saved(self) -> bool:
        scene = self._scene
        saved = scene.world.service.get_current_answer(scene.holder, scene.sequence)
        return saved is not None and saved.blank and not saved.track_answers

    def _recorded(self) -> bool:
        boxes = self._scene.world.rows(
            "SELECT b.kind FROM bounding_box b JOIN observation o ON o.id = b.observation"
            " WHERE b.id NOT IN (SELECT removed FROM removal_record)"
        )
        return boxes == [(BoxKind.DETECTED.value,)]

    def _blank_row(self) -> str:
        ((row,),) = self._scene.world.rows("SELECT id FROM field_of_a_sequence WHERE track IS NULL")
        return str(row)

    def _waits_for_the_sweep(self) -> bool:
        entries = self._scene.world.rows(
            "SELECT reason, waiting FROM review_queue_entry WHERE field_of_a_sequence = ?",
            self._blank_row(),
        )
        return entries == [(ReviewReason.DISPUTED_BLANK.value, 1)]

    def _tobias_reports_an_animal(self) -> bool:
        scene = self._scene
        evidence = FieldStates(scene.world.own.connection).evidence(
            FieldOfASequenceId(uuid.UUID(self._blank_row()))
        )
        ((current,),) = scene.world.rows(
            "SELECT COUNT(DISTINCT classified_by) FROM answer WHERE state = ?",
            AnswerState.CURRENT.value,
        )
        return (
            evidence is not None
            and current == 2  # Nora and Tobias.
            and evidence.shape.animal_value
            in {value for given in evidence.answers for value in given.values}
        )
