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
from dataclasses import replace
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, ValidationError

from pacha.annotation.consensus.restricted import agreeing_answers_set, readers_in_force
from pacha.annotation.consensus.rule import MILLIONTHS
from pacha.annotation.defaults import RULE_PARAMETERS, RuleValues
from pacha.annotation.domain import ConsensusRule, RuleSettings
from pacha.annotation.proposal_states import accept
from pacha.annotation.species_groups import PlacedGroup, SpeciesGroup, SpeciesGroups
from pacha.shared_kernel.dtos import (
    NumberFieldLimits,
    RestrictedFieldAgreement,
    SpeciesThreat,
)
from pacha.shared_kernel.enumerations import FieldReaders, TaxonRank, ThreatCategory
from pacha.shared_kernel.errors import InvalidInputError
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
    "species_group",
    "species_in_group",
)
"""The setting tables that only this module's handler writes, which a replay clears.

The species groups stand among them, because a group begins with the version that forms it.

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
# one's sensitive mark, which the consensus rule reads (D-696, D-948), and its species group, by
# which the review queue is cut and a calibration learns (A67, UC-06 V5, D-715).
_MARK_SPECIES: Final = (
    "UPDATE species SET sensitive = EXISTS (SELECT 1 FROM species_consensus_setting c"
    "  JOIN consensus_rule r ON r.id = c.consensus_rule"
    "  WHERE r.organisation_ruled = :organisation AND c.species = species.id AND c.sensitive = 1),"
    ' "group" = (SELECT g.species_group FROM species_in_group g'
    "  JOIN consensus_rule r ON r.id = g.consensus_rule"
    "  WHERE r.organisation_ruled = :organisation AND g.species = species.id)"
    " WHERE id IN (SELECT v.id FROM field_value v JOIN observation_field o ON o.id = v.field"
    "  WHERE o.organisation = :organisation)"
)


def species_threats_of(connection: sqlite3.Connection, rule: str) -> tuple[SpeciesThreat, ...]:
    """Give the threat setting of each species that a version of the rule holds, by species.

    Args:
        connection: The module's own file.
        rule: The version's identifier, as its row keeps it.

    Returns:
        The two categories and the sensitive mark of each species.
    """
    return tuple(
        SpeciesThreat(
            species=SpeciesId(uuid.UUID(str(species))),
            iucn=None if iucn is None else ThreatCategory(str(iucn)),
            national=None if national is None else ThreatCategory(str(national)),
            sensitive=bool(sensitive),
        )
        for species, iucn, national, sensitive in connection.execute(
            "SELECT species, iucn_category, national_category, sensitive"
            " FROM species_consensus_setting WHERE consensus_rule = ? ORDER BY species",
            (rule,),
        ).fetchall()
    )


class _NumberFieldBody(BaseModel):
    """A number field's setting as the body writes it; None marks an open upper end."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    field: ObservationFieldId
    range_low: float
    range_high: float | None
    tolerance: float


