"""The contract tests of list_storage_places, an operation of Synchronisation.

The operation lists the places in the storage where the organisation's folders may go. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_storage_places",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The storage account of the access is one the storage confirmed for her, or none "
                "where the storage has no accounts (UC-46 main.1, UC-46 E2)."
            ),
            ocl="access.account->isEmpty() or StorageAccountView[access.account]->notEmpty()",
            param="access",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: place, name, kind.",
            ocl=(
                "StorageProviderPort.placesFor(access)->collect(p | Tuple{place = p.place, name = "
                "p.name, kind = p.kind})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
