"""The contract binding of the ten queries of the calibration page (UC-47), over one scene.

The scene founds an organisation whose expert and annotator agree on two Final fields
(tests/support/calibration_contract.py). The queries that read a counted calibration land two: a
first one that returns to the roles' starting values, and a second one that sets the annotator at
0.9 on the sex. The validation report reads the expert's answers after the scene draws their
fields at random.
"""

# pylint: disable=duplicate-code  # Every binding repeats the heads of the protocol's methods.

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.dtos import (
    CalibrationEntry,
    CalibrationPreview,
    CalibrationResult,
    CalibrationSchedule,
    CheckPrecision,
    ExpertsCheckSetting,
    FieldReliability,
    GroupReliability,
    ReturnWarning,
    RuleChange,
    ValidationReport,
    ValueChange,
)
from pacha.shared_kernel.enumerations import (
    CalibratedValue,
    ExpertsCheckTrigger,
    ScheduleFrequency,
    ValidationMethod,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import CalibrationId, FieldOfASequenceId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.bus import stamp_at
from tests.support.calibration_contract import CalibrationScene, _Binding, calibration_of
from tests.support.calibration_fields import draw_at_random

_SIGNER: Final = "Greta"
"""The invented display name of the scene's coordinator."""

_SET_FIGURE: Final = 0.9
"""The annotator's figure on the sex under the second calibration."""

_READ_THE_COUNTED: Final = frozenset(
    {
        "get_calibration_result",
        "get_counted_calibration",
        "get_return_warning",
        "list_calibrations",
    }
)
"""The queries that read a counted calibration, so the scene lands two first."""


@dataclass
class CalibrationQueryBinding(_Binding):
    """The contract binding of one query of the calibration page.

    Attributes:
        scene: The founded organisation with its two confirmed fields.
        operation: The query's name.
        landed: The calibrations that counted, in arrival order.
    """

    operation: str = ""
    landed: list[CalibrationId] = field(default_factory=list)

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the opener of one query's binding.

        Args:
            operation: The query's name.

        Returns:
            The function that opens the binding in a folder of the test's own.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                scene = CalibrationScene.found(world)
                world.people.names[scene.rules.coordinator] = _SIGNER
                binding = cls(scene, operation)
                if operation in _READ_THE_COUNTED:
                    binding.land_two()
                yield binding

        return open_world

    def land_two(self) -> None:
        """Land the return to the starting values, then the calibration that replaces it."""
        self.scene.counted_calibration()
        self.landed.append(self._newest())
        second = calibration_of(
            self.scene, [self.scene.annotator], _SET_FIGURE, replaced=self.landed[0]
        )
        self.scene.world.arrive(second)
        self.landed.append(self._newest())

    def _newest(self) -> CalibrationId:
        found = self.scene.row("SELECT id FROM calibration ORDER BY number DESC LIMIT 1")
        assert found is not None
        return CalibrationId(uuid.UUID(str(found[0])))

    def arrange(self, clause: Clause) -> Call:
        """Arrange the call of the query for a clause.

        The preview's X1 takes away the answers that taught the figures (UC-47 E1). The report
        draws the two confirmed fields two days before their answers arrived.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        scene = self.scene
        arguments: dict[str, object] = {"coordinator": scene.rules.coordinator}
        if self.operation == "get_calibration_preview":
            arguments["first_computed_at"] = None
            if clause.identifier == "X1":
                with scene.world.own.transaction() as connection:
                    connection.execute("DELETE FROM answer")
        if self.operation == "get_check_precision":
            arguments["sequences"] = 100
        if self.operation == "get_return_warning":
            arguments["target"] = self.landed[0]
        if self.operation == "get_validation_report":
            drawn = scene.world.clock.now() - dt.timedelta(days=2)
            fields = scene.world.rows("SELECT id FROM field_of_a_sequence")
            with scene.world.own.transaction() as connection:
                for (each,) in fields:
                    draw_at_random(connection, FieldOfASequenceId(uuid.UUID(str(each))), drawn)
        return Call(scene.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the coordinator, the calibration or the number that the call needs is there.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds.
        """
        if precondition.identifier == "P1":
            return self.is_coordinator(call.arguments["coordinator"])
        if precondition.identifier == "P2":
            if self.operation == "get_check_precision":
                return call.arguments["sequences"] == 100
            wanted = call.arguments.get("target", self.landed[-1])
            return self.scene.row("SELECT 1 FROM calibration WHERE id = ?", str(wanted)) is not None
        message = f"the calibration's queries have no precondition {precondition.identifier}"
        raise AssertionError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the result holds what the scene arranged, field by field.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when every field of the result matches the scene.
        """
        del clause, call  # Each query has one result clause, which the operation decides.
        read: Callable[[object], bool] = getattr(self, f"_{self.operation}")
        return read(result)

    def _get_calibration_preview(self, result: object) -> bool:
        # The annotator was right on both checked answers, so she stands at the top of her role's
        # range (D-708), beside its starting value. Nobody checked the expert, who has no row.
        assert isinstance(result, CalibrationPreview)
        rows: tuple[GroupReliability | FieldReliability, ...] = (
            *result.group_reliabilities,
            *result.field_reliabilities,
        )
        figures = {
            (row.person, row.record, row.reliability, row.in_use, row.at_bound) for row in rows
        }
        return (
            figures
            == {
                (self.scene.annotator, 1.0, 0.99, 0.8, True),
            }
            and {row.group for row in result.group_reliabilities} == {self.scene.rules.group}
            and {row.field for row in result.field_reliabilities}
            == {self.scene.rules.field(FieldRole.SEX)}
            and (result.replaces, result.rule_version) == (None, 1)
            and not (result.become_final or result.stop_being_final or result.audit)
            and not (result.drawing_weights or result.model_precisions)
            and result.flagged_annotators == frozenset()
            and result.since_first_computed is None
        )

    def _get_calibration_result(self, result: object) -> bool:
        return result == CalibrationResult(
            calibration=self.landed[1],
            replaces=self.landed[0],
            rule_version=1,
            signed_by=_SIGNER,
            became_final=(),
            stopped_being_final=(),
            disagreements=(),
        )

    def _get_calibration_schedule(self, result: object) -> bool:
        # The Clock is off until a coordinator turns it on (D-712).
        return result == CalibrationSchedule(frequency=ScheduleFrequency.NEVER, day=None, hour=None)

    def _get_check_precision(self, result: object) -> bool:
        # 1.96 standard errors of a share of 5% over 100 sequences are 4.3 points (D-743).
        assert isinstance(result, CheckPrecision)
        return result.sequences == 100 and round(result.margin, 4) == 0.0427

    def _entry(self, place: int, minute: int) -> CalibrationEntry:
        return CalibrationEntry(
            calibration=self.landed[place],
            saved_by=_SIGNER,
            saved_at=stamp_at(minute),
            counted=True,
        )

    def _get_counted_calibration(self, result: object) -> bool:
        return result == self._entry(1, self.scene.world.minutes)

    def _list_calibrations(self, result: object) -> bool:
        last = self.scene.world.minutes
        return result == [self._entry(1, last), self._entry(0, last - 1)]

    def _get_experts_check_setting(self, result: object) -> bool:
        # The scene's one expert takes part until a coordinator chooses others (D-742).
        return result == ExpertsCheckSetting(
            triggers=frozenset({ExpertsCheckTrigger.EXPERT_JOINS_OR_LEAVES}),
            final_sequences_needed=100,
            experts=frozenset({self.scene.expert}),
            sequences=100,
        )

    def _get_latest_rule_change(self, result: object) -> bool:
        assert isinstance(result, RuleChange)
        signed = self.scene.row("SELECT signed_at FROM consensus_rule")
        return (result.rule_version, result.changed_by) == (1, _SIGNER) and signed == (
            to_column(result.changed_at),
        )

    def _get_return_warning(self, result: object) -> bool:
        return result == ReturnWarning(
            target=self.landed[0],
            changes=(
                ValueChange(
                    person=self.scene.annotator,
                    value=CalibratedValue.RELIABILITY,
                    now=_SET_FIGURE,
                    after=0.8,
                    field=self.scene.rules.field(FieldRole.SEX),
                ),
            ),
            fields_becoming_final=0,
            fields_stopping_being_final=0,
        )

    def _get_validation_report(self, result: object) -> bool:
        # The two fields lie on one sequence, whose answers came after the draw, so no method
        # had a vote to decide with and each one errs.
        assert isinstance(result, ValidationReport)
        return (
            (result.sequences, result.below_validation_size) == (1, True)
            and [each.method for each in result.methods] == list(ValidationMethod)
            and all(each.accuracy.value == 0.0 for each in result.methods)
            and len(result.months) == len(ValidationMethod)
            and result.expert_agreement == ()
            and result.detector_misses.threshold == 0.2
        )
