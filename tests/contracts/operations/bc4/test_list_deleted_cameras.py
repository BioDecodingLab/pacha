"""The contract tests of list_deleted_cameras, an operation of FieldRegister.

The operation lists the deleted cameras that can be restored, each marked when the restore needs a
fix. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_deleted_cameras",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-12 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: camera, needs_fix.",
            ocl=(
                "Camera.allInstances()->select(c | c.deletedAt->notEmpty())->collect(c | "
                "Tuple{camera = summaryOf(c), needs_fix = restoreConflicts(c)->notEmpty()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
