"""The calibrations, audits and Clock preparations, as Annotation's own file keeps them.

A calibration counts from its arrival when it replaces the calibration counted at that arrival
and was computed under the rule version that rules then. Of two calibrations that replace the
same one, the first to arrive counts (D-710, UC-47 E2). The other stays in the history marked not
counted, and so does a calibration computed under a version that a newer one replaced before it
arrived (UC-47 E7): its row names its author and its arrival, and its values reach no vote. The
bus hands records in arrival order on every computer, so every computer keeps the same
calibrations (D-694, D-1091).

An audit counts once it arrives, and each of its disagreements then waits in the review queue
with the reason «disagreement of the audit» (UC-47 V3.2, D-739). The flagged annotators reach
the audit's row through their own record, which only coordinators' computers receive (D-960).

The reader ``CalibrationReads`` gives the service and the judge the calibration counted now and
the values of each calibration, so the commands and the handler read one statement of each table.
"""

import datetime as dt
import json
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.annotation.consensus.field_states import ruled_fields
from pacha.annotation.consensus.rule import arrival_order
from pacha.annotation.domain import (
    AuditFlags,
    CalibrationValues,
    FieldReliability,
    GroupReliability,
    ReliabilityParts,
    RoleAverage,
)
from pacha.annotation.sequence_fields import field_counted_on
from pacha.shared_kernel.dtos import ModelPrecisionFigure, PersonWeights
from pacha.shared_kernel.enumerations import AuditModel, ReviewReason, Role
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    FieldOfASequenceId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SpeciesGroupId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

COORDINATOR_RECORD_TYPES: Final = frozenset({AuditFlags.record_type})
"""Annotation's record types that the outbox's folder rule sends to the coordinators' folder.

The flags name the annotators who agree with the experts too often, so only coordinators read
them, in the folder that no annotator's computer receives (D-354, D-960, UC-47 V3.2)."""

CALIBRATION_TABLES: Final = (
    "calibration",
    "reliability",
    "group_reliability",
    "field_reliability",
    "drawing_weight",
    "model_precision",
    "role_average",
    "audit",
    "audit_disagreement",
    "calibration_prepared",
    "uncounted_calibration",
)
"""The tables that only this module's handlers write, which a replay clears and derives again."""

# The calibration counted now is the newest of the organisation, the one that no other replaced
# (the contracts' def «counted»). The organisation is that of the rule version it was computed
# under (A115).
_COUNTED: Final = (
    "SELECT c.id, c.number FROM calibration c JOIN consensus_rule r ON r.id = c.computed_under"
    " WHERE r.organisation = ?"
    " AND NOT EXISTS (SELECT 1 FROM calibration n WHERE n.replaced = c.id)"
)
_COUNTED_IN_FULL: Final = (
    "SELECT c.id, c.replaced, r.number, c.accepted_by, c.arrived_at, c.arrived_record, c.audit"
    " FROM calibration c JOIN consensus_rule r ON r.id = c.computed_under"
    " WHERE r.organisation = ?"
    " AND NOT EXISTS (SELECT 1 FROM calibration n WHERE n.replaced = c.id)"
)
_HISTORY: Final = (
    "SELECT c.id, c.accepted_by, c.arrived_at, c.arrived_record, 1 FROM calibration c"
    " JOIN consensus_rule r ON r.id = c.computed_under WHERE r.organisation = ?"
    " UNION ALL SELECT id, accepted_by, arrived_at, arrived_record, 0"
    " FROM uncounted_calibration WHERE organisation = ?"
)
_RELIABILITIES: Final = (
    "SELECT r.person, r.value, r.easy_score, r.hard_score, r.at_bound, g.species_group, f.field"
    " FROM reliability r LEFT JOIN group_reliability g ON g.id = r.id"
    " LEFT JOIN field_reliability f ON f.id = r.id WHERE r.calibration = ? ORDER BY r.id"
)
_INSERT_RELIABILITY: Final = (
    "INSERT INTO reliability (id, value, easy_score, hard_score, at_bound, person, calibration)"
    " VALUES (?, ?, ?, ?, ?, ?, ?)"
)


