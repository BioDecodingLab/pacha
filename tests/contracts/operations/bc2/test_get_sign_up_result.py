"""The contract tests of get_sign_up_result, an operation of Synchronisation.

The operation returns the person that the sign-up created and her state. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_sign_up_result",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The storage account is one the storage confirmed for her, or none where the "
                "storage has no accounts (UC-44 main.4, UC-44 E2.3, UC-44 E3)."
            ),
            ocl="storage_account->isEmpty() or StorageAccountView[storage_account]->notEmpty()",
            param="storage_account",
        ),
        Clause.precondition(
            "P2",
            (
                "An organisation with this identifier is among those found, and its founding "
                "record carries its founder's valid signature (UC-44 main.4, UC-44 V4.1)."
            ),
            ocl="OrganisationView[organisation]->notEmpty()",
            param="organisation",
        ),
        Clause.precondition(
            "P3",
            (
                "A person record of the organisation matches her account, and this computer holds "
                "a key registered under it (UC-44 main.4, UC-44 V4.1, UC-44 E2.3)."
            ),
            ocl="people->exists(p | p.matchesAccount(storage_account))",
            param=None,
        ),
        Clause.precondition(
            "P4",
            "The computer login holds no other person and no other storage account (UC-44 E7).",
            ocl="not LocalLogin.holdsAnother(storage_account)",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "The registration of this computer's key is not rejected, and no earlier member "
                "counted the same display name (UC-44 E15, UC-44 E13)."
            ),
            ocl=(
                "not ComputerKey.ofThisComputer(people->any(p | "
                "p.matchesAccount(storage_account))).isRejected()"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: organisation, roles, "
                "account, computer_key."
            ),
            ocl=(
                "let p = people->any(q | q.matchesAccount(storage_account)) in Tuple{organisation "
                "= p.organisation.name, roles = p.rolesInForce(), account = storage_account, "
                "computer_key = ComputerKey.ofThisComputer(p).computer_key}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
