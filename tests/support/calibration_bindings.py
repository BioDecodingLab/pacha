"""The contract bindings of the four calibration commands, over the scene of calibration_contract.

A calibration and an audit take effect from their arrival (D-371), so each binding lands the
records that the call wrote, as the cloud store would, before it reads the module's file.
"""

import json
import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from pacha.annotation.calibration_records import CalibrationReads
from pacha.annotation.domain import CalibrationValues, OrganisationSettings
from pacha.annotation.rule_records import RuleReads
from pacha.shared_kernel.dtos import CalibrationPreview
from pacha.shared_kernel.enumerations import CalibrationFrequency
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import CalibrationId
from pacha.shared_kernel.records import Record
from tests.contracts.operations.contract import Call, Clause
from tests.support.calibration_contract import (
    CalibrationScene,
    _Binding,
    call_of,
    confirmed_exists,
    preview_parts_exist,
)


def _number(clause: Clause) -> int:
    return int(clause.identifier[1:])


def _rule_id(scene: CalibrationScene) -> str:
    rule = RuleReads(scene.world.own.connection).in_force(scene.world.people.organisation)
    assert rule is not None
    return str(rule.id)


def _calibration_holds(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # The new calibration, its record and what it should hold.
    scene: CalibrationScene,
    number: int,
    calibration: CalibrationId,
    record: Record,
    *,
    replaced: CalibrationId | None,
    values: CalibrationValues,
) -> bool:
    """Read the clauses Q1 to Q28 that every new calibration shares."""
    row = scene.row(
        "SELECT signed_at, arrived_at, arrived_record, computed_under, accepted_by, replaced"
        " FROM calibration WHERE id = ?",
        str(calibration),
    )
    if row is None:
        return False
    signed_at, arrived_at, arrived_record, computed_under, accepted_by, replaced_row = row
    checks = {
        1: True,
        2: signed_at == to_column(scene.world.clock.now()),
        3: arrived_at is not None and arrived_record == str(record.identifier),
        4: computed_under == _rule_id(scene),
        5: accepted_by == str(scene.rules.coordinator),
        6: replaced is not None and replaced_row == str(replaced),
    }
    if number in checks:
        return bool(checks[number])
    kept = CalibrationReads(scene.world.own.connection).values_of(calibration)
    assert kept is not None
    if number <= 14:
        return set(kept.group_reliabilities) == set(values.group_reliabilities) and bool(
            values.group_reliabilities
        )
    if number <= 22:
        return set(kept.field_reliabilities) == set(values.field_reliabilities) and bool(
            values.field_reliabilities
        )
    if number == 23:
        miss = scene.row(
            "SELECT box_miss, box_weight FROM drawing_weight WHERE calibration = ?",
            str(calibration),
        )
        return (
            miss is not None
            and abs(float(str(miss[0])) * float(str(miss[1])) - 1) < 1e-12
            and kept.drawing_weights == values.drawing_weights
        )
    return kept.model_precisions == values.model_precisions and bool(values.model_precisions)


def _audit_holds(
    scene: CalibrationScene, number: int, audit: Record, preview: CalibrationPreview
) -> bool:
    """Read the audit's clauses: its row, its disagreements and its flags."""
    row = scene.row(
        "SELECT made_at, ran_under, flagged_annotators FROM audit WHERE id = ?",
        str(audit.identifier),
    )
    if row is None:
        return False
    made_at, ran_under, flagged = row
    if number == 1:
        return True
    if number == 2:
        return made_at == to_column(scene.world.clock.now())
    if number == 3:
        return ran_under == _rule_id(scene)
    if number == 10:
        return set(json.loads(str(flagged))) == {str(p) for p in preview.flagged_annotators}
    kept = scene.world.rows(
        "SELECT found_by, confidence, field_of_a_sequence, preferred_value FROM audit_disagreement"
        " WHERE audit = ?",
        str(audit.identifier),
    )
    given = {
        (f.found_by.value, f.confidence, str(f.field), str(f.preferred_value))
        for f in preview.audit
    }
    entries = scene.world.rows(
        "SELECT field_of_a_sequence FROM review_queue_entry WHERE entered_queue_record = ?",
        str(audit.identifier),
    )
    return set(kept) == given and len(entries) == len(given) > 0


def _records_of(records: Iterable[Record], kind: str) -> Record:
    return next(record for record in records if record.type == kind)


