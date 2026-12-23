"""A founded organisation whose coordinator signs versions of the consensus rule, and its binding.

The scene founds the organisation, so version 1 of the rule is in force, and gives it the parts
that a version's settings name: an invented species, a species group and an expert's pending
threat category proposal. The species and the proposal come as their records, which every computer
and every replay derive again. A species group begins with the version that forms it, and the
founding's version 1 forms none, so the scene writes one into version 1 by hand. The bindings of
update_consensus_rule and reject_threat_category_proposal arrange each clause on the scene and
read the module's file.
"""

import hashlib
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.defaults import DEFAULT_RULE, RULE_PARAMETERS, FieldRole
from pacha.annotation.domain import REJECTION_REASON, ThreatCategoryProposal
from pacha.annotation.field_reads import FieldReads
from pacha.shared_kernel.dtos import (
    AcceptedRank,
    NumberFieldLimits,
    RestrictedFieldAgreement,
    RuleParameters,
    SpeciesThreat,
)
from pacha.shared_kernel.enumerations import Role, TaxonRank, ThreatCategory, ThreatList
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    PersonId,
    RecordId,
    RuleVersionNumber,
    SpeciesGroupId,
    SpeciesId,
    ThreatCategoryProposalId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.annotation_founding import founding_record
from tests.support.fields import value_row

GROUP_NAME: Final = "Roedores"
"""The name of the scene's species group."""


def field_of(founding: Record, role: FieldRole) -> ObservationFieldId:
    """Give the identifier that the founding's handler derives for a default field.

    Args:
        founding: The founding record.
        role: The field's role.

    Returns:
        The field's identifier, as the founding tests pin it.
    """
    return ObservationFieldId(
        uuid.uuid5(founding.identifier, f"annotation: observation field: {role.value}")
    )


def species_value_record(
    world: PartitionWorld, founding: Record, author: PersonId, name: str
) -> tuple[SpeciesId, Record]:
    """Add an invented species to a founding's species field and give its value's record.

    A replay clears the values and the species and derives them again from their records, so a
    species that stays its organisation's through a replay comes as its value's record.

    Args:
        world: The wired module, whose file holds the founding's fields.
        founding: The founding record of the species' organisation.
        author: The person who adds the species.
        name: Its invented scientific name.

    Returns:
        The species and the record of its value, which waits for the test to land it.

    Raises:
        LookupError: The founding gave the organisation no species field.
    """
    species_field = FieldReads(world.own.connection).find(field_of(founding, FieldRole.SPECIES))
    if species_field is None:
        message = "the founding gave the organisation no species field"
        raise LookupError(message)
    (value,) = species_field.add_values([value_row(name)], added_at=world.clock.now())
    record = Record(
        identifier=value.record,
        type=value.record_type,
        version=1,
        author=author,
        key=world.key,
        time=world.clock.now(),
        superseded_record=None,
        body=value.body(),
    )
    return SpeciesId(value.id), record


def proposal_record_of(world: PartitionWorld, species: SpeciesId) -> Record:
    """Give an invented expert's record that the national list gives a species as Vulnerable.

    Args:
        world: The wired module.
        species: The species that the proposal concerns.

    Returns:
        The proposal's record, which waits for the test to land it.
    """
    made_at = world.clock.now()
    proposal = ThreatCategoryProposal(
        id=ThreatCategoryProposalId(new_record_id(made_at)),
        species=species,
        threat_list=ThreatList.NATIONAL,
        category=ThreatCategory.VULNERABLE,
        proposed_by=PersonId(uuid.uuid4()),
    )
    return Record(
        identifier=RecordId(proposal.id),
        type=proposal.record_type,
        version=1,
        author=proposal.proposed_by,
        key=world.key,
        time=made_at,
        superseded_record=None,
        body=proposal.body(),
    )


def bare_parameters(**changes: object) -> RuleParameters:
    """Give the default values with no setting, changed as asked.

    Args:
        **changes: The parameters to change, by name.

    Returns:
        The parameters.
    """
    return RuleParameters(
        **{name: getattr(DEFAULT_RULE, name) for name in RULE_PARAMETERS},
        number_field_limits=(),
        restricted_field_agreements=(),
        accepted_ranks=(),
        threat_categories=(),
        sensitive_species=frozenset(),
        accepted_proposals=frozenset(),
    ).model_copy(update=changes)


