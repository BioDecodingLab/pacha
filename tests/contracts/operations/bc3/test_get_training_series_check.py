"""The contract tests of get_training_series_check, an operation of Models.

The operation returns what PACHA checks in each configuration of a series of runs, and the estimated
duration of all. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_training_series_check",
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
                "Every configuration names an existing dataset version, learned fields, base model "
                "and continued run (UC-29 V5.1)."
            ),
            ocl=(
                "configurations->forAll(c | datasetVersions[c.dataset_version]->notEmpty() and "
                "c.learned_fields->forAll(f | FieldView[f]->notEmpty()) and "
                "(c.base_model->notEmpty() implies models[c.base_model]->notEmpty()))"
            ),
            param="configurations",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: checks, total_duration.",
            ocl=(
                "Tuple{checks = configurations->collect(c | checkOf(c)), total_duration = "
                "configurations->collect(c | checkOf(c).total_duration)->sum()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
