"""The contract tests of get_archive_import_result, an operation of MediaService.

The operation returns what the archive import created. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_archive_import_result",
    query=True,
    definitions=(
        Definition(
            "importedCards",
            ocl="cards->select(c | c.importedFrom(source))",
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: imported_cards, "
                "waiting_cards, discarded_card, removed_files, task."
            ),
            ocl=(
                "Tuple{imported_cards = importedCards->collect(c | cardResult(c)), waiting_cards = "
                "importedCards->select(c | c.awaitsAnswer)->collect(c | Tuple{card_label = "
                "c.label, reason = waitingReason(c)}), discarded_card = discardedCard(), "
                "removed_files = discardedFiles()->size(), task = TaskView.importTaskOf(source)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
