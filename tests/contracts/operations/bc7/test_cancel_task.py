"""The contract tests of cancel_task, an operation of DesktopShell.

The person cancels a task that is running or waiting; PACHA discards it whole except the units it
finished. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=DesktopShell,
    operation="cancel_task",
    query=False,
    definitions=(
        Definition(
            "a_task",
            ocl="tasks[task]",
            reads="own store",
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
            (
                "A task with this identifier is listed on this computer under her login, or waits "
                "behind her (UC-50 V1.1)."
            ),
            ocl="a_task->notEmpty()",
            param="task",
        ),
        Clause.precondition(
            "P3",
            (
                "The task is running or waiting, and it is no synchronisation and no erasure "
                "(UC-50 V1.1, UC-50 E2, UC-14 V10.1, UC-14 V15.1, D-576)."
            ),
            ocl=(
                "(a_task.state = #Running or a_task.state = #Queued) and a_task.kind <> "
                "#Synchronisation and a_task.kind <> #FileErasure and a_task.kind <> "
                "#MessageErasure and a_task.kind <> #RecycleBinEmptying and a_task.kind <> "
                "#CopyRemoval"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The task is cancelled and discarded whole, or it shows Stopping until its next "
                "safe point and then Cancelled (UC-50 V1.2, E2.1; D-570)."
            ),
            ocl="a_task^set_state(if a_task.atSafePoint() then #Cancelled else #Stopping endif)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "The task keeps only its whole finished units, such as the cards of an archive "
                "import, or the last checkpoint of a training run for seven days (UC-50 V1.2; "
                "D-816)."
            ),
            ocl="a_task^set_kept(keptOf(a_task))",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
