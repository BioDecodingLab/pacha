"""The contract tests of get_inference_job_kit_offer, an operation of Models.

The operation returns the job kit that carries the inference run to a high-performance computer
(HPC), with the run recorded. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_inference_job_kit_offer",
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
                "named model exists (UC-33 V6.2)."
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
        Clause.result(
            "The result holds the fields that its definition gives: inference_run, job_kit.",
            ocl=(
                "Tuple{inference_run = latestRunOf(member).summary(), job_kit = "
                "jobKitFor(latestRunOf(member))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
