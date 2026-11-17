"""The contract tests of get_acceptance_targets, an operation of Models.

The operation returns the acceptance targets in force, with their version, signer and the values
they replace. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_acceptance_targets",
    query=True,
    definitions=(
        Definition(
            "inForce",
            ocl="acceptanceTargets->select(t | t.replacedBy->isEmpty())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-25 V5.1).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: version, targets, "
                "signed_by, signed_at."
            ),
            ocl=(
                "Tuple{version = inForce->collect(version)->max(), targets = inForce->collect(t | "
                "Tuple{target = t.kind, value = t.line, replaces = t.replaces.line, default = "
                "t.kind.defaultLine()}), signed_by = inForce->any(true).signedBy.id, signed_at = "
                "inForce->collect(signedAt)->max()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
