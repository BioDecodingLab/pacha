"""The contract tests of record_backup_keeper, an operation of MediaService.

A coordinator names the person who keeps a backup place, after the keeper lost the coordinator role
or was set inactive. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="record_backup_keeper",
    query=False,
    definitions=(
        Definition(
            "a_place",
            ocl="backupPlaces[backup_place]",
            reads="own store",
        ),
        Definition(
            "a_keeper",
            ocl="PeopleView[keeper]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-36 pre, "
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
            "A backup place with this identifier exists (UC-36 V9.2).",
            ocl="a_place->notEmpty()",
            param="backup_place",
        ),
        Clause.precondition(
            "P3",
            "The new keeper exists and holds the coordinator role (UC-36 V9.2, D-862).",
            ocl="a_keeper->notEmpty() and a_keeper.rolesInForce->includes(#Coordinator)",
            param="keeper",
        ),
        Clause.postcondition(
            "Q1",
            "The place names the new keeper in place of the old one (UC-36 V9.2).",
            ocl="a_place^replace_keeper(keeper)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
