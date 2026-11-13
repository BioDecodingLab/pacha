"""The contract tests of list_inference_missing_media, an operation of MediaService.

The operation lists the media of the request that this computer does not hold. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_inference_missing_media",
    query=True,
    definitions=(
        Definition(
            "scope_media",
            ocl=(
                "allMedia->select(m | request.scope.cards->includes(m.card) or "
                "request.scope.deployments->includes(m.deployment) or "
                "(request.scope.survey->notEmpty() and "
                "SurveyView[request.scope.survey].deployments->includes(m.deployment)) or "
                "request.scope.batches->exists(b | BatchView[b].sequences->includes(m.sequence)))"
            ),
            reads="own store and BC1 and BC4 views",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-33 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "Every card, deployment, survey and batch of request.scope exists, and so does the "
                "named model (UC-33 pre, UC-33 main.1, UC-33 E5.1)."
            ),
            ocl=(
                "request.scope.cards->forAll(c | cards[c]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "(request.scope.survey->isEmpty() or SurveyView[request.scope.survey]->notEmpty()) "
                "and request.scope.batches->forAll(b | BatchView[b]->notEmpty()) and "
                "(request.named_model->isEmpty() or ModelView[request.named_model]->notEmpty())"
            ),
            param="request",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: media.",
            ocl="scope_media->reject(m | MediaStore.holds(m))->collect(m | m.id)",
        ),
    ),
)

TestContract = CONTRACT.tests()
