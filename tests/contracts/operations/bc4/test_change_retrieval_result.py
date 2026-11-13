"""The contract tests of change_retrieval_result, an operation of FieldRegister.

The coordinator corrects the result of the camera's last retrieval between working and failed; the
camera takes the state the new result gives. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="change_retrieval_result",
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
            "new_kind",
            ocl=(
                "if result = #RetrievedWorking then #retrievedAndWorking else #retrievedAndFailed "
                "endif"
            ),
            reads="own store",
        ),
        Definition(
            "last_working",
            ocl="lastKnownWorking(ended)",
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
            "A camera with this identifier exists and is not deleted (UC-12 V8.3).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            "A camera event with this identifier exists and belongs to the camera (UC-12 V8.3).",
            ocl="a_camera.events->exists(e | e.id = event)",
            param="event",
        ),
        Clause.precondition(
            "P4",
            (
                "The event is a retrieval, and its result differs from the new result (UC-12 V8.1, "
                "UC-12 V8.3, D-636)."
            ),
            ocl=(
                "a_camera.events->select(e | e.id = event)->forAll(e | (e.kind = "
                "#retrievedAndWorking or e.kind = #retrievedAndFailed) and e.kind <> new_kind)"
            ),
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
        Clause.postcondition(
            "Q1",
            "A correcting event exists, and the history keeps the first result (D-626).",
            ocl="new_correction.new_instance_of(CameraEvent)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The first new event is the correction of the typed result.",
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
            "The correction undoes the retrieval with the first result.",
            ocl="new_correction^add_corrected(last_event)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "A retrieval with the corrected result exists.",
            ocl="new_retrieval.new_instance_of(CameraEvent)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The new retrieval carries the corrected result.",
            ocl="new_retrieval^set_kind(new_kind)",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The new retrieval keeps the date of the first one.",
            ocl="new_retrieval^set_date(last_event.date)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The new retrieval belongs to the camera.",
            ocl="new_retrieval^add_camera(a_camera)",
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "The ended deployment is ended by the retrieval with the corrected result.",
            ocl="ended^replace_endingEvent(new_retrieval)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "A period without work exists that the sampling effort leaves out (D-666, D-784).",
            ocl="new_period.new_instance_of(PeriodWithoutWork)",
            guard="the new result is retrieved and failed",
        ),
        Clause.postcondition(
            "Q12",
            (
                "The period runs from the last moment the camera is known to have worked to the "
                "retrieval."
            ),
            ocl="new_period^set_period(Tuple{start = last_working, end = ended.period.end})",
            guard="the new result is retrieved and failed",
        ),
        Clause.postcondition(
            "Q13",
            "The period belongs to the ended deployment.",
            ocl="new_period^add_deployment(ended)",
            guard="the new result is retrieved and failed",
        ),
        Clause.postcondition(
            "Q14",
            "The period without work that the failed retrieval added is removed.",
            ocl=(
                "ended.periodsWithoutWork->select(p | p.origin = #failedRetrieval)->forAll(p | "
                "p^destroy())"
            ),
            guard="the new result is retrieved and working",
        ),
    ),
)

TestContract = CONTRACT.tests()
