"""The contract tests of get_outbox_summary, an operation of Synchronisation.

The operation returns the answers that wait to be sent and how long this computer has been offline.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_outbox_summary",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="people[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: answers_waiting, "
                "offline_for, reminder_due."
            ),
            ocl=(
                "Tuple{answers_waiting = RecordOutbox.size(), offline_for = "
                "ExchangeLog.offlineFor(), reminder_due = ExchangeLog.offlineFor() >= 1 hour}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
