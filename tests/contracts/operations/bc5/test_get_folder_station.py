"""The contract tests of get_folder_station, an operation of MediaService.

The operation returns the station that a card folder's name stands for, and the name for its
mapping. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_folder_station",
    query=True,
    definitions=(
        Definition(
            "own_name",
            ocl="withoutCopyPrefix(folderLabel(card_folder))",
            reads="the folder's path",
        ),
        Definition(
            "code",
            ocl="stationCode(own_name, folderNamePattern)",
            reads="own store",
        ),
        Definition(
            "by_name",
            ocl="folderMappings->any(m | m.folder_name = own_name)",
            reads="own store",
        ),
        Definition(
            "by_code",
            ocl="folderMappings->any(m | m.folder_name = code)",
            reads="own store",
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
        Clause.result(
            "The result holds the fields that its definition gives: station, folder_name.",
            ocl=(
                "Tuple{station = if by_name->notEmpty() then by_name.station else if "
                "by_code->notEmpty() then by_code.station else StationView.withCode(code) endif "
                "endif, folder_name = if code->notEmpty() then code else own_name endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
