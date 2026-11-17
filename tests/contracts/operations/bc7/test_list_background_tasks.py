"""The contract tests of list_background_tasks, an operation of DesktopShell.

The operation lists the background tasks of the person: imports, backups, transfers and runs. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=DesktopShell,
    operation="list_background_tasks",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-50 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: task, kind, organisation, "
                "state, units_done, units_total, time_left, speed, days_left_at_limit, "
                "room_on_this_computer, result, failure, kept, listed_until, daily_reminder, "
                "waits_for_other_person, restart_reason, offered."
            ),
            ocl=(
                "tasks->select(t | t.person = member or t.state = #Queued)->collect(t | Tuple{task "
                "= t.task, kind = t.kind, organisation = t.organisation.name, state = t.state, "
                "units_done = t.progress().unitsDone, units_total = t.progress().unitsTotal, "
                "time_left = t.progress().timeLeft, speed = t.progress().speed, days_left_at_limit "
                "= t.daysLeftAtLimit(), room_on_this_computer = t.roomOnThisComputer(), result = "
                "t.result, failure = t.failure, kept = t.kept, listed_until = t.listedUntil, "
                "daily_reminder = t.dailyReminder, waits_for_other_person = t.person <> member and "
                "t.state = #Queued, restart_reason = t.restartReason, offered = t.offered()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
