"""The contract tests of undo_last_camera_event, an operation of FieldRegister.

The coordinator undoes the last event of a camera: a correcting event returns the camera to its
earlier state and reopens the deployment that the event ended. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="undo_last_camera_event",
    query=False,
    definitions=(
        Definition(
            "a_camera",
            ocl="cameras[camera]",
            reads="own store",
        ),
        Definition(
            "last_event",
            ocl="lastEvent(a_camera)",
            reads="own store",
        ),
        Definition(
            "ended",
            ocl="a_camera.deployments->select(x | x.endingEvent = event)->any(true)",
            reads="own store",
        ),
        Definition(
            "newer",
            ocl=(
                "a_camera.deployments->select(x | x.deletedAt->isEmpty() and x.period.start > "
                "last_event.date)->any(true)"
            ),
            reads="own store",
        ),
        Definition(
            "replacing",
            ocl=(
                "ended.station.deployments->select(x | x.camera <> a_camera and "
                "x.deletedAt->isEmpty() and x.previous = ended)->any(true)"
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
            "A camera with this identifier exists and is not deleted (UC-12 V5.3, UC-12 V7.2).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            (
                "A camera event with this identifier exists and belongs to the camera (UC-12 V5.3, "
                "UC-12 V7.2)."
            ),
            ocl="a_camera.events->exists(e | e.id = event)",
            param="event",
        ),
        Clause.precondition(
            "P4",
            (
                "The event is not itself a correction, because an undo cannot be undone (UC-12 "
                "V5.4, D-624, I-05)."
            ),
            ocl="a_camera.events->select(e | e.id = event).kind <> #correction",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.LastEventChanged,
            "The camera's last event is not the event the window named (UC-12 E5, D-612).",
            ocl="lastEvent(a_camera) <> event IMPLIES raise LastEventChanged",
        ),
        Clause.exception(
            "X2",
            errors.CameraHasLaterDeployment,
            (
                "The camera has a deployment that is not deleted and starts after the event, "
                "whether or not it holds photos or videos (UC-12 E9, D-625, D-910)."
            ),
            ocl=(
                "a_camera.deployments->exists(x | x.deletedAt->isEmpty() and x.period.start > "
                "lastEvent(a_camera).date) IMPLIES raise CameraHasLaterDeployment"
            ),
        ),
        Clause.exception(
            "X3",
            errors.NewerDeploymentHoldsMedia,
            (
                "A newer deployment of another camera at the same station holds photos or videos "
                "(UC-12 E8, D-625)."
            ),
            ocl=(
                "(replacing->notEmpty() and MediaView.mediaCount(replacing) > 0) IMPLIES raise "
                "NewerDeploymentHoldsMedia"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A correcting event exists, and both events stay in the camera's history (D-612).",
            ocl="new_correction.new_instance_of(CameraEvent)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The new event is a correction.",
            ocl="new_correction^set_kind(#correction)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The correction is dated today by PACHA's clock.",
            ocl="new_correction^set_date(TrustedClock.now().date)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The correction belongs to the camera.",
            ocl="new_correction^add_camera(a_camera)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The correction undoes the last event.",
            ocl="new_correction^add_corrected(last_event)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The deployment that the event ended has no ending event, so it is open again.",
            ocl="ended^remove_endingEvent()",
            guard="the event ended a deployment",
        ),
        Clause.postcondition(
            "Q7",
            "The reopened deployment has no end.",
            ocl="ended^set_period(Tuple{start = ended.period.start, end = None})",
            guard="the event ended a deployment",
        ),
        Clause.postcondition(
            "Q8",
            (
                "The newer deployment of another camera at the same station is deleted and can be "
                "restored."
            ),
            ocl="replacing^set_deletedAt(TrustedClock.now())",
            guard="a newer deployment without photos or videos replaced the camera at the station",
        ),
        Clause.postcondition(
            "Q9",
            (
                "The period without work that the retrieval with a failure added is removed, and "
                "its nights return to the effort."
            ),
            ocl=(
                "ended.periodsWithoutWork->select(p | p.origin = #failedRetrieval)->forAll(p | "
                "p^destroy())"
            ),
            guard="the event was a retrieval with a failure",
        ),
    ),
)

TestContract = CONTRACT.tests()
