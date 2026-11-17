"""The contract tests of list_media_not_on_this_computer, an operation of MediaService.

The operation lists the media of the export scope that this computer does not hold. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_media_not_on_this_computer",
    query=True,
    definitions=(
        Definition(
            "scope_media",
            ocl=(
                "allMedia->select(m | scope.deployments->includes(m.deployment) or "
                "scope.surveys->exists(s | "
                "SurveyView[s].deployments->includes(m.deployment)))->select(m | "
                "scope.period->isEmpty() or (m.timestamp >= scope.period.start and m.timestamp <= "
                "scope.period.end))"
            ),
            reads="own store and BC4 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-11 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every survey and deployment of the scope exists (UC-11 pre, UC-11 E5.1).",
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(d | DeploymentView[d]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: media.",
            ocl="scope_media->reject(m | MediaStore.holds(m))->collect(m | m.id)",
        ),
    ),
)

TestContract = CONTRACT.tests()
