"""The contract tests of get_model_comparison, an operation of Models.

The operation returns the models that do the job side by side, each with its size, state, timing,
errors, measures and detection threshold, and a suggested trade-off. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_model_comparison",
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
            "A person with this identifier exists and holds the expert role (UC-26 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A job, an observation field, with this identifier exists (UC-26 main.1).",
            ocl="FieldView[job]->notEmpty()",
            param="job",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: job, models, "
                "other_chooser, suggestion."
            ),
            ocl=(
                "Tuple{job = job, models = f.models->collect(m | m.asModelRow()), other_chooser = "
                "choiceNotices->any(n | n.job = job and n.expert <> expert), suggestion = "
                "tradeOffOf(f.models)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
