"""The contract tests of update_deployment, an operation of FieldRegister.

The coordinator changes a deployment: its camera, station, dates, end with the retrieval result, UTC
offset, surveys, settings or geometry. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="update_deployment",
    query=False,
    definitions=(
        Definition(
            "a_dep",
            ocl="deployments[deployment]",
            reads="own store",
        ),
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
        Definition(
            "new_camera_of",
            ocl="if change.camera->notEmpty() then cameras[change.camera] else a_dep.camera endif",
            reads="own store",
        ),
        Definition(
            "the_station",
            ocl=(
                "if change.station->notEmpty() then stations[change.station] else a_dep.station "
                "endif"
            ),
            reads="own store",
        ),
        Definition(
            "dates",
            ocl=(
                "Tuple{camera = new_camera_of.id, deployment = deployment, start = change.start, "
                "end = change.end, visit_moment = None}"
            ),
            reads="own store",
        ),
        Definition(
            "retrieval_kind",
            ocl=(
                "if change.retrieval_result = #RetrievedWorking then #retrievedAndWorking else "
                "#retrievedAndFailed endif"
            ),
            reads="own store",
        ),
        Definition(
            "last_working",
            ocl="lastKnownWorking(a_dep)",
            reads="own store",
        ),
        Definition(
            "seen_record",
            ocl=(
                "the record of a_dep that coordinator read last (D-580, the record a change "
                "supersedes)"
            ),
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
            (
                "A deployment with this identifier exists and is not deleted (UC-13 Update, step "
                "1, UC-13 V5.1, UC-13 V7.1)."
            ),
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.precondition(
            "P3",
            (
                "A camera, station or survey that the change names exists, and a camera is not "
                "deleted (UC-13 Update, step 1)."
            ),
            ocl=(
                "(change.camera->notEmpty() implies (cameras[change.camera]->notEmpty() and "
                "cameras[change.camera].deletedAt->isEmpty())) and (change.station->notEmpty() "
                "implies stations[change.station]->notEmpty()) and (change.surveys->notEmpty() "
                "implies change.surveys->forAll(s | surveys[s]->notEmpty() and "
                "surveys[s].deletedAt->isEmpty()))"
            ),
            param="change",
        ),
        Clause.precondition(
            "P4",
            (
                "An end comes with its result, because the end is the camera's retrieval event "
                "(UC-13 Update, step 1, D-621)."
            ),
            ocl="change.end->notEmpty() implies change.retrieval_result->notEmpty()",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.CameraNotAvailable,
            (
                "The camera is not Registered: it is deployed elsewhere, faulty, lost or retired "
                "(UC-13 E1)."
            ),
            ocl=(
                "(change.camera->notEmpty() and new_camera_of.state <> #Registered) IMPLIES raise "
                "CameraNotAvailable"
            ),
        ),
        Clause.exception(
            "X2",
            errors.DatesConflict,
            (
                "The end comes before the start, a date is later than today, or the period "
                "overlaps another deployment of the camera (UC-13 E2, I-06)."
            ),
            ocl="list_date_conflicts(dates)->notEmpty() IMPLIES raise DatesConflict",
        ),
        Clause.exception(
            "X3",
            errors.CoordinatesInvalid,
            "The coordinates are missing, or latitude or longitude is out of range (UC-13 E4).",
            ocl=(
                "list_coordinate_problems(the_station.position, "
                "a_dep.surveys->collect(id))->exists(p | p.kind = #Missing or p.kind = #Invalid) "
                "IMPLIES raise CoordinatesInvalid"
            ),
        ),
        Clause.exception(
            "X4",
            errors.DatesExcludeImportedMedia,
            (
                "The new start is later than the first medium, or the new end is earlier than the "
                "last medium with a confirmed time (UC-13 E6, D-664)."
            ),
            ocl=(
                "(change.start > MediaView.firstMediumTime(a_dep) or change.end < "
                "MediaView.lastConfirmedTime(a_dep)) IMPLIES raise DatesExcludeImportedMedia"
            ),
        ),
        Clause.exception(
            "X5",
            errors.WarningNotConfirmed,
            (
                "A far coordinate, dates outside the periods of its surveys, or a change of the "
                "trap-nights that a survey already counts, with no confirmation (UC-13 E4, UC-13 "
                "E5, UC-35 E3, D-792)."
            ),
            ocl=(
                "((change.station->notEmpty() and list_coordinate_problems(the_station.position, "
                "a_dep.surveys->collect(id))->exists(p | p.kind = #FarFromOtherDeployments) and "
                "not change.acknowledged_warnings->includes(#FarCoordinates)) or "
                "(change.start->notEmpty() and get_survey_period_check(coordinator, change.start, "
                "change.end, a_dep.surveys->collect(id)).nights_outside_all_surveys > 0 and not "
                "change.acknowledged_warnings->includes(#DatesOutsideSurveyPeriods)) or "
                "(change.surveys->notEmpty() and surveysChangeTrapNights(a_dep, change.surveys) "
                "and not change.acknowledged_warnings->includes(#SurveyTrapNightsChange))) IMPLIES "
                "raise WarningNotConfirmed"
            ),
        ),
        Clause.exception(
            "X6",
            errors.DeploymentEditedMeanwhile,
            "Someone else changed the deployment after the version she read (UC-13 E7, CE-5).",
            ocl="a_dep.currentRecord() <> seen_record IMPLIES raise DeploymentEditedMeanwhile",
        ),
        Clause.postcondition(
            "Q1",
            "The deployment names the camera she corrected.",
            ocl="a_dep^replace_camera(new_camera_of)",
            guard="change.camera is given",
        ),
        Clause.postcondition(
            "Q2",
            "The deployment stands at the station she corrected.",
            ocl="a_dep^replace_station(the_station)",
            guard="change.station is given",
        ),
        Clause.postcondition(
            "Q3",
            "The deployment takes the start or the end she gave.",
            ocl=(
                "a_dep^set_period(Tuple{start = if change.start->notEmpty() then change.start else "
                "a_dep.period.start endif, end = if change.end->notEmpty() then change.end else "
                "a_dep.period.end endif})"
            ),
            guard="change.start or change.end is given",
        ),
        Clause.postcondition(
            "Q4",
            "The deployment takes the corrected offset from UTC.",
            ocl="a_dep^set_utcOffset(change.utc_offset)",
            guard="change.utc_offset is given",
        ),
        Clause.postcondition(
            "Q5",
            "The deployment joins each survey she added.",
            ocl=(
                "change.surveys->select(s | not a_dep.surveys->includes(surveys[s]))->forAll(s | "
                "a_dep^add_surveys(surveys[s]))"
            ),
            guard="change.surveys is given",
        ),
        Clause.postcondition(
            "Q6",
            "The deployment leaves each survey she removed.",
            ocl=(
                "a_dep.surveys->select(x | not change.surveys->includes(x.id))->forAll(x | "
                "a_dep^remove_surveys(x))"
            ),
            guard="change.surveys is given",
        ),
        Clause.postcondition(
            "Q7",
            "The deployment keeps who set it up.",
            ocl="a_dep^set_setupBy(change.set_up_by)",
            guard="change.set_up_by is given",
        ),
        Clause.postcondition(
            "Q8",
            "The deployment keeps the camera's delay.",
            ocl="a_dep^set_cameraDelay(change.camera_settings.camera_delay)",
            guard="when the camera settings are given",
        ),
        Clause.postcondition(
            "Q9",
            "The deployment keeps the capture setting.",
            ocl="a_dep^set_captureSetting(change.camera_settings.capture_setting)",
            guard="when the camera settings are given",
        ),
        Clause.postcondition(
            "Q10",
            "The deployment keeps the detection distance.",
            ocl="a_dep^set_detectionDistance(change.detection_geometry.distance)",
            guard="when the detection geometry is given",
        ),
        Clause.postcondition(
            "Q11",
            "The deployment keeps the camera height.",
            ocl="a_dep^set_cameraHeight(change.detection_geometry.height)",
            guard="when the detection geometry is given",
        ),
        Clause.postcondition(
            "Q12",
            "The deployment keeps the camera tilt.",
            ocl="a_dep^set_cameraTilt(change.detection_geometry.tilt)",
            guard="when the detection geometry is given",
        ),
        Clause.postcondition(
            "Q13",
            "The deployment keeps the camera heading.",
            ocl="a_dep^set_cameraHeading(change.detection_geometry.heading)",
            guard="when the detection geometry is given",
        ),
        Clause.postcondition(
            "Q14",
            "The deployment keeps the angle of view.",
            ocl="a_dep^set_angleOfViewDegrees(change.detection_geometry.angle_of_view_degrees)",
            guard="when the detection geometry is given with an angle of view",
        ),
        Clause.postcondition(
            "Q15",
            "The deployment keeps the area marked in front of the camera.",
            ocl=(
                "a_dep^set_markedAreaSquareMetres(change.detection_geometry.marked_area_square_metr"
                "es)"
            ),
            guard="when the detection geometry is given with a marked area",
        ),
        Clause.postcondition(
            "Q16",
            "A retrieval event exists, which leaves the camera Registered or Faulty (D-612).",
            ocl="new_event.new_instance_of(CameraEvent)",
            guard=(
                "the change ends an Active deployment (an end and a result are given, and it has "
                "no ending event yet)"
            ),
        ),
        Clause.postcondition(
            "Q17",
            "The end is the camera's retrieval event, with the result she gave.",
            ocl="new_event^set_kind(retrieval_kind)",
            guard=(
                "the change ends an Active deployment (an end and a result are given, and it has "
                "no ending event yet)"
            ),
        ),
        Clause.postcondition(
            "Q18",
            "The event carries the date of the end.",
            ocl="new_event^set_date(change.end.date)",
            guard=(
                "the change ends an Active deployment (an end and a result are given, and it has "
                "no ending event yet)"
            ),
        ),
        Clause.postcondition(
            "Q19",
            "The event belongs to the deployment's camera.",
            ocl="new_event^add_camera(a_dep.camera)",
            guard=(
                "the change ends an Active deployment (an end and a result are given, and it has "
                "no ending event yet)"
            ),
        ),
        Clause.postcondition(
            "Q20",
            "The retrieval event ends the deployment.",
            ocl="a_dep^add_endingEvent(new_event)",
            guard=(
                "the change ends an Active deployment (an end and a result are given, and it has "
                "no ending event yet)"
            ),
        ),
        Clause.postcondition(
            "Q21",
            "A period without work exists that the sampling effort leaves out (D-666).",
            ocl="new_period.new_instance_of(PeriodWithoutWork)",
            guard=(
                "the result given is retrieved and failed, and the change ends an Active "
                "deployment or corrects to failed the result of an ended one (D-784)"
            ),
        ),
        Clause.postcondition(
            "Q22",
            "The period runs from the last moment the camera is known to have worked to the end.",
            ocl=(
                "new_period^set_period(Tuple{start = last_working, end = if change.end->notEmpty() "
                "then change.end else a_dep.period.end endif})"
            ),
            guard=(
                "the result given is retrieved and failed, and the change ends an Active "
                "deployment or corrects to failed the result of an ended one (D-784)"
            ),
        ),
        Clause.postcondition(
            "Q23",
            "The period belongs to the deployment.",
            ocl="new_period^add_deployment(a_dep)",
            guard=(
                "the result given is retrieved and failed, and the change ends an Active "
                "deployment or corrects to failed the result of an ended one (D-784)"
            ),
        ),
        Clause.postcondition(
            "Q24",
            (
                "The retrieval that ended the deployment takes the corrected result; the history "
                "keeps the first one (D-784, D-626)."
            ),
            ocl="a_dep.endingEvent^set_kind(retrieval_kind)",
            guard=(
                "the deployment has an ending event, and change.retrieval_result differs from its "
                "result"
            ),
        ),
        Clause.postcondition(
            "Q25",
            (
                "The period without work that the failed retrieval added is removed, and its "
                "nights return to the effort (D-784)."
            ),
            ocl=(
                "a_dep.periodsWithoutWork->select(p | p.origin = #failedRetrieval)->forAll(p | "
                "p^destroy())"
            ),
            guard="the change corrects to retrieved and working the result of an ended deployment",
        ),
    ),
)

TestContract = CONTRACT.tests()
