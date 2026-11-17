"""The contract tests of get_camera_holding_identifier, an operation of FieldRegister.

The operation returns the camera that already holds the identifier, a live one first, if any. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_camera_holding_identifier",
    query=True,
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
            (
                "The identifier is the text she typed for a camera, and it may belong to no camera "
                "(UC-12 E1.1)."
            ),
            ocl="identifier->notEmpty()",
            param="identifier",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: camera, identifier, "
                "camera_make, camera_model, owner, state, station, deleted."
            ),
            ocl=(
                "let h = Camera.allInstances()->select(c | c.identifier = identifier)->sortedBy(c "
                "| c.deletedAt->notEmpty()) in if h->isEmpty() then None else "
                "summaryOf(h->first()) endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