class _GroupBody(BaseModel):
    """A species group as the body writes it; the signature gave each one its identifier."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    species_group: SpeciesGroupId
    name: str
    rank: TaxonRank
    species: tuple[SpeciesId, ...]


class _RuleBody(BaseModel):
    """The keys of a version's body, as ConsensusRule.body writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    organisation: OrganisationId
    replaces: RuleVersionNumber
    values: dict[str, JsonValue]
    number_fields: tuple[_NumberFieldBody, ...]
    restricted_fields: tuple[RestrictedFieldAgreement, ...]
    accepted_ranks: tuple[_GroupBody, ...]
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
        ConsensusRule.body writes, or a rule that its species groups keep. A handler that raised
        on such a body would hold every later record back for good.
    """
    try:
        body = _RuleBody.model_validate_json(json.dumps(record.body))
        given = dict(body.values)
        millionths = _MILLIONTHS.validate_python(
            given.pop("detector_blank_weight_millionths"), strict=True
        )
        given["detector_blank_weight"] = millionths / MILLIONTHS
        values = _VALUES.validate_json(json.dumps(given), strict=True)
        groups = SpeciesGroups(
            tuple(
                PlacedGroup(
                    group=SpeciesGroup(
                        id=each.species_group, name=each.name, organisation=body.organisation
                    ),
                    accepted_rank=each.rank,
                    species=frozenset(each.species),
                )
                for each in body.accepted_ranks
            )
        )
    except (KeyError, ValidationError, InvalidInputError):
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
        groups=groups,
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
    """Give each species of the organisation the mark and the group of the version that rules it.

    A version that comes into force marks the sensitive species and places each species in its
    group. The arrival of a species' value does the same, since it may come after the version that
    names the species. Either order of arrival therefore gives every computer the same mark and
    the same group (C52 of D-1079, A67).

    Args:
        connection: Annotation's own file, inside the handler's transaction.
        organisation: The organisation whose species are marked.
    """
    connection.execute(_MARK_SPECIES, {"organisation": str(organisation)})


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
        """Write a version over the one it replaces, with its settings, its groups and its marks."""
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
        try:
            groups = SpeciesGroups.at_arrival(
                version.settings.groups.given,
                read_groups(self._connection, replaced, version.organisation),
            )
        except InvalidInputError:
            # Only a body that gives a formed group another name is refused here, and no PACHA signs
            # one. A formed group keeps its name (C44), so the body gives no version, as a body that
            # breaks the format gives none.
            return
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
        rows.write_groups(groups)
        rows.carry_from(replaced)
        accept(self._connection, version.id, version.settings.accepted_proposals)
        mark_species(self._connection, version.organisation)


class _SettingRows:
    """Writes the setting rows of one version, each under an identifier that the version gives."""

    def __init__(self, connection: sqlite3.Connection, version: RecordId) -> None:
        self._connection = connection
        self._version = version

    def write(self, settings: RuleSettings) -> None:
        """Write a row for each field and species that the version's record sets (A238, A114, A208).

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

    def write_groups(self, groups: SpeciesGroups) -> None:
        """Write each species group that the version holds, its accepted rank and its species.

        The groups that the version leaves out are among them, since they pass on to it with
        their species and their rank (A67, A207).

        Args:
            groups: The groups that the version holds.
        """
        rule = str(self._version)
        # A group keeps its row, since no later version changes its name or its organisation.
        self._connection.executemany(
            "INSERT OR IGNORE INTO species_group (id, name, organisation) VALUES (?, ?, ?)",
            [
                (str(each.group.id), each.group.name, str(each.group.organisation))
                for each in groups.held
            ],
        )
        self._connection.executemany(
            "INSERT INTO group_consensus_setting"
            " (id, accepted_rank, consensus_rule, species_group) VALUES (?, ?, ?, ?)",
            [
                (self._row("group consensus setting", group), rank.value, rule, str(group))
                for group, rank in groups.accepted_ranks.items()
            ],
        )
        self._connection.executemany(
            "INSERT INTO species_in_group (consensus_rule, species, species_group)"
            " VALUES (?, ?, ?)",
            [(rule, str(species), str(group)) for species, group in groups.group_of.items()],
        )

    def carry_from(self, replaced: str) -> None:
        """Keep each setting of the version replaced whose field the new one leaves out.

        A field created or restricted after she read the rule would otherwise lose its setting
        when her version arrives, and it would have no range in force.
        Species pass on only as she gives them, since leaving a species out takes its sensitive
        mark away by her choice (D-1000).

        Args:
            replaced: The identifier of the version replaced.
        """
        for row in self._connection.execute(
            _RANGES_LEFT_OUT, (replaced, str(self._version))
        ).fetchall():
            self._connection.execute(
                "INSERT OR REPLACE INTO number_field_setting"
                " (id, consensus_rule, number_field, range, tolerance) VALUES (?, ?, ?, ?, ?)",
                (
                    self._row("number field setting", uuid.UUID(str(row[0]))),
                    str(self._version),
                    *row,
                ),
            )
        self._carry_agreeing_answers(replaced)

    def _carry_agreeing_answers(self, replaced: str) -> None:
        # The number passes on from the records that arrived, since the version replaced may also
        # hold the row of a restriction that waits on its author's computer alone (D-370, D-1091).
        # A lifted restriction passes its number on only where a version of the rule set it too.
        for (found,) in self._connection.execute(
            _FIELDS_WITHOUT_AGREEING, (str(self._version),)
        ).fetchall():
            field = ObservationFieldId(uuid.UUID(str(found)))
            number = agreeing_answers_set(self._connection, field)
            restricted = readers_in_force(self._connection, field) is not FieldReaders.EVERY_MEMBER
            of_the_rule = self._connection.execute(
                _AGREEING_OF_THE_VERSION, (replaced, str(field))
            ).fetchone()
            if number is not None and (restricted or of_the_rule is not None):
                self._connection.execute(
                    "INSERT OR REPLACE INTO field_consensus_setting"
                    " (id, consensus_rule, observation_field, agreeing_answers)"
                    " VALUES (?, ?, ?, ?)",
                    (
                        self._row("field consensus setting", field),
                        str(self._version),
                        str(field),
                        number,
                    ),
                )

    def _row(self, kind: str, item: uuid.UUID) -> str:
        # Every computer derives the same identifier from the version and the item, so a second
        # handing and a replay find the same rows (C52 of D-1079).
        return str(uuid.uuid5(self._version, f"annotation: {kind}: {item}"))


