"""The contract tests of get_consensus_rule, an operation of Annotation.

The operation returns the consensus rule version in force: its parameters, who signed it and when,
and what it changed from the version it replaced. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_consensus_rule",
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: version, parameters, "
                "signed_by, signed_at, replaced."
            ),
            ocl=(
                "Tuple{version = rule_in_force.number, parameters = parametersOf(rule_in_force), "
                "signed_by = rule_in_force.signedBy.displayName, signed_at = "
                "rule_in_force.signedAt, replaced = "
                "rule_in_force.changesFrom(rule_in_force.replaces)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
