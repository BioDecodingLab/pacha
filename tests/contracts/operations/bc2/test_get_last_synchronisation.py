"""The contract tests of get_last_synchronisation, an operation of Synchronisation.

The operation returns when the person's computer last synchronised and whether the figures may be
out of date. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_last_synchronisation",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-51 pre).",
            ocl="people[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: last_synchronised_at, "
                "figures_may_be_out_of_date."
            ),
            ocl=(
                "Tuple{last_synchronised_at = ExchangeLog.lastSuccess().synchronisedAt, "
                "figures_may_be_out_of_date = not ExchangeLog.connected()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
