"""The contract tests of get_latest_rule_change, an operation of Annotation.

The operation returns the last change of the consensus rule: its version, who changed it and when.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_latest_rule_change",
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
            "A person with this identifier exists and holds the coordinator role (UC-47 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: rule_version, changed_by, "
                "changed_at."
            ),
            ocl=(
                "Tuple{rule_version = rule_in_force.number, changed_by = "
                "rule_in_force.signedBy.displayName, changed_at = rule_in_force.arrivedAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