class _ReliabilityBody(BaseModel):
    """One reliability as Calibration.body writes it."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    person: PersonId
    value: float
    easy_score: float | None
    hard_score: float | None
    at_bound: bool


class _GroupBody(_ReliabilityBody):
    """A reliability for a species group."""

    species_group: SpeciesGroupId


class _FieldBody(_ReliabilityBody):
    """A reliability for a field other than the species."""

    field: ObservationFieldId


class _RoleBody(BaseModel):
    """A role's averages as Calibration.body writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    role: Role
    average: float
    easy_average: float
    hard_average: float
    pull_strength: float
    box_miss: float | None
    span_weight: float | None


class _CalibrationBody(BaseModel):
    """The keys of a calibration's body."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    calibration: CalibrationId
    organisation: OrganisationId
    computed_under: RecordId
    replaced: CalibrationId | None
    audit: RecordId | None
    group_reliabilities: tuple[_GroupBody, ...]
    field_reliabilities: tuple[_FieldBody, ...]
    drawing_weights: tuple[PersonWeights, ...]
    model_precisions: tuple[ModelPrecisionFigure, ...]
    role_averages: tuple[_RoleBody, ...]


class _DisagreementBody(BaseModel):
    """One disagreement as Audit.body writes it."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    found_by: AuditModel
    confidence: float
    field_of_a_sequence: FieldOfASequenceId
    preferred_value: FieldValueId


class _AuditBody(BaseModel):
    """The keys of an audit's body."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    organisation: OrganisationId
    ran_under: RecordId
    disagreements: tuple[_DisagreementBody, ...]


class _FlagsBody(BaseModel):
    """The keys of an audit's flags."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    audit: RecordId
    ran_under: RecordId
    annotators: frozenset[PersonId]


