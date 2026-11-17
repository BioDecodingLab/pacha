"""The contract tests of end_decision_notice, an operation of Models.

The expert leaves without accepting or rejecting, and PACHA ends her decision notice. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="end_decision_notice",
    query=False,
    definitions=(
        Definition(
            "a_notice",
            ocl="decisionNotices->any(n | n.model = model and n.expert = expert)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-25 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-25 V4.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.postcondition(
            "Q1",
            "The decision notice of the expert on the model ends.",
            ocl="a_notice^destroy()",
            guard="a notice of this expert on this model exists",
        ),
    ),
)

TestContract = CONTRACT.tests()