@dataclass
class AcceptCalibrationBinding(_Binding):
    """The contract binding of accept_calibration."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange each exception's condition alone, and a counted calibration for every clause.

        X1 lands version 2 of the rule after the preview (UC-47 E3). X2 writes an answer that
        arrives after the preview (UC-47 E5). X3 lands another calibration over the same one
        after the preview (UC-47 E6). Every other clause starts from a counted calibration, so
        the new one names the calibration it replaces (Q6).

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        scene = self.scene
        if not clause.identifier.startswith("X"):
            scene.counted_calibration()
        preview = scene.preview()
        if clause.identifier == "X1":
            scene.rules.change(1)
        elif clause.identifier == "X2":
            scene.answer_after(preview)
        elif clause.identifier == "X3":
            scene.counted_calibration()
        return call_of(
            scene, "accept_calibration", coordinator=scene.rules.coordinator, preview=preview
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the coordinator, the preview's parts and a confirmed field exist."""
        preview = call.arguments["preview"]
        assert isinstance(preview, CalibrationPreview)
        if precondition.identifier == "P1":
            return self.is_coordinator(call.arguments["coordinator"])
        if precondition.identifier == "P2":
            return preview_parts_exist(self.scene, preview)
        return confirmed_exists(self.scene)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Land the act's records and read the calibration, its values and its audit."""
        assert result is None
        preview = call.arguments["preview"]
        assert isinstance(preview, CalibrationPreview)
        scene = self.scene
        records = scene.land_written()
        audit = _records_of(records, "Audit")
        calibration = _records_of(records, "Calibration")
        number = _number(clause)
        if number <= 28:
            kept = CalibrationReads(scene.world.own.connection).values_of(preview.calibration)
            if kept is None:
                return False
            given = _given_values(preview, kept)
            return _calibration_holds(
                scene,
                number,
                preview.calibration,
                calibration,
                replaced=preview.replaces,
                values=given,
            )
        if number == 39:
            linked = scene.row(
                "SELECT audit FROM calibration WHERE id = ?", str(preview.calibration)
            )
            return linked == (str(audit.identifier),)
        return _audit_holds(scene, {29: 1, 30: 2, 31: 3, 38: 10}.get(number, 4), audit, preview)


def _given_values(preview: CalibrationPreview, kept: CalibrationValues) -> CalibrationValues:
    # The preview's rows in the domain's form, read back through the same reader, so that a
    # value that the handler wrote wrongly differs from the preview's.
    groups = {(r.person, r.species_group): r for r in kept.group_reliabilities}
    fields = {(r.person, r.field): r for r in kept.field_reliabilities}
    same_groups = all(
        (row.person, row.group) in groups
        and (
            groups[(row.person, row.group)].value,
            groups[(row.person, row.group)].at_bound,
            groups[(row.person, row.group)].easy_score,
            groups[(row.person, row.group)].hard_score,
        )
        == (row.reliability, row.at_bound, row.easy_score, row.hard_score)
        for row in preview.group_reliabilities
    )
    same_fields = all(
        (row.person, row.field) in fields
        and (
            fields[(row.person, row.field)].value,
            fields[(row.person, row.field)].at_bound,
            fields[(row.person, row.field)].easy_score,
            fields[(row.person, row.field)].hard_score,
        )
        == (row.reliability, row.at_bound, row.easy_score, row.hard_score)
        for row in preview.field_reliabilities
    )
    return CalibrationValues(
        group_reliabilities=kept.group_reliabilities
        if same_groups and len(groups) == len(preview.group_reliabilities)
        else (),
        field_reliabilities=kept.field_reliabilities
        if same_fields and len(fields) == len(preview.field_reliabilities)
        else (),
        drawing_weights=preview.drawing_weights,
        model_precisions=preview.model_precisions,
    )


