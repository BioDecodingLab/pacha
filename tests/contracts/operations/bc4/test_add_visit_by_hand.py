"""The contract tests of add_visit_by_hand, an operation of FieldRegister.

The coordinator records a revision, retrieval, swap or relocation that no Epicollect entry reported,
and the deployment changes as an Epicollect visit changes it. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="add_visit_by_hand",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
        Definition(
            "a_dep",
            ocl="deployments[deployment]",
            reads="own store",
        ),
        Definition(
            "event_kind",
            ocl="if visit.camera_on then #retrievedAndWorking else #retrievedAndFailed endif",
            reads="own store",
        ),
        Definition(
            "last_working",
            ocl="lastKnownWorking(a_dep)",
            reads="own store",
        ),
        Definition(
            "the_station",
            ocl="if visit.station->notEmpty() then stations[visit.station] else new_station endif",
            reads="own store",
        ),
        Definition(
            "dates",
            ocl=(
                "Tuple{camera = a_dep.camera.id, deployment = deployment, start = None, end = "
                "None, visit_moment = visit.moment}"
            ),
            reads="own store",
        ),
        Definition(
            "registered",
            ocl=(
                "get_existing_registration(coordinator, a_dep.camera.id, a_dep.station.id, "
                "visit.moment.date, visit.action)"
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
            "A deployment with this identifier exists and is not deleted (UC-13 V11.1).",
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.precondition(
            "P3",
            (
                "A camera or station that the visit names exists; a card it names may still wait "
                "for its import (UC-13 V11.1, UC-13 V11.2)."
            ),
            ocl=(
                "(visit.camera_brought->notEmpty() implies "
                "cameras[visit.camera_brought]->notEmpty()) and (visit.station->notEmpty() implies "
                "stations[visit.station]->notEmpty())"
            ),
            param="visit",
        ),
        Clause.precondition(
            "P4",
            (
                "A swap names the camera it brings, and a relocation names its new station or adds "
                "one as new (UC-13 V11.1, UC-13 V11.2)."
            ),
            ocl=(
                "(visit.action = #swap implies visit.camera_brought->notEmpty()) and (visit.action "
                "= #relocation implies (visit.station->notEmpty() xor "
                "visit.new_station->notEmpty()))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.CameraNotAvailable,
            (
                "The camera is not Registered: it is deployed elsewhere, faulty, lost or retired "
                "(UC-13 E1, D-612)."
            ),
            ocl=(
                "(visit.action = #swap and cameras[visit.camera_brought].state <> #Registered) "
                "IMPLIES raise CameraNotAvailable"
            ),
        ),
        Clause.exception(
            "X2",
            errors.DatesConflict,
            (
                "The visit falls before the deployment's placement or after its end, or a date is "
                "later than today (UC-13 E2, D-665)."
            ),
            ocl="list_date_conflicts(dates)->notEmpty() IMPLIES raise DatesConflict",
        ),
        Clause.exception(
            "X3",
            errors.VisitAlreadyRegistered,
            (
                "A registered visit has the same camera, station, day and action (UC-13 E15, "
                "D-654, D-678)."
            ),
            ocl="registered.registered_visit->notEmpty() IMPLIES raise VisitAlreadyRegistered",
        ),
        Clause.postcondition(
            "Q1",
            "A new station exists in PACHA's list.",
            ocl="new_station.new_instance_of(Station)",
            guard="the visit names a new station",
        ),
        Clause.postcondition(
            "Q2",
            "The new station carries the code she gave.",
            ocl="new_station^set_code(visit.new_station.code)",
            guard="the visit names a new station",
        ),
        Clause.postcondition(
            "Q3",
            "The new station belongs to the organisation.",
            ocl="new_station^add_organisation(org)",
            guard="the visit names a new station",
        ),
        Clause.postcondition(
            "Q4",
            "The station keeps the name of its location.",
            ocl="new_station^set_locationName(visit.new_station.location_name)",
            guard="the visit names a new station",
        ),
        Clause.postcondition(
            "Q5",
            "The station keeps its coordinates, which only coordinators see (D-354).",
            ocl="new_station^set_position(visit.new_station.coordinates)",
            guard="the visit names a new station",
        ),
        Clause.postcondition(
            "Q6",
            "A new visit exists, typed by hand (D-649, D-665).",
            ocl="new_visit.new_instance_of(Visit)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The visit is dated at the time she gave.",
            ocl="new_visit^set_moment(visit.moment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The visit records the action she chose.",
            ocl="new_visit^set_action(visit.action)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The visit belongs to the deployment.",
            ocl="new_visit^add_deployment(a_dep)",
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "The visit keeps whether the camera was on when the team arrived.",
            ocl="new_visit^set_cameraOn(visit.camera_on)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "The visit keeps whether the team found the clock wrong (D-1036).",
            ocl="new_visit^set_clockFoundWrong(visit.clock_found_wrong)",
            guard="visit.clock_found_wrong is given",
        ),
        Clause.postcondition(
            "Q12",
            "The visit keeps the time the camera showed before the correction (D-1036).",
            ocl="new_visit^set_cameraTimeBeforeCorrection(visit.camera_time_before_correction)",
            guard="visit.camera_time_before_correction is given",
        ),
        Clause.postcondition(
            "Q13",
            "The visit names the card it took out; the card waits for its import (UC-14).",
            ocl="new_visit^add_cardTakenOut(visit.card_out)",
            guard="visit.card_out is given and the card is already imported",
        ),
        Clause.postcondition(
            "Q14",
            "The visit names the card it put in.",
            ocl="new_visit^add_cardPutIn(visit.card_in)",
            guard="visit.card_in is given and the card is already imported",
        ),
        Clause.postcondition(
            "Q15",
            "A period without work exists that the sampling effort leaves out (D-648, D-666).",
            ocl="new_period.new_instance_of(PeriodWithoutWork)",
            guard=(
                "the visit is a revision and the camera was off or the visit is a retrieval and "
                "the camera was off"
            ),
        ),
        Clause.postcondition(
            "Q16",
            "The period runs from the last moment the camera is known to have worked to the visit.",
            ocl="new_period^set_period(Tuple{start = last_working, end = visit.moment})",
            guard=(
                "the visit is a revision and the camera was off or the visit is a retrieval and "
                "the camera was off"
            ),
        ),
        Clause.postcondition(
            "Q17",
            "The period belongs to the deployment.",
            ocl="new_period^add_deployment(a_dep)",
            guard=(
                "the visit is a revision and the camera was off or the visit is a retrieval and "
                "the camera was off"
            ),
        ),
        Clause.postcondition(
            "Q18",
            "The period names the visit that found the camera off.",
            ocl="new_period^add_foundAt(new_visit)",
            guard=(
                "the visit is a revision and the camera was off or the visit is a retrieval and "
                "the camera was off"
            ),
        ),
        Clause.postcondition(
            "Q19",
            "A retrieval event exists for the camera taken out (D-649).",
            ocl="new_event.new_instance_of(CameraEvent)",
            guard="the visit is a retrieval or a swap",
        ),
        Clause.postcondition(
            "Q20",
            (
                "The retrieval or swap gives the camera a retrieval event with the result of the "
                "visit."
            ),
            ocl="new_event^set_kind(event_kind)",
            guard="the visit is a retrieval or a swap",
        ),
        Clause.postcondition(
            "Q21",
            "The event carries the date of the visit.",
            ocl="new_event^set_date(visit.moment.date)",
            guard="the visit is a retrieval or a swap",
        ),
        Clause.postcondition(
            "Q22",
            "The event belongs to the camera the visit takes out.",
            ocl="new_event^add_camera(a_dep.camera)",
            guard="the visit is a retrieval or a swap",
        ),
        Clause.postcondition(
            "Q23",
            "The event names the visit that gave it.",
            ocl="new_event^add_visit(new_visit)",
            guard="the visit is a retrieval or a swap",
        ),
        Clause.postcondition(
            "Q24",
            "The retrieval event ends the deployment.",
            ocl="a_dep^add_endingEvent(new_event)",
            guard="the visit is a retrieval or a swap",
        ),
        Clause.postcondition(
            "Q25",
            "The deployment ends at the visit.",
            ocl="a_dep^set_period(Tuple{start = a_dep.period.start, end = visit.moment})",
            guard="the visit is a retrieval, a swap or a relocation",
        ),
        Clause.postcondition(
            "Q26",
            "A deployment starts for the camera the swap brings (D-613).",
            ocl="new_dep_swap.new_instance_of(Deployment)",
            guard="the visit is a swap",
        ),
        Clause.postcondition(
            "Q27",
            (
                "The new deployment carries a readable code that no other live deployment holds "
                "(I-81)."
            ),
            ocl=(
                "new_dep_swap^set_code(deploymentCode(cameras[visit.camera_brought], "
                "a_dep.station, visit.moment))"
            ),
            guard="the visit is a swap",
        ),
        Clause.postcondition(
            "Q28",
            "The new deployment starts at the visit.",
            ocl="new_dep_swap^set_period(Tuple{start = visit.moment, end = None})",
            guard="the visit is a swap",
        ),
        Clause.postcondition(
            "Q29",
            "The new deployment takes the offset of the one that ended (D-649).",
            ocl="new_dep_swap^set_utcOffset(a_dep.utcOffset)",
            guard="the visit is a swap",
        ),
        Clause.postcondition(
            "Q30",
            "The new deployment names the camera the swap brings.",
            ocl="new_dep_swap^add_camera(cameras[visit.camera_brought])",
            guard="the visit is a swap",
        ),
        Clause.postcondition(
            "Q31",
            "The new deployment stands at the same station.",
            ocl="new_dep_swap^add_station(a_dep.station)",
            guard="the visit is a swap",
        ),
        Clause.postcondition(
            "Q32",
            "The new deployment follows the old one in the station's deployment group.",
            ocl="new_dep_swap^add_previous(a_dep)",
            guard="the visit is a swap",
        ),
        Clause.postcondition(
            "Q33",
            "The swap visit started the new deployment.",
            ocl="new_dep_swap^add_startingVisit(new_visit)",
            guard="the visit is a swap",
        ),
        Clause.postcondition(
            "Q34",
            "A deployment starts for the camera at its new point (D-649).",
            ocl="new_dep_move.new_instance_of(Deployment)",
            guard="the visit is a relocation",
        ),
        Clause.postcondition(
            "Q35",
            (
                "The new deployment carries a readable code that no other live deployment holds "
                "(I-81)."
            ),
            ocl="new_dep_move^set_code(deploymentCode(a_dep.camera, the_station, visit.moment))",
            guard="the visit is a relocation",
        ),
        Clause.postcondition(
            "Q36",
            "The new deployment starts at the visit.",
            ocl="new_dep_move^set_period(Tuple{start = visit.moment, end = None})",
            guard="the visit is a relocation",
        ),
        Clause.postcondition(
            "Q37",
            "The new deployment takes the offset of the one that ended (D-649).",
            ocl="new_dep_move^set_utcOffset(a_dep.utcOffset)",
            guard="the visit is a relocation",
        ),
        Clause.postcondition(
            "Q38",
            "The new deployment names the same camera.",
            ocl="new_dep_move^add_camera(a_dep.camera)",
            guard="the visit is a relocation",
        ),
        Clause.postcondition(
            "Q39",
            "The new deployment stands at the new point.",
            ocl="new_dep_move^add_station(the_station)",
            guard="the visit is a relocation",
        ),
        Clause.postcondition(
            "Q40",
            "The relocation visit started the new deployment.",
            ocl="new_dep_move^add_startingVisit(new_visit)",
            guard="the visit is a relocation",
        ),
    ),
)

TestContract = CONTRACT.tests()
