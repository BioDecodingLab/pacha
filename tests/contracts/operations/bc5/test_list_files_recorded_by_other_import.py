"""The contract tests of list_files_recorded_by_other_import, an operation of MediaService.

The operation lists the files of a card that another computer recorded. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_files_recorded_by_other_import",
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: file, imported_by, "
                "imported_at."
            ),
            ocl=(
                "a_card.media->select(m | RecordView.computerOf(m) <> "
                "ComputerView.current())->collect(m | Tuple{file = m.fileName, imported_by = "
                "m.importedBy, imported_at = m.importedAt})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
