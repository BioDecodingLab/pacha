"""The contract tests of get_required_version, an operation of DesktopShell.

The operation returns the version of PACHA that the shared folder requires. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=DesktopShell,
    operation="get_required_version",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "The storage account is one the storage confirmed for her (UC-44 E1.1).",
            ocl="StorageAccountView[storage_account]->notEmpty()",
            param="storage_account",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: version.",
            ocl="VersionRecord.requiredVersion(storage_account)",
        ),
    ),
)

TestContract = CONTRACT.tests()
