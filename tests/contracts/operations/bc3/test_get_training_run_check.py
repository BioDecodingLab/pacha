"""The contract tests of get_training_run_check, an operation of Models.

The operation returns what PACHA checks in the configuration before it starts the run: hardware,
estimated durations, crops per category, the split and its warnings. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_training_run_check",
    query=True,
    definitions=(
        Definition(
            "v",
            ocl="datasetVersions[configuration.dataset_version]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-29 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            (
                "The dataset version, every learned field, the base model and the run it continues "
                "all exist (UC-29 main.1, UC-29 E4)."
            ),
            ocl=(
                "datasetVersions[configuration.dataset_version]->notEmpty() and "
                "configuration.learned_fields->forAll(f | FieldView[f]->notEmpty()) and "
                "(configuration.base_model->notEmpty() implies "
                "models[configuration.base_model]->notEmpty()) and "
                "(configuration.continues->notEmpty() implies "
                "trainingRuns[configuration.continues]->notEmpty())"
            ),
            param="configuration",
        ),
        Clause.exception(
            "X1",
            errors.TrainingConfigurationInvalid,
            "The configuration is invalid (UC-29 E1).",
            ocl=(
                "listConfigurationProblems(configuration)->notEmpty() IMPLIES raise "
                "TrainingConfigurationInvalid"
            ),
        ),
        Clause.exception(
            "X2",
            errors.NoRoomForTrainingRun,
            (
                "The local store lacks room for the media still to receive and for the checkpoint "
                "(UC-29 E6)."
            ),
            ocl=(
                "trainingRoom(configuration).media_size + "
                "trainingRoom(configuration).checkpoint_size > "
                "trainingRoom(configuration).free_room IMPLIES raise NoRoomForTrainingRun"
            ),
        ),
        Clause.exception(
            "X3",
            errors.TrainingMediaMissing,
            (
                "Some media the run reads, those of groups 2 to 5, are missing from the cloud "
                "store, no longer match their fingerprints, or were marked lost (UC-29 E11, UC-10 "
                "E20)."
            ),
            ocl="unverifiedMedia(configuration)->notEmpty() IMPLIES raise TrainingMediaMissing",
        ),
        Clause.exception(
            "X4",
            errors.TrainingMediaErased,
            (
                "Some media the run reads were erased, marked borrado, or moved under retener "
                "(UC-29 E21)."
            ),
            ocl="erasedMedia(configuration)->notEmpty() IMPLIES raise TrainingMediaErased",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: hardware, epoch_duration, "
                "total_duration, gpu_total_duration, minimum_crops, category_crops, split, "
                "has_test_stations, validation_epochs, seen_stations, changed_labels, "
                "unchecked_fields, media_in_bin."
            ),
            ocl="checkOf(configuration)",
        ),
    ),
)

TestContract = CONTRACT.tests()
