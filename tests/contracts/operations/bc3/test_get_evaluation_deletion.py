"""The contract tests of get_evaluation_deletion, an operation of Models.

The operation returns who deleted the evaluation and when, read from the record of its removal. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_evaluation_deletion",
    query=True,
    definitions=(
        Definition(
            "removal",
            ocl="removalRecordOf(evaluation)",
            reads="the record of removal (D-228)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or the ML practitioner "
                "role (UC-39 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #MLPractitioner)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "The identifier names an evaluation that the practitioner deleted (UC-39 E2.1, D-228).",
            ocl="evaluationRemoved(evaluation)",
            param="evaluation",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evaluation, deleted_by, "
                "deleted_at."
            ),
            ocl=(
                "Tuple{evaluation = evaluation, deleted_by = "
                "PeopleView[removal.signedBy].displayName, deleted_at = removal.madeAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
