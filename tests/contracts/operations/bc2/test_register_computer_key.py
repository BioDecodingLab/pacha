"""The contract tests of register_computer_key, an operation of Synchronisation.

A person who already signed up registers the key of a new computer. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="register_computer_key",
    query=False,
    definitions=(
        Definition(
            "a_person",
            ocl="people->any(p | p.matchesAccount(storage_account))",
            reads="own store; a recorded person matches by the fingerprint of her contact",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The storage account is one the storage confirmed for her, or none where the "
                "storage has no accounts (UC-44 V4.1, UC-44 E3)."
            ),
            ocl="storage_account->isEmpty() or StorageAccountView[storage_account]->notEmpty()",
            param="storage_account",
        ),
        Clause.precondition(
            "P2",
            (
                "An organisation with this identifier is among those found, and its founding "
                "record carries its founder's valid signature (UC-44 V4.1)."
            ),
            ocl="OrganisationView[organisation]->notEmpty()",
            param="organisation",
        ),
        Clause.precondition(
            "P3",
            (
                "A person record of the organisation matches her account: she already signed up on "
                "another computer (UC-44 V4.1, UC-44 V4)."
            ),
            ocl="a_person->notEmpty()",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "The storage account that writes the registration is the contact in her person "
                "file, or, on a network drive, the registration proves that its author knows her "
                "PACHA password (UC-44 E15, D-812, D-1003)."
            ),
            ocl="RegistrationProof.holds(storage_account, credentials)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.ComputerLoginInUse,
            (
                "Another person, or another storage account, already uses PACHA under this "
                "computer login (UC-44 E7)."
            ),
            ocl="LocalLogin.holdsAnother(storage_account) IMPLIES raise ComputerLoginInUse",
        ),
        Clause.postcondition(
            "Q1",
            "This computer has a signing key for the organisation, registered under her person.",
            ocl="new_key.new_instance_of(ComputerKey) and new_key^add_person(a_person)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
