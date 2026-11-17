"""The contract tests of get_room_check, an operation of Annotation.

The operation tells how much room the batch's media need and how much room this computer has above
the 2 GB it keeps free. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_room_check",
    query=True,
    definitions=(
        Definition(
            "a_batch",
            ocl="batches[batch]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-01 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-01 E5.1).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: media_size, free_above_floor.",
            ocl=(
                "Tuple{media_size = MediaView.totalSize(a_batch), free_above_floor = "
                "LocalStore.freeBytes() - LocalStore.floorBytes()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
