"""The contract tests of get_camera, an operation of FieldRegister.

The operation returns one camera with its state, events and deployments; the owner, the comment and
an event's typed reason go to coordinators only. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_camera",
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
            "A person with this identifier exists in the organisation (UC-12 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A camera with this identifier exists (UC-12 Create, step 2, UC-12 Update, step 2, "
                "UC-12 Retrieve, step 1, UC-12 V1.2, UC-12 V4.4, UC-12 V5.4, UC-12 V6.3, UC-12 "
                "V7.3, UC-12 V8.4, UC-12 E2.1, UC-12 E5.1)."
            ),
            ocl="cameras[camera]->notEmpty()",
            param="camera",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: identifier, camera_make, "
                "camera_model, owner, serial_number, comment, state, events, deployments."
            ),
            ocl=(
                "Tuple{identifier = a.identifier, camera_make = a.cameraMake.name, camera_model = "
                "a.cameraModel.name, owner = a.owner.name, serial_number = a.serialNumber, comment "
                "= a.comment, state = a.state, events = a.events->collect(e | Tuple{kind = e.kind, "
                "date = e.date, reason = e.reason, correcting = e.kind = #correction}), "
                "deployments = a.deployments->collect(x | summaryOf(x))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
