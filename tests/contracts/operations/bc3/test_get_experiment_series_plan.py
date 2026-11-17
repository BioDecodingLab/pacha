"""The contract tests of get_experiment_series_plan, an operation of Models.

The operation returns the runs that an experiment series would start, each with its check, and the
estimated duration of all. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_experiment_series_plan",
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
            "The dataset version of the series exists (UC-29 V7.1).",
            ocl="datasetVersions[series.dataset_version]->notEmpty()",
            param="series",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: runs, total_duration.",
            ocl="experimentSeriesPlan(series)",
        ),
    ),
)

TestContract = CONTRACT.tests()