class _PreparedBody(BaseModel):
    """The keys of a preparation by the Clock."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    organisation: OrganisationId
    coordinators: frozenset[PersonId]


def _read[Body: BaseModel](kind: type[Body], record: Record) -> Body | None:
    # A body that breaks the format its class writes changes nothing: a handler that raised on
    # it would hold every later record back for good.
    try:
        return kind.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


def _counts(record: Record, arrival: ArrivalKey | None) -> bool:
    return arrival is not None and record.verdict is not Verdict.NOT_COUNTED


@dataclass(frozen=True)
class CountedCalibration:
    """The calibration that the rule counts now, without its values.

    Attributes:
        identifier: The calibration.
        replaced: The calibration that it replaced, or None for the first one.
        rule_version: The number of the rule version under which PACHA computed it.
        accepted_by: The coordinator who signed it.
        arrival: Its arrival, from which it counts.
        audit: The audit that she accepted with it, or None for a return (UC-47 V5.3).
    """

    identifier: CalibrationId
    replaced: CalibrationId | None
    rule_version: int
    accepted_by: PersonId
    arrival: ArrivalKey
    audit: RecordId | None


@dataclass(frozen=True)
class CalibrationInHistory:
    """One calibration of the history that a coordinator picks from (UC-47 V5.1).

    Attributes:
        identifier: The calibration.
        accepted_by: The coordinator who signed it.
        arrival: Its arrival.
        counted: Whether it counted from its arrival. A calibration that a later one replaced
            counted, and one that lost at its arrival never did (UC-47 E2, E7).
    """

    identifier: CalibrationId
    accepted_by: PersonId
    arrival: ArrivalKey
    counted: bool


class CalibrationReads:
    """Reads the calibrations that Annotation's file keeps."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def counted(self, organisation: OrganisationId) -> tuple[CalibrationId, int] | None:
        """Give the calibration that counts now, with its number.

        Args:
            organisation: The organisation whose rule it calibrates.

        Returns:
            Its identifier and number; None while no calibration counts.
        """
        found = self._connection.execute(_COUNTED, (str(organisation),)).fetchone()
        return None if found is None else (CalibrationId(uuid.UUID(str(found[0]))), int(found[1]))

    def counted_in_full(self, organisation: OrganisationId) -> CountedCalibration | None:
        """Give the calibration that counts now, with who signed it and what it replaced.

        Args:
            organisation: The organisation whose rule it calibrates.

        Returns:
            The calibration; None while no calibration counts.
        """
        found = self._connection.execute(_COUNTED_IN_FULL, (str(organisation),)).fetchone()
        if found is None:
            return None
        identifier, replaced, rule_version, accepted_by, stamp, record, audit = found
        return CountedCalibration(
            CalibrationId(uuid.UUID(str(identifier))),
            None if replaced is None else CalibrationId(uuid.UUID(str(replaced))),
            int(rule_version),
            PersonId(uuid.UUID(str(accepted_by))),
            _arrival(stamp, record),
            None if audit is None else RecordId(uuid.UUID(str(audit))),
        )

    def history(self, organisation: OrganisationId) -> list[CalibrationInHistory]:
        """List every calibration of the organisation that arrived, the newest first.

        Args:
            organisation: The organisation.

        Returns:
            The calibrations, those that never counted among them (UC-47 V5.1, E2).
        """
        rows = self._connection.execute(_HISTORY, (str(organisation), str(organisation)))
        found = [
            CalibrationInHistory(
                CalibrationId(uuid.UUID(str(identifier))),
                PersonId(uuid.UUID(str(accepted_by))),
                _arrival(stamp, record),
                bool(counted),
            )
            for identifier, accepted_by, stamp, record, counted in rows
        ]
        return sorted(found, key=lambda each: arrival_order(each.arrival), reverse=True)

    def answers_since(self, organisation: OrganisationId, instant: dt.datetime) -> int:
        """Count the answers of the organisation that arrived after an instant (UC-47 E5).

        Args:
            organisation: The organisation.
            instant: When PACHA computed the values she reviews.

        Returns:
            The answers whose arrival stamp is later.
        """
        found = self._connection.execute(
            "SELECT COUNT(*) FROM observation o JOIN field_of_a_sequence f"
            " ON f.id = o.field_of_a_sequence JOIN observation_field of ON of.id = f.field"
            " WHERE of.organisation = ? AND o.arrived_at > ?",
            (str(organisation), to_column(instant)),
        ).fetchone()
        return int(found[0])

    def values_of(self, calibration: CalibrationId) -> CalibrationValues | None:
        """Give the values that a calibration sets, which a return copies (D-711).

        Args:
            calibration: The calibration.

        Returns:
            Its values; None when the file keeps no such calibration.
        """
        connection = self._connection
        kept = connection.execute("SELECT 1 FROM calibration WHERE id = ?", (str(calibration),))
        if kept.fetchone() is None:
            return None
        groups: list[GroupReliability] = []
        fields: list[FieldReliability] = []
        for person, value, easy, hard, at_bound, group, field in connection.execute(
            _RELIABILITIES, (str(calibration),)
        ):
            common: ReliabilityParts = {
                "person": PersonId(uuid.UUID(str(person))),
                "value": float(value),
                "easy_score": None if easy is None else float(easy),
                "hard_score": None if hard is None else float(hard),
                "at_bound": bool(at_bound),
            }
            if group is not None:
                groups.append(
                    GroupReliability(**common, species_group=SpeciesGroupId(uuid.UUID(str(group))))
                )
            else:
                fields.append(
                    FieldReliability(**common, field=ObservationFieldId(uuid.UUID(str(field))))
                )
        return CalibrationValues(
            group_reliabilities=tuple(groups),
            field_reliabilities=tuple(fields),
            drawing_weights=self._weights(calibration),
            model_precisions=self._precisions(calibration),
            role_averages=self._roles(calibration),
        )

    def _weights(self, calibration: CalibrationId) -> tuple[PersonWeights, ...]:
        rows = self._connection.execute(
            "SELECT person, box_weight, span_weight FROM drawing_weight"
            " WHERE calibration = ? ORDER BY person",
            (str(calibration),),
        )
        return tuple(
            PersonWeights(
                person=PersonId(uuid.UUID(str(person))),
                box_weight=float(box),
                span_weight=float(span),
            )
            for person, box, span in rows
        )

    def _precisions(self, calibration: CalibrationId) -> tuple[ModelPrecisionFigure, ...]:
        rows = self._connection.execute(
            "SELECT model, value, precision FROM model_precision"
            " WHERE calibration = ? ORDER BY model, value",
            (str(calibration),),
        )
        return tuple(
            ModelPrecisionFigure(
                model=ModelId(uuid.UUID(str(model))), category=str(value), precision=float(p)
            )
            for model, value, p in rows
        )

    def _roles(self, calibration: CalibrationId) -> tuple[RoleAverage, ...]:
        rows = self._connection.execute(
            "SELECT role, average, easy_average, hard_average, pull_strength, box_miss,"
            " span_weight FROM role_average WHERE calibration = ? ORDER BY role",
            (str(calibration),),
        )
        return tuple(
            RoleAverage(
                role=Role(str(role)),
                average=float(average),
                easy_average=float(easy),
                hard_average=float(hard),
                pull_strength=float(strength),
                box_miss=None if box is None else float(box),
                span_weight=None if span is None else float(span),
            )
            for role, average, easy, hard, strength, box, span in rows
        )


