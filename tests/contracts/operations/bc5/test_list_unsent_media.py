"""The contract tests of list_unsent_media, an operation of MediaService.

The operation lists the media that the person has not sent to the cloud store yet. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_unsent_media",
    query=True,
    definitions=(
        Definition(
            "unsent",
            ocl="allMedia->select(m | m.importedBy = person and not SyncView.cloudHolds(m))",
            reads="own store and BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-36 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A person with this identifier exists in the organisation (UC-36 V10.1).",
            ocl="PeopleView[person]->notEmpty()",
            param="person",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: card, media_count.",
            ocl=(
                "unsent->collect(m | m.card)->asSet()->collect(c | Tuple{card = c.label, "
                "media_count = unsent->select(m | m.card = c)->size()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
