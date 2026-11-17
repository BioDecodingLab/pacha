"""The contract tests of get_undo_refusal, an operation of FieldRegister.

The operation returns why the camera's last event cannot be undone: a later deployment, or a newer
deployment that holds media. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_undo_refusal",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="cameras[camera]",
            reads="own store",
        ),
        Definition(
            "last",
            ocl="lastEvent(a)",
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
            "A camera with this identifier exists and is not deleted (UC-12 E8.1, UC-12 E9.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            (
                "The camera has a deployment later than its last event, or a newer deployment of "
                "another camera at the station holds media (UC-12 E8.1, UC-12 E9.1)."
            ),
            ocl="hasLaterDeployment(a) or newerDeploymentHoldsMedia(a)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: reason, later_deployment, "
                "ended_deployment, offers_result_change."
            ),
            ocl=(
                "Tuple{reason = if hasLaterDeployment(a) then #LaterDeployment else "
                "#NewerDeploymentHoldsMedia endif, later_deployment = laterDeployment(a), "
                "ended_deployment = endedBy(last), offers_result_change = last.kind = "
                "#retrievedAndWorking or last.kind = #retrievedAndFailed}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
