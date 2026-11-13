"""The contract tests of get_deployment, an operation of FieldRegister.

The operation returns one deployment with its place, effort, visits and media counts; the exact
place, the habitat and the field team names go to coordinators only. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_deployment",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-13 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A deployment with this identifier exists (UC-13 Update, step 2, UC-13 Retrieve, "
                "step 1, UC-13 V2.2, UC-13 V5.2, UC-13 V7.2, UC-13 V12.2, UC-13 E7.1)."
            ),
            ocl="deployments[deployment]->notEmpty()",
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, code, camera, "
                "camera_state, station, place, start, end, end_cause, utc_offset, state, "
                "survey_efforts, trap_nights, camera_settings, detection_geometry, group, "
                "media_count, sequence_counts, visits, effort_exclusions, purposes, carcass, "
                "set_up_by, no_media_reason."
            ),
            ocl="detailOf(deployments[deployment])",
        ),
    ),
)

TestContract = CONTRACT.tests()
