"""The contract tests of list_client_guide_steps, an operation of Synchronisation.

The operation lists the steps that create the organisation's client in the storage's console for the
kind of account. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_client_guide_steps",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The storage has accounts, and an audience is given only for a Google Workspace "
                "account (UC-46 main.1, UC-46 V4.2, UC-46 E2)."
            ),
            ocl=(
                "StorageKind.hasAccounts(storage) and (audience->isEmpty() or (storage = "
                "#GoogleDrive and account_kind = #Organisation))"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: page, instruction, "
                "confirmed_by_founder."
            ),
            ocl="ClientGuideStep.allFor(storage, account_kind, audience)",
        ),
    ),
)

TestContract = CONTRACT.tests()
