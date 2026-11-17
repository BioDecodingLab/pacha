"""The contract tests of confirm_import, an operation of FieldRegister.

The coordinator confirms the deployments of an Epicollect or register import: PACHA records each
with its visits, its entries, and the cameras and stations that are new. The generator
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
    operation="confirm_import",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
        Definition(
            "plan",
            ocl="importPlan(confirmation)",
            reads="own store",
        ),
        Definition(
            "confirmed",
            ocl=(
                "plan.deployments->select(b | "
                "confirmation.confirmed_deployments->includes(b.built_deployment))"
            ),
            reads="own store",
        ),
        Definition(
            "camera_of",
            ocl=(
                "the camera of each built deployment b: the camera of the preview, or the one "
                "named in the doubt resolution"
            ),
            reads="own store",
        ),
        Definition(
            "station_of",
            ocl=(
                "the station of each built deployment b: the listed station or the new one she "
                "confirmed"
            ),
            reads="own store",
        ),
        Definition(
            "entryOf",
            ocl="the entry that each visit v was read from",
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
                "Every survey, camera, station and memory card that the confirmation names exists, "
                "and every confirmed deployment is one of the preview (UC-13 V9.3, D-647)."
            ),
            ocl=(
                "confirmation.request.surveys->forAll(s | surveys[s]->notEmpty() and "
                "surveys[s].deletedAt->isEmpty()) and confirmation.grouping_corrections->forAll(g "
                "| (g.camera->notEmpty() implies cameras[g.camera]->notEmpty()) and "
                "(g.station->notEmpty() implies stations[g.station]->notEmpty()) and "
                "(g.memory_card->notEmpty() implies memoryCards[g.memory_card]->notEmpty())) and "
                "confirmation.confirmed_deployments->forAll(c | plan.deployments->exists(b | "
                "b.built_deployment = c))"
            ),
            param="confirmation",
        ),
        Clause.precondition(
            "P3",
            (
                "Every doubt of a confirmed deployment has a resolution she chose, because PACHA "
                "never fixes a visit silently (UC-13 V9.3, UC-13 E14, D-652)."
            ),
            ocl=(
                "confirmed->forAll(b | b.doubts->forAll(db | "
                "confirmation.doubt_resolutions->exists(r | r.doubt = db.doubt)))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.EntryAlreadyRegistered,
            "An entry of a confirmed deployment is already registered (UC-13 E11, D-647, D-654).",
            ocl=(
                "confirmed->exists(b | b.visits->exists(v | entryRegistered(entryOf(v)))) IMPLIES "
                "raise EntryAlreadyRegistered"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "A new camera exists for each camera that the confirmed deployments name and PACHA "
                "did not know (UC-12 V9)."
            ),
            ocl="confirmed->forAll(b | b.new_camera.new_instance_of(Camera))",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q2",
            "The camera carries the label read from the register.",
            ocl="confirmed->forAll(b | b.new_camera^set_identifier(b.camera_label))",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q3",
            "The camera belongs to the organisation.",
            ocl="confirmed->forAll(b | b.new_camera^add_organisation(org))",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q4",
            "A registration event exists for each new camera.",
            ocl="confirmed->forAll(b | b.new_registration.new_instance_of(CameraEvent))",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q5",
            "The first event of the camera is its registration.",
            ocl="confirmed->forAll(b | b.new_registration^set_kind(#registered))",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q6",
            "The event is dated today by PACHA's clock.",
            ocl="confirmed->forAll(b | b.new_registration^set_date(TrustedClock.now().date))",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q7",
            "The event belongs to the new camera.",
            ocl="confirmed->forAll(b | b.new_registration^add_camera(b.new_camera))",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q8",
            (
                "A new station exists for each station that the confirmed deployments name and "
                "PACHA did not know (D-620)."
            ),
            ocl="confirmed->forAll(b | b.new_station.new_instance_of(Station))",
            guard="the station is new to PACHA",
        ),
        Clause.postcondition(
            "Q9",
            "The station carries the code read from the register.",
            ocl="confirmed->forAll(b | b.new_station^set_code(b.station_label))",
            guard="the station is new to PACHA",
        ),
        Clause.postcondition(
            "Q10",
            "The station belongs to the organisation.",
            ocl="confirmed->forAll(b | b.new_station^add_organisation(org))",
            guard="the station is new to PACHA",
        ),
        Clause.postcondition(
            "Q11",
            "One deployment exists for each deployment she confirmed.",
            ocl="confirmed->forAll(b | b.new_dep.new_instance_of(Deployment))",
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The deployment carries a readable code that no other live deployment holds (I-81).",
            ocl=(
                "confirmed->forAll(b | b.new_dep^set_code(deploymentCode(camera_of(b), "
                "station_of(b), b.start)))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            (
                "The deployment runs from its first visit to its last, as the five rules of D-652 "
                "build it."
            ),
            ocl="confirmed->forAll(b | b.new_dep^set_period(Tuple{start = b.start, end = b.end}))",
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "The deployment takes the time zone she gave.",
            ocl="confirmed->forAll(b | b.new_dep^set_utcOffset(confirmation.request.utc_offset))",
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The deployment names its camera.",
            ocl="confirmed->forAll(b | b.new_dep^add_camera(camera_of(b)))",
            guard=None,
        ),
        Clause.postcondition(
            "Q16",
            "The deployment stands at its station.",
            ocl="confirmed->forAll(b | b.new_dep^add_station(station_of(b)))",
            guard=None,
        ),
        Clause.postcondition(
            "Q17",
            "The deployment joins each survey she chose for the import (D-785).",
            ocl=(
                "confirmed->forAll(b | confirmation.request.surveys->forAll(s | "
                "b.new_dep^add_surveys(surveys[s])))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q18",
            "One visit exists for each visit of a confirmed deployment (D-649).",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_visit.new_instance_of(Visit)))",
            guard=None,
        ),
        Clause.postcondition(
            "Q19",
            "The visit keeps the time the team typed, or the time the phone created the entry.",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_visit^set_moment(v.moment)))",
            guard=None,
        ),
        Clause.postcondition(
            "Q20",
            "The visit keeps its action.",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_visit^set_action(v.action)))",
            guard=None,
        ),
        Clause.postcondition(
            "Q21",
            "The visit belongs to its deployment.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | v.new_visit^add_deployment(b.new_dep)))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q22",
            "The visit keeps whether the camera was on.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | v.new_visit^set_cameraOn(v.camera_on)))"
            ),
            guard="v.camera_on is given",
        ),
        Clause.postcondition(
            "Q23",
            "The visit keeps whether the team found the clock wrong (D-1036).",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_visit^set_clockFoundWrong(v.clock_found_wrong)))"
            ),
            guard="v.clock_found_wrong is given",
        ),
        Clause.postcondition(
            "Q24",
            "The visit keeps the time the camera showed before the correction (D-1036).",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_visit^set_cameraTimeBeforeCorrection(v.camera_time_before_correction)))"
            ),
            guard="v.camera_time_before_correction is given",
        ),
        Clause.postcondition(
            "Q25",
            "One entry exists for each visit read from Epicollect.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_entry.new_instance_of(EpicollectEntry)))"
            ),
            guard="the visit has an Epicollect entry",
        ),
        Clause.postcondition(
            "Q26",
            "The entry keeps its Epicollect identifier.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_entry^set_identifier(entryOf(v).identifier)))"
            ),
            guard="the visit has an Epicollect entry",
        ),
        Clause.postcondition(
            "Q27",
            "The entry keeps when the phone created it.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_entry^set_createdAt(entryOf(v).createdAt)))"
            ),
            guard="the visit has an Epicollect entry",
        ),
        Clause.postcondition(
            "Q28",
            "The entry keeps when it was uploaded.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_entry^set_uploadedAt(entryOf(v).uploadedAt)))"
            ),
            guard="the visit has an Epicollect entry",
        ),
        Clause.postcondition(
            "Q29",
            "The entry keeps when PACHA imported it.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_entry^set_importedAt(TrustedClock.now())))"
            ),
            guard="the visit has an Epicollect entry",
        ),
        Clause.postcondition(
            "Q30",
            "The entry keeps the station name as typed.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_entry^set_stationName(entryOf(v).stationName)))"
            ),
            guard="the visit has an Epicollect entry",
        ),
        Clause.postcondition(
            "Q31",
            "The entry names the visit read from it.",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_entry^add_visit(v.new_visit)))",
            guard="the visit has an Epicollect entry",
        ),
        Clause.postcondition(
            "Q32",
            "The entry names who imported it.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_entry^add_importedBy(coordinator)))"
            ),
            guard="the visit has an Epicollect entry",
        ),
        Clause.postcondition(
            "Q33",
            "A period without work exists for each visit that found the camera off (D-648, D-666).",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_period.new_instance_of(PeriodWithoutWork)))"
            ),
            guard="the visit found the camera off at a revision, or at a retrieval",
        ),
        Clause.postcondition(
            "Q34",
            "The period runs from the last moment the camera is known to have worked to the visit.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | v.new_period^set_period(Tuple{start = "
                "lastKnownWorking(b.new_dep), end = v.moment})))"
            ),
            guard="the visit found the camera off at a revision, or at a retrieval",
        ),
        Clause.postcondition(
            "Q35",
            "The period belongs to the deployment.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_period^add_deployment(b.new_dep)))"
            ),
            guard="the visit found the camera off at a revision, or at a retrieval",
        ),
        Clause.postcondition(
            "Q36",
            "The period names the visit that found the camera off.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | v.new_period^add_foundAt(v.new_visit)))"
            ),
            guard="the visit found the camera off at a revision, or at a retrieval",
        ),
        Clause.postcondition(
            "Q37",
            "A retrieval event exists for each retrieval visit (D-649).",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_event.new_instance_of(CameraEvent)))"
            ),
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q38",
            "The retrieval gives the camera a retrieval event with its result.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | v.new_event^set_kind(if v.camera_on "
                "then #retrievedAndWorking else #retrievedAndFailed endif)))"
            ),
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q39",
            "The event carries the date of the visit.",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_event^set_date(v.moment.date)))",
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q40",
            "The event belongs to the camera.",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_event^add_camera(camera_of(b))))",
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q41",
            "The event names the visit that gave it.",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_event^add_visit(v.new_visit)))",
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q42",
            "The retrieval event ends its deployment.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "b.new_dep^add_endingEvent(v.new_event)))"
            ),
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q43",
            "The visit names each purpose the field team marked (D-655).",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | purposesOf(v)->forAll(p | "
                "v.new_visit^add_purposes(purposes[p]))))"
            ),
            guard="the visit marks purposes",
        ),
        Clause.postcondition(
            "Q44",
            "A new purpose exists on the list the form offers.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | purposesOf(v)->forAll(p | "
                "p.new_purpose.new_instance_of(Purpose))))"
            ),
            guard="no purpose of that name exists yet",
        ),
        Clause.postcondition(
            "Q45",
            "The purpose carries the name on the form's list.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | purposesOf(v)->forAll(p | "
                "p.new_purpose^set_name(p))))"
            ),
            guard="no purpose of that name exists yet",
        ),
        Clause.postcondition(
            "Q46",
            "The purpose belongs to the organisation.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | purposesOf(v)->forAll(p | "
                "p.new_purpose^add_organisation(org))))"
            ),
            guard="no purpose of that name exists yet",
        ),
        Clause.postcondition(
            "Q47",
            "A carcass exists for each visit that found or supplied one (D-655).",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_carcass.new_instance_of(Carcass)))"
            ),
            guard="the visit marks a carcass",
        ),
        Clause.postcondition(
            "Q48",
            "The carcass keeps whether the team supplied it.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_carcass^set_supplied(carcassOf(v).supplied)))"
            ),
            guard="the visit marks a carcass",
        ),
        Clause.postcondition(
            "Q49",
            "The carcass belongs to its visit.",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_carcass^add_visit(v.new_visit)))",
            guard="the visit marks a carcass",
        ),
        Clause.postcondition(
            "Q50",
            "The carcass keeps its animal.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_carcass^set_animal(carcassOf(v).animal)))"
            ),
            guard="the visit marks a carcass with an animal",
        ),
        Clause.postcondition(
            "Q51",
            "The carcass keeps its weight.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_carcass^set_weight(carcassOf(v).weight)))"
            ),
            guard="the visit marks a carcass with a weight",
        ),
        Clause.postcondition(
            "Q52",
            "The carcass keeps its state.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_carcass^set_state(carcassOf(v).state)))"
            ),
            guard="the visit marks a carcass with a state",
        ),
        Clause.postcondition(
            "Q53",
            "One kept answer exists for each answer that PACHA keeps as written (D-650).",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | v.answers->select(a | "
                "a.kept_as_written)->forAll(a | a.new_kept.new_instance_of(KeptAnswer))))"
            ),
            guard="the answer is kept as written",
        ),
        Clause.postcondition(
            "Q54",
            "The answer keeps the question as the form words it.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | v.answers->select(a | "
                "a.kept_as_written)->forAll(a | a.new_kept^set_question(a.question))))"
            ),
            guard="the answer is kept as written",
        ),
        Clause.postcondition(
            "Q55",
            "The answer belongs to its visit.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | v.answers->select(a | "
                "a.kept_as_written)->forAll(a | a.new_kept^add_visit(v.new_visit))))"
            ),
            guard="the answer is kept as written",
        ),
        Clause.postcondition(
            "Q56",
            "The answer keeps its text.",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | v.answers->select(a | "
                "a.kept_as_written)->forAll(a | a.new_kept^set_text(a.answer))))"
            ),
            guard="the answer is typed, not recorded as audio",
        ),
        Clause.postcondition(
            "Q57",
            "A ControlPhoto exists for each control photo that the entry names (D-1036, D-1086).",
            ocl=(
                "confirmed->forAll(b | b.visits->forAll(v | "
                "v.new_check.new_instance_of(ControlPhoto)))"
            ),
            guard="the entry names control photos",
        ),
        Clause.postcondition(
            "Q58",
            "The control photo comes from the visit's entry.",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_check^set_source(#visitEntry)))",
            guard="the entry names control photos",
        ),
        Clause.postcondition(
            "Q59",
            "The control photo belongs to its visit.",
            ocl="confirmed->forAll(b | b.visits->forAll(v | v.new_check^add_visit(v.new_visit)))",
            guard="the entry names control photos",
        ),
        Clause.postcondition(
            "Q60",
            "A deleted camera that she confirmed to restore returns to the lists (D-789).",
            ocl=(
                "confirmation.grouping_corrections->select(g | g.restore_deleted_camera)->forAll(g "
                "| cameras[g.camera]^set_deletedAt(None))"
            ),
            guard="the correction restores the deleted camera",
        ),
        Clause.postcondition(
            "Q61",
            "A spelling exists for each grouping she corrected (D-647).",
            ocl=(
                "confirmation.grouping_corrections->select(g | g.kind = #Camera and "
                "g.camera->notEmpty())->forAll(g | g.new_spelling.new_instance_of(CameraSpelling))"
            ),
            guard="the correction names a camera",
        ),
        Clause.postcondition(
            "Q62",
            "The spelling carries the label the register used.",
            ocl=(
                "confirmation.grouping_corrections->select(g | g.kind = #Camera and "
                "g.camera->notEmpty())->forAll(g | g.new_spelling^set_text(g.typed_label))"
            ),
            guard="the correction names a camera",
        ),
        Clause.postcondition(
            "Q63",
            "The spelling belongs to the camera she chose.",
            ocl=(
                "confirmation.grouping_corrections->select(g | g.kind = #Camera and "
                "g.camera->notEmpty())->forAll(g | g.new_spelling^add_camera(cameras[g.camera]))"
            ),
            guard="the correction names a camera",
        ),
        Clause.postcondition(
            "Q64",
            "A doubt she resolved with an end date ends the open deployment on that date (D-652).",
            ocl=(
                "confirmation.doubt_resolutions->select(r | r.end_date->notEmpty())->forAll(r | "
                "doubtDeployment(r)^set_period(Tuple{start = doubtDeployment(r).period.start, end "
                "= r.end_date}))"
            ),
            guard="the resolution gives an end date",
        ),
    ),
)

TestContract = CONTRACT.tests()
