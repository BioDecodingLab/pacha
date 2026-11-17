"""The contract tests of get_sign_up_prefill, an operation of Synchronisation.

The operation returns the values that the sign-up form starts with. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_sign_up_prefill",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The storage account is one the storage confirmed for her, or none where the "
                "storage has no accounts (UC-44 main.2, UC-44 V6.2, UC-44 E3)."
            ),
            ocl="storage_account->isEmpty() or StorageAccountView[storage_account]->notEmpty()",
            param="storage_account",
        ),
        Clause.precondition(
            "P2",
            (
                "An organisation with this identifier is among those found, and its founding "
                "record carries its founder's valid signature (UC-44 main.2, UC-44 V6.2)."
            ),
            ocl="OrganisationView[organisation]->notEmpty()",
            param="organisation",
        ),
        Clause.precondition(
            "P3",
            (
                "At least one folder shared with the account holds an organisation, and one "
                "founding record matches a pasted join code and carries its founder's valid "
                "signature (UC-44 E4, UC-44 E5, UC-44 E12)."
            ),
            ocl="OrganisationView[organisation]->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: suggested_full_name, "
                "recorded_by_coordinator, commitment_text."
            ),
            ocl=(
                "let m = people->any(p | p.matchesAccount(storage_account)) in "
                "Tuple{suggested_full_name = m.fullName, recorded_by_coordinator = m->notEmpty(), "
                "commitment_text = OrganisationView[organisation].commitmentText()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
