"""The contract tests of undo_camera_restore, an operation of FieldRegister.

The coordinator undoes the restore of a camera and its fixes in one act, until something recorded
since depends on them. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="undo_camera_restore",
    query=False,
    definitions=(
        Definition(
            "a_camera",
            ocl="cameras[camera]",
            reads="own store",
        ),
        Definition(
            "beforeRestore",
            ocl="the camera's record that the restore superseded",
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
            "A camera with this identifier exists and is not deleted (UC-12 V4.undo.3).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            (
                "The camera was restored, and no undo has reversed that restore (UC-12 V4.4, UC-12 "
                "V4.undo.1)."
            ),
            ocl="restoreStands(a_camera)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.RestoreUndoBlocked,
            "A record made after the restore depends on it (UC-12 V4.undo.2, D-674, D-711).",
            ocl="restoreHasDependents(a_camera) IMPLIES raise RestoreUndoBlocked",
        ),
        Clause.postcondition(
            "Q1",
            "The camera is deleted again, with the time of its first deletion.",
            ocl="a_camera^set_deletedAt(beforeRestore.deletedAt)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The camera takes back the identifier it had before the fixes.",
            ocl="a_camera^set_identifier(beforeRestore.identifier)",
            guard="the restore changed the identifier",
        ),
    ),
)

TestContract = CONTRACT.tests()
