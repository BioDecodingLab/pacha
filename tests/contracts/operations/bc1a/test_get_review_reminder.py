"""The contract tests of get_review_reminder, an operation of Annotation.

The operation returns the reminder that fields wait for a review batch, when it is due. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_review_reminder",
    query=True,
    definitions=(
        Definition(
            "waitingEntries",
            ocl="queueEntries->select(e | e.waiting)",
            reads="own store",
        ),
        Definition(
            "longestWait",
            ocl="TrustedClock.now() - waitingEntries->collect(e | e.enteredQueueAt)->min()",
            reads="own store and clock",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 V5.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: fields_waiting, longest_wait.",
            ocl=(
                "if waitingEntries->size() > 50 or longestWait > 3.days then Tuple{fields_waiting "
                "= waitingEntries->size(), longest_wait = longestWait} else None endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
