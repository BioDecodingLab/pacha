"""The contract tests of get_evaluation_options, an operation of Models.

The operation returns the levels and warnings that an evaluation of the model on the version offers:
the estimate of each level, whether a GPU exists and whether the version has test stations. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_evaluation_options",
    query=True,
    definitions=(
        Definition(
            "v",
            ocl="datasetVersions[dataset_version]",
            reads="own store",
        ),
    ),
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
            (
                "A model with this identifier exists, and its weights remain (UC-32 main.1, UC-32 "
                "E4.1)."
            ),
            ocl="models[model]->notEmpty() and not models[model].weightsRetired",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "A dataset version with this identifier exists (UC-32 main.1, UC-32 E4.1).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: levels, gpu_available, "
                "has_test_stations, can_be_accepted, stress_tests_possible."
            ),
            ocl=(
                "Tuple{levels = EvaluationLevel.allInstances()->collect(l | Tuple{level = l, "
                "estimated_duration = estimateOf(l, models[model], v), needs_gpu = needsGpu(l)}), "
                "gpu_available = TaskView.gpuAvailable(), has_test_stations = v.hasTestStations, "
                "can_be_accepted = v.hasTestStations, stress_tests_possible = "
                "stressTestsPossible(models[model], v)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
