"""The contract tests of get_reopen_offer, an operation of FieldRegister.

The operation returns whether the deployment that the deleted one replaced can be reopened. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_reopen_offer",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="deployments[deployment]",
            reads="own store",
        ),
        Definition(
            "replaced",
            ocl="a.previous",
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
            "A deployment with this identifier exists and is not deleted (UC-13 V17.1).",
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: replaced_deployment, "
                "offer_available, replaced_camera_status."
            ),
            ocl=(
                "Tuple{replaced_deployment = if replaced->isEmpty() then None else "
                "summaryOf(replaced) endif, offer_available = replaced->notEmpty() and "
                "MediaView.mediaCount(a) = 0 and sameDay(replaced, a) and not "
                "replaced.camera.eventSince(replaced), replaced_camera_status = if "
                "replaced->isEmpty() then None else statusOf(replaced.camera) endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
