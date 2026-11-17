"""The contract tests of get_make_model_mismatch, an operation of FieldRegister.

The operation returns the make, model or serial number in which the photos of a card disagree with
the camera's record. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_make_model_mismatch",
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
            "A camera with this identifier exists and is not deleted (UC-12 E7.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            (
                "The photos name a make, model or serial number, and one of them differs from the "
                "record (UC-12 E7.1, D-623)."
            ),
            ocl=(
                "photoNames(a)->notEmpty() and (photoNames(a).cameraMake <> a.cameraMake.name or "
                "photoNames(a).cameraModel <> a.cameraModel.name or photoNames(a).serialNumber <> "
                "a.serialNumber)"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: camera, recorded_make, "
                "recorded_model, recorded_serial_number, photos_make, photos_model, "
                "photos_serial_number, card."
            ),
            ocl=(
                "let p = MediaView.cameraNamesOfLastCard(a) in if p->isEmpty() then None else "
                "Tuple{camera = camera, recorded_make = a.cameraMake.name, recorded_model = "
                "a.cameraModel.name, recorded_serial_number = a.serialNumber, photos_make = "
                "p.cameraMake, photos_model = p.cameraModel, photos_serial_number = "
                "p.serialNumber, card = p.card} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
