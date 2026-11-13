"""The contract tests of register_deployment_from_entries, an operation of FieldRegister.

The coordinator registers the deployment that the chosen Epicollect entries describe, with its
visits, as an import of the register does. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="register_deployment_from_entries",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
        Definition(
            "built",
            ocl="buildDeployment(station, entries)",
            reads="own store",
        ),
        Definition(
            "camera_of",
            ocl=(
                "the camera of the built deployment: the camera read from the entries by owner and "
                "number"
            ),
            reads="own store",
        ),
        Definition(
            "a_station",
            ocl="stations[station]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, UC-13 pre)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A station with this identifier exists (UC-14 V9.3, UC-14 V11.2).",
            ocl="stations[station]->notEmpty()",
            param="station",
        ),
        Clause.precondition(
            "P3",
            (
                "Every identifier names an entry of the Epicollect register (UC-14 V9.3, UC-14 "
                "V11.2, D-363)."
            ),
            ocl="entries->forAll(e | epicollectEntryExists(e))",
            param="entries",
        ),
        Clause.exception(
            "X1",
            errors.EntryAlreadyRegistered,
            "An entry is already registered (UC-13 E11, D-647, D-654).",
            ocl="entries->exists(e | entryRegistered(e)) IMPLIES raise EntryAlreadyRegistered",
        ),
        Clause.postcondition(
            "Q1",
            "A new camera exists when the entries name one that PACHA did not know (UC-12 V9).",
            ocl="new_camera.new_instance_of(Camera)",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q2",
            "The camera carries the label read from the register.",
            ocl="new_camera^set_identifier(built.camera_label)",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q3",
            "The camera belongs to the organisation.",
            ocl="new_camera^add_organisation(org)",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q4",
            "A registration event exists for the new camera.",
            ocl="new_registration.new_instance_of(CameraEvent)",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q5",
            "The first event of the camera is its registration.",
            ocl="new_registration^set_kind(#registered)",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q6",
            "The event is dated today by PACHA's clock.",
            ocl="new_registration^set_date(TrustedClock.now().date)",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q7",
            "The event belongs to the new camera.",
            ocl="new_registration^add_camera(new_camera)",
            guard="the camera is new to PACHA",
        ),
        Clause.postcondition(
            "Q8",
            "A new deployment exists for the entries she chose.",
            ocl="new_dep.new_instance_of(Deployment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The deployment carries a readable code that no other live deployment holds (I-81).",
            ocl="new_dep^set_code(deploymentCode(camera_of, a_station, built.start))",
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            (
                "The deployment runs from its first visit to its last, as the five rules of D-652 "
                "build it."
            ),
            ocl="new_dep^set_period(Tuple{start = built.start, end = built.end})",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "The deployment takes the time zone of the last answer she gave (UC-13 V9.1).",
            ocl="new_dep^set_utcOffset(lastUtcOffset(coordinator))",
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The deployment names its camera.",
            ocl="new_dep^add_camera(camera_of)",
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The deployment stands at its station.",
            ocl="new_dep^add_station(a_station)",
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "One visit exists for each entry she chose (D-649).",
            ocl="built.visits->forAll(v | v.new_visit.new_instance_of(Visit))",
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The visit keeps the time the team typed, or the time the phone created the entry.",
            ocl="built.visits->forAll(v | v.new_visit^set_moment(v.moment))",
            guard=None,
        ),
        Clause.postcondition(
            "Q16",
            "The visit keeps its action.",
            ocl="built.visits->forAll(v | v.new_visit^set_action(v.action))",
            guard=None,
        ),
        Clause.postcondition(
            "Q17",
            "The visit belongs to the deployment.",
            ocl="built.visits->forAll(v | v.new_visit^add_deployment(new_dep))",
            guard=None,
        ),
        Clause.postcondition(
            "Q18",
            "The visit keeps whether the camera was on.",
            ocl="built.visits->forAll(v | v.new_visit^set_cameraOn(v.camera_on))",
            guard="v.camera_on is given",
        ),
        Clause.postcondition(
            "Q19",
            "One entry exists for each visit.",
            ocl="built.visits->forAll(v | v.new_entry.new_instance_of(EpicollectEntry))",
            guard=None,
        ),
        Clause.postcondition(
            "Q20",
            "The entry keeps its Epicollect identifier.",
            ocl="built.visits->forAll(v | v.new_entry^set_identifier(entryOf(v).identifier))",
            guard=None,
        ),
        Clause.postcondition(
            "Q21",
            "The entry keeps when the phone created it.",
            ocl="built.visits->forAll(v | v.new_entry^set_createdAt(entryOf(v).createdAt))",
            guard=None,
        ),
        Clause.postcondition(
            "Q22",
            "The entry keeps when it was uploaded.",
            ocl="built.visits->forAll(v | v.new_entry^set_uploadedAt(entryOf(v).uploadedAt))",
            guard=None,
        ),
        Clause.postcondition(
            "Q23",
            "The entry keeps when PACHA imported it.",
            ocl="built.visits->forAll(v | v.new_entry^set_importedAt(TrustedClock.now()))",
            guard=None,
        ),
        Clause.postcondition(
            "Q24",
            "The entry keeps the station name as typed.",
            ocl="built.visits->forAll(v | v.new_entry^set_stationName(entryOf(v).stationName))",
            guard=None,
        ),
        Clause.postcondition(
            "Q25",
            "The entry names the visit read from it.",
            ocl="built.visits->forAll(v | v.new_entry^add_visit(v.new_visit))",
            guard=None,
        ),
        Clause.postcondition(
            "Q26",
            "The entry names who imported it.",
            ocl="built.visits->forAll(v | v.new_entry^add_importedBy(coordinator))",
            guard=None,
        ),
        Clause.postcondition(
            "Q27",
            "A period without work exists for each visit that found the camera off (D-648, D-666).",
            ocl="built.visits->forAll(v | v.new_period.new_instance_of(PeriodWithoutWork))",
            guard="the visit found the camera off at a revision, or at a retrieval",
        ),
        Clause.postcondition(
            "Q28",
            "The period runs from the last moment the camera is known to have worked to the visit.",
            ocl=(
                "built.visits->forAll(v | v.new_period^set_period(Tuple{start = "
                "lastKnownWorking(new_dep), end = v.moment}))"
            ),
            guard="the visit found the camera off at a revision, or at a retrieval",
        ),
        Clause.postcondition(
            "Q29",
            "The period belongs to the deployment.",
            ocl="built.visits->forAll(v | v.new_period^add_deployment(new_dep))",
            guard="the visit found the camera off at a revision, or at a retrieval",
        ),
        Clause.postcondition(
            "Q30",
            "The period names the visit that found the camera off.",
            ocl="built.visits->forAll(v | v.new_period^add_foundAt(v.new_visit))",
            guard="the visit found the camera off at a revision, or at a retrieval",
        ),
        Clause.postcondition(
            "Q31",
            "A retrieval event exists for each retrieval visit (D-649).",
            ocl="built.visits->forAll(v | v.new_event.new_instance_of(CameraEvent))",
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q32",
            "The retrieval gives the camera a retrieval event with its result.",
            ocl=(
                "built.visits->forAll(v | v.new_event^set_kind(if v.camera_on then "
                "#retrievedAndWorking else #retrievedAndFailed endif))"
            ),
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q33",
            "The event carries the date of the visit.",
            ocl="built.visits->forAll(v | v.new_event^set_date(v.moment.date))",
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q34",
            "The event belongs to the camera.",
            ocl="built.visits->forAll(v | v.new_event^add_camera(camera_of))",
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q35",
            "The event names the visit that gave it.",
            ocl="built.visits->forAll(v | v.new_event^add_visit(v.new_visit))",
            guard="the visit is a retrieval",
        ),
        Clause.postcondition(
            "Q36",
            "The retrieval event ends the deployment.",
            ocl="built.visits->forAll(v | new_dep^add_endingEvent(v.new_event))",
            guard="the visit is a retrieval",
        ),
    ),
)

TestContract = CONTRACT.tests()