def _arrival(stamp: object, record: object) -> ArrivalKey:
    return ArrivalKey(dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record))))


def computed_at(calibration: CalibrationId) -> dt.datetime:
    """Read when PACHA computed a preview from the identifier it made then.

    The identifier is a UUID version 7, whose first 48 bits hold the milliseconds since 1970 of
    the trusted time at which it was made (D-371, pacha.shared_kernel.records.new_record_id).

    Args:
        calibration: The preview's identifier.

    Returns:
        The instant, in UTC.
    """
    milliseconds = calibration.int >> 80
    return dt.datetime(1970, 1, 1, tzinfo=dt.UTC) + dt.timedelta(milliseconds=milliseconds)


class CalibrationHandler:
    """Puts a calibration in force at its arrival, when it replaces the calibration counted then.

    The subscriber composes this handler with the judge, which then reads every field of the
    organisation again with the new values, in both directions (D-731,
    pacha.annotation.consensus.field_states.calibrated_fields).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the calibration and its values once its record arrives and counts.

        Args:
            record: The calibration's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_CalibrationBody, record)
        if not _counts(record, arrival) or body is None or arrival is None:
            return
        connection = self._connection
        identifier = str(body.calibration)
        # A second handing finds the calibration's own row, which now counts, so it writes
        # nothing again (C52 of D-1079).
        if connection.execute("SELECT 1 FROM calibration WHERE id = ?", (identifier,)).fetchone():
            return
        counted = CalibrationReads(connection).counted(body.organisation)
        ruling = connection.execute(
            "SELECT id FROM consensus_rule WHERE organisation_ruled = ?", (str(body.organisation),)
        ).fetchone()
        # The first calibration to replace the counted one wins (D-710). When a newer version of
        # the rule arrived first, the version she computed under rules no more (UC-47 E7).
        replaces_counted = (None if counted is None else counted[0]) == body.replaced
        if not replaces_counted or ruling is None or str(ruling[0]) != str(body.computed_under):
            # A second handing finds the row, so the history names the calibration once.
            connection.execute(
                "INSERT OR IGNORE INTO uncounted_calibration (id, organisation, accepted_by,"
                " arrived_at, arrived_record) VALUES (?, ?, ?, ?, ?)",
                (
                    identifier,
                    str(body.organisation),
                    str(record.author),
                    to_column(arrival.stamp),
                    str(record.identifier),
                ),
            )
            return
        connection.execute(
            "INSERT INTO calibration (id, signed_at, arrived_at, number, accepted_by,"
            " weighed_people, computed_under, replaced, audit, arrived_record)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                identifier,
                to_column(record.time),
                to_column(arrival.stamp),
                1 if counted is None else counted[1] + 1,
                str(record.author),
                json.dumps(sorted(str(each.person) for each in body.drawing_weights)),
                str(body.computed_under),
                to_column(body.replaced),
                to_column(body.audit),
                str(record.identifier),
            ),
        )
        self._write_values(body)

    def _write_values(self, body: _CalibrationBody) -> None:
        connection = self._connection
        calibration = str(body.calibration)
        for group in body.group_reliabilities:
            row = _row(calibration, "group", group.person, group.species_group)
            connection.execute(_INSERT_RELIABILITY, _reliability(row, group, calibration))
            connection.execute(
                "INSERT INTO group_reliability (id, species_group) VALUES (?, ?)",
                (row, str(group.species_group)),
            )
        for field in body.field_reliabilities:
            row = _row(calibration, "field", field.person, field.field)
            connection.execute(_INSERT_RELIABILITY, _reliability(row, field, calibration))
            connection.execute(
                "INSERT INTO field_reliability (id, field) VALUES (?, ?)", (row, str(field.field))
            )
        connection.executemany(
            "INSERT INTO drawing_weight (id, box_miss, box_weight, span_weight, calibration,"
            " person) VALUES (?, ?, ?, ?, ?, ?)",
            [
                # Her box miss is the inverse of her box weight (Q23, D-709).
                (
                    _row(calibration, "weight", w.person),
                    1 / w.box_weight,
                    w.box_weight,
                    w.span_weight,
                    calibration,
                    str(w.person),
                )
                for w in body.drawing_weights
            ],
        )
        connection.executemany(
            "INSERT INTO model_precision (id, precision, model, calibration, value)"
            " VALUES (?, ?, ?, ?, ?)",
            [
                # The category of a precision is the identifier of the value it names (A128).
                (
                    _row(calibration, "precision", m.model, m.category),
                    m.precision,
                    str(m.model),
                    calibration,
                    m.category,
                )
                for m in body.model_precisions
            ],
        )
        connection.executemany(
            "INSERT INTO role_average (id, average, easy_average, hard_average, pull_strength,"
            " box_miss, span_weight, calibration, role) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    _row(calibration, "role", r.role.value),
                    r.average,
                    r.easy_average,
                    r.hard_average,
                    r.pull_strength,
                    r.box_miss,
                    r.span_weight,
                    calibration,
                    r.role.value,
                )
                for r in body.role_averages
            ],
        )


class AuditHandler:
    """Keeps an audit and places each of its disagreements in the review queue (UC-47 V3.2)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the audit, its disagreements and their entries once its record arrives.

        Args:
            record: The audit's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_AuditBody, record)
        if not _counts(record, arrival) or body is None or arrival is None:
            return
        audit = str(record.identifier)
        _insert_audit(self._connection, audit, record.time, body.ran_under)
        for each in body.disagreements:
            field = str(each.field_of_a_sequence)
            # The computer that ran the audit may not have known yet that two tracks are one
            # animal, and an expert answers the animal's field (UC-37).
            counted_on, named_field = field_counted_on(self._connection, each.field_of_a_sequence)
            self._connection.execute(
                "INSERT OR IGNORE INTO audit_disagreement (id, found_by, confidence, audit,"
                " field_of_a_sequence, preferred_value, named_field) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    _row(audit, "disagreement", field),
                    each.found_by.value,
                    each.confidence,
                    audit,
                    str(counted_on),
                    str(each.preferred_value),
                    to_column(named_field),
                ),
            )
            # The disagreement enters the review queue at the audit's arrival, so every computer
            # places it at the same instant (D-371, D-739). It waits from then on, whatever the
            # field's state, because the bus hands records in arrival order: no answer that ends
            # the wait can be here before the audit. The judge ends the wait at such an answer
            # (D-731, D-1091).
            self._connection.execute(
                "INSERT OR IGNORE INTO review_queue_entry (id, reason, entered_queue_at, waiting,"
                " raised_by, field_of_a_sequence, entered_queue_record, named_field)"
                " VALUES (?, ?, ?, 1, NULL, ?, ?, ?)",
                (
                    _row(audit, "queue", field),
                    ReviewReason.DISAGREEMENT_OF_THE_AUDIT.value,
                    to_column(arrival.stamp),
                    str(counted_on),
                    audit,
                    to_column(named_field),
                ),
            )


