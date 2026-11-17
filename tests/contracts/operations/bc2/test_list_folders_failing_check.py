"""The contract tests of list_folders_failing_check, an operation of Synchronisation.

The operation lists the shared folders that fail the founding check, each with the failed check. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_folders_failing_check",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "The storage account is one the storage confirmed for her (UC-44 main.2).",
            ocl="StorageAccountView[storage_account]->notEmpty()",
            param="storage_account",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: folder, shared_by.",
            ocl=(
                "StorageProviderPort.foldersSharedWith(storage_account)->select(f | "
                "join_codes->exists(c | c.matches(f)) and not "
                "f.hasValidFounderSignature())->collect(f | Tuple{folder = f.folder, shared_by = "
                "f.sharedBy})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
