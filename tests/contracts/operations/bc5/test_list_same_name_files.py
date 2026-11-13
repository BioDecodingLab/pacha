"""The contract tests of list_same_name_files, an operation of MediaService.

The operation lists the files of the card that share a name with another file. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_same_name_files",
    query=True,
    definitions=(
        Definition(
            "files",
            ocl="SourceFolder.files(card_folder)",
            reads="the card folder",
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
            "The result holds the fields that its definition gives: file_name, files.",
            ocl=(
                "files->collect(f | f.file_name)->asSet()->select(n | files->select(f | "
                "f.file_name = n)->size() > 1)->collect(n | Tuple{file_name = n, files = "
                "files->select(f | f.file_name = n)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
