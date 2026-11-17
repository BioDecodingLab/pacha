"""The contract tests of get_inference_run, an operation of Models.

The operation returns one inference run as a summary, or nothing when it no longer exists. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_inference_run",
    query=True,
    definitions=(
        Definition(
            "r",
            ocl="inferenceRuns[inference_run]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the ML practitioner or the "
                "coordinator role (UC-33 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #MLPractitioner or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "The identifier names a run that exists or was removed (UC-33 V3.2, UC-33 V7.2, "
                "UC-33 E10.1, UC-33 E13.1)."
            ),
            ocl=(
                "inferenceRuns[inference_run]->notEmpty() or "
                "removalRecordOf(inference_run)->notEmpty()"
            ),
            param="inference_run",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: inference_run, state, "
                "covers, models, estimated_end, stop_reason, started_by, computer, queued_behind, "
                "waiting_for_room."
            ),
            ocl=(
                "if r->isEmpty() then None else r->collect(r | Tuple{inference_run = r.id, state = "
                "r.state, covers = r.scope(), models = r.models->collect(id), estimated_end = "
                "TaskView.estimatedEndOf(r), stop_reason = r.stopReason, started_by = "
                "r.startedBy.id, computer = TaskView.computerOf(r), queued_behind = "
                "TaskView.queuedBehind(r), waiting_for_room = r.state = #WaitingForRoom}) endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
