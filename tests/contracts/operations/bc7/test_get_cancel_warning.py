"""The contract tests of get_cancel_warning, an operation of DesktopShell.

The operation returns the hours of work that cancelling the task would throw away, if any. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=DesktopShell,
    operation="get_cancel_warning",
    query=True,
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
            "The task is running or waiting (UC-50 V1.1).",
            ocl="a_task.state = #Running or a_task.state = #Queued",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: hours_thrown_away.",
            ocl=(
                "let t = tasks[task] in if t.hoursOfFinishedWork() > 0 then "
                "Tuple{hours_thrown_away = t.hoursOfFinishedWork()} else None endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
