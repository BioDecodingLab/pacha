"""The contract tests of get_free_space_check, an operation of MediaService.

The operation returns whether this computer has room for the card's files. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=MediaService,
    operation="get_free_space_check",
    query=True,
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
                "The result holds the fields that its definition gives: card_size, free_space, "
                "minimum_free."
            ),
            ocl=(
                "Tuple{card_size = SourceFolder.files(card_folder)->collect(f | "
                "f.size_bytes)->sum(), free_space = MediaStore.freeSpace(), minimum_free = "
                "2147483648}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
