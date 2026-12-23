"""The calibrations that counted, as the vote of one observation field reads them.

A calibration counts from its arrival, as a version of the rule does, and an accepted calibration
judges every field again with its numbers (D-731). The judge therefore follows one line of
arrivals: each version of the rule and each calibration, in the order that every computer shares
(D-694, D-1091). At each arrival the vote reads the version in force with the calibration in
force. For example, version 1 arrives at 08:00, calibration cal-1 at 09:00 and version 2 at 10:00:
answers that arrived at 09:30 count at cal-1's figures under version 1, and version 2's arrival
reads them again at cal-1's figures under version 2 (UC-47 E7).
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final

from pacha.annotation.consensus.judgement import RuleVersion, RuleVersions
from pacha.annotation.consensus.rule import (
    FigurePoints,
    LearnedPoints,
    Points,
    arrival_order,
    points_of,
)
from pacha.annotation.consensus.taxa import NO_PLACEMENT, Placement
from pacha.shared_kernel.enumerations import FieldKind
from pacha.shared_kernel.identifiers import (
    CalibrationId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SpeciesGroupId,
)
from pacha.shared_kernel.values import ArrivalKey

LAST_RECORD: Final = RecordId(uuid.UUID(int=(1 << 128) - 1))
"""The highest record identifier, which puts what a preview proposes after every record of its
instant, so it judges every answer that had arrived (D-1091)."""

_COUNTED: Final = (
    "SELECT c.id, c.arrived_at, c.arrived_record FROM calibration c"
    " JOIN consensus_rule r ON r.id = c.computed_under WHERE r.organisation = ?"
)
_FIELD_FIGURES: Final = (
    "SELECT r.person, r.value FROM reliability r JOIN field_reliability f ON f.id = r.id"
    " WHERE r.calibration = ? AND f.field = ?"
)
_GROUP_FIGURES: Final = (
    "SELECT r.person, g.species_group, r.value FROM reliability r"
    " JOIN group_reliability g ON g.id = r.id WHERE r.calibration = ?"
)


@dataclass(frozen=True)
class Weights:
    """The weights of one rule version that turn a reliability into points of the vote.

    Attributes:
        animal: The weight of an animal answer.
        blank: The weight of a blank answer.
    """

    animal: float
    blank: float


@dataclass(frozen=True)
class VersionArrival:
    """One rule version as the judge reads it, with its arrival.

    Attributes:
        arrival: The arrival of its record, from which it ruled.
        version: Its parameters and its sensitive values for one observation field.
        weights: Its weights of an animal and a blank answer.
        identifier: The identifier of its record, which keys the points it gives.
        placement: The species group in which it places each value of a species field. A species
            answer counts at its author's figure for that group (D-715).
    """

    arrival: ArrivalKey
    version: RuleVersion
    weights: Weights
    identifier: RecordId
    placement: Placement = NO_PLACEMENT


@dataclass(frozen=True)
class ProposedCalibration:
    """A calibration that a coordinator reviews and has not signed (UC-47 main.2, V5.2).

    Attributes:
        identifier: The identifier that the preview gives it.
        groups: Each person's reliability on the species of each group.
        fields: Each person's reliability on each field other than the species.
        stamp: The trusted time of the review, at which it would arrive.
    """

    identifier: CalibrationId
    groups: Mapping[tuple[PersonId, SpeciesGroupId], float]
    fields: Mapping[tuple[PersonId, ObservationFieldId], float]
    stamp: dt.datetime

    def arriving_after(self, arrivals: Iterable[ArrivalKey]) -> ArrivalKey:
        """Give the arrival that puts it after every version and calibration that arrived.

        A notary may stamp one of them after this computer's clock, and she reviews these values
        over all of them, so the proposed calibration takes the latest stamp (D-694, D-1091).

        Args:
            arrivals: The arrivals of the versions and the calibrations.

        Returns:
            Its arrival key.
        """
        return ArrivalKey(max([self.stamp, *(key.stamp for key in arrivals)]), LAST_RECORD)


class Calibrations:
    """Reads the calibrations that counted and gives each arrival its calibration's points.

    One instance serves the handling of one record, as FieldStates does, so it reads each
    calibration's figures once per observation field and rule version (QA-8).
    """

    def __init__(
        self, connection: sqlite3.Connection, proposed: ProposedCalibration | None = None
    ) -> None:
        """Keep the connection to the module's own file, inside the subscriber's transaction.

        Args:
            connection: The connection to Annotation's own file.
            proposed: A calibration that no coordinator signed, which joins every line last; only
                a preview passes one.
        """
        self._connection = connection
        self._proposed = proposed
        self._arrivals: dict[OrganisationId, list[tuple[ArrivalKey, CalibrationId]]] = {}
        self._points: dict[tuple[CalibrationId, RecordId, ObservationFieldId], LearnedPoints] = {}

    def follow(
        self,
        organisation: OrganisationId,
        observation_field: ObservationFieldId,
        kind: FieldKind,
        versions: Sequence[VersionArrival],
    ) -> RuleVersions:
        """Merge the versions and the calibrations into one line of arrivals.

        Args:
            organisation: The organisation whose rule they are.
            observation_field: The field whose figures the vote reads.
            kind: The field's kind; only a species field reads the figures per species group.
            versions: Each version, sorted by arrival; the first rules before every other.

        Returns:
            The versions in force at each arrival, each with the calibration in force at it.
        """
        calibrations = list(self._arrivals_of(organisation))
        if self._proposed is not None:
            arrived = [each.arrival for each in versions] + [key for key, _ in calibrations]
            calibrations.append((self._proposed.arriving_after(arrived), self._proposed.identifier))
        if not calibrations:
            return RuleVersions(
                versions[0].version, tuple((each.arrival, each.version) for each in versions[1:])
            )
        entries = sorted(
            [(each.arrival, index, True) for index, each in enumerate(versions)]
            + [(arrival, index, False) for index, (arrival, _) in enumerate(calibrations)],
            key=lambda entry: arrival_order(entry[0]),
        )
        version = 0
        calibration: CalibrationId | None = None
        line: list[tuple[ArrivalKey, RuleVersion]] = []
        for arrival, index, is_version in entries:
            if is_version:
                version = index
            else:
                calibration = calibrations[index][1]
            line.append(
                (arrival, self._under(versions[version], calibration, observation_field, kind))
            )
        return RuleVersions(line[0][1], tuple(line[1:]))

    def known_at(
        self,
        organisation: OrganisationId,
        observation_field: ObservationFieldId,
        kind: FieldKind,
        version: VersionArrival,
        instant: ArrivalKey,
    ) -> RuleVersion:
        """Give one version of the rule with the calibration that was in force at an arrival.

        Args:
            organisation: The organisation whose rule it is.
            observation_field: The field whose figures the vote reads.
            kind: The field's kind.
            version: The version.
            instant: The arrival; a calibration that arrived after it stays out (D-740).

        Returns:
            The version, at the roles' starting values when no calibration had arrived.
        """
        known = [
            calibration
            for arrival, calibration in self._arrivals_of(organisation)
            if arrival_order(arrival) <= arrival_order(instant)
        ]
        return self._under(version, known[-1] if known else None, observation_field, kind)

    def _under(
        self,
        version: VersionArrival,
        calibration: CalibrationId | None,
        observation_field: ObservationFieldId,
        kind: FieldKind,
    ) -> RuleVersion:
        if calibration is None:
            return version.version
        key = (calibration, version.identifier, observation_field)
        if key not in self._points:
            self._points[key] = self._learned(calibration, version, observation_field, kind)
        rule = replace(version.version.rule, learned=self._points[key])
        return replace(version.version, rule=rule)

    def _learned(
        self,
        calibration: CalibrationId,
        version: VersionArrival,
        observation_field: ObservationFieldId,
        kind: FieldKind,
    ) -> LearnedPoints:
        weights = version.weights
        fields = {
            person: _figure(value, weights)
            for person, value in self._field_figures(calibration, observation_field)
        }
        groups: dict[tuple[PersonId, SpeciesGroupId], Points] = {}
        if kind is FieldKind.SPECIES:
            groups = {
                named: points_of(value, weights.animal)
                for named, value in self._group_figures(calibration).items()
            }
        # The role averages stay out of the vote: they are the targets of the pull, and a person
        # without a figure keeps her role's starting value in the version (D-695, D-722).
        return LearnedPoints(fields, groups, version.placement)

    def _field_figures(
        self, calibration: CalibrationId, observation_field: ObservationFieldId
    ) -> list[tuple[PersonId, float]]:
        # A proposed calibration has no row, so its figures come from the review itself.
        if self._proposed is not None and calibration == self._proposed.identifier:
            return [
                (person, value)
                for (person, asked), value in self._proposed.fields.items()
                if asked == observation_field
            ]
        rows = self._connection.execute(_FIELD_FIGURES, (str(calibration), str(observation_field)))
        return [(PersonId(uuid.UUID(str(person))), float(value)) for person, value in rows]

    def _group_figures(
        self, calibration: CalibrationId
    ) -> Mapping[tuple[PersonId, SpeciesGroupId], float]:
        if self._proposed is not None and calibration == self._proposed.identifier:
            return self._proposed.groups
        return {
            (PersonId(uuid.UUID(str(person))), SpeciesGroupId(uuid.UUID(str(group)))): float(value)
            for person, group, value in self._connection.execute(
                _GROUP_FIGURES, (str(calibration),)
            )
        }

    def _arrivals_of(self, organisation: OrganisationId) -> list[tuple[ArrivalKey, CalibrationId]]:
        if organisation not in self._arrivals:
            rows = self._connection.execute(_COUNTED, (str(organisation),)).fetchall()
            arrivals = [
                (
                    ArrivalKey(
                        dt.datetime.fromisoformat(str(arrived_at)), RecordId(uuid.UUID(str(record)))
                    ),
                    CalibrationId(uuid.UUID(str(identifier))),
                )
                for identifier, arrived_at, record in rows
            ]
            # Every computer orders the calibrations by their arrival keys, as it orders the
            # answers (D-694, D-1091).
            arrivals.sort(key=lambda each: arrival_order(each[0]))
            self._arrivals[organisation] = arrivals
        return self._arrivals[organisation]


def _figure(reliability: float, weights: Weights) -> FigurePoints:
    # A figure on a field other than the species weighs a blank at the version's blank weight,
    # as the starting values do (D-731).
    return FigurePoints(
        points_of(reliability, weights.animal), points_of(reliability, weights.blank)
    )
