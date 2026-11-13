"""The contract tests of get_active_deployment, an operation of FieldRegister.

The operation returns the deployment that the camera has now, if any. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_active_deployment",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="cameras[camera]",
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
            "A camera with this identifier exists and is not deleted (UC-13 Create, step 2).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, code, camera, "
                "camera_state, station, place, start, end, end_cause, utc_offset, state, "
                "survey_efforts, trap_nights, camera_settings, detection_geometry, group, "
                "media_count, sequence_counts, visits, effort_exclusions, purposes, carcass, "
                "set_up_by, no_media_reason."
            ),
            ocl=(
                "let x = a.deployments->select(y | y.deletedAt->isEmpty() and y.state = "
                "#Active)->any(true) in if x->isEmpty() then None else detailOf(x) endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
