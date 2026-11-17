"""The contract tests of get_clock_check, an operation of MediaService.

The operation returns where the times of the card jump or leave the deployment's period, the control
photos PACHA offers and the clock's error on arrival at each visit that gives one. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_clock_check",
    query=True,
    definitions=(
        Definition(
            "a_card",
            ocl="cards[card]",
            reads="own store",
        ),
        Definition(
            "files",
            ocl="a_card.media",
            reads="own store",
        ),
        Definition(
            "a_deployment",
            ocl="DeploymentView[a_card.deployment]",
            reads="BC4 view",
        ),
        Definition(
            "a_visits",
            ocl="VisitView.revisedOrRetrieved(a_deployment.id)",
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
            (
                "The card is an imported card with this identifier, or a card folder named for an "
                "import that is under way (UC-14 V14.1, UC-14 E4.1)."
            ),
            ocl="card.oclIsKindOf(CardId) implies cards[card]->notEmpty()",
            param="card",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: jumps, "
                "control_photo_offers, clock_errors_on_arrival."
            ),
            ocl=(
                "Tuple{jumps = clockJumps(files, a_deployment.period), control_photo_offers = "
                "controlPhotos(a_card, a_visits), clock_errors_on_arrival = a_visits->collect(v | "
                "Tuple{visit = v.id, source = arrivalSource(v), error = v.clockOffsetOnArrival})}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
