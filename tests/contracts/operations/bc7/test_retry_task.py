"""The contract tests of retry_task, an operation of DesktopShell.

The person continues a task that failed or was interrupted from where it stopped, or from the
beginning when an event since the stop requires it. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=DesktopShell,
    operation="retry_task",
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
                "behind her (UC-50 V2.1)."
            ),
            ocl="a_task->notEmpty()",
            param="task",
        ),
        Clause.precondition(
            "P3",
            "The task failed or was interrupted (UC-50 V2.1).",
            ocl="a_task.state = #Failed or a_task.state = #Interrupted",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The task runs again, or waits behind the tasks that hold the hardware (UC-50 "
                "V2.2; UC-29 V5, D-1022)."
            ),
            ocl=(
                "a_task^set_state(if HardwareQueue.isHeld() and a_task.isHeavy() then #Queued else "
                "#Running endif)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "The task says why it starts again from the beginning: an anonymisation, an access "
                "change, a blanked answer, an erased file or message, a change of the media choice "
                "or a mark not public (UC-50 V2.2)."
            ),
            ocl="a_task^set_restartReason(eventSinceStop(a_task))",
            guard="eventSinceStop(a_task)->notEmpty()",
        ),
    ),
)

TestContract = CONTRACT.tests()
