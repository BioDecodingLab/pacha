"""The contract tests of list_range_violations, an operation of Annotation.

The operation lists each value of the parameters that lies outside its range, with the range and the
other parameter it depends on. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_range_violations",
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
                "The result holds the fields that its definition gives: parameter, range, "
                "dependent_on."
            ),
            ocl=(
                "parameterNames()->select(n | not inRange(n, parameters, "
                "rule_in_force))->collect(n | Tuple{parameter = n, range = rangeOf(n, parameters), "
                "dependent_on = rangeDependsOn(n)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
