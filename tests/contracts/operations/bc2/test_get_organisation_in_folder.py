"""The contract tests of get_organisation_in_folder, an operation of Synchronisation.

The operation returns the organisation whose founding record sits in the folder, if any. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_organisation_in_folder",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The folder is on a storage without accounts, and she gave a user name and a "
                "password (UC-44 E3.2)."
            ),
            ocl="drive_folder <> ''",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: organisation, name, shared_by.",
            ocl=(
                "let f = StorageProviderPort.folderAt(drive_folder) in if f->isEmpty() or not "
                "f.hasValidFounderSignature() then None else Tuple{organisation = f.organisation, "
                "name = f.name, shared_by = f.sharedBy} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