def holds_coordinator(world: PartitionWorld, call: Call) -> bool:
    """Tell whether the call's coordinator holds the coordinator role (UC-37 P1).

    Args:
        world: The wired module.
        call: The arranged call.

    Returns:
        True when the people view gives her the role.
    """
    coordinator = call.arguments["coordinator"]
    assert isinstance(coordinator, uuid.UUID)
    reading = world.people.readings.get(PersonId(coordinator))
    return reading is not None and Role.COORDINATOR in reading.roles_in_force


def names_exist(world: PartitionWorld, given: RuleParameters) -> bool:
    """Tell whether every species, group, field and proposal that the parameters name exists.

    Args:
        world: The wired module.
        given: The parameters of the call.

    Returns:
        True when the module's file holds each of them.
    """
    named = (
        ("SELECT 1 FROM species WHERE id = ?", given.sensitive_species),
        (
            "SELECT 1 FROM species_group WHERE id = ?",
            {each.species_group for each in given.accepted_ranks if each.species_group is not None},
        ),
        (
            "SELECT 1 FROM species WHERE id = ?",
            {species for each in given.accepted_ranks for species in each.species},
        ),
        (
            "SELECT 1 FROM observation_field WHERE id = ?",
            {each.field for each in given.number_field_limits}
            | {each.field for each in given.restricted_field_agreements},
        ),
        ("SELECT 1 FROM threat_category_proposal WHERE id = ?", given.accepted_proposals),
    )
    return all(
        bool(world.rows(statement, str(each)))
        for statement, identifiers in named
        for each in identifiers
    )


