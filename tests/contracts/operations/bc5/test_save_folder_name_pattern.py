"""The contract tests of save_folder_name_pattern, an operation of MediaService.

The coordinator saves the pattern that card folder names follow, so PACHA reads the station and
revision from each name. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="save_folder_name_pattern",
    query=False,
    definitions=(
        Definition(
            "an_organisation",
            ocl="OrganisationView.current()",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, D-392, UC-14 V9.1)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.postcondition(
            "Q1",
            (
                "The organisation keeps the pattern, such as ST03_R1 for station ST03, revision 1 "
                "(UC-14 V9.1)."
            ),
            ocl="an_organisation^set_folderName(folder_name_pattern)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
