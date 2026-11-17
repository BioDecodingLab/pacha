"""The contract tests of create_backup_place, an operation of MediaService.

The coordinator records a disk or a cloud account that the organisation owns as a backup place, with
the coordinator who keeps it. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media import errors
from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="create_backup_place",
    query=False,
    definitions=(
        Definition(
            "an_organisation",
            ocl="OrganisationView.current()",
            reads="BC2 view",
        ),
        Definition(
            "a_keeper",
            ocl="PeopleView[new_place.keeper]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-15 pre, "
                "QA-5, D-392, UC-15 V2.1)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The person named as keeper exists and holds the coordinator role (UC-15 V2.1, "
                "UC-15 E5, D-862)."
            ),
            ocl="a_keeper->notEmpty() and a_keeper.rolesInForce->includes(#Coordinator)",
            param="new_place",
        ),
        Clause.precondition(
            "P3",
            (
                "The location is neither on the same disk as the local store nor in the cloud "
                "store or its account (UC-15 E4, UC-15 E4.1, UC-15 E5.1)."
            ),
            ocl="BackupDestination.problem(new_place.location)->isEmpty()",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.BackupPlaceNameTaken,
            (
                "Another backup place of the organisation already holds this name, which is unique "
                "(BackupPlace, Object-Oriented Analysis and Design for Information Systems, "
                "§12.7.1)."
            ),
            ocl=(
                "backupPlaces->exists(p | p.name = new_place.name) IMPLIES raise "
                "BackupPlaceNameTaken"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new backup place exists.",
            ocl="new_place.new_instance_of(BackupPlace)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The place keeps its name.",
            ocl="new_place^set_name(new_place.name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The place is a disk or a cloud account.",
            ocl="new_place^set_kind(new_place.kind)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The place names the coordinator who keeps it (UC-15 V2.1; D-862).",
            ocl="new_place^add_keeper(new_place.keeper)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The place belongs to the organisation that owns it.",
            ocl="new_place^add_organisation(an_organisation)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
