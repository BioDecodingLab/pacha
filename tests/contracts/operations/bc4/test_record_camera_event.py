"""The contract tests of record_camera_event, an operation of FieldRegister.

The coordinator records a dated event of a camera that is neither a retrieval nor a swap; an event
that loses the camera ends its deployment on the last date it was verified working. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="record_camera_event",
    query=False,
    definitions=(
        Definition(
            "a_camera",
            ocl="cameras[camera]",
            reads="own store",
        ),
        Definition(
            "allowed",
            ocl="allowedDates(a_camera)",
            reads="own store",
        ),
        Definition(
            "open_deployment",
            ocl=(
                "a_camera.deployments->select(x | x.deletedAt->isEmpty() and x.state = "
                "#Active)->any(true)"
            ),
            reads="own store",
        ),
        Definition(
            "seen_record",
            ocl=(
                "the record of a_camera that coordinator read last (D-580, the record a change "
                "supersedes)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-12 pre, "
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
            (
                "A camera with this identifier exists and is not deleted (UC-12 Update, step 1, "
                "UC-13 V2.1)."
            ),
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            (
                "The event is one that Manage cameras records: neither a retrieval, nor a swap, "
                "nor a correction, nor the registration (UC-12 Update, step 1, UC-13 V11.1)."
            ),
            ocl=(
                "not (event.kind = #retrievedAndWorking or event.kind = #retrievedAndFailed or "
                "event.kind = #registered or event.kind = #correction)"
            ),
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "An event that loses the camera carries the last date it was verified working "
                "(UC-12 Update, step 1, UC-13 V2.1, D-910)."
            ),
            ocl=(
                "(event.kind = #notFoundAtAVisit or event.kind = #lost or event.kind = #stolen) "
                "implies event.last_verified_working->notEmpty()"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.CameraEventNotAllowedFromState,
            "The camera's state does not allow this kind of event next (UC-12 E2, D-612).",
            ocl=(
                "possibleEvents(a_camera)->excludes(event.kind) IMPLIES raise "
                "CameraEventNotAllowedFromState"
            ),
        ),
        Clause.exception(
            "X2",
            errors.EventDateOutsideAllowedDates,
            (
                "The date is before the camera's last event, before the start of its current "
                "deployment when that is later, or after today (UC-12 E4, D-622, D-637)."
            ),
            ocl=(
                "(event.date < allowed.earliest or event.date > allowed.latest) IMPLIES raise "
                "EventDateOutsideAllowedDates"
            ),
        ),
        Clause.exception(
            "X3",
            errors.LastVerifiedWorkingTooEarly,
            (
                "The last date verified working is earlier than the later of the deployment's "
                "start and the time of its last photo or video with a confirmed time (UC-12 E10, "
                "UC-13 E2, UC-13 E6, D-664)."
            ),
            ocl=(
                "((event.kind = #notFoundAtAVisit or event.kind = #lost or event.kind = #stolen) "
                "and event.last_verified_working < allowed.earliest_last_verified_working) IMPLIES "
                "raise LastVerifiedWorkingTooEarly"
            ),
        ),
        Clause.exception(
            "X4",
            errors.CameraEditedMeanwhile,
            "Someone else changed the camera after the version she read (UC-12 E5, CE-5).",
            ocl="a_camera.currentRecord() <> seen_record IMPLIES raise CameraEditedMeanwhile",
        ),
        Clause.postcondition(
            "Q1",
            "A new camera event exists.",
            ocl="new_event.new_instance_of(CameraEvent)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The event records what happened.",
            ocl="new_event^set_kind(event.kind)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The event carries the date she chose within the dates allowed.",
            ocl="new_event^set_date(event.date)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The event belongs to the camera.",
            ocl="new_event^add_camera(a_camera)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The event keeps the last date the camera was verified working.",
            ocl="new_event^set_lastVerifiedWorking(event.last_verified_working)",
            guard="event.kind is notFoundAtAVisit, lost or stolen",
        ),
        Clause.postcondition(
            "Q6",
            "The event keeps the reason she typed.",
            ocl="new_event^set_reason(event.reason)",
            guard="event.reason is given",
        ),
        Clause.postcondition(
            "Q7",
            "The event ends the camera's open deployment.",
            ocl="open_deployment^add_endingEvent(new_event)",
            guard="event.kind is notFoundAtAVisit, lost or stolen",
        ),
        Clause.postcondition(
            "Q8",
            (
                "The deployment ends on the last date the camera was verified working, not on the "
                "date of the event."
            ),
            ocl=(
                "open_deployment^set_period(Tuple{start = open_deployment.period.start, end = "
                "event.last_verified_working})"
            ),
            guard="event.kind is notFoundAtAVisit, lost or stolen",
        ),
    ),
)

TestContract = CONTRACT.tests()
