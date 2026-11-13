"""The contract tests of list_media_shortfalls, an operation of MediaService.

The operation lists the people whose computers lack the media of their assignments. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_media_shortfalls",
    query=True,
    definitions=(
        Definition(
            "open_reports",
            ocl="shortfallReports->select(r | AssignmentView.isOpen(r.person, r.batch))",
            reads="own store and BC1 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-07 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: person, batch, "
                "sequences_waiting, room_needed, room_free_above_floor."
            ),
            ocl=(
                "open_reports->collect(r | Tuple{person = r.person, batch = r.batch, "
                "sequences_waiting = r.sequences_waiting, room_needed = r.room_needed, "
                "room_free_above_floor = r.room_free_above_floor})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
