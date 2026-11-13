"""The contract tests of get_free_space_result, an operation of MediaService.

The operation returns the space that the last freeing returned and the files it kept. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_free_space_result",
    query=True,
    definitions=(
        Definition(
            "freeing",
            ocl="TaskView.freeingOf(this_computer)",
            reads="BC7 view of the progress record kept in the core",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-41 pre, "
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
            "The key is the key of the computer the coordinator works on (UC-41 main.4).",
            ocl="ComputerView.current() = this_computer",
            param="this_computer",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: removed_files, "
                "files_still_here, space_freed, kept_files, interrupted_by."
            ),
            ocl=(
                "Tuple{removed_files = freeing.removed_files->size(), files_still_here = "
                "freeing.files_still_here->size(), space_freed = freeing.removed_files->collect(m "
                "| m.sizeBytes)->sum(), kept_files = freeing.kept_files->collect(k | "
                "Tuple{file_name = k.medium.fileName, reason = k.reason}), interrupted_by = "
                "freeing.interrupted_by}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
