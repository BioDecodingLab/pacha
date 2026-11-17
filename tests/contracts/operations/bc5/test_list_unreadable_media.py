"""The contract tests of list_unreadable_media, an operation of MediaService.

The operation lists the media of the dataset version that this computer cannot read. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_unreadable_media",
    query=True,
    definitions=(
        Definition(
            "needed",
            ocl="DatasetVersionView.mediaForLevel(dataset_version, level)",
            reads="BC3 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-29 pre, UC-32 pre).",
            ocl="PeopleView[ml_practitioner]->notEmpty()",
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A dataset version with this identifier exists (UC-29 E5.1, UC-32 E5.1).",
            ocl="DatasetVersionView[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: medium, problem.",
            ocl=(
                "needed->collect(id | allMedia[id])->select(m | m.fileState <> #available or not "
                "MediaStore.holds(m))->collect(m | Tuple{medium = m.id, problem = if m.fileState = "
                "#erased then #Erased else if m.fileState = #retained then #Retained else if "
                "m.fileState = #lost then #MarkedLost else if m.fileState = #unreadable then "
                "#Unreadable else if m.fileState = #unverified then #Unverified else "
                "#NotOnThisComputer endif endif endif endif endif})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
