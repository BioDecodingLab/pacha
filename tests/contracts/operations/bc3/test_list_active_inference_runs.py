"""The contract tests of list_active_inference_runs, an operation of Models.

The operation lists the inference runs that are waiting or running, each as a summary. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_active_inference_runs",
    query=True,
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
                "The state and stop reason of each run report a failure after the start, and a "
                "stop by a shutdown or a power cut (UC-33 main.4, UC-33 E3, UC-33 E10)."
            ),
            ocl="true",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: inference_run, state, "
                "covers, models, estimated_end, stop_reason, started_by, computer, queued_behind, "
                "waiting_for_room."
            ),
            ocl=(
                "inferenceRuns->select(r | r.state = #Queued or r.state = #Running or r.state = "
                "#WaitingForRoom or r.state = #OutOnAnHpc or r.state = #Interrupted)->collect(r | "
                "Tuple{inference_run = r.id, state = r.state, covers = r.scope(), models = "
                "r.models->collect(id), estimated_end = TaskView.estimatedEndOf(r), stop_reason = "
                "r.stopReason, started_by = r.startedBy.id, computer = TaskView.computerOf(r), "
                "queued_behind = TaskView.queuedBehind(r), waiting_for_room = r.state = "
                "#WaitingForRoom})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
