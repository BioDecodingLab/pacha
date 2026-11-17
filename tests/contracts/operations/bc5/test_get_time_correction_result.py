"""The contract tests of get_time_correction_result, an operation of MediaService.

The operation returns the new media times after the clock correction. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_time_correction_result",
    query=True,
    definitions=(
        Definition(
            "a_card",
            ocl="cards[card]",
            reads="own store",
        ),
        Definition(
            "a_deployment",
            ocl="DeploymentView[a_card.deployment]",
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
            "A card with this identifier exists (UC-14 V14.3).",
            ocl="cards[card]->notEmpty()",
            param="card",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: media_redated, "
                "night_share, card_visit, visit_changed, files_outside_period."
            ),
            ocl=(
                "Tuple{media_redated = a_card.media->select(m | m.timestamp <> "
                "m.cameraTimestamp)->size(), night_share = a_card.media->select(m | "
                "m.isNight)->size() / a_card.media->size(), card_visit = "
                "cardVisit(a_card.takenOutAt), visit_changed = bestVisit(a_card) <> "
                "a_card.takenOutAt, files_outside_period = a_card.media->select(m | "
                "m.timeConfirmed)->reject(m | a_deployment.period.includes(m.timestamp))->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
