"""The contract tests of list_deployments_naming_camera, an operation of FieldRegister.

The operation lists the deployments that use the camera, so the warning of a deletion says how many
and which one is open. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_deployments_naming_camera",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="cameras[camera]",
            reads="own store",
        ),
    ),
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
        Clause.precondition(
            "P2",
            "A camera with this identifier exists and is not deleted (UC-12 E3.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, code, camera, "
                "station, place, start, end, state, trap_nights."
            ),
            ocl="a.deployments->select(x | x.deletedAt->isEmpty())->collect(x | summaryOf(x))",
        ),
    ),
)

TestContract = CONTRACT.tests()
