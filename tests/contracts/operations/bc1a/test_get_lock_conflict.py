"""The contract tests of get_lock_conflict, an operation of Annotation.

The operation returns the partition lock that stands in the way of the scope. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_lock_conflict",
    query=True,
    definitions=(
        Definition(
            "blocking",
            ocl=(
                "partitionLocks->select(l | l.holder <> coordinator and l.scope.kind = scope.kind "
                "and l.sharesLevel(scope))"
            ),
            reads="own store, partition locks (strike S12)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 E3.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station, deployment, prioritised set and batch that the scope names "
                "exists (UC-06 E3.1)."
            ),
            ocl="scope.survey->isEmpty() or SurveyView[scope.survey]->notEmpty()",
            param="scope",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: holder, since, asked_for, "
                "asked_fields, shared_levels."
            ),
            ocl=(
                "blocking->collect(l | Tuple{holder = l.holder, since = l.since, asked_for = "
                "l.scope, asked_fields = l.fields, shared_levels = "
                "l.sharedLevels(scope)})->any(true)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
