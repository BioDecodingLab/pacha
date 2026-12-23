"""The scenario binding of UC-47, Calibrate the consensus rule.

Each flow has steps of its own: V3 here, V2 in uc_47_report.py, V4 and V5 in uc_47_settings.py,
V6 in uc_47_experts_check.py, and the flows in which something arrives during the review in
uc_47_review.py. Every other flow reports pending with the work it waits for, in the table
_WAITING; the coder of that work replaces its entry with the flow's steps.

The scene wires the real service, outbox, bus and subscriber over a file of its own, and plays
the cloud store, which receives each record that the people sign (tests/support/calibration_page).
"""

import re
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.annotation.calibration_records import CalibrationReads
from pacha.annotation.consensus.audit_models import PeerGroup
from pacha.annotation.consensus.learning import RANGES, CellRecord, Pull, Tally, learn
from pacha.annotation.defaults import FieldRole
from pacha.local_api.core import folder_rule_of
from pacha.shared_kernel.dtos import (
    CalibrationPreview,
    GroupReliability,
    SharedFolder,
)
from pacha.shared_kernel.enumerations import FolderKind, ReviewReason, Role
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    FieldOfASequenceId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import new_record_id
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.annotation.uc_47_experts_check import ExpertsCheckSteps
from tests.scenario_bindings.annotation.uc_47_report import ReportSteps
from tests.scenario_bindings.annotation.uc_47_review import (
    ArrivalSteps,
    NewVersionSteps,
    OvertakenSteps,
    ReplacedSteps,
    RuleFirstSteps,
)
from tests.scenario_bindings.annotation.uc_47_settings import ReturnSteps, ScheduleSteps
from tests.support.annotation import PartitionWorld
from tests.support.calibration_contract import CalibrationScene, finding_on
from tests.support.calibration_page import CalibrationPage, FlowSteps
from tests.support.scenario_worlds import digest_of, unknown_step

_COORDINATORS: Final = SharedFolder(folder="coordinators", shared_by="Valle Alto Trust")
_FOLDERS: Final = {
    FolderKind.SHARED_FOLDER: SharedFolder(folder="shared", shared_by="Valle Alto Trust"),
    FolderKind.COORDINATORS_FOLDER: _COORDINATORS,
}
"""The organisation's two folders, whose rule the core's outbox files each record by (D-354)."""

_AUDITED: Final = 3
"""The fields above the audit's line in flow V3."""

_WAITING: Final = {
    "main": (
        "the weights of the drawn boxes, which no open issue owns yet, and the stored proposals of"
        " a model, which issue #666 builds and its precision reads"
    ),
    "V1": (
        "the Clock, which runs prepare_calibration at the hour of the schedule and which no open"
        " issue owns yet"
    ),
    "E1": "task #248",
    "E4": "task #248",
}
"""The flows whose steps wait for other work, with that work."""


