"""The contract tests of get_make_model_proposal, an operation of FieldRegister.

The operation returns the make, model and serial number that the camera's photos suggest, when its
make or model is empty. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_make_model_proposal",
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
            "A camera with this identifier exists and is not deleted (UC-12 V6.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            (
                "The camera's make or model is empty, or its serial number is, so the photos can "
                "add something; a name that differs goes to get_make_model_mismatch (UC-12 V6.1, "
                "UC-12 E7)."
            ),
            ocl="a.cameraMake->isEmpty() or a.cameraModel->isEmpty() or a.serialNumber->isEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: camera, camera_make, "
                "camera_model, serial_number, card."
            ),
            ocl=(
                "let p = MediaView.cameraNamesOfLastCard(a) in if p->isEmpty() then None else "
                "Tuple{camera = camera, camera_make = p.cameraMake, camera_model = p.cameraModel, "
                "serial_number = p.serialNumber, card = p.card} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
