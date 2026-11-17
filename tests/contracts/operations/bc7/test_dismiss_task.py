"""The contract tests of dismiss_task, an operation of DesktopShell.

The person gives up the retry of a task that failed or was interrupted; PACHA treats it as
cancelled. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=DesktopShell,
    operation="dismiss_task",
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
                "behind her (UC-50 V4.1)."
            ),
            ocl="a_task->notEmpty()",
            param="task",
        ),
        Clause.precondition(
            "P3",
            "The task failed or was interrupted (UC-50 V4.1).",
            ocl="a_task.state = #Failed or a_task.state = #Interrupted",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The task counts as cancelled (UC-50 V4.2).",
            ocl="a_task^set_state(#Cancelled)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The task keeps only the whole units it had finished (UC-50 V4.2).",
            ocl="a_task^set_kept(keptOf(a_task))",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
