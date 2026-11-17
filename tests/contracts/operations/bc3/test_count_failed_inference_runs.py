"""The contract tests of count_failed_inference_runs, an operation of Models.

The operation counts the Failed inference runs that match the coverage, model and period, which the
list hides by default. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="count_failed_inference_runs",
    query=True,
    definitions=(
        Definition(
            "matching",
            ocl=(
                "inferenceRuns->select(r | (covered->isEmpty() or r.coversAny(covered)) and "
                "(model->isEmpty() or r.models->exists(m | m.id = model)) and (period->isEmpty() "
                "or (r.period.start.date >= period.start and r.period.start.date <= period.end)) "
                "and r.state = #Failed)"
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
            (
                "The card, deployments, survey and batches of the coverage, when given, exist "
                "(UC-40 E2.1)."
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
            "P3",
            "A model, when given, exists (UC-40 E2.1).",
            ocl="model->notEmpty() implies models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: count.",
            ocl="matching->size()",
        ),
    ),
)

TestContract = CONTRACT.tests()
