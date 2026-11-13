"""The contract tests of list_deleted_deployments, an operation of FieldRegister.

The operation lists the deployments that were deleted and can be restored, each marked when the
restore needs a fix. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_deleted_deployments",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: deployment, needs_fix.",
            ocl=(
                "Deployment.allInstances()->select(x | x.deletedAt->notEmpty())->collect(x | "
                "Tuple{deployment = summaryOf(x), needs_fix = restoreConflicts(x)->notEmpty()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
