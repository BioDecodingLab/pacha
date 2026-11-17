"""The contract tests of get_period_without_work_check, an operation of FieldRegister.

The operation returns whether a period without work fits inside the deployment, and how many photos
and videos it would cover. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_period_without_work_check",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="deployments[deployment]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A deployment with this identifier exists and is not deleted (UC-13 E12.1).",
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: outside_deployment, "
                "overlapping_deployment, photo_count, video_count, nights_left_out."
            ),
            ocl=(
                "Tuple{outside_deployment = not a.period.includes(period), overlapping_deployment "
                "= overlapDeployment(a.camera, period), photo_count = MediaView.photoCountIn(a, "
                "period), video_count = MediaView.videoCountIn(a, period), nights_left_out = "
                "nightsOf(period)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
