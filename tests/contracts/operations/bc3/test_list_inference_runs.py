"""The contract tests of list_inference_runs, an operation of Models.

The operation lists the inference runs that match the coverage, model and period, each with its
models, outcome and counts, and the Failed ones when asked. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="list_inference_runs",
    query=True,
    definitions=(
        Definition(
            "matching",
            ocl=(
                "inferenceRuns->select(r | (covered->isEmpty() or r.coversAny(covered)) and "
                "(model->isEmpty() or r.models->exists(m | m.id = model)) and (period->isEmpty() "
                "or (r.period.start.date >= period.start and r.period.start.date <= period.end)) "
                "and (failed_included or r.state <> #Failed))"
            ),
            reads=(
                "own store; a run covers a card through InferenceRun.cards, deployments through "
                "InferenceRun.deployments, a survey through InferenceRun.survey, a batch through "
                "Batch.inferenceRuns, and any of them through the sequences of "
                "InferenceRun.coveredSequences (UC-40 main.1, D-325); it uses a model through "
                "InferenceRun.models; it was made at the start of InferenceRun.period"
            ),
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the ML practitioner or the "
                "coordinator role (UC-40 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #MLPractitioner or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "The computer key names this computer (UC-40 main.2).",
            ocl=(
                "ComputerKeyView[this_computer]->notEmpty() and "
                "ComputerKeyView[this_computer].isThisComputer"
            ),
            param="this_computer",
        ),
        Clause.precondition(
            "P3",
            (
                "The card, deployments, survey and batches of the coverage, when given, exist "
                "(UC-40 main.1, UC-40 V1.1)."
            ),
            ocl=(
                "covered->notEmpty() implies ((covered.card->notEmpty() implies "
                "CardView[covered.card]->notEmpty()) and covered.deployments->forAll(d | "
                "DeploymentView[d]->notEmpty()) and (covered.survey->notEmpty() implies "
                "SurveyView[covered.survey]->notEmpty()) and covered.batches->forAll(b | "
                "BatchView[b]->notEmpty()))"
            ),
            param="covered",
        ),
        Clause.precondition(
            "P4",
            "A model, when given, exists (UC-40 main.1, UC-40 V1.1).",
            ocl="model->notEmpty() implies models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: inference_run, name, "
                "covers, started_by, models, made_on, duration, progress, "
                "sequences_with_proposals, sequences_not_used, media_not_read, state, "
                "failure_reason, retry_offered, ran_on."
            ),
            ocl=(
                "matching->collect(r | Tuple{inference_run = r.id, name = r.name(), covers = "
                "Tuple{cards = r.cards.id, deployments = r.deployments.id, survey = r.survey.id, "
                "batches = r.batch.id->asSet()}, started_by = PeopleView[r.startedBy].displayName, "
                "models = r.models->collect(m | Tuple{model = m.name, version = m.version, role = "
                "r.useOf(m).role, untested = r.useOf(m).untestedWhenRun, detection_threshold = "
                "r.useOf(m).detectionThreshold}), made_on = r.period.start.date, duration = if "
                "r.state = #Finished then r.period.end - r.period.start else None endif, progress "
                "= TaskView.progressOf(r), sequences_with_proposals = r.observations->collect(o | "
                "o.sequence)->asSet()->size(), sequences_not_used = r.sequencesNotUsed(), "
                "media_not_read = r.mediaNotRead, state = r.state, failure_reason = r.stopReason, "
                "retry_offered = r.state = #Interrupted and TaskView.computerOf(r) = "
                "this_computer, ran_on = if TaskView.computerOf(r) = this_computer then None else "
                "TaskView.computerNameOf(r) endif})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
