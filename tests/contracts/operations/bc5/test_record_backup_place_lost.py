"""The contract tests of record_backup_place_lost, an operation of MediaService.

The coordinator records that a backup place is lost or has failed, so its copies stop counting as
verified. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="record_backup_place_lost",
    query=False,
    definitions=(
        Definition(
            "a_place",
            ocl="backupPlaces[backup_place]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-15 pre, "
                "QA-5, D-392, UC-15 V6.1)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A backup place with this identifier exists (UC-15 V6.1).",
            ocl="a_place->notEmpty()",
            param="backup_place",
        ),
        Clause.postcondition(
            "Q1",
            (
                "The place is recorded lost; each copy on it stops counting as verified (UC-15 "
                "V6.2; D-913)."
            ),
            ocl="a_place^set_lost(true)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
