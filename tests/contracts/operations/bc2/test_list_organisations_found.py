"""The contract tests of list_organisations_found, an operation of Synchronisation.

The operation lists the organisations whose shared folders the storage account can reach and whose
join codes match. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_organisations_found",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "The storage account is one the storage confirmed for her (UC-44 main.2).",
            ocl="StorageAccountView[storage_account]->notEmpty()",
            param="storage_account",
        ),
        Clause.precondition(
            "P2",
            "The storage has accounts (UC-44 E3).",
            ocl="StorageKind.hasAccounts(storage)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Each pasted join code is valid and carries a client PACHA can use (UC-44 E11, "
                "UC-44 main.1)."
            ),
            ocl="join_codes->notEmpty() and join_codes->forAll(c | c.isValid())",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: organisation, name, shared_by.",
            ocl=(
                "StorageProviderPort.foldersSharedWith(storage_account)->select(f | "
                "f.hasValidFounderSignature() and join_codes->exists(c | c.matches(f)))->collect(f "
                "| Tuple{organisation = f.organisation, name = f.name, shared_by = f.sharedBy})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
