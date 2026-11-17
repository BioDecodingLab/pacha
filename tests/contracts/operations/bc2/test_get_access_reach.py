"""The contract tests of get_access_reach, an operation of Synchronisation.

The operation returns what the access PACHA asks of the storage reaches, in the storage's own words,
and whether an administrator blocks it. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_access_reach",
    query=True,
    clauses=(
        Clause.result(
            (
                "The result holds the fields that its definition gives: wording, "
                "blocked_by_administrator."
            ),
            ocl="StorageProviderPort.accessReach(storage)",
        ),
    ),
)

TestContract = CONTRACT.tests()
