"""The contract tests of get_dataset_export, an operation of Models.

The operation returns the folder that holds the exported files of the dataset version. The copy
meant for publication has a folder of its own, which drops the file of every medium that shows
people or carries the mark «no público» and keeps its row, marked. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_dataset_export",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-08 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A dataset version with this identifier exists (UC-08 V5.1).",
            ocl="datasetVersions[dataset_version]->notEmpty()",
            param="dataset_version",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: folder, parts, "
                "media_left_out, dropped_fields."
            ),
            ocl=(
                "if for_publication then datasetVersions[dataset_version].publicationFolder() else "
                "datasetVersions[dataset_version].exportedFolder() endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
