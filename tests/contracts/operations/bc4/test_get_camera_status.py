"""The contract tests of get_camera_status, an operation of FieldRegister.

The operation returns the camera's state and the station where it stands. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_camera_status",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="cameras[camera]",
            reads="own store",
        ),
        Definition(
            "open_deployment",
            ocl=(
                "a.deployments->select(x | x.deletedAt->isEmpty() and x.state = #Active)->any(true)"
            ),
            reads="own store",
        ),
    ),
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
        Clause.precondition(
            "P2",
            "A camera with this identifier exists (UC-13 Delete, step 2, UC-13 E1.1).",
            ocl="cameras[camera]->notEmpty()",
            param="camera",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: camera, state, station, since.",
            ocl=(
                "Tuple{camera = camera, state = a.state, station = open_deployment.station.code, "
                "since = if open_deployment->notEmpty() then open_deployment.period.start.date "
                "else lastEvent(a).date endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
