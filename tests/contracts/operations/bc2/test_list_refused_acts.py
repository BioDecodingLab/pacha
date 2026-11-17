"""The contract tests of list_refused_acts, an operation of Synchronisation.

The operation lists the acts of other members that this computer refused, each with its cause. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_refused_acts",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-10 pre).",
            ocl="people[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the coordinator role in force (UC-10 E23.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: record_file, record, "
                "author, computer_key, reason, arrived_at."
            ),
            ocl=(
                "RefusedAct.allInstances()->collect(r | Tuple{record_file = r.recordFile, record = "
                "r.record, author = r.author, computer_key = r.computer_key, reason = r.reason, "
                "arrived_at = r.arrivedAt})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
