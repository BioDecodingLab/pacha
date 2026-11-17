"""The contract tests of list_camera_restore_conflicts, an operation of FieldRegister.

The operation lists what stops a deleted camera from coming back, each with a proposed fix. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_camera_restore_conflicts",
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
            "A camera with this identifier exists and is deleted (UC-12 V4.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->notEmpty()",
            param="camera",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: conflict, proposed_fix.",
            ocl=(
                "if Camera.allInstances()->exists(c | c <> a and c.deletedAt->isEmpty() and "
                "c.identifier = a.identifier) then Sequence{Tuple{conflict = #IdentifierTaken, "
                "proposed_fix = Tuple{kind = #AnotherIdentifier, new_identifier = "
                "freeIdentifierLike(a.identifier)}}} else Sequence{} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
