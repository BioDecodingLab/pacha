"""The contract tests of record_card_problem, an operation of MediaService.

The coordinator records that a card of a deployment was lost or cannot be read, with the reason, so
that only that card's period counts as worked without data. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="record_card_problem",
    query=False,
    definitions=(
        Definition(
            "a_card",
            ocl="cards[card]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5, D-392)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A card with this identifier exists (UC-13 V12.1).",
            ocl="a_card->notEmpty()",
            param="card",
        ),
        Clause.precondition(
            "P3",
            (
                "The card holds no media and has no failure recorded yet (UC-13 V12.1, UC-14 "
                "E18.2, I-10)."
            ),
            ocl="a_card.media->isEmpty() and a_card.failure->isEmpty()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A failure record exists for the card.",
            ocl="new_failure.new_instance_of(CardFailure)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The record says whether the card was lost or is unreadable.",
            ocl="new_failure^set_kind(problem)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The record keeps the reason she gave.",
            ocl="new_failure^set_reason(reason)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            (
                "The failure belongs to its card; a card with a failure holds no media (UC-13 "
                "V12.1; D-668)."
            ),
            ocl="new_failure^add_card(a_card)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
