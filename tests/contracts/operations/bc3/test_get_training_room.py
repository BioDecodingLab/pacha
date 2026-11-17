"""The contract tests of get_training_room, an operation of Models.

The operation returns whether this computer has room for the run: the media still to receive, the
checkpoint and the free room. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_training_room",
    query=True,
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
                "all exist (UC-29 E6.1)."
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: media_size, "
                "checkpoint_size, free_room."
            ),
            ocl=(
                "Tuple{media_size = "
                "MediaView.sizeToReceive(datasetVersions[configuration.dataset_version]), "
                "checkpoint_size = checkpointSizeOf(configuration), free_room = "
                "MediaView.freeRoom()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
