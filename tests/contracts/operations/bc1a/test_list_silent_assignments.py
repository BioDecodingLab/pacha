"""The contract tests of list_silent_assignments, an operation of Annotation.

The operation lists the assignments that have had no answer for the days of the notice. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_silent_assignments",
    query=True,
    definitions=(
        Definition(
            "noticeDays",
            ocl="Organisation.assignmentIdleDays",
            reads="the organisation's settings (Organisation.assignmentIdleDays, 14 by default)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 V6.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, batch, person, "
                "since."
            ),
            ocl=(
                "assignments->select(a | (a.state = #Issued or a.state = #BeingWorked) and "
                "a.silentSince(noticeDays)->notEmpty())->collect(a | Tuple{assignment = a.id, "
                "batch = a.batch.id, person = a.holder.id, since = a.silentSince(noticeDays)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
