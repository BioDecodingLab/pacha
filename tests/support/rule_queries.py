"""The contract binding of the seven queries of the rule page (UC-37), over one founded scene.

The scene founds an organisation, so version 1 is in force with an expert's pending proposal
(tests/support/rule_contract.py). The queries that read a signed version land version 2, which
lowers the minimum of agreeing people to 2 and lists the scene's species as Vulnerable. The
binding arranges each clause on that scene and reads the result against the scene's own values.
"""

# pylint: disable=duplicate-code  # Every binding of the rule repeats the protocol's method heads.

import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.defaults import DEFAULT_RULE, RULE_PARAMETERS
from pacha.annotation.rule_reading import PARAMETER_TEXTS
from pacha.shared_kernel.dtos import (
    ConsensusRuleVersion,
    FeasibilityWarning,
    ParameterChange,
    RangeViolation,
    RuleParameterInfo,
    RuleParameters,
    RulePreview,
    SpeciesThreat,
    ThreatCategoryProposalView,
)
from pacha.shared_kernel.enumerations import (
    FeasibilityKind,
    FinalityCase,
    Role,
    ThreatCategory,
    ThreatList,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.rule_contract import RuleScene, holds_coordinator, names_exist

_SIGNER: Final = "Greta"
"""The invented display name of the scene's coordinator."""

_EXPERT: Final = "Olga"
"""The invented display name of the expert who proposed the category."""

_LOWERED: Final = 2
"""The minimum of agreeing people that version 2 sets, below the default of 3."""

_RAISED_TARGET: Final = 0.975
"""The target that version 2 sets for the list of parameters, above the default of 0.95."""

# The queries that read a signed version land version 2 first, with these changes; the others
# read version 1.
_VERSION_2: Final[dict[str, dict[str, object]]] = {
    "get_consensus_rule": {"minimum_agreeing_people": _LOWERED},
    "get_species_threat": {"minimum_agreeing_people": _LOWERED},
    "list_rule_parameters": {"ordinary_target": _RAISED_TARGET},
}


@dataclass
class RuleQueryBinding:
    """The contract binding of one query of the rule page.

    Attributes:
        operation: The query's name.
        scene: The founded organisation.
    """

    operation: str
    scene: RuleScene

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
                scene = RuleScene.found(world)
                world.people.names[scene.coordinator] = _SIGNER
                proposer = scene.proposal_record.author
                world.people.give(proposer, Role.EXPERT)
                world.people.names[proposer] = _EXPERT
                if operation in _VERSION_2:
                    scene.change(1, **_VERSION_2[operation])
                yield cls(operation, scene)

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the call of the query for a clause.

        The preview's X1 types a target of 1.2 (UC-37 E1). Its X2 lands a version that lists
        the species as Vulnerable, then previews values that leave the species out of the
        sensitive species (UC-37 E5). The feasibility warning gives the organisation two active
        annotators, fewer than the three agreeing people of the default rule (UC-37 E4).

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        scene = self.scene
        arguments: dict[str, object] = {"coordinator": scene.coordinator}
        changes: dict[str, object] = {}
        if clause.identifier == "X1" or self.operation == "list_range_violations":
            changes["ordinary_target"] = 1.2
        if clause.identifier == "X2":
            scene.change(1)
            changes = {"threat_categories": (), "sensitive_species": frozenset()}
        if self.operation == "get_rule_feasibility_warning":
            for _ in range(2):
                scene.world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
        if self.operation == "get_species_threat":
            arguments["species"] = scene.species
        elif self.operation.startswith(("get_rule_", "list_range_")):
            arguments["parameters"] = scene.parameters(**changes)
        return Call(scene.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the coordinator, the species or every part that the parameters name exist.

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
            given = call.arguments.get("parameters")
            if isinstance(given, RuleParameters):
                return names_exist(world, given)
            return bool(world.rows("SELECT 1 FROM species WHERE id = ?", str(self.scene.species)))
        message = f"the rule page's queries have no precondition {precondition.identifier}"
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

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return self.scene.digest()

    def _get_consensus_rule(self, result: object) -> bool:
        # Version 2 lowered only the minimum, and its settings list the species as sensitive.
        assert isinstance(result, ConsensusRuleVersion)
        row = self.scene.version(2)
        return (
            result.version == _LOWERED
            and result.signed_by == _SIGNER
            and to_column(result.signed_at) == row["signed_at"]
            and result.replaced
            == (ParameterChange(parameter="minimum_agreeing_people", before=3.0, after=2.0),)
            and result.parameters.minimum_agreeing_people == _LOWERED
            and result.parameters.sensitive_species == frozenset({self.scene.species})
            and result.parameters.accepted_proposals == frozenset({self.scene.proposal})
        )

    def _get_rule_preview(self, result: object) -> bool:
        # The founded organisation holds no field of a sequence yet, so nothing would change.
        assert isinstance(result, RulePreview)
        ordinary = result.requirements[0]
        return (
            [each.case for each in result.requirements] == list(FinalityCase)
            and [(mix.annotators, mix.experts) for mix in ordinary.combinations] == [(3, 0), (1, 1)]
            and not result.effect.leaving_final
            and not result.effect.becoming_final
        )

    def _get_rule_feasibility_warning(self, result: object) -> bool:
        return result == FeasibilityWarning(
            kind=FeasibilityKind.ANNOTATORS_CANNOT_FINISH_FIELDS,
            fields_waiting_for_expert=0,
            fields_waiting_on_coordinators_list=0,
        )

    def _get_species_threat(self, result: object) -> bool:
        return result == SpeciesThreat(
            species=self.scene.species,
            iucn=ThreatCategory.NEAR_THREATENED,
            national=ThreatCategory.VULNERABLE,
            sensitive=True,
        )

    def _list_range_violations(self, result: object) -> bool:
        return result == [
            RangeViolation(parameter="ordinary_target", range="0.51 to 0.995", dependent_on=None)
        ]

    def _list_rule_parameters(self, result: object) -> bool:
        # Version 2 raised only the target, so the detector's cap ranges over half of its 3.66
        # points, and every other value stays its default.
        assert isinstance(result, list)
        infos = {each.parameter: each for each in result if isinstance(each, RuleParameterInfo)}
        target = infos.pop("ordinary_target")
        texts = PARAMETER_TEXTS["ordinary_target"]
        return (
            [each.parameter for each in result] == list(RULE_PARAMETERS)
            and (target.value, target.default, target.range)
            == (_RAISED_TARGET, DEFAULT_RULE.ordinary_target, "0.51 to 0.995")
            and (target.definition, target.effect) == (texts.definition, texts.effect)
            and infos["detector_blank_weight"].range == "0 to 1.831781"
            and all(
                each.value == each.default == getattr(DEFAULT_RULE, name)
                for name, each in infos.items()
            )
        )

    def _list_threat_category_proposals(self, result: object) -> bool:
        record = self.scene.proposal_record
        return result == [
            ThreatCategoryProposalView(
                proposal=self.scene.proposal,
                species=self.scene.species,
                threat_list=ThreatList.NATIONAL,
                category=ThreatCategory.VULNERABLE,
                proposed_by=_EXPERT,
                proposed_at=record.time.replace(microsecond=record.time.microsecond // 1000 * 1000),
            )
        ]
