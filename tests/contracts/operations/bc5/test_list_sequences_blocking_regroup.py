"""The contract tests of list_sequences_blocking_regroup, an operation of MediaService.

The operation lists the sequences of the card that carry answers or sit in open batches, which stop
the card from regrouping. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_sequences_blocking_regroup",
    query=True,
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
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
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
            "A card with this identifier exists (UC-14 E12.1).",
            ocl="a_card->notEmpty()",
            param="card",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence, carries_answers, "
                "open_batch."
            ),
            ocl=(
                "a_card.sequences->select(s | ObservationView.answersOf(s)->notEmpty() or "
                "BatchView.openBatchesHolding(s)->notEmpty())->collect(s | Tuple{sequence = s.id, "
                "carries_answers = ObservationView.answersOf(s)->notEmpty(), open_batch = "
                "BatchView.openBatchesHolding(s)->any(true)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
