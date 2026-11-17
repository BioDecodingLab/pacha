"""The contract tests of end_review_notice, an operation of Models.

The expert leaves without a verdict, and PACHA ends her review notice. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="end_review_notice",
    query=False,
    definitions=(
        Definition(
            "a_notice",
            ocl="reviewNotices->any(n | n.evaluation = evaluation and n.expert = expert)",
            reads="own store",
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
            "An evaluation with this identifier exists (UC-24 V1.1).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.postcondition(
            "Q1",
            "The review notice of the expert on the evaluation ends.",
            ocl="a_notice^destroy()",
            guard="a notice of this expert on this evaluation exists",
        ),
    ),
)

TestContract = CONTRACT.tests()
