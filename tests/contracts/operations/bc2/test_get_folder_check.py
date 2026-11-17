"""The contract tests of get_folder_check, an operation of Synchronisation.

The operation returns whether the founder may create the organisation's folder in the place. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_folder_check",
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
            "The place is one of the places the storage offers (UC-46 main.1).",
            ocl="StorageProviderPort.placesFor(founder)->exists(p | p.place = place)",
            param="place",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: state, existing.",
            ocl=(
                "let f = StorageProviderPort.folderNamed(place, organisation_name) in Tuple{state "
                "= if f->isEmpty() then #Free else if f.hasValidFounderSignature() then "
                "#OrganisationExists else #NoValidFoundingRecord endif endif, existing = if "
                "f->notEmpty() and f.hasValidFounderSignature() then f.existingOrganisation() else "
                "None endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
