"""The contract tests of download_new_version, an operation of DesktopShell.

PACHA downloads a newer version of itself from the shared folder in the background and checks its
signature. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.desktop_shell import errors
from pacha.desktop_shell.service import DesktopShell
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=DesktopShell,
    operation="download_new_version",
    query=False,
    definitions=(
        Definition(
            "offer",
            ocl="VersionRecord.newerThanThisVersion()",
            reads="the version record in the shared folder (D-1097)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-10 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.exception(
            "X1",
            errors.UpdateSignatureInvalid,
            "The signature of the downloaded version fails PACHA's own check (D-592).",
            ocl="not offer.signatureIsValid() IMPLIES raise UpdateSignatureInvalid",
        ),
        Clause.postcondition(
            "Q1",
            "A download task lists the new version as background work (UC-10 V5.2; QA-9).",
            ocl=(
                "new_task.new_instance_of(BackgroundTask) and new_task^set_kind(#Download) and "
                "new_task^add_person(member)"
            ),
            guard="offer->notEmpty()",
        ),
        Clause.postcondition(
            "Q2",
            "The task runs.",
            ocl="new_task^set_state(#Running)",
            guard="offer->notEmpty()",
        ),
    ),
)

TestContract = CONTRACT.tests()
