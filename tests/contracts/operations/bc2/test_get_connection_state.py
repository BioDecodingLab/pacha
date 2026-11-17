"""The contract tests of get_connection_state, an operation of Synchronisation.

The operation returns whether this computer reaches the storage service. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_connection_state",
    query=True,
    clauses=(
        Clause.result(
            (
                "The result holds the fields that its definition gives: network_answers, "
                "storage_answers."
            ),
            ocl="StorageProviderPort.connectionState(storage)",
        ),
    ),
)

TestContract = CONTRACT.tests()
