"""The contract tests of delete_training_run, an operation of Models.

The ML practitioner deletes a Failed run that produced no model, together with its checkpoint. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="delete_training_run",
    query=False,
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
            "A training run with this identifier exists (UC-29 V1.1).",
            ocl="trainingRuns[training_run]->notEmpty()",
            param="training_run",
        ),
        Clause.exception(
            "X1",
            errors.TrainingRunNotDeletable,
            (
                "The run is not Failed, a later run continued from its checkpoint, or a configured "
                "or queued run is to continue from it (UC-29 E15)."
            ),
            ocl=(
                "trainingRuns[training_run].state <> #Failed or "
                "trainingRuns[training_run].continuations->notEmpty() IMPLIES raise "
                "TrainingRunNotDeletable"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The training run is removed.",
            ocl="trainingRuns[training_run]^destroy()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
