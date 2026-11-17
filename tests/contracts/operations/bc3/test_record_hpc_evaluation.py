"""The contract tests of record_hpc_evaluation, an operation of Models.

The ML practitioner records an evaluation that will run on a high-performance computer (HPC), before
the job kit leaves. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="record_hpc_evaluation",
    query=False,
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
            "A model with this identifier exists, and its weights remain (UC-32 V3.1).",
            ocl="models[model]->notEmpty() and not models[model].weightsRetired",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "A dataset version with this identifier exists (UC-32 V3.1).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.precondition(
            "P4",
            (
                "The model shares at least one category with the dataset version (UC-32 E1, UC-32 "
                "V3.1)."
            ),
            ocl="sharedCategories(models[model], datasetVersions[dataset_version])->notEmpty()",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "PACHA does not refuse the kit: her account opens neither the coordinators' folder "
                "nor the third folder, and the model is not for local use only (UC-32 V3.1, UC-32 "
                "V3.2, UC-33 E11)."
            ),
            ocl="jobKitRefusal(ml_practitioner, Set{model})->isEmpty()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new evaluation exists.",
            ocl="new_evaluation.new_instance_of(Evaluation)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The evaluation records when it was started.",
            ocl="new_evaluation^set_ranAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The evaluation records how far it goes.",
            ocl="new_evaluation^set_level(level)",
            guard="a level is given",
        ),
        Clause.postcondition(
            "Q4",
            "A detector's evaluation keeps the threshold it ran at.",
            ocl="new_evaluation^set_detectionThreshold(models[model].detectionThreshold)",
            guard="the model is a detector",
        ),
        Clause.postcondition(
            "Q5",
            "The evaluation is out on an HPC.",
            ocl="new_evaluation^set_state(#OutOnAnHpc)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The evaluation names its model.",
            ocl="new_evaluation^add_model(models[model])",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The evaluation names the dataset version.",
            ocl="new_evaluation^add_datasetVersion(datasetVersions[dataset_version])",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The evaluation names the person who started it.",
            ocl="new_evaluation^add_ranBy(ml_practitioner)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The evaluation names the model in use that it compares with.",
            ocl="new_evaluation^add_modelInUse(modelInUseFor(models[model]))",
            guard="a model is in use for the job and it is not this model",
        ),
        Clause.postcondition(
            "Q10",
            "A classifier's evaluation names the detector whose boxes it reads.",
            ocl="new_evaluation^add_detectorInUse(detectorInUseFor(models[model]))",
            guard="the model is a classifier",
        ),
    ),
)

TestContract = CONTRACT.tests()
