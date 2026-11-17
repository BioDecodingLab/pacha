"""The contract tests of list_card_sequences, an operation of MediaService.

The operation lists the sequences of the card. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_card_sequences",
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
            "A card with this identifier exists (UC-14 V8.2).",
            ocl="a_card->notEmpty()",
            param="card",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence, media_count, "
                "start, end."
            ),
            ocl=(
                "a_card.sequences->collect(s | Tuple{sequence = s.id, media_count = "
                "s.media->size(), start = s.media->collect(m | m.timestamp)->min(), end = "
                "s.media->collect(m | m.timestamp)->max()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
