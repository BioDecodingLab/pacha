"""The contract tests of post_review_notice, an operation of Models.

PACHA posts the notice that the expert is reviewing the evaluation, so that another expert who opens
it reads her name and since when. The notice blocks nothing. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="post_review_notice",
    query=False,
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
            "An evaluation with this identifier exists (UC-24 main.1, UC-24 pre).",
            ocl="evaluations[evaluation]->notEmpty()",
            param="evaluation",
        ),
        Clause.postcondition(
            "Q1",
            "A review notice exists for the evaluation, naming the expert and the time.",
            ocl=(
                "new_notice.new_instance_of(ReviewNotice) and new_notice^set_expert(expert) and "
                "new_notice^set_since(TrustedClock.now())"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