@dataclass
class RuleScene:
    """A founded organisation with one coordinator, a species, a group and a pending proposal.

    Attributes:
        world: The wired module.
        coordinator: The coordinator who signs versions.
        founding: The founding record, which carries version 1.
        species: An invented species of the founding's species field, not sensitive.
        species_record: The record of the species' value, which arrives after the founding.
        group: An invented species group of the organisation.
        proposal_record: The record of an expert's pending proposal that the national list gives
            the species as Vulnerable, which arrives in the species record's file.
    """

    world: PartitionWorld
    coordinator: PersonId
    founding: Record
    species: SpeciesId
    species_record: Record
    group: SpeciesGroupId
    proposal_record: Record

    @property
    def proposal(self) -> ThreatCategoryProposalId:
        """The expert's proposal, whose identifier is that of its record."""
        return ThreatCategoryProposalId(self.proposal_record.identifier)

    @classmethod
    def found(cls, world: PartitionWorld, *, coordinator: PersonId | None = None) -> Self:
        """Found the organisation and give it a species, a group and a pending proposal.

        Args:
            world: A fresh world.
            coordinator: The founder, such as the person whom Synchronisation's real file holds;
                None for an invented one.

        Returns:
            The scene, with the founding arrived.
        """
        coordinator = PersonId(uuid.uuid4()) if coordinator is None else coordinator
        world.people.give(coordinator, Role.COORDINATOR)
        founding = founding_record(
            world.clock, organisation=world.people.organisation, founder=coordinator
        )
        world.arrive(founding)
        species, species_record = species_value_record(
            world, founding, coordinator, "Cuniculus inventus"
        )
        proposal_record = proposal_record_of(world, species)
        # The species table gives the value and the proposal in one act, so one file carries
        # them, as add_field_values writes them (UC-43 V2).
        world.arrive_in_one_file(species_record, proposal_record)
        scene = cls(
            world,
            coordinator,
            founding,
            species,
            species_record,
            SpeciesGroupId(uuid.uuid4()),
            proposal_record,
        )
        scene.hold_group_in(world)
        return scene

    def hold_group_in(self, world: PartitionWorld) -> None:
        """Make version 1 of the rule hold the scene's group, with the species rank and no species.

        Args:
            world: The computer whose file holds version 1.
        """
        organisation = str(self.world.people.organisation)
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO species_group (id, name, organisation) VALUES (?, ?, ?)",
                (str(self.group), GROUP_NAME, organisation),
            )
            connection.execute(
                "INSERT INTO group_consensus_setting"
                " (id, accepted_rank, consensus_rule, species_group)"
                " SELECT ?, 'species', id, ? FROM consensus_rule"
                " WHERE number = 1 AND organisation = ?",
                (
                    str(uuid.uuid5(self.group, "setting of version 1")),
                    str(self.group),
                    organisation,
                ),
            )

    def place(self, species: SpeciesId) -> None:
        """Make the version in force hold a species in the scene's group, by hand.

        Args:
            species: The species, which stands in no group yet.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO species_in_group (consensus_rule, species, species_group)"
                " SELECT id, ?, ? FROM consensus_rule WHERE organisation_ruled = ?",
                (str(species), str(self.group), str(self.world.people.organisation)),
            )
            connection.execute(
                'UPDATE species SET "group" = ? WHERE id = ?', (str(self.group), str(species))
            )

    def known_in(self, other: PartitionWorld) -> None:
        """Make another computer's people view know the organisation and its coordinator.

        Synchronisation's records give every computer the same people, and the handler of a
        rejection reads her role there at its arrival (UC-37 P1).

        Args:
            other: A world of another computer, before any record arrives in it.
        """
        other.people.organisation = self.world.people.organisation
        other.people.give(self.coordinator, Role.COORDINATOR)

    def add_species(
        self,
        species: SpeciesId,
        name: str,
        *,
        sensitive: bool = False,
        field: ObservationFieldId | None = None,
    ) -> None:
        """Add an invented species to a species field, the founding's by default.

        Args:
            species: The species' identifier.
            name: Its invented scientific name.
            sensitive: Its sensitive mark before any version names it.
            field: The species field that lists it, when another organisation's field does.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position) VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 99)",
                (
                    str(species),
                    to_column(wording_of(name)),
                    to_column(self.world.clock.now()),
                    str(self.field(FieldRole.SPECIES) if field is None else field),
                ),
            )
        self.add_species_row(species, name, sensitive=sensitive)

    def add_species_row(self, species: SpeciesId, name: str, *, sensitive: bool = False) -> None:
        """Add the row of an invented species by hand, as its value's record would write it.

        Args:
            species: The species' identifier, which its value in a species field shares.
            name: Its invented scientific name.
            sensitive: Its sensitive mark before any version names it.
        """
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO species (id, scientific_name, rank, feeding_guild, sensitive,"
                ' identified_individually, taxonomic_group, "group")'
                " VALUES (?, ?, ?, NULL, ?, 0, NULL, NULL)",
                (str(species), name, TaxonRank.SPECIES.value, int(sensitive)),
            )

    def species_value(self, name: str) -> tuple[SpeciesId, Record]:
        """Add an invented species to the founding's species field, with its value's record.

        The value and the species' row exist at once, since a version may name only a species that
        exists (P3), and the record waits for the test to land it.

        Args:
            name: Its invented scientific name.

        Returns:
            The species and the record of its value.
        """
        species, record = species_value_record(self.world, self.founding, self.coordinator, name)
        self.add_species(species, name)
        return species, record

    def field(self, role: FieldRole) -> ObservationFieldId:
        """Give the identifier of one default field of the organisation.

        Args:
            role: The field's role.

        Returns:
            The identifier.
        """
        return field_of(self.founding, role)

    def parameters(self, **changes: object) -> RuleParameters:
        """Give the default values with one setting of every kind, changed as asked.

        The settings give the count a range from 0 to 20 animals, restrict the sex to 2 agreeing
        answers, accept the group at the genus, and list the species as Vulnerable and sensitive,
        which takes in the pending proposal.

        Args:
            **changes: The parameters to change, by name.

        Returns:
            The parameters.
        """
        given = RuleParameters(
            **{name: getattr(DEFAULT_RULE, name) for name in RULE_PARAMETERS},
            number_field_limits=(
                NumberFieldLimits(
                    field=self.field(FieldRole.COUNT), range_low=0.0, range_high=20.0, tolerance=2.0
                ),
            ),
            restricted_field_agreements=(
                RestrictedFieldAgreement(field=self.field(FieldRole.SEX), agreeing_answers=2),
            ),
            accepted_ranks=(self.accepted(TaxonRank.GENUS),),
            threat_categories=(
                SpeciesThreat(
                    species=self.species,
                    iucn=ThreatCategory.NEAR_THREATENED,
                    national=ThreatCategory.VULNERABLE,
                    sensitive=True,
                ),
            ),
            sensitive_species=frozenset({self.species}),
            accepted_proposals=frozenset({self.proposal}),
        )
        return given.model_copy(update=changes)

    def accepted(self, rank: TaxonRank) -> AcceptedRank:
        """Give the scene's group another accepted rank and keep its species.

        Args:
            rank: The accepted rank.

        Returns:
            The item of the parameters, with the species that the version in force holds in it.
        """
        held = self.world.rows(
            "SELECT g.species FROM species_in_group g JOIN consensus_rule r"
            " ON r.id = g.consensus_rule WHERE r.organisation_ruled = ? AND g.species_group = ?",
            str(self.world.people.organisation),
            str(self.group),
        )
        return AcceptedRank(
            species_group=self.group,
            name=GROUP_NAME,
            rank=rank,
            species=frozenset(SpeciesId(uuid.UUID(str(species))) for (species,) in held),
        )

    def sign(self, replaces: int = 1, **changes: object) -> Record:
        """Sign a version over the given one through the service, without landing it.

        Args:
            replaces: The number of the version it replaces.
            **changes: The parameters to change, by name.

        Returns:
            The version's record, which waits in the outbox.
        """
        self.world.service.update_consensus_rule(
            self.coordinator, RuleVersionNumber(replaces), self.parameters(**changes)
        )
        return self.written()

    def change(self, replaces: int = 1, **changes: object) -> Record:
        """Sign a version over the given one and land its record.

        Args:
            replaces: The number of the version it replaces.
            **changes: The parameters to change, by name.

        Returns:
            The version's record.
        """
        record = self.sign(replaces, **changes)
        self.world.arrive(record)
        return record

    def written(self) -> Record:
        """Give the last record that the service wrote."""
        return self.world.outbox.appended[-1][-1]

    def version(self, number: int) -> dict[str, object]:
        """Read the row of one version of the organisation's rule.

        Args:
            number: The version's number.

        Returns:
            The row's columns by name.
        """
        cursor = self.world.own.connection.execute(
            "SELECT * FROM consensus_rule WHERE number = ?", (number,)
        )
        (row,) = cursor.fetchall()
        return dict(zip([column[0] for column in cursor.description], row, strict=True))

    def digest(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()


# The postconditions Q4 to Q21 set one parameter each, in the contract's order.
_COLUMN_OF: Final = {
    "Q4": "ordinary_target",
    "Q5": "sensitive_target",
    "Q6": "annotator_starting_reliability",
    "Q7": "expert_starting_reliability",
    "Q8": "minimum_agreeing_people",
    "Q9": "animal_answer_weight",
    "Q10": "blank_answer_weight",
    "Q11": "blank_minimum_annotators",
    "Q12": "detector_blank_weight",
    "Q13": "answers_before_experts",
    "Q14": "sensitive_species_experts",
    "Q15": "annotators_beside_one_expert",
    "Q16": "individual_needs_expert",
    "Q17": "count_tolerance_share",
    "Q18": "blank_audit_share",
    "Q19": "audit_line",
    "Q20": "random_check_share",
    "Q21": "box_match_overlap",
}

# Every parameter differs from its default, so each column shows that the version wrote it.
_CHANGED: Final[dict[str, object]] = {
    "ordinary_target": 0.975,
    "sensitive_target": 0.99,
    "annotator_starting_reliability": 0.75,
    "expert_starting_reliability": 0.96,
    "minimum_agreeing_people": 2,
    "animal_answer_weight": 1.5,
    "blank_answer_weight": 0.4,
    "blank_minimum_annotators": 5,
    "detector_blank_weight": 1.2,
    "answers_before_experts": 6,
    "sensitive_species_experts": 3,
    "annotators_beside_one_expert": 3,
    "individual_needs_expert": False,
    "count_tolerance_share": 0.2,
    "blank_audit_share": 0.15,
    "audit_line": 0.8,
    "random_check_share": 0.05,
    "box_match_overlap": 0.6,
}


@dataclass
class UpdateRuleBinding:
    """The contract binding of update_consensus_rule.

    Attributes:
        scene: The founded organisation.
    """

    scene: RuleScene

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a founded organisation with version 1 in force.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(RuleScene.found(world))

    def arrange(self, clause: Clause) -> Call:
        """Arrange each exception's condition alone, and every setting for every other clause.

        X1 types a target of 1.2 (UC-37 E1). X2 lands another version 2 first and still replaces
        version 1 (UC-37 E2). X3 lands a version 2 that lists the species as Vulnerable, then
        replaces it with no categories for the species and the species left out of the sensitive
        species, so only the species table in force lists it (UC-37 E5).

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        scene = self.scene
        changes = dict(_CHANGED)
        replaces = 1
        if clause.identifier == "X1":
            changes["ordinary_target"] = 1.2
        elif clause.identifier == "X2":
            scene.change(1)
        elif clause.identifier == "X3":
            scene.change(1)
            replaces = 2
            changes["threat_categories"] = ()
            changes["sensitive_species"] = frozenset()
        arguments = {
            "coordinator": scene.coordinator,
            "replaces": RuleVersionNumber(replaces),
            "parameters": scene.parameters(**changes),
        }
        return Call(scene.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the coordinator, the replaced version and every named part exist.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds.
        """
        world = self.scene.world
        if precondition.identifier == "P1":
            return holds_coordinator(world, call)
        if precondition.identifier == "P2":
            return bool(
                world.rows(
                    "SELECT 1 FROM consensus_rule WHERE number = ?", str(call.arguments["replaces"])
                )
            )
        if precondition.identifier == "P3":
            given = call.arguments["parameters"]
            assert isinstance(given, RuleParameters)
            return names_exist(world, given)
        message = f"no binding reads the precondition {precondition.identifier}"
        raise AssertionError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the version holds what the clause says once its record arrives.

        A version is in force from its arrival (D-371), so the world lands the record that the
        call wrote, as the cloud store would, and reads the rows.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the clause holds.
        """
        assert result is None
        scene = self.scene
        record = scene.written()
        scene.world.arrive(record)
        given = call.arguments["parameters"]
        assert isinstance(given, RuleParameters)
        row = scene.version(2)
        number = clause.identifier
        if number in {"Q1", "Q22", "Q23", "Q24"}:
            replaced = scene.version(1)
            return (row["id"], row["organisation"], row["signed_by"], row["replaces"]) == (
                str(record.identifier),
                str(scene.world.people.organisation),
                str(scene.coordinator),
                replaced["id"],
            ) and replaced["organisation_ruled"] is None
        if number == "Q2":
            # Q2 takes the signing time from the trusted clock. The world's clock stands still
            # until a test moves it, so its time now is the time at which the service signed.
            return row["signed_at"] == to_column(scene.world.clock.now())
        if number == "Q3":
            return _in_force_from_arrival(scene, row, record)
        if number in _COLUMN_OF:
            name = _COLUMN_OF[number]
            return bool(row[name] == getattr(given, name))
        return _setting_holds(scene, number, str(record.identifier))

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return self.scene.digest()


_REASON: Final = "The national list gives the species as Near Threatened"


@dataclass
class RejectProposalBinding:
    """The contract binding of reject_threat_category_proposal.

    Attributes:
        scene: The founded organisation, whose expert's proposal is Pending.
    """

    scene: RuleScene

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a founded organisation whose expert's proposal has arrived.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(RuleScene.found(world))

    def arrange(self, clause: Clause) -> Call:
        """Arrange her rejection, after another coordinator's for X1.

        X1 lands another coordinator's rejection first, so the proposal is Rejected when she
        rejects it (UC-37 E2). The other half of X1, a version that took the proposal in, has its
        test in tests/unit/annotation/test_proposal_rejection.py.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        scene = self.scene
        if clause.identifier == "X1":
            other = PersonId(uuid.uuid4())
            scene.world.people.give(other, Role.COORDINATOR)
            scene.world.service.reject_threat_category_proposal(
                other, scene.proposal, "The species is listed already"
            )
            scene.world.arrive(scene.written())
        arguments = {
            "coordinator": scene.coordinator,
            "threat_category_proposal": scene.proposal,
            "reason": _REASON,
        }
        return Call(scene.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the coordinator and the proposal exist.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds.
        """
        world = self.scene.world
        if precondition.identifier == "P1":
            return holds_coordinator(world, call)
        if precondition.identifier == "P2":
            return bool(
                world.rows(
                    "SELECT 1 FROM threat_category_proposal WHERE id = ?",
                    str(call.arguments["threat_category_proposal"]),
                )
            )
        message = f"no binding reads the precondition {precondition.identifier}"
        raise AssertionError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the proposal is Rejected with her reason, before and after the arrival.

        Her computer shows her rejection at once (D-577), and the record that the cloud store
        stamps keeps it Rejected, signed by her, over the proposal's record (UC-37 V3.2). The
        record carries the proposal's own body with her reason, so the expert's notice names the
        proposal and its author (D-580).

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the clause holds.
        """
        assert result is None
        if clause.identifier != "Q1":
            message = f"no binding reads the postcondition {clause.identifier}"
            raise AssertionError(message)
        scene = self.scene
        state = "SELECT state, rejection_reason, accepted_in FROM threat_category_proposal"
        waiting = scene.world.rows(state)
        record = scene.written()
        scene.world.arrive(record)
        reason = call.arguments["reason"]
        rejected = [("Rejected", reason, None)]
        return (
            waiting == rejected
            and scene.world.rows(state) == rejected
            and (record.type, record.author, record.superseded_record)
            == ("ThreatCategoryProposal", scene.coordinator, scene.proposal_record.identifier)
            and record.body == {**scene.proposal_record.body, REJECTION_REASON: reason}
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return self.scene.digest()


def _in_force_from_arrival(scene: RuleScene, row: dict[str, object], record: Record) -> bool:
    # The new version starts at its arrival and stays open; the replaced version's span ends at
    # the same instant (D-371, D-1095).
    replaced = json.loads(str(scene.version(1)["in_force"]))
    return (
        json.loads(str(row["in_force"])) == {"start": row["arrived_at"], "end": None}
        and replaced["end"] == row["arrived_at"]
        and row["arrived_record"] == str(record.identifier)
        and row["organisation_ruled"] == str(scene.world.people.organisation)
    )


def _setting_holds(scene: RuleScene, clause: str, rule: str) -> bool:
    world = scene.world
    if clause == "Q25":
        return world.rows(
            "SELECT number_field, range, tolerance FROM number_field_setting"
            " WHERE consensus_rule = ?",
            rule,
        ) == [(str(scene.field(FieldRole.COUNT)), '{"end":20.0,"start":0.0}', 2.0)]
    if clause == "Q26":
        return world.rows(
            "SELECT observation_field, agreeing_answers FROM field_consensus_setting"
            " WHERE consensus_rule = ?",
            rule,
        ) == [(str(scene.field(FieldRole.SEX)), 2)]
    if clause == "Q27":
        return world.rows(
            "SELECT species_group, accepted_rank FROM group_consensus_setting"
            " WHERE consensus_rule = ?",
            rule,
        ) == [(str(scene.group), TaxonRank.GENUS.value)]
    if clause == "Q28":
        return world.rows(
            "SELECT species, iucn_category, national_category, sensitive"
            " FROM species_consensus_setting WHERE consensus_rule = ?",
            rule,
        ) == [
            (
                str(scene.species),
                ThreatCategory.NEAR_THREATENED.value,
                ThreatCategory.VULNERABLE.value,
                1,
            )
        ]
    if clause == "Q29":
        return world.rows(
            "SELECT state, accepted_in FROM threat_category_proposal WHERE id = ?",
            str(scene.proposal),
        ) == [("Accepted", rule)]
    message = f"no binding reads the postcondition {clause}"
    raise AssertionError(message)