# The ranges of the version replaced whose number field the new version leaves out. The setting of a
# new field that waits shows on its author's computer alone (D-577), so a version that carried it
# would hold there a row that no other computer has.
_RANGES_LEFT_OUT: Final = (
    "SELECT number_field, range, tolerance FROM number_field_setting"
    " WHERE consensus_rule = ? AND number_field NOT IN"
    " (SELECT number_field FROM number_field_setting WHERE consensus_rule = ?)"
    " AND id NOT IN (SELECT id FROM field_version WHERE arrived_stamp IS NULL)"
)
# The fields to which a version gives no number of agreeing answers of its own.
_FIELDS_WITHOUT_AGREEING: Final = (
    "SELECT f.id FROM observation_field f JOIN consensus_rule r ON r.organisation = f.organisation"
    " WHERE r.id = ?1 AND f.id NOT IN"
    " (SELECT observation_field FROM field_consensus_setting WHERE consensus_rule = ?1)"
    " ORDER BY f.id"
)
# The number that a version of the rule gave a field, apart from the row of a restriction, which
# carries the identifier of its setting's record.
_AGREEING_OF_THE_VERSION: Final = (
    "SELECT 1 FROM field_consensus_setting s WHERE s.consensus_rule = ?"
    " AND s.observation_field = ?"
    " AND NOT EXISTS (SELECT 1 FROM field_version w WHERE w.entity = s.id)"
)


def read_groups(
    connection: sqlite3.Connection, version: str, organisation: OrganisationId
) -> tuple[PlacedGroup, ...]:
    """Read the species groups that one version of the rule holds, as its arrival wrote them.

    Args:
        connection: The connection to Annotation's own file.
        version: The identifier of the version.
        organisation: The organisation that it ruled.

    Returns:
        Each group with its accepted rank and its species, in the order of the groups'
        identifiers. The species include those whose values have not arrived on this computer.
    """
    placed: dict[str, set[SpeciesId]] = {}
    for species, group in connection.execute(
        "SELECT species, species_group FROM species_in_group WHERE consensus_rule = ?", (version,)
    ):
        placed.setdefault(str(group), set()).add(SpeciesId(uuid.UUID(str(species))))
    rows = connection.execute(
        "SELECT g.id, g.name, s.accepted_rank FROM group_consensus_setting s"
        " JOIN species_group g ON g.id = s.species_group WHERE s.consensus_rule = ? ORDER BY g.id",
        (version,),
    )
    return tuple(
        PlacedGroup(
            group=SpeciesGroup(
                id=SpeciesGroupId(uuid.UUID(str(group))), name=str(name), organisation=organisation
            ),
            accepted_rank=TaxonRank(str(rank)),
            species=frozenset(placed.get(str(group), ())),
        )
        for group, name, rank in rows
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

    def numbered(self, organisation: OrganisationId, number: int) -> ConsensusRule | None:
        """Read one version of the organisation's rule by its number.

        Args:
            organisation: The organisation.
            number: The version's number, such as 7.

        Returns:
            The version; None when the file holds no version of that number.
        """
        version = self.in_force(organisation)
        while version is not None and version.number != number:
            version = self.replaced(version)
        return version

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
                groups=self._groups(rule, organisation),
                species=species_threats_of(self._connection, rule),
                accepted_proposals=frozenset(
                    ThreatCategoryProposalId(uuid.UUID(str(proposal)))
                    for (proposal,) in self._rows(
                        "SELECT id FROM threat_category_proposal WHERE accepted_in = ?", rule
                    )
                ),
            ),
        )

    def _groups(self, rule: str, organisation: OrganisationId) -> SpeciesGroups:
        # A species that left the list, by a deletion or because a rival took its name, keeps its
        # place in the rows of the version, and the page shows it no more. A species whose value
        # has not arrived has no version here yet. It stays in its group, since a coordinator who
        # signs what this computer shows would otherwise take it out unseen (C52 of D-1079).
        left = frozenset(
            SpeciesId(uuid.UUID(str(species)))
            for (species,) in self._rows(
                "SELECT g.species FROM species_in_group g WHERE g.consensus_rule = ?"
                " AND NOT EXISTS (SELECT 1 FROM species s WHERE s.id = g.species)"
                " AND EXISTS (SELECT 1 FROM field_version v WHERE v.entity = g.species)",
                rule,
            )
        )
        return SpeciesGroups(
            tuple(
                replace(each, species=each.species - left)
                for each in read_groups(self._connection, rule, organisation)
            )
        )

    def species_of(self, organisation: OrganisationId) -> frozenset[SpeciesId]:
        """Read every value of the organisation's species list, retired ones included.

        Args:
            organisation: The organisation, whose species fields list the species.

        Returns:
            The species and the values of a coarser rank, such as a genus (C43).
        """
        rows = self._connection.execute(
            "SELECT s.id FROM species s JOIN field_value v ON v.id = s.id"
            " JOIN observation_field o ON o.id = v.field WHERE o.organisation = ?",
            (str(organisation),),
        )
        return frozenset(SpeciesId(uuid.UUID(str(row[0]))) for row in rows)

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
