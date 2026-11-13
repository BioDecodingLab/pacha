"""The contract tests of get_undo_preview, an operation of FieldRegister.

The operation returns what undoing the camera's last event would change: the event, the state it
returns to, a deployment it reopens and a newer deployment it deletes. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_undo_preview",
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
            "A camera with this identifier exists and is not deleted (UC-12 V5.1, UC-12 V7.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            (
                "The camera has no deployment later than its last event, and no newer deployment "
                "of another camera at the station holds media (UC-12 V5.2, UC-12 E8, UC-12 E9)."
            ),
            ocl="not hasLaterDeployment(a) and not newerDeploymentHoldsMedia(a)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: event, event_kind, "
                "returns_to_state, reopens_deployment, nights_returned_to_effort, "
                "newer_deployment, offers_result_change."
            ),
            ocl=(
                "Tuple{event = last.id, event_kind = last.kind, returns_to_state = "
                "stateBefore(last), reopens_deployment = endedBy(last)->notEmpty(), "
                "nights_returned_to_effort = nightsOfFailedPeriod(last), newer_deployment = "
                "replacingDeployment(last), offers_result_change = last.kind = "
                "#retrievedAndWorking or last.kind = #retrievedAndFailed}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
