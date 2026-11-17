"""The contract tests of list_client_audiences, an operation of Synchronisation.

The operation lists the audiences that the client guide covers for the kind of account. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_client_audiences",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "The storage is Google Drive and the account belongs to an organisation (UC-46 "
                "V4.1, UC-46 V4)."
            ),
            ocl="storage = #GoogleDrive and account_kind = #Organisation",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: audience, shows_warning, "
                "people_limit, admits."
            ),
            ocl="AudienceOption.allFor(storage, account_kind)",
        ),
    ),
)

TestContract = CONTRACT.tests()
