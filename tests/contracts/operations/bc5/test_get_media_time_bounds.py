"""The contract tests of get_media_time_bounds, an operation of MediaService.

The operation returns the earliest and latest media times of the deployment. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_media_time_bounds",
    query=True,
    definitions=(
        Definition(
            "a_deployment_media",
            ocl="allMedia->select(m | m.deployment = deployment)",
            reads="own store",
        ),
        Definition(
            "last",
            ocl="a_deployment_media->select(m | m.timeConfirmed)->collect(m | m.timestamp)->max()",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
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
            "A deployment with this identifier exists (UC-13 E6.1).",
            ocl="DeploymentView[deployment]->notEmpty()",
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: first_medium_time, "
                "last_confirmed_medium_time, card."
            ),
            ocl=(
                "Tuple{first_medium_time = a_deployment_media->collect(m | m.timestamp)->min(), "
                "last_confirmed_medium_time = a_deployment_media->select(m | "
                "m.timeConfirmed)->collect(m | m.timestamp)->max(), card = "
                "a_deployment_media->select(m | m.timestamp = last)->any(true).card.label}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
