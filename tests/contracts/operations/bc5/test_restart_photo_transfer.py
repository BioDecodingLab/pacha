"""The contract tests of restart_photo_transfer, an operation of MediaService.

The member starts again a cancelled photo transfer that the list of background work still shows, and
the transfer skips the photos already complete. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="restart_photo_transfer",
    query=False,
    definitions=(
        Definition(
            "a_task",
            ocl="TaskView[task]",
            reads="BC7 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-50 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A task with this identifier exists in the list of background work (UC-50 V5.1).",
            ocl="a_task->notEmpty()",
            param="task",
        ),
        Clause.precondition(
            "P3",
            "The task is a cancelled photo transfer (UC-50 V5.1).",
            ocl="a_task.kind = #PhotoTransfer and a_task.state = #Cancelled",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The transfer runs again (UC-50 V5.2).",
            ocl="a_task^set_status(#Running)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
