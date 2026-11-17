"""The contract tests of get_storage_account, an operation of Synchronisation.

The operation returns the account that the storage client is signed in with. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_storage_account",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "The client carries a client identifier (UC-46 main.1).",
            ocl="client.client_id <> ''",
            param="client",
        ),
        Clause.exception(
            "X1",
            errors.ComputerLoginInUse,
            "Her computer login already holds another storage account (UC-46 E13).",
            ocl=(
                "LocalLogin.holdsAnother(StorageProviderPort.signedInAccount(storage, client)) "
                "IMPLIES raise ComputerLoginInUse"
            ),
        ),
        Clause.result(
            "The result holds the fields that its definition gives: account.",
            ocl="StorageProviderPort.signedInAccount(storage, client)",
        ),
    ),
)

TestContract = CONTRACT.tests()
