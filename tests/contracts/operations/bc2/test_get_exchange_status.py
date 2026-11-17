"""The contract tests of get_exchange_status, an operation of Synchronisation.

The operation returns whether this computer can exchange changes now and what blocks it. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_exchange_status",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-10 pre).",
            ocl="people[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: outcome, "
                "last_exchange_succeeded_at, records_waiting."
            ),
            ocl=(
                "let x = ExchangeLog.last() in Tuple{outcome = x.outcome, "
                "last_exchange_succeeded_at = ExchangeLog.lastSuccess().synchronisedAt, "
                "records_waiting = RecordOutbox.size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
