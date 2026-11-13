"""The contract tests of restore_camera, an operation of FieldRegister.

The coordinator restores a deleted camera after she accepts or changes the fixes that PACHA proposed
for each conflict. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="restore_camera",
    query=False,
    definitions=(
        Definition(
            "a_camera",
            ocl="cameras[camera]",
            reads="own store",
        ),
        Definition(
            "identifierAfterFixes",
            ocl=(
                "if fixes->exists(f | f.new_identifier->notEmpty()) then fixes->any(f | "
                "f.new_identifier->notEmpty()).new_identifier else a_camera.identifier endif"
            ),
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
            "A camera with this identifier exists and is deleted (UC-12 V4.3, UC-12 V3.confirm.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->notEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            "Every fix names the new identifier it gives (UC-12 V4.3, D-674).",
            ocl="fixes->forAll(f | f.new_identifier->notEmpty())",
            param="fixes",
        ),
        Clause.exception(
            "X1",
            errors.RestoreConflictUnresolved,
            (
                "A conflict recorded since the deletion remains after the fixes (UC-12 V4.2, "
                "D-674, D-789)."
            ),
            ocl=(
                "Camera.allInstances()->exists(c | c <> a_camera and c.deletedAt->isEmpty() and "
                "c.identifier = identifierAfterFixes) IMPLIES raise RestoreConflictUnresolved"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "The camera leaves the deleted list and returns in the state it had before the "
                "deletion (D-674)."
            ),
            ocl="a_camera^set_deletedAt(None)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "The camera takes the other identifier she accepted, when a new camera now uses "
                "its own."
            ),
            ocl="a_camera^set_identifier(identifierAfterFixes)",
            guard="a fix gives another identifier",
        ),
    ),
)

TestContract = CONTRACT.tests()
