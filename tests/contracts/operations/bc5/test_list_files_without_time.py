"""The contract tests of list_files_without_time, an operation of MediaService.

The operation lists the files that carry no readable time. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_files_without_time",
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
            (
                "The result holds the fields that its definition gives: file, file_name, "
                "size_bytes, time, problem."
            ),
            ocl=(
                "files->select(f | f.problem = #NoReadableTime)->collect(f | Tuple{file = f.file, "
                "file_name = f.file_name, size_bytes = f.size_bytes, time = f.time, problem = "
                "f.problem})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
