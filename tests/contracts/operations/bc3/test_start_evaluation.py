"""The contract tests of start_evaluation, an operation of Models.

The ML practitioner starts an evaluation of the model on the dataset version at a level, with the
warnings she accepts; it runs, or waits Queued when another run holds the hardware. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="start_evaluation",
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
            "A model with this identifier exists, and its weights remain (UC-32 main.1).",
            ocl="models[model]->notEmpty() and not models[model].weightsRetired",
            param="model",
        ),
        Clause.precondition(
            "P3",
            "A dataset version with this identifier exists (UC-32 main.1).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.precondition(
            "P4",
            "The model shares at least one category with the dataset version (UC-32 E1).",
            ocl="sharedCategories(models[model], datasetVersions[dataset_version])->notEmpty()",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "Each warning that applies to this model and version was accepted: no test at a "
                "new place, an evaluation of the model on the version already exists, held-back "
                "stations the model saw, or no held-back station unseen (UC-32 E4, UC-32 E4.2, "
                "UC-32 E6, UC-32 E6.2, UC-32 E7, UC-32 E7.2, UC-32 E14, UC-32 E14.2)."
            ),
            ocl=(
                "warningsFor(models[model], datasetVersions[dataset_version], level)->forAll(w | "
                "accepted_warnings->includes(w))"
            ),
            param=None,
        ),
        Clause.precondition(
            "P6",
            (
                "No condition is put on the hardware: when another run holds it, the evaluation "
                "waits Queued and starts by itself (UC-32 E2, UC-32 E2.1, D-826)."
            ),
            ocl="true",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.EvaluationMediaMissing,
            (
                "Some media of the version are missing from the cloud store or no longer match "
                "their fingerprints (UC-32 E9, UC-10 E20)."
            ),
            ocl=(
                "unverifiedMedia(datasetVersions[dataset_version])->notEmpty() IMPLIES raise "
                "EvaluationMediaMissing"
            ),
        ),
        Clause.exception(
            "X2",
            errors.EvaluationMediaErased,
            (
                "Some media of the version were erased through Borrar el archivo or an emptied "
                "Papelera (UC-32 E15)."
            ),
            ocl=(
                "erasedMedia(datasetVersions[dataset_version])->notEmpty() IMPLIES raise "
                "EvaluationMediaErased"
            ),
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
            (
                "The evaluation is Running when the hardware is free and nothing it trains waits "
                "for the training pack."
            ),
            ocl="new_evaluation^set_state(#Running)",
            guard=(
                "no run holds the hardware, and the evaluation trains no run or this computer "
                "holds the training pack (D-1096)"
            ),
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
        Clause.postcondition(
            "Q11",
            (
                "The evaluation stays Queued behind the run that holds the hardware, or until the "
                "training pack is downloaded and its signature checks."
            ),
            ocl="new_evaluation^set_state(#Queued)",
            guard=(
                "another run holds the hardware (UC-32 E2.2; D-826), or the evaluation trains and "
                "this computer lacks the training pack (D-1096)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
