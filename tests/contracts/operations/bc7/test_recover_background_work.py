"""The contract tests of recover_background_work, an operation of DesktopShell.

When PACHA starts again, it rebuilds half-written record files, runs the missed synchronisation,
continues the network tasks and marks every other unfinished task interrupted. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=DesktopShell,
    operation="recover_background_work",
    query=False,
    definitions=(
        Definition(
            "unfinished",
            ocl="tasks->select(t | t.state = #Running or t.state = #Stopping)",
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
        Clause.postcondition(
            "Q1",
            (
                "The uploads and downloads of photos, the Epicollect fetches and the notary stamps "
                "that were under way continue by themselves while her access still allows them "
                "(UC-50 V3.1; D-571, D-572)."
            ),
            ocl=(
                "unfinished->select(t | t.isNetworkTask() and "
                "t.accessStillAllows(member))->forAll(t | t^set_state(#Running))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "Every other task that was running shows Interrupted, because PACHA was quit, the "
                "computer shut down or the power failed, and waits for her retry. A queued task "
                "keeps its place, so the next one starts by itself (UC-50 V3.1; D-577, D-1022, "
                "D-1060)."
            ),
            ocl=(
                "unfinished->reject(t | t.isNetworkTask() and "
                "t.accessStillAllows(member))->forAll(t | t^set_state(#Interrupted))"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