@dataclass
class DeclineCalibrationBinding(_Binding):
    """The contract binding of decline_calibration."""

    def arrange(self, clause: Clause) -> Call:
        """Arrange the preview of two confirmed fields, with a finding and a flag.

        Args:
            clause: The clause to arrange; every clause takes the same state.

        Returns:
            The service and the arguments of the call.
        """
        del clause  # The contract states no exception, so one state serves every clause.
        scene = self.scene
        return call_of(
            scene,
            "decline_calibration",
            coordinator=scene.rules.coordinator,
            preview=scene.preview(),
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the coordinator and the preview's parts exist."""
        preview = call.arguments["preview"]
        assert isinstance(preview, CalibrationPreview)
        if precondition.identifier == "P1":
            return self.is_coordinator(call.arguments["coordinator"])
        return preview_parts_exist(self.scene, preview)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Land the act's records and read the audit; no calibration is saved."""
        assert result is None
        preview = call.arguments["preview"]
        assert isinstance(preview, CalibrationPreview)
        records = self.scene.land_written()
        if self.scene.row("SELECT 1 FROM calibration") is not None:
            return False
        return _audit_holds(self.scene, _number(clause), _records_of(records, "Audit"), preview)


@dataclass
class PrepareCalibrationBinding(_Binding):
    """The contract binding of prepare_calibration."""

    def arrange(self, clause: Clause) -> Call:
        """Turn the organisation's Clock on, as a calibration schedule does (D-712).

        Args:
            clause: The clause to arrange; every clause takes the same state.

        Returns:
            The service and the arguments of the call.
        """
        del clause  # The contract states no exception, so one state serves every clause.
        scene = self.scene
        # set_calibration_schedule keeps its skeleton body, so the coordinator's settings record
        # gains a schedule in the form of OrganisationSettings.body(), and its arrival turns the
        # Clock on through the settings handler (D-712).
        starting = OrganisationSettings.starting(scene.world.people.organisation)
        scene.world.service.set_assignment_idle_days(
            scene.rules.coordinator, starting.assignment_idle_days
        )
        (setting,) = scene.world.outbox.appended[-1]
        weekly = {"frequency": CalibrationFrequency.EVERY_WEEK.value, "day": 0, "hour": "06:00:00"}
        scene.world.arrive(
            setting.model_copy(update={"body": {**setting.body, "calibration_schedule": weekly}})
        )
        # The Clock runs on a coordinator's own computer, whose key she holds (UC-47 V1.2).
        scene.world.people.keys[scene.world.key] = scene.rules.coordinator
        return call_of(scene, "prepare_calibration", organisation=scene.world.people.organisation)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the organisation exists and its Clock is on."""
        organisation = str(call.arguments["organisation"])
        if precondition.identifier == "P1":
            return (
                self.scene.row("SELECT 1 FROM consensus_rule WHERE organisation = ?", organisation)
                is not None
            )
        found = self.scene.row(
            "SELECT calibration_clock_on FROM organisation_settings WHERE organisation = ?",
            organisation,
        )
        return found == (1,)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Land the preparation and read whom it tells: every coordinator, and no values (Q1)."""
        assert result is None
        del clause, call  # Q1 is the one clause, and the record names whom it tells.
        (record,) = self.scene.land_written()
        told = self.scene.row(
            "SELECT coordinators FROM calibration_prepared WHERE id = ?", str(record.identifier)
        )
        return (
            told == (json.dumps([str(self.scene.rules.coordinator)]),)
            and set(record.body) == {"organisation", "coordinators"}
            and self.scene.row("SELECT 1 FROM calibration") is None
        )


@dataclass
class ReturnToCalibrationBinding(_Binding):
    """The contract binding of return_to_calibration."""

    def arrange(self, clause: Clause) -> Call:
        """Accept a calibration of the confirmed fields, whose values the return copies.

        Args:
            clause: The clause to arrange; every clause takes the same state.

        Returns:
            The service and the arguments of the call.
        """
        del clause  # The contract states no exception, so one state serves every clause.
        scene = self.scene
        preview = scene.preview()
        scene.world.service.accept_calibration(scene.rules.coordinator, preview)
        scene.land_written()
        return call_of(
            scene,
            "return_to_calibration",
            coordinator=scene.rules.coordinator,
            target=preview.calibration,
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the coordinator and the target exist; she confirmed the warning (P3)."""
        if precondition.identifier == "P1":
            return self.is_coordinator(call.arguments["coordinator"])
        if precondition.identifier == "P2":
            target = call.arguments["target"]
            return (
                target is None
                or self.scene.row("SELECT 1 FROM calibration WHERE id = ?", str(target)) is not None
            )
        return True

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Land the return and read the new calibration against the target's values."""
        assert result is None
        target = call.arguments["target"]
        assert isinstance(target, uuid.UUID)
        reads = CalibrationReads(self.scene.world.own.connection)
        values = reads.values_of(CalibrationId(target))
        (record,) = self.scene.land_written()
        new = CalibrationId(uuid.UUID(str(record.body["calibration"])))
        assert values is not None
        return _calibration_holds(
            self.scene,
            _number(clause),
            new,
            record,
            replaced=CalibrationId(target),
            values=values,
        )
