"""The versions of the consensus rule, as Annotation's own file keeps them.

A version is in force from its arrival until the next version's arrival (D-371, D-908, D-1095).
The handler writes a version once its record arrives and counts, and the version it replaces
stops ruling at that instant. Two coordinators may sign a change over the same version on two
computers. The first change to arrive counts. The other stays in the history of records, not
counted, and keeps no row here (UC-37 E3.1, D-370, D-698). The bus hands records in arrival
order on every computer, so every computer keeps the same versions (D-694, D-1091).

The reader ``RuleReads`` gives the service the version in force, so the command and the handler
read one statement of each table.
"""

import datetime as dt
import json
import math
import sqlite3
import uuid
from collections.abc import Iterable
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, ValidationError

from pacha.annotation.consensus.rule import MILLIONTHS
from pacha.annotation.defaults import RULE_PARAMETERS, RuleValues
from pacha.annotation.domain import ConsensusRule, RuleSettings
from pacha.annotation.proposal_states import accept
from pacha.shared_kernel.dtos import (
    AcceptedRank,
    NumberFieldLimits,
    RestrictedFieldAgreement,
    SpeciesThreat,
)
from pacha.shared_kernel.enumerations import TaxonRank, ThreatCategory
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    RuleVersionNumber,
    SpeciesGroupId,
    SpeciesId,
    ThreatCategoryProposalId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Interval

RULE_SETTING_TABLES: Final = (
    "field_consensus_setting",
    "group_consensus_setting",
    "species_consensus_setting",
)
"""The setting tables that only this module's handler writes, which a replay clears.

The settings of the number fields share their table with the settings that a new field's record
gives, so ``FIELD_TABLES`` of pacha.annotation.field_records lists that table.
"""