@dataclass
class KeepingSteps:
    """The steps of flow V3, in which a coordinator keeps the values in use.

    Attributes:
        scene: The founded organisation, with an expert and an annotator who agree.
        people: The people that the steps name, by name.
        in_use: The calibration in use, once a Given step saved it.
        bruno: What the calibration learns of Bruno S. on medium mammals.
        audited: The fields above the audit's line.
    """

    scene: CalibrationScene
    people: dict[str, PersonId] = field(default_factory=dict)
    in_use: CalibrationId | None = None
    bruno: float | None = None
    audited: list[FieldOfASequenceId] = field(default_factory=list)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def _unknown(self, step: Step) -> NoReturn:
        unknown_step("UC-47", step)

    def _person(self, name: str, role: Role) -> PersonId:
        if name not in self.people:
            self.people[name] = PersonId(uuid.uuid4())
            self.world.people.give(self.people[name], role)
        return self.people[name]

    # --- Given

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        text = step.text
        if re.fullmatch(r"the values in use are calibration cal-3 of .+", text):
            self.scene.counted_calibration()
            counted = CalibrationReads(self.world.own.connection).counted(
                self.world.people.organisation
            )
            assert counted is not None
            self.in_use = counted[0]
        elif re.fullmatch(r"Bruno S\., an annotator, would fall on medium mammals .+", text):
            self._person("Bruno S.", Role.ANNOTATOR)
        elif re.fullmatch(r"Bruno S\. worked 149 easy fields and 18 hard ones", text):
            pass  # The next step learns from these counts, which the scenario gives as figures.
        elif re.fullmatch(r"PACHA pulls the two scores of Bruno S\. .+ mix to 0\.69", text):
            record = CellRecord(Tally(11, 19), Tally(3, 8), easy_fields=149, hard_fields=18)
            pull = Pull(average=0.80, easy_average=0.81, hard_average=0.70, strength=20)
            self.bruno = learn(record, pull, RANGES[PeerGroup.ANNOTATORS]).value
            # The scenario states the mix as a figure, which the learning must give.
            assert round(self.bruno, 2) == 0.69, self.bruno
        elif text == "the audit names three fields above its line":
            sex = self.scene.rules.field(FieldRole.SEX)
            self.audited = [
                self.scene.confirm(SequenceId(uuid.uuid4()), sex, self.scene.other_sex)
                for _ in range(_AUDITED)
            ]
        elif re.fullmatch(r"the calibration flags (.+), an annotator", text):
            self._person("Felipe Guzmán", Role.ANNOTATOR)
        else:
            self._unknown(step)

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        if not re.fullmatch(r"(.+), a coordinator, declines the new values", step.text):
            self._unknown(step)
        self.world.service.decline_calibration(self.scene.rules.coordinator, self._preview())
        # The cloud store stamps the act's records, and every computer then handles them.
        self.scene.land_written()

    def _preview(self) -> CalibrationPreview:
        assert self.bruno is not None
        group = self.scene.rules.group
        return CalibrationPreview(
            calibration=CalibrationId(new_record_id(self.world.clock.now())),
            replaces=self.in_use,
            rule_version=1,
            group_reliabilities=(
                GroupReliability(
                    person=self.people["Bruno S."],
                    group=group,
                    record=14 / 27,
                    reliability=self.bruno,
                    in_use=0.78,
                    easy_score=0.70,
                    hard_score=0.61,
                    at_bound=False,
                ),
            ),
            field_reliabilities=(),
            drawing_weights=(),
            model_precisions=(),
            flagged_annotators=frozenset({self.people["Felipe Guzmán"]}),
            become_final=(),
            stop_being_final=(),
            audit=tuple(finding_on(each, self.scene.other_sex) for each in self.audited),
            since_first_computed=None,
        )

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        text = step.text
        written = [record for act in self.world.outbox.appended for record in act]
        if text == "no calibration is saved":
            # The only calibration is cal-3, and her act wrote the audit and its flags alone.
            act = [record.type for record in self.world.outbox.appended[-1]]
            saved = self.world.rows("SELECT id FROM calibration")
            return act == ["Audit", "AuditFlags"] and saved == [(str(self.in_use),)]
        if text == "cal-3 stays in use":
            counted = CalibrationReads(self.world.own.connection).counted(
                self.world.people.organisation
            )
            return counted is not None and counted[0] == self.in_use
        if re.fullmatch(r"the three fields named by the audit go to the review queue .+", text):
            queued = self.world.rows(
                "SELECT e.field_of_a_sequence FROM review_queue_entry e"
                " JOIN audit a ON a.id = e.entered_queue_record WHERE e.reason = ?"
                " ORDER BY e.field_of_a_sequence",
                ReviewReason.DISAGREEMENT_OF_THE_AUDIT.value,
            )
            return [str(each) for (each,) in queued] == sorted(str(f) for f in self.audited)
        if re.fullmatch(r"(.+) stays flagged for the coordinators in a signed record .+", text):
            flags = [record for record in written if record.type == "AuditFlags"]
            kept = self.world.rows("SELECT flagged_annotators FROM audit")
            felipe = str(self.people["Felipe Guzmán"])
            return (
                len(flags) == 1
                and flags[0].body["annotators"] == [felipe]
                and kept == [(f'["{felipe}"]',)]
                and folder_rule_of(_FOLDERS).folder_of(flags[0]) == _COORDINATORS
            )
        return self._unknown(step)


_FLOWS: Final[Mapping[str, Callable[[CalibrationPage], FlowSteps]]] = {
    "V2": ReportSteps,
    "V4": ScheduleSteps,
    "V5": ReturnSteps,
    "V6": ExpertsCheckSteps,
    "E2": ReplacedSteps,
    "E3": NewVersionSteps,
    "E5": ArrivalSteps,
    "E6": OvertakenSteps,
    "E7": RuleFirstSteps,
}
"""The steps of each flow whose operations are built, besides those of V3."""


@dataclass
class CalibrationWorld:
    """The world of UC-47, which hands each step to the steps of its flow.

    Attributes:
        page: The scene that every flow starts from.
        steps: The steps of the scenario's flow, once its first step chose them.
    """

    page: CalibrationPage
    steps: FlowSteps | KeepingSteps | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with CalibrationPage.open(folder) as page:
            yield cls(page)

    def _of(self, step: Step) -> FlowSteps | KeepingSteps:
        if self.steps is None:
            if step.flow in _WAITING:
                pytest.skip(f"{PENDING} UC-47 flow {step.flow} waits for {_WAITING[step.flow]}")
            self.steps = (
                KeepingSteps(self.page.scene) if step.flow == "V3" else _FLOWS[step.flow](self.page)
            )
        return self.steps

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        steps = self._of(step)
        if isinstance(steps, KeepingSteps):
            steps.given(step)
        else:
            assert steps.perform(step), step.text

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        steps = self._of(step)
        if isinstance(steps, KeepingSteps):
            steps.when(step)
        else:
            assert steps.perform(step), step.text

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        steps = self._of(step)
        return steps.then(step) if isinstance(steps, KeepingSteps) else steps.perform(step)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        return digest_of(self.page.world)


open_world = CalibrationWorld.open
__all__ = ["CalibrationWorld", "open_world"]
