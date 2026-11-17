"""The contract tests of list_askable_fields, an operation of Annotation.

The operation lists the observation fields for the scope, each with the number of sequences where it
is Final and, when it cannot be asked, the reason. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_askable_fields",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 main.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station, deployment, prioritised set and batch that the scope names "
                "exists (UC-06 main.1)."
            ),
            ocl="scope.survey->isEmpty() or SurveyView[scope.survey]->notEmpty()",
            param="scope",
        ),
        Clause.exception(
            "X1",
            errors.NothingCanEnterBatch,
            "No sequence or doubtful field of the request can enter a batch (UC-06 E1).",
            ocl="scopeEntering(scope)->isEmpty() IMPLIES raise NothingCanEnterBatch",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: field, final_in, refusal.",
            ocl=(
                "fields->collect(f | Tuple{field = f.id, final_in = f.countFinalIn(scope), refusal "
                "= f.refusalFor(scope)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
