"""The contract tests of get_card_model_result, an operation of Models.

The operation returns the card's sequences with the models' proposals once an inference run covered
the card, for a card that nobody will annotate. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_card_model_result",
    query=True,
    definitions=(
        Definition(
            "card_runs",
            ocl="inferenceRuns->select(r | r.cards->includes(card))",
            reads="own store",
        ),
        Definition(
            "covered",
            ocl="card_runs.coveredSequences",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-14 V13.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A card with this identifier exists (UC-14 V13.1).",
            ocl="CardView[card]->notEmpty()",
            param="card",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: labelled_sequences, "
                "listed_apart, without_result, detector_found_nothing."
            ),
            ocl=(
                "Tuple{labelled_sequences = card_runs.observations->select(o | "
                "o.automated)->collect(o | o.asSequenceLabel()), listed_apart = "
                "card_runs.observations->reject(o | o.automated)->collect(o | "
                "o.asSequenceLabel()), without_result = CardView[card].sequences->select(s | not "
                "covered->includes(s)), detector_found_nothing = covered->select(s | "
                "s.proposals->isEmpty())}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
