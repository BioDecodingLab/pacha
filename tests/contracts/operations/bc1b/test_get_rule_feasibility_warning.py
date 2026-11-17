"""The contract tests of get_rule_feasibility_warning, an operation of Annotation.

The operation warns, without blocking, when the organisation's active people can no longer meet the
rule, and counts the fields that would wait. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_rule_feasibility_warning",
    query=True,
    definitions=(
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-37 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every species, species group, field and threat category proposal that the "
                "parameters name exists (UC-37 main.1, UC-37 V2.1)."
            ),
            ocl=(
                "parameters.sensitive_species->forAll(s | species[s]->notEmpty()) and "
                "parameters.accepted_ranks->forAll(a | speciesGroups[a.species_group]->notEmpty()) "
                "and parameters.number_field_limits->forAll(l | "
                "observationFields[l.field]->notEmpty()) and "
                "parameters.restricted_field_agreements->forAll(a | "
                "observationFields[a.field]->notEmpty()) and "
                "parameters.accepted_proposals->forAll(p | threatCategoryProposals[p]->notEmpty())"
            ),
            param="parameters",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: kind, "
                "fields_waiting_for_expert, fields_waiting_on_coordinators_list."
            ),
            ocl=(
                "if canMeet(parameters, activePeople()) then None else Tuple{kind = "
                "infeasibilityKind(parameters), fields_waiting_for_expert = "
                "fieldsWaitingForExpert(parameters)->size(), fields_waiting_on_coordinators_list = "
                "fieldsWaitingOnCoordinators(parameters)->size()} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
