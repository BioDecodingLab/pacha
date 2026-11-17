"""The contract tests of get_client_check, an operation of Synchronisation.

The operation returns what PACHA's check of the organisation's client found wrong or missing, and
the console page to open. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_client_check",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The client carries a client identifier and the confirmation that the founder "
                "published it (UC-46 main.1, UC-46 E11)."
            ),
            ocl="client.client_id <> '' and client.published_confirmed",
            param="client",
        ),
        Clause.precondition(
            "P2",
            "The storage has accounts, so it needs a client (UC-46 E2, UC-46 main.1).",
            ocl="StorageKind.hasAccounts(storage)",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: problems, page_to_open.",
            ocl="StorageProviderPort.checkClient(storage, client)",
        ),
    ),
)

TestContract = CONTRACT.tests()
