"""The contract tests of get_deployment_status, an operation of FieldRegister.

The operation returns the deployment as it is now: its state, its dates and whether it was deleted.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_deployment_status",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="deployments[deployment]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-14 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A deployment with this identifier exists (UC-14 E17.1).",
            ocl="deployments[deployment]->notEmpty()",
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, code, camera, "
                "state, deleted, start, end."
            ),
            ocl=(
                "Tuple{deployment = a.id, code = a.code, camera = a.camera.id, state = a.state, "
                "deleted = a.deletedAt->notEmpty(), start = a.period.start, end = a.period.end}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
