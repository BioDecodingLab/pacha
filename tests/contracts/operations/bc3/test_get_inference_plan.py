"""The contract tests of get_inference_plan, an operation of Models.

The operation returns what the inference run would cover and which models it would use: one run per
batch, the models of each run, the sequences and media to classify, the hardware and the estimated
time. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_inference_plan",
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
                "Every card, deployment, survey and batch that request.scope names exists, and a "
                "named model exists (UC-33 main.1, UC-33 V1.1, UC-33 V2.1)."
            ),
            ocl=(
                "request.scope.cards->forAll(c | CardView[c]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "(request.scope.survey->notEmpty() implies "
                "SurveyView[request.scope.survey]->notEmpty()) and request.scope.batches->forAll(b "
                "| BatchView[b]->notEmpty()) and (request.named_model->notEmpty() implies "
                "models[request.named_model]->notEmpty())"
            ),
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "Sequences that already carry the usual result of a model and version of the run "
                "are skipped: the plan counts only the sequences that lack it (UC-33 main.1, UC-33 "
                "E4, D-835)."
            ),
            ocl="true",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.NothingLeftToClassify,
            (
                "Every sequence of the selection already carries the usual result of every model "
                "of the run (UC-33 E9, UC-33 E7, D-835)."
            ),
            ocl=(
                "plan.runs->forAll(p | p.sequences_to_classify = 0) IMPLIES raise "
                "NothingLeftToClassify"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: runs, hardware, "
                "total_estimated_time, time_limit, over_time_limit, can_make_kit."
            ),
            ocl=(
                "Tuple{runs = planRuns(member, request), hardware = TaskView.hardwareOf(member), "
                "total_estimated_time = planRuns(member, request).estimated_time->sum(), "
                "time_limit = OrganisationView.current.timeLimit, over_time_limit = "
                "planRuns(member, request).estimated_time->sum() > "
                "OrganisationView.current.timeLimit, can_make_kit = jobKitRefusal(member, "
                "plannedModels(request))->isEmpty()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
