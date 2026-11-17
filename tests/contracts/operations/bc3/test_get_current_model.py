"""The contract tests of get_current_model, an operation of Models.

The operation returns the model that is current for the job, the model it superseded and who set it
and when. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_current_model",
    query=True,
    definitions=(
        Definition(
            "f",
            ocl="fields[job]",
            reads="BC1 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-26 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A job, an observation field, with this identifier exists (UC-26 main.6, UC-26 "
                "E2.1, UC-34 E3.1)."
            ),
            ocl="FieldView[job]->notEmpty()",
            param="job",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: job, current, superseded, "
                "set_by, set_at."
            ),
            ocl=(
                "Tuple{job = job, current = f.currentModel.id, superseded = f.previousModel().id, "
                "set_by = f.currentModelRecord().signedBy, set_at = f.currentModelRecord().madeAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
