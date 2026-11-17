"""The contract tests of get_correction_summary, an operation of Models.

The operation returns the corrections people made to the current model's proposals since it was set,
or in the period: counts, correction rate per category and month, new species, grounds for a retrain
and drift. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_correction_summary",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-34 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A job, an observation field, with this identifier exists (UC-34 main.1).",
            ocl="FieldView[job]->notEmpty()",
            param="job",
        ),
        Clause.precondition(
            "P3",
            (
                "When nobody answered with the model's proposals in the period asked, the summary "
                "shows no correction rate and still lists each species the model does not know "
                "with its crops (UC-34 main.1, UC-34 E1, D-844)."
            ),
            ocl="true",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, model_set_at, "
                "period, sequences_answered, corrections, categories, new_species, grounds, "
                "deployments, new_stations, drift."
            ),
            ocl="correctionSummary(job, period)",
        ),
    ),
)

TestContract = CONTRACT.tests()
