"""The contract tests of get_storage_facts, an operation of Synchronisation.

The operation returns what the storage service offers for the kind of account. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_storage_facts",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The account kind is given when the storage has accounts, and empty for a network "
                "drive (UC-46 main.1, UC-46 E2)."
            ),
            ocl="StorageKind.hasAccounts(storage) = account_kind->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: storage, account_kind, "
                "needs_client, needs_join_code, keeps_own_login, quota, people_limit, item_limit, "
                "files_per_season, alert_share, required_account."
            ),
            ocl="StorageFacts.of(storage, account_kind)",
        ),
    ),
)

TestContract = CONTRACT.tests()
