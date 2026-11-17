"""The contract tests of sign_up, an operation of Synchronisation.

The invited person gives her names and accepts the commitment, and PACHA records her in the
organisation with her key. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="sign_up",
    query=False,
    definitions=(
        Definition(
            "a_person",
            ocl="people->any(p | p.matchesAccount(storage_account))",
            reads="own store; a recorded person matches by the fingerprint of her contact",
        ),
        Definition(
            "the_org",
            ocl="organisation",
            reads="own store; one organisation for each local store",
        ),
        Definition(
            "the_person",
            ocl="if a_person->notEmpty() then a_person else new_person endif",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The storage account is one the storage confirmed for her, or none where the "
                "storage has no accounts (UC-44 main.3, UC-44 E3, UC-44 E2)."
            ),
            ocl="storage_account->isEmpty() or StorageAccountView[storage_account]->notEmpty()",
            param="storage_account",
        ),
        Clause.precondition(
            "P2",
            (
                "The organisation of the request is among those found, and its founding record "
                "carries its founder's valid signature (UC-44 main.2, UC-44 main.3)."
            ),
            ocl="OrganisationView[request.organisation]->notEmpty()",
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "The full name and the display name are not empty, and she accepted the commitment "
                "of her organisation (UC-44 main.3, UC-44 E6, UC-44 E2, UC-44 V2, D-811)."
            ),
            ocl=(
                "request.full_name <> '' and request.display_name <> '' and "
                "request.commitment_accepted"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.DisplayNameInUse,
            "Another member of the organisation already uses the display name (UC-44 E6, I-01).",
            ocl=(
                "people->exists(p | (a_person->isEmpty() or p.id <> a_person.id) and p.displayName "
                "= request.display_name) IMPLIES raise DisplayNameInUse"
            ),
        ),
        Clause.exception(
            "X2",
            errors.ComputerLoginInUse,
            (
                "Another person, or another storage account, already uses PACHA under this "
                "computer login (UC-44 E7)."
            ),
            ocl="LocalLogin.holdsAnother(storage_account) IMPLIES raise ComputerLoginInUse",
        ),
        Clause.postcondition(
            "Q1",
            "A new person exists when no coordinator recorded her: a member awaiting a role.",
            ocl="new_person.new_instance_of(Person)",
            guard="a_person->isEmpty()",
        ),
        Clause.postcondition(
            "Q2",
            "The new person has her full name.",
            ocl="new_person^set_fullName(request.full_name)",
            guard="a_person->isEmpty()",
        ),
        Clause.postcondition(
            "Q3",
            "The new person has the language she chose.",
            ocl="new_person^set_language(request.language)",
            guard="a_person->isEmpty()",
        ),
        Clause.postcondition(
            "Q4",
            "The new person belongs to the organisation.",
            ocl="new_person^add_organisation(the_org)",
            guard="a_person->isEmpty()",
        ),
        Clause.postcondition(
            "Q5",
            (
                "The person has the display name she wrote, also when a coordinator recorded her "
                "first (D-810)."
            ),
            ocl="the_person^set_displayName(request.display_name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "A recorded person has the language she chose.",
            ocl="a_person^set_language(request.language)",
            guard="a_person->notEmpty()",
        ),
        Clause.postcondition(
            "Q7",
            (
                "This computer has its own signing key for the organisation, registered under her "
                "person."
            ),
            ocl="new_key.new_instance_of(ComputerKey) and new_key^add_person(the_person)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