class AuditFlagsHandler:
    """Writes the flagged annotators into their audit's row (A118, D-960).

    The flags and the audit travel in one act, whose records may arrive in either order inside
    their file, so either handler may write the audit's row first.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the flags once their record arrives.

        Args:
            record: The flags' record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_FlagsBody, record)
        if not _counts(record, arrival) or body is None:
            return
        audit = str(body.audit)
        _insert_audit(self._connection, audit, record.time, body.ran_under)
        self._connection.execute(
            "UPDATE audit SET flagged_annotators = ? WHERE id = ?",
            (json.dumps(sorted(str(person) for person in body.annotators)), audit),
        )


class CalibrationPreparedHandler:
    """Keeps the Clock's preparation, which saves no values (UC-47 V1.2, D-712)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the preparation once its record arrives.

        Args:
            record: The preparation's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_PreparedBody, record)
        if not _counts(record, arrival) or body is None:
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO calibration_prepared (id, organisation, coordinators)"
            " VALUES (?, ?, ?)",
            (
                str(record.identifier),
                str(body.organisation),
                json.dumps(sorted(str(person) for person in body.coordinators)),
            ),
        )


def _insert_audit(
    connection: sqlite3.Connection, audit: str, made_at: dt.datetime, ran_under: RecordId
) -> None:
    # The act's time is the audit's time, which both of its records carry (D-371).
    connection.execute(
        "INSERT OR IGNORE INTO audit (id, made_at, flagged_annotators, ran_under)"
        " VALUES (?, ?, '[]', ?)",
        (audit, to_column(made_at), str(ran_under)),
    )


def _row(calibration: str, kind: str, *parts: object) -> str:
    # Each row's identifier follows from its calibration and what it describes, so every
    # computer and every replay give the same identifier (C52 of D-1079).
    name = ": ".join(str(part) for part in (kind, *parts))
    return str(uuid.uuid5(uuid.UUID(calibration), f"annotation: {name}"))


def _reliability(
    row: str, given: _ReliabilityBody, calibration: str
) -> tuple[str, float, float | None, float | None, int, str, str]:
    return (
        row,
        given.value,
        given.easy_score,
        given.hard_score,
        int(given.at_bound),
        str(given.person),
        calibration,
    )


def calibrated_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give every field of the organisation once a calibration comes into force (D-731).

    A calibration that waits, that does not count or that lost to an earlier one keeps no row,
    so it changes no reading and names no field (UC-47 E2, E7).

    Args:
        connection: The connection to Annotation's own file.
        record: The calibration's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields of a sequence of the organisation, or nothing.
    """
    calibration = record.body.get("calibration")
    kept = connection.execute(
        "SELECT 1 FROM calibration WHERE id = ? AND arrived_record = ?",
        (str(calibration), str(record.identifier)),
    ).fetchone()
    return [] if kept is None else ruled_fields(connection, record, arrival)
