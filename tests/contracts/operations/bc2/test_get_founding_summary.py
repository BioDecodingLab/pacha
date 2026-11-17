"""The contract tests of get_founding_summary, an operation of Synchronisation.

The operation returns what the founding created: the folders, the join code and the coordinator. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_founding_summary",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The storage account of the access is one the storage confirmed for her, or none "
                "where the storage has no accounts (UC-46 main.1, UC-46 E2)."
            ),
            ocl="founder.account->isEmpty() or StorageAccountView[founder.account]->notEmpty()",
            param="founder",
        ),
        Clause.precondition(
            "P2",
            "The place is one of the places the storage offers (UC-46 main.4).",
            ocl="StorageProviderPort.placesFor(founder)->exists(p | p.place = place)",
            param="place",
        ),
        Clause.precondition(
            "P3",
            (
                "The founding wrote every part of step 4: the organisation exists under this name "
                "(UC-46 E4, UC-46 main.4)."
            ),
            ocl="organisations->exists(x | x.name = organisation_name)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: organisation_name, "
                "folder_name, first_trusted_key, recovery_code, join_code, sharing_lock, "
                "disk_lock, checklist."
            ),
            ocl=(
                "let o = organisations->any(x | x.name = organisation_name) in "
                "Tuple{organisation_name = o.name, folder_name = folderNameOf(o), "
                "first_trusted_key = FoundingRecord.of(o).firstKey(), recovery_code = "
                "SpareKey.recoveryCodeOnce(o), join_code = JoinCode.of(o), sharing_lock = "
                "StorageProviderPort.sharingLockOf(o), disk_lock = DiskLockPort.state(), checklist "
                "= foundingChecklist(o)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
