"""The contract tests of get_room_for_run, an operation of Models.

The operation returns whether this computer has room for the run: the media needed, the free room
and the number of parts the run needs. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_room_for_run",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the ML practitioner or the "
                "coordinator role (UC-33 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #MLPractitioner or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "Every card, deployment, survey and batch that request.scope names exists, and a "
                "named model exists (UC-33 E2.1)."
            ),
            ocl=(
                "request.scope.cards->forAll(c | CardView[c]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "(request.scope.survey->notEmpty() implies "
                "SurveyView[request.scope.survey]->notEmpty()) and request.scope.batches->forAll(b "
                "| BatchView[b]->notEmpty()) and (request.named_model->notEmpty() implies "
                "models[request.named_model]->notEmpty())"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: media_needed, room_free, "
                "parts_needed."
            ),
            ocl=(
                "Tuple{media_needed = MediaView.sizeOf(request.scope), room_free = "
                "MediaView.freeRoom(), parts_needed = (MediaView.sizeOf(request.scope) / "
                "MediaView.freeRoom()).ceiling()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
