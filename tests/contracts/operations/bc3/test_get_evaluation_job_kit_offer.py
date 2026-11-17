"""The contract tests of get_evaluation_job_kit_offer, an operation of Models.

The operation returns the job kit that carries the evaluation to a high-performance computer (HPC),
with the evaluation recorded. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_evaluation_job_kit_offer",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-32 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists, and its weights remain (UC-32 V3.2).",
            ocl="models[model]->notEmpty() and not models[model].weightsRetired",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "A dataset version with this identifier exists (UC-32 V3.2).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: evaluation, job_kit.",
            ocl=(
                "Tuple{evaluation = latestEvaluation(ml_practitioner, model, "
                "dataset_version).summary(), job_kit = jobKitFor(latestEvaluation(ml_practitioner, "
                "model, dataset_version))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
