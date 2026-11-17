"""The contract tests of get_weights_deletion_preview, an operation of Models.

The operation returns what deleting the model's weights would free and what stays: version, weights
size, thresholds and metrics. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_weights_deletion_preview",
    query=True,
    definitions=(
        Definition(
            "m",
            ocl="models[model]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or the ML practitioner "
                "role (UC-27 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #MLPractitioner)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A model with this identifier exists (UC-27 main.1, UC-27 E1, UC-27 E2, UC-27 E3, "
                "UC-27 E6)."
            ),
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.exception(
            "X1",
            errors.ModelStateKeepsWeights,
            "The model is Registered, Accepted or Current (UC-27 E1, D-851, I-78).",
            ocl=(
                "models[model].state = #Registered or models[model].state = #Accepted or "
                "models[model].state = #Current IMPLIES raise ModelStateKeepsWeights"
            ),
        ),
        Clause.exception(
            "X2",
            errors.ModelWeightsInUse,
            (
                "An inference run, an evaluation or a training run of the model is running, "
                "queued, interrupted or out on an HPC, or a configured training run takes it as "
                "its base (UC-27 E2)."
            ),
            ocl="blockingRuns(model)->notEmpty() IMPLIES raise ModelWeightsInUse",
        ),
        Clause.exception(
            "X3",
            errors.WeightsAlreadyDeleted,
            (
                "The model's weights are already retired, or a deletion of them waits for stamps "
                "or a witness (UC-27 E3, UC-27 E5)."
            ),
            ocl=(
                "models[model].weightsRetired or deletionWaiting(model) IMPLIES raise "
                "WeightsAlreadyDeleted"
            ),
        ),
        Clause.exception(
            "X4",
            errors.DetectorBoxesInUse,
            (
                "The model is a detector, and a current or accepted species model reads its boxes "
                "(UC-27 E6)."
            ),
            ocl=(
                "models[model].oclIsKindOf(Detector) and "
                "speciesModelsReadingBoxes(model)->notEmpty() IMPLIES raise DetectorBoxesInUse"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, version, "
                "weights_size, thresholds, metrics."
            ),
            ocl=(
                "Tuple{model = model, version = m.version, weights_size = weightsFileSize(m), "
                "thresholds = m.decision.acceptedCategories->collect(c | Tuple{category = c, "
                "threshold = m.decision.acceptedCategory[c].threshold}), metrics = "
                "m.decision.acceptedCategories->collect(c | "
                "m.decision.acceptedCategory[c].figures())}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
