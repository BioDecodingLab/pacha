"""The contract tests of list_backups_not_cleaned, an operation of MediaService.

The operation lists the backup places that still hold the erased text of a message. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_backups_not_cleaned",
    query=True,
    definitions=(
        Definition(
            "erasedAt",
            ocl="MessageView[message].erasedAt",
            reads="BC1 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-45 pre, "
                "UC-45 V7.1, D-957)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A message with this identifier exists and its text was erased (UC-45 V7.3).",
            ocl="MessageView[message]->notEmpty() and MessageView[message].erasedAt->notEmpty()",
            param="message",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: name.",
            ocl=(
                "backupPlaces->select(p | p.lastRunAt->isEmpty() or p.lastRunAt < "
                "erasedAt)->collect(p | p.name)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
