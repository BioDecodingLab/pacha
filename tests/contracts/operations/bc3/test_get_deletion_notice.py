"""The contract tests of get_deletion_notice, an operation of Models.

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
    operation="get_deletion_notice",
    query=True,
    definitions=(
        Definition(
            "removal",
            ocl="removalRecordOf(evaluation)",
            reads="own store, the record of removal",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-24 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "An evaluation with this identifier exists (UC-24 E4.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.precondition(
            "P3",
            "The evaluation was deleted (UC-24 E4.1, D-228).",
            ocl="evaluationRemoved(evaluation)",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: deleted_by, deleted_at.",
            ocl="Tuple{deleted_by = removal.signedBy, deleted_at = removal.madeAt}",
        ),
    ),
)

TestContract = CONTRACT.tests()
