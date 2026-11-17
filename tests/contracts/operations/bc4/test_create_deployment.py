"""The contract tests of create_deployment, an operation of FieldRegister.

The coordinator places a camera at a station: the deployment starts Active with its surveys, UTC
offset, settings and a placement as its first visit. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="create_deployment",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
        Definition(
            "a_camera",
            ocl="cameras[new_deployment.camera]",
            reads="own store",
        ),
        Definition(
            "the_station",
            ocl=(
                "if new_deployment.station->notEmpty() then stations[new_deployment.station] else "
                "new_station endif"
            ),
            reads="own store",
        ),
        Definition(
            "dates",
            ocl=(
                "Tuple{camera = new_deployment.camera, deployment = None, start = "
                "new_deployment.start, end = None, visit_moment = None}"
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
            "The camera exists and is not deleted (UC-13 Create, step 1, UC-13 V4.1).",
            ocl=(
                "cameras[new_deployment.camera]->notEmpty() and "
                "cameras[new_deployment.camera].deletedAt->isEmpty()"
            ),
            param="new_deployment",
        ),
        Clause.precondition(
            "P3",
            (
                "She names a station from PACHA's list or adds one as new, never both, and a "
                "listed station exists (UC-13 Create, step 1)."
            ),
            ocl=(
                "(new_deployment.station->notEmpty() xor new_deployment.new_station->notEmpty()) "
                "and (new_deployment.station->notEmpty() implies "
                "stations[new_deployment.station]->notEmpty())"
            ),
            param="new_deployment",
        ),
        Clause.precondition(
            "P4",
            (
                "The deployment names one or more surveys, and each exists and is not deleted "
                "(UC-13 Create, step 1, D-609)."
            ),
            ocl=(
                "new_deployment.surveys->notEmpty() and new_deployment.surveys->forAll(s | "
                "surveys[s]->notEmpty() and surveys[s].deletedAt->isEmpty())"
            ),
            param="new_deployment",
        ),
        Clause.exception(
            "X1",
            errors.CameraNotAvailable,
            (
                "The camera is not Registered: it is deployed elsewhere, faulty, lost or retired "
                "(UC-13 E1, D-612)."
            ),
            ocl="a_camera.state <> #Registered IMPLIES raise CameraNotAvailable",
        ),
        Clause.exception(
            "X2",
            errors.DatesConflict,
            (
                "A date is later than today or the period overlaps another deployment of the "
                "camera (UC-13 E2, I-06)."
            ),
            ocl="list_date_conflicts(dates)->notEmpty() IMPLIES raise DatesConflict",
        ),
        Clause.exception(
            "X3",
            errors.CoordinatesInvalid,
            "The coordinates are missing, or latitude or longitude is out of range (UC-13 E4).",
            ocl=(
                "(new_deployment.new_station->notEmpty() and "
                "list_coordinate_problems(new_deployment.new_station.coordinates, "
                "new_deployment.surveys)->exists(p | p.kind = #Missing or p.kind = #Invalid)) "
                "IMPLIES raise CoordinatesInvalid"
            ),
        ),
        Clause.exception(
            "X4",
            errors.WarningNotConfirmed,
            (
                "A coordinate far from the other deployments of its surveys, or dates outside the "
                "periods of its surveys, with no confirmation (UC-13 E4, UC-13 E5, D-609)."
            ),
            ocl=(
                "((new_deployment.new_station->notEmpty() and "
                "list_coordinate_problems(new_deployment.new_station.coordinates, "
                "new_deployment.surveys)->exists(p | p.kind = #FarFromOtherDeployments) and not "
                "new_deployment.acknowledged_warnings->includes(#FarCoordinates)) or "
                "(get_survey_period_check(coordinator, new_deployment.start, None, "
                "new_deployment.surveys).nights_outside_all_surveys > 0 and not "
                "new_deployment.acknowledged_warnings->includes(#DatesOutsideSurveyPeriods))) "
                "IMPLIES raise WarningNotConfirmed"
            ),
        ),
        Clause.exception(
            "X5",
            errors.DeploymentAlreadyRegistered,
            (
                "A deployment that is not deleted already holds this camera at this station from "
                "this start (UC-13 E15, D-654)."
            ),
            ocl=(
                "a_camera.deployments->exists(x | x.deletedAt->isEmpty() and x.station = "
                "the_station and x.period.start = new_deployment.start) IMPLIES raise "
                "DeploymentAlreadyRegistered"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new station exists in PACHA's list.",
            ocl="new_station.new_instance_of(Station)",
            guard="she adds the station as new",
        ),
        Clause.postcondition(
            "Q2",
            "The new station carries the code she gave.",
            ocl="new_station^set_code(new_deployment.new_station.code)",
            guard="she adds the station as new",
        ),
        Clause.postcondition(
            "Q3",
            "The new station belongs to the organisation.",
            ocl="new_station^add_organisation(org)",
            guard="she adds the station as new",
        ),
        Clause.postcondition(
            "Q4",
            "The station keeps the name of its location.",
            ocl="new_station^set_locationName(new_deployment.new_station.location_name)",
            guard="she adds the station as new",
        ),
        Clause.postcondition(
            "Q5",
            "The station keeps its coordinates, which only coordinators see (D-354).",
            ocl="new_station^set_position(new_deployment.new_station.coordinates)",
            guard="she adds the station as new",
        ),
        Clause.postcondition(
            "Q6",
            "A new deployment exists, Active, and its camera becomes Deployed.",
            ocl="new_dep.new_instance_of(Deployment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The deployment carries a readable code that no other live deployment holds (I-81).",
            ocl="new_dep^set_code(deploymentCode(a_camera, the_station, new_deployment.start))",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The deployment starts at the date and time she gave and has no end yet.",
            ocl="new_dep^set_period(Tuple{start = new_deployment.start, end = None})",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The deployment carries the place's offset from UTC.",
            ocl="new_dep^set_utcOffset(new_deployment.utc_offset)",
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "The deployment names its camera.",
            ocl="new_dep^add_camera(a_camera)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "The deployment stands at its station.",
            ocl="new_dep^add_station(the_station)",
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The deployment belongs to each survey she chose.",
            ocl="new_deployment.surveys->forAll(s | new_dep^add_surveys(surveys[s]))",
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The deployment keeps who set it up, in the coordinators' folder.",
            ocl="new_dep^set_setupBy(new_deployment.set_up_by)",
            guard="someone is named as having set it up",
        ),
        Clause.postcondition(
            "Q14",
            "The deployment keeps the camera's delay.",
            ocl="new_dep^set_cameraDelay(new_deployment.camera_settings.camera_delay)",
            guard="when the camera settings are given",
        ),
        Clause.postcondition(
            "Q15",
            "The deployment keeps the capture setting.",
            ocl="new_dep^set_captureSetting(new_deployment.camera_settings.capture_setting)",
            guard="when the camera settings are given",
        ),
        Clause.postcondition(
            "Q16",
            "The deployment keeps the detection distance.",
            ocl="new_dep^set_detectionDistance(new_deployment.detection_geometry.distance)",
            guard="when the detection geometry is given",
        ),
        Clause.postcondition(
            "Q17",
            "The deployment keeps the camera height.",
            ocl="new_dep^set_cameraHeight(new_deployment.detection_geometry.height)",
            guard="when the detection geometry is given",
        ),
        Clause.postcondition(
            "Q18",
            "The deployment keeps the camera tilt.",
            ocl="new_dep^set_cameraTilt(new_deployment.detection_geometry.tilt)",
            guard="when the detection geometry is given",
        ),
        Clause.postcondition(
            "Q19",
            "The deployment keeps the camera heading.",
            ocl="new_dep^set_cameraHeading(new_deployment.detection_geometry.heading)",
            guard="when the detection geometry is given",
        ),
        Clause.postcondition(
            "Q20",
            "The deployment keeps the angle of view.",
            ocl=(
                "new_dep^set_angleOfViewDegrees(new_deployment.detection_geometry.angle_of_view_deg"
                "rees)"
            ),
            guard="when the detection geometry is given with an angle of view",
        ),
        Clause.postcondition(
            "Q21",
            "The deployment keeps the area marked in front of the camera.",
            ocl=(
                "new_dep^set_markedAreaSquareMetres(new_deployment.detection_geometry.marked_area_s"
                "quare_metres)"
            ),
            guard="when the detection geometry is given with a marked area",
        ),
        Clause.postcondition(
            "Q22",
            "A placement visit exists as the first visit of the deployment (D-665).",
            ocl="new_visit.new_instance_of(Visit)",
            guard=None,
        ),
        Clause.postcondition(
            "Q23",
            "The placement is dated at the start of the deployment.",
            ocl="new_visit^set_moment(new_deployment.start)",
            guard=None,
        ),
        Clause.postcondition(
            "Q24",
            "The first visit is the placement.",
            ocl="new_visit^set_action(#placement)",
            guard=None,
        ),
        Clause.postcondition(
            "Q25",
            "The visit belongs to the new deployment.",
            ocl="new_visit^add_deployment(new_dep)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
