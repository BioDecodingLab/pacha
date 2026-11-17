"""The contract tests of record_reference_distance, an operation of FieldRegister.

The coordinator records the known distance, in metres, at which a photo of the deployment was taken
to calibrate the camera. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="record_reference_distance",
    query=False,
    definitions=(
        Definition(
            "a_medium",
            ocl="MediaView[medium]",
            reads="view of BC5",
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
            "A medium with this identifier exists (UC-13 V7.1).",
            ocl="MediaView[medium]->notEmpty()",
            param="medium",
        ),
        Clause.postcondition(
            "Q1",
            (
                "A record of the Field register keeps the medium and the distance, in metres, at "
                "which the photo was taken. Media sets the medium's referenceDistanceMetres in its "
                "own file when it applies the record (D-1088)."
            ),
            ocl="new_reference^set_referenceDistanceMetres(distance)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
