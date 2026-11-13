"""The contract tests of list_changed_sequences, an operation of MediaService.

The operation lists the sequences that the repeated import changed. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_changed_sequences",
    query=True,
    definitions=(
        Definition(
            "a_card",
            ocl="cards->select(c | c.label = card_label)->any(true)",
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
            "A visit with this identifier exists (UC-14 V1.4).",
            ocl="VisitView[visit]->notEmpty()",
            param="visit",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence, "
                "gained_or_changed_photos, is_new, carries_answers, authors."
            ),
            ocl=(
                "a_card.sequences->select(s | importAdded(s)->notEmpty() or "
                "importMade(s))->collect(s | Tuple{sequence = s.id, gained_or_changed_photos = "
                "importAdded(s)->notEmpty(), is_new = importMade(s), carries_answers = "
                "ObservationView.answersOf(s)->notEmpty(), authors = "
                "ObservationView.authorsOf(s)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
