"""The contract tests of get_result_change_preview, an operation of FieldRegister.

The operation returns what changing the result of the camera's last retrieval would change: its
state and the nights that leave or return to the effort. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_result_change_preview",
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
            "A camera with this identifier exists and is not deleted (UC-12 V8.1).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            (
                "The camera's last event is a retrieval, and the camera has no deployment later "
                "than it (UC-12 V8.1, UC-12 E9)."
            ),
            ocl=(
                "(last.kind = #retrievedAndWorking or last.kind = #retrievedAndFailed) and not "
                "hasLaterDeployment(a)"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: event, new_result, "
                "new_state, nights_leaving_effort, nights_returning_to_effort."
            ),
            ocl=(
                "Tuple{event = last.id, new_result = if last.kind = #retrievedAndWorking then "
                "#RetrievedFailed else #RetrievedWorking endif, new_state = if last.kind = "
                "#retrievedAndWorking then #Faulty else #Registered endif, nights_leaving_effort = "
                "if last.kind = #retrievedAndWorking then nightsOfNewPeriod(last) else None endif, "
                "nights_returning_to_effort = if last.kind = #retrievedAndFailed then "
                "nightsOfFailedPeriod(last) else None endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
