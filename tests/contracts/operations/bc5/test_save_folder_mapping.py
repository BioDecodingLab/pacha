"""The contract tests of save_folder_mapping, an operation of MediaService.

The coordinator saves that card folders with this name come from the station, so PACHA matches the
folder to its station the next time. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="save_folder_mapping",
    query=False,
    definitions=(
        Definition(
            "a_station",
            ocl="StationView[station]",
            reads="BC4 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, D-392)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A station with this identifier exists (UC-14 main.1, UC-14 V4.1).",
            ocl="a_station->notEmpty()",
            param="station",
        ),
        Clause.precondition(
            "P3",
            (
                "The folder's name matches no station by the project's pattern (UC-14 main.1, "
                "UC-14 V9.2)."
            ),
            ocl="not matchesPattern(folder_name)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The mapping keeps the folder name.",
            ocl="new_mapping^set_folderName(folder_name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The mapping names the station of folders with this name (UC-14 main.1).",
            ocl="new_mapping^add_station(station)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