# The 18 parameters are the columns of the same names, in the order of RULE_PARAMETERS, which
# the handler and the reader follow.
# A version rules its organisation while organisation_ruled names it (A204). A version that lost
# on arrival keeps no row, so the version replaced must still rule when the change arrives.
_RULING: Final = (
    "SELECT id, number, signed_at, signed_by, ordinary_target,sensitive_target,"
    " annotator_starting_reliability,expert_starting_reliability,minimum_agreeing_people,"
    " animal_answer_weight,blank_answer_weight,blank_minimum_annotators,"
    " detector_blank_weight,answers_before_experts,sensitive_species_experts,"
    " annotators_beside_one_expert,individual_needs_expert,count_tolerance_share,"
    " blank_audit_share,random_check_share,audit_line,box_match_overlap"
    " FROM consensus_rule WHERE organisation_ruled = ?"
)
# The values of the version that a version replaced, read by the identifier of the version that
# replaced it (A205).
_REPLACED: Final = (
    "SELECT id, number, signed_at, signed_by, ordinary_target,sensitive_target,"
    " annotator_starting_reliability,expert_starting_reliability,minimum_agreeing_people,"
    " animal_answer_weight,blank_answer_weight,blank_minimum_annotators,"
    " detector_blank_weight,answers_before_experts,sensitive_species_experts,"
    " annotators_beside_one_expert,individual_needs_expert,count_tolerance_share,"
    " blank_audit_share,random_check_share,audit_line,box_match_overlap"
    " FROM consensus_rule WHERE id = (SELECT replaces FROM consensus_rule WHERE id = ?)"
)
# The span of the version replaced ends where the new version's span starts (C12, D-1095).
_STOP_RULING: Final = (
    "UPDATE consensus_rule SET organisation_ruled = NULL,"
    " in_force = json_set(in_force, '$.end', ?) WHERE id = ?"
)
_INSERT_RULE: Final = (
    "INSERT INTO consensus_rule (ordinary_target,sensitive_target,"
    " annotator_starting_reliability,expert_starting_reliability,minimum_agreeing_people,"
    " animal_answer_weight,blank_answer_weight,blank_minimum_annotators,"
    " detector_blank_weight,answers_before_experts,sensitive_species_experts,"
    " annotators_beside_one_expert,individual_needs_expert,count_tolerance_share,"
    " blank_audit_share,random_check_share,audit_line,box_match_overlap,"
    " id, number, signed_at, arrived_at, in_force, organisation, organisation_ruled,"
    " signed_by, replaces, arrived_record)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
    " ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
# The species of an organisation are the values of its species fields; Annotation keeps no other
# link from a species to an organisation. The version that rules the organisation decides each
# one's sensitive mark, which the consensus rule reads (D-696, D-948).
_MARK_SENSITIVE: Final = (
    "UPDATE species SET sensitive = EXISTS (SELECT 1 FROM species_consensus_setting c"
    "  JOIN consensus_rule r ON r.id = c.consensus_rule"
    "  WHERE r.organisation_ruled = :organisation AND c.species = species.id AND c.sensitive = 1)"
    " WHERE id IN (SELECT v.id FROM field_value v JOIN observation_field o ON o.id = v.field"
    "  WHERE o.organisation = :organisation)"
)


class _NumberFieldBody(BaseModel):
    """A number field's setting as the body writes it; None marks an open upper end."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    field: ObservationFieldId
    range_low: float
    range_high: float | None
    tolerance: float


class _RuleBody(BaseModel):
    """The keys of a version's body, as ConsensusRule.body writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    organisation: OrganisationId
    replaces: RuleVersionNumber
    values: dict[str, JsonValue]
    number_fields: tuple[_NumberFieldBody, ...]
    restricted_fields: tuple[RestrictedFieldAgreement, ...]
    accepted_ranks: tuple[AcceptedRank, ...]
    species: tuple[SpeciesThreat, ...]
    accepted_proposals: frozenset[ThreatCategoryProposalId]


_VALUES: Final = TypeAdapter(RuleValues)
# Strict mode refuses a boolean and a float, so only whole millionths read back (D-1044, D-1047).
_MILLIONTHS: Final = TypeAdapter(int)


def read_version(record: Record) -> tuple[RuleVersionNumber, ConsensusRule] | None:
    """Read a version's record into the number it replaces and the version itself.

    The detector's vote travels in whole millionths of a point, so it reads back exactly
    (D-1044). The version's number is one above the number it replaces.

    Args:
        record: The version's record.

    Returns:
        The number replaced and the version; None when the body breaks the format that
        ConsensusRule.body writes. A handler that raised on such a body would hold every later
        record back for good.
    """
    try:
        body = _RuleBody.model_validate_json(json.dumps(record.body))
        given = dict(body.values)
        millionths = _MILLIONTHS.validate_python(
            given.pop("detector_blank_weight_millionths"), strict=True
        )
        given["detector_blank_weight"] = millionths / MILLIONTHS
        values = _VALUES.validate_json(json.dumps(given), strict=True)
    except (KeyError, ValidationError):
        return None
    settings = RuleSettings(
        number_fields=tuple(
            NumberFieldLimits(
                field=each.field,
                range_low=each.range_low,
                range_high=math.inf if each.range_high is None else each.range_high,
                tolerance=each.tolerance,
            )
            for each in body.number_fields
        ),
        restricted_fields=body.restricted_fields,
        accepted_ranks=body.accepted_ranks,
        species=body.species,
        accepted_proposals=body.accepted_proposals,
    )
    version = ConsensusRule(
        id=RecordId(record.identifier),
        number=RuleVersionNumber(body.replaces + 1),
        organisation=body.organisation,
        signed_by=record.author,
        signed_at=record.time,
        values=values,
        settings=settings,
    )
    return body.replaces, version


def mark_species(connection: sqlite3.Connection, organisation: OrganisationId) -> None:
    """Mark each species of the organisation sensitive as the version that rules it says.

    A version that comes into force marks them, and so does the arrival of a species' value,
    which may come after the version that lists the species. Either order of arrival therefore
    gives every computer the same mark (C52 of D-1079).

    Args:
        connection: Annotation's own file, inside the handler's transaction.
        organisation: The organisation whose species are marked.
    """
    connection.execute(_MARK_SENSITIVE, {"organisation": str(organisation)})


class ConsensusRuleHandler:
    """Puts a version of the rule in force at its arrival, when it replaces the version in force.

    The version replaced stops ruling at the same instant, and its span in force closes there
    (A204). A version that waits changes nothing. A version that the arrival check refused keeps
    no row, and so does a change over a version that no longer rules, which lost to an earlier
    change (UC-37 E3.1, D-698). The subscriber composes this handler with the judge, which then
    reads every field of the organisation again under the new version (D-694,
    pacha.annotation.consensus.field_states.versioned_fields).

    A replay clears the versions, the proposals and the species, and derives them again from
    their records in arrival order. Each version takes in only the proposals that are still
    Pending at its arrival (pacha.annotation.proposal_states), and each species takes the mark of
    the version in force at its arrival. So every computer derives the same rows from the same
    arrivals, even when a version stops counting in a replay (C52 of D-1079, D-370).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Put a version in force once its record arrives and counts.

        Args:
            record: The version's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is None or record.verdict is Verdict.NOT_COUNTED:
            return
        read = read_version(record)
        if read is None:
            return
        replaces, version = read
        self._put_in_force(version, replaces, arrival, RecordId(record.identifier))

    def _put_in_force(
        self,
        version: ConsensusRule,
        replaces: RuleVersionNumber,
        arrival: ArrivalKey,
        arrived_record: RecordId,
    ) -> None:
        """Write a version over the one it replaces, its settings, its proposals and its marks."""
        ruling = self._connection.execute(
            "SELECT id FROM consensus_rule WHERE organisation_ruled = ? AND number = ?",
            (str(version.organisation), replaces),
        ).fetchone()
        # A change over a version that no longer rules lost to an earlier change (D-698), and a
        # second handing of a counted version finds its own version ruling in that place, so it
        # writes nothing again (C52 of D-1079).
        if ruling is None:
            return
        replaced = str(ruling[0])
        self._connection.execute(_STOP_RULING, (to_column(arrival.stamp), replaced))
        self._connection.execute(
            _INSERT_RULE,
            (
                *(to_column(getattr(version.values, name)) for name in RULE_PARAMETERS),
                str(version.id),
                version.number,
                to_column(version.signed_at),
                to_column(arrival.stamp),
                to_column(Interval(arrival.stamp, None)),
                str(version.organisation),
                str(version.organisation),
                str(version.signed_by),
                replaced,
                str(arrived_record),
            ),
        )
        rows = _SettingRows(self._connection, version.id)
        rows.write(version.settings)
        rows.carry_from(replaced)
        accept(self._connection, version.id, version.settings.accepted_proposals)
        mark_species(self._connection, version.organisation)


class _SettingRows:
    """Writes the setting rows of one version, each under an identifier that the version gives."""

    def __init__(self, connection: sqlite3.Connection, version: RecordId) -> None:
        self._connection = connection
        self._version = version

    def write(self, settings: RuleSettings) -> None:
        """Write one row for each setting that the version's record names (A238, A114, A207, A208).

        Args:
            settings: The version's settings.
        """
        rule = str(self._version)
        self._connection.executemany(
            "INSERT OR REPLACE INTO number_field_setting"
            " (id, range, tolerance, consensus_rule, number_field) VALUES (?, ?, ?, ?, ?)",
            [
                (
                    self._row("number field setting", each.field),
                    to_column(
                        Interval(
                            each.range_low, None if math.isinf(each.range_high) else each.range_high
                        )
                    ),
                    each.tolerance,
                    rule,
                    str(each.field),
                )
                for each in settings.number_fields
            ],
        )
        self._connection.executemany(
            "INSERT OR REPLACE INTO field_consensus_setting"
            " (id, agreeing_answers, consensus_rule, observation_field) VALUES (?, ?, ?, ?)",
            [
                (
                    self._row("field consensus setting", each.field),
                    each.agreeing_answers,
                    rule,
                    str(each.field),
                )
                for each in settings.restricted_fields
            ],
        )
        self._connection.executemany(
            "INSERT OR REPLACE INTO group_consensus_setting"
            " (id, accepted_rank, consensus_rule, species_group) VALUES (?, ?, ?, ?)",
            [
                (
                    self._row("group consensus setting", each.species_group),
                    each.rank.value,
                    rule,
                    str(each.species_group),
                )
                for each in settings.accepted_ranks
            ],
        )
        self._connection.executemany(
            "INSERT OR REPLACE INTO species_consensus_setting"
            " (id, iucn_category, national_category, sensitive, consensus_rule, species)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    self._row("species consensus setting", each.species),
                    None if each.iucn is None else each.iucn.value,
                    None if each.national is None else each.national.value,
                    to_column(each.sensitive),
                    rule,
                    str(each.species),
                )
                for each in settings.species
            ],
        )

    def carry_from(self, replaced: str) -> None:
        """Keep each setting of the version replaced whose field or group the new one leaves out.

        A field created or restricted, or a group added, after she read the rule would otherwise
        lose its setting when her version arrives, and the field would have no range in force.
        Species pass on only as she gives them, since leaving a species out takes its sensitive
        mark away by her choice (D-1000).

        Args:
            replaced: The identifier of the version replaced.
        """
        for kind, left_out, insert in _CARRIED:
            for row in self._connection.execute(
                left_out, (replaced, str(self._version))
            ).fetchall():
                self._connection.execute(
                    insert, (self._row(kind, uuid.UUID(str(row[0]))), str(self._version), *row)
                )

    def _row(self, kind: str, item: uuid.UUID) -> str:
        # Every computer derives the same identifier from the version and the item, so a second
        # handing and a replay find the same rows (C52 of D-1079).
        return str(uuid.uuid5(self._version, f"annotation: {kind}: {item}"))


# The settings that pass from one version to the next when the new version leaves their item
# out: the kind that derives the row's identifier, the rows left out and the copy's statement.
_CARRIED: Final = (
    (
        "number field setting",
        (
            "SELECT number_field, range, tolerance FROM number_field_setting"
            " WHERE consensus_rule = ? AND number_field NOT IN"
            " (SELECT number_field FROM number_field_setting WHERE consensus_rule = ?)"
        ),
        (
            "INSERT OR REPLACE INTO number_field_setting"
            " (id, consensus_rule, number_field, range, tolerance) VALUES (?, ?, ?, ?, ?)"
        ),
    ),
    (
        "field consensus setting",
        (
            "SELECT observation_field, agreeing_answers FROM field_consensus_setting"
            " WHERE consensus_rule = ? AND observation_field NOT IN"
            " (SELECT observation_field FROM field_consensus_setting WHERE consensus_rule = ?)"
        ),
        (
            "INSERT OR REPLACE INTO field_consensus_setting"
            " (id, consensus_rule, observation_field, agreeing_answers) VALUES (?, ?, ?, ?)"
        ),
    ),
    (
        "group consensus setting",
        (
            "SELECT species_group, accepted_rank FROM group_consensus_setting"
            " WHERE consensus_rule = ? AND species_group NOT IN"
            " (SELECT species_group FROM group_consensus_setting WHERE consensus_rule = ?)"
        ),
        (
            "INSERT OR REPLACE INTO group_consensus_setting"
            " (id, consensus_rule, species_group, accepted_rank) VALUES (?, ?, ?, ?)"
        ),
    ),
)


class RuleReads:
    """Reads the version of the rule in force from Annotation's own file."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def in_force(self, organisation: OrganisationId) -> ConsensusRule | None:
        """Read the version that rules the organisation, with every setting it gives.

        Args:
            organisation: The organisation.

        Returns:
            The version in force; None when the file holds no rule of the organisation, since
            its founding record has not reached this computer (D-1098).
        """
        row = self._connection.execute(_RULING, (str(organisation),)).fetchone()
        return None if row is None else self._version(row, organisation)

    def replaced(self, rule: ConsensusRule) -> ConsensusRule | None:
        """Read the version that one version replaced, with every setting it gives (A205).

        Args:
            rule: The version.

        Returns:
            The version it replaced; None for version 1, which replaced none.
        """
        row = self._connection.execute(_REPLACED, (str(rule.id),)).fetchone()
        return None if row is None else self._version(row, rule.organisation)

    # A row of the file holds the columns of _RULING, whose types SQLite gives at run time.
    def _version(self, row: tuple[Any, ...], organisation: OrganisationId) -> ConsensusRule:
        rule = str(row[0])
        values = RuleValues(
            **{
                name: bool(value) if name == "individual_needs_expert" else value
                for name, value in zip(RULE_PARAMETERS, row[4:], strict=True)
            }
        )
        return ConsensusRule(
            id=RecordId(uuid.UUID(rule)),
            number=RuleVersionNumber(int(row[1])),
            organisation=organisation,
            signed_by=PersonId(uuid.UUID(str(row[3]))),
            signed_at=_instant(row[2]),
            values=values,
            settings=RuleSettings(
                number_fields=tuple(self._number_fields(rule)),
                restricted_fields=tuple(
                    RestrictedFieldAgreement(
                        field=ObservationFieldId(uuid.UUID(str(field))),
                        agreeing_answers=int(str(count)),
                    )
                    for field, count in self._rows(
                        "SELECT observation_field, agreeing_answers FROM field_consensus_setting"
                        " WHERE consensus_rule = ? ORDER BY observation_field",
                        rule,
                    )
                ),
                accepted_ranks=tuple(
                    AcceptedRank(
                        species_group=SpeciesGroupId(uuid.UUID(str(group))),
                        rank=TaxonRank(str(rank)),
                    )
                    for group, rank in self._rows(
                        "SELECT species_group, accepted_rank FROM group_consensus_setting"
                        " WHERE consensus_rule = ? ORDER BY species_group",
                        rule,
                    )
                ),
                species=tuple(
                    SpeciesThreat(
                        species=SpeciesId(uuid.UUID(str(species))),
                        iucn=None if iucn is None else ThreatCategory(str(iucn)),
                        national=None if national is None else ThreatCategory(str(national)),
                        sensitive=bool(sensitive),
                    )
                    for species, iucn, national, sensitive in self._rows(
                        "SELECT species, iucn_category, national_category, sensitive"
                        " FROM species_consensus_setting WHERE consensus_rule = ? ORDER BY species",
                        rule,
                    )
                ),
                accepted_proposals=frozenset(
                    ThreatCategoryProposalId(uuid.UUID(str(proposal)))
                    for (proposal,) in self._rows(
                        "SELECT id FROM threat_category_proposal WHERE accepted_in = ?", rule
                    )
                ),
            ),
        )

    def sensitive_species(self, organisation: OrganisationId) -> frozenset[SpeciesId]:
        """Read the species that the version in force marks sensitive.

        Species.sensitive follows the version that rules now (D-696, D-948), so the species
        table holds the marks of that version.

        Args:
            organisation: The organisation, whose species field lists the species.

        Returns:
            The sensitive species.
        """
        rows = self._connection.execute(
            "SELECT s.id FROM species s JOIN field_value v ON v.id = s.id"
            " JOIN observation_field o ON o.id = v.field"
            " WHERE o.organisation = ? AND s.sensitive = 1",
            (str(organisation),),
        )
        return frozenset(SpeciesId(uuid.UUID(str(row[0]))) for row in rows)

    def _number_fields(self, rule: str) -> Iterable[NumberFieldLimits]:
        # A number field created without a highest value keeps an open end, which the setting
        # gives as infinity (UC-43, D-803).
        for field, span, tolerance in self._rows(
            "SELECT number_field, range, tolerance FROM number_field_setting"
            " WHERE consensus_rule = ? ORDER BY number_field",
            rule,
        ):
            ends = json.loads(str(span))
            yield NumberFieldLimits(
                field=ObservationFieldId(uuid.UUID(str(field))),
                range_low=float(ends["start"]),
                range_high=math.inf if ends["end"] is None else float(ends["end"]),
                tolerance=float(str(tolerance)),
            )

    def _rows(self, statement: str, rule: str) -> list[tuple[object, ...]]:
        return list(self._connection.execute(statement, (rule,)).fetchall())


def _instant(text: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(text))
