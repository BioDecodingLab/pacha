"""The contract bindings of the import's queries, over one scene of a connected project.

The coordinator connected «Camera trap register», saved the form's mapping and imported the
season of CAM 301 at ST41: a placement with a typed note, a revision that found the camera off
and a retrieval. The project then holds one new placement of CAM 302 at ST42, and the register
two spellings of one memory card (UC-13 V6, V8, V14 to V16, E8 to E15, UC-51 V6).
"""

# pylint: disable=duplicate-code  # The queries share their preconditions and readings.

import dataclasses
import datetime as dt
import uuid
import zipfile
from collections.abc import Callable
from typing import Final

from pacha.field_register.tables import (
    CameraRow,
    EpicollectEntryRow,
    MemoryCardRow,
    StationRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import (
    ChangedQuestion,
    DeploymentRebuild,
    EpicollectConnectionView,
    ExistingRegistration,
    FormLists,
    FormQuestion,
    ImportPreview,
    ImportRequest,
    RegisteredEntry,
    RegisterErasurePreview,
    VisitChanges,
    VisitDeletion,
)
from pacha.shared_kernel.enumerations import (
    DeletedEntryAction,
    DoubtKind,
    EpicollectConnectionState,
    QuestionChange,
    RegisterFileProblem,
    VisitAction,
    VisitAnswerKind,
)
from pacha.shared_kernel.identifiers import (
    CameraId,
    EpicollectEntryId,
    StationId,
    SurveyId,
    VisitId,
)
from pacha.shared_kernel.values import Fingerprint
from tests.contract_bindings.field_register.epicollect import (
    MAPPING,
    NOTES,
    OFFSET,
    PROJECT,
    confirm_all,
    connected,
    season,
    visit_entry,
)
from tests.contract_bindings.field_register.queries import QueryBinding, returns, survey_exists
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import (
    COORDINATOR,
    NEAR,
    NOW,
    ORGANISATION,
    RegisterWorld,
    typed_time,
)

READ_AT: Final = dt.datetime(2026, 10, 19, 17, 40, tzinfo=dt.UTC)
"""When the scene's last read of the project happened."""

CARDS: Final = ("CAM12_R1", "cam-012_r1")
"""Two spellings of one memory card that the register holds."""

FORM: Final = tuple(
    FormQuestion(position=int(match.question.split("_")[0]), title=match.question)
    for match in sorted(MAPPING, key=lambda m: m.question)
)
"""The form's questions, each one that the mapping holds."""


def scene(world: RegisterWorld, *, new_question: bool = True) -> SurveyId:
    """Arrange the connected project, its imported season and one new placement.

    Args:
        world: The test's world.
        new_question: Whether the form also asks «14_Observaciones», which the mapping lacks.

    Returns:
        The survey of the import.
    """
    connected(world)
    world.service.save_form_mapping(COORDINATOR, set(MAPPING))
    world.epicollect.questions = list(FORM)
    if new_question:
        world.epicollect.questions.append(FormQuestion(position=14, title=NOTES))
    survey = world.survey()
    season(world)
    world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset({survey})))
    placement = visit_entry(
        40, VisitAction.PLACEMENT, typed_time(2026, 5, 2, 9, 0), camera="CAM 302", station="ST42"
    )
    # ST42 stands about 5 km from ST41, so the 30 m reach of any station leaves it new (UC-13 V9.2).
    world.epicollect.add(dataclasses.replace(placement, gps_reading=NEAR))
    with world.own.bound():
        for spelling in CARDS:
            MemoryCardRow.create(
                id=str(uuid.uuid4()), identifier=spelling, organisation=str(ORGANISATION)
            )
    world.epicollect.read_at = READ_AT
    return survey


def request(survey: SurveyId) -> ImportRequest:
    """Give the request of the scene's import, at UTC minus five."""
    return ImportRequest(
        register_file=None, period=None, utc_offset=OFFSET, surveys=frozenset({survey})
    )


def visit_of(world: RegisterWorld, action: VisitAction) -> VisitId:
    """Give the scene's visit of CAM 301 with this action."""
    (row,) = world.rows(VisitRow, VisitRow.action == action.value)
    return VisitId(uuid.UUID(row.id))


def entry_of(world: RegisterWorld, action: VisitAction) -> str:
    """Give Epicollect's identifier of the entry that registered the visit with this action."""
    visit = visit_of(world, action)
    (row,) = world.rows(EpicollectEntryRow, EpicollectEntryRow.visit == str(visit))
    return str(row.identifier)


def _surveys_exist(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2 of the import's queries: every survey exists, and a time zone is given."""
    a_request = arguments["request"]
    return isinstance(a_request, ImportRequest) and all(
        survey_exists(world, survey) for survey in a_request.surveys
    )


def _holds(*_: object) -> bool:
    """Read a precondition that the scene meets by its construction, such as P3 without a file."""
    return True


def _no_changed_question(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P4 of get_import_preview: the form's questions match the saved mapping."""
    del arguments
    return [q.title for q in world.epicollect.questions] == [q.title for q in FORM]


def _camera_and_station(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2 and P3 of get_existing_registration: the camera is live and the station exists."""
    cameras = world.rows(CameraRow, CameraRow.id == str(arguments["camera"]))
    stations = world.rows(StationRow, StationRow.id == str(arguments["station"]))
    return len(stations) == 1 and len(cameras) == 1 and cameras[0].deleted_at is None


def _named_visits_exist(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2 of list_deployment_rebuilds: every visit that the changes name exists."""
    changes = arguments["visit_changes"]
    assert isinstance(changes, VisitChanges)
    named = {c.visit for c in changes.answer_choices} | {d.visit for d in changes.visit_deletions}
    return all(world.rows(VisitRow, VisitRow.id == str(visit)) for visit in named)


def _a_plain_call(
    arrange: Callable[[RegisterWorld, SurveyId], Arguments], *, new_question: bool = True
) -> Callable[[RegisterWorld], Arguments]:
    """Give the plain call of a query over the scene, with the coordinator as its actor."""

    def plain(world: RegisterWorld) -> Arguments:
        survey = scene(world, new_question=new_question)
        return {"coordinator": COORDINATOR, **arrange(world, survey)}

    return plain


def _excel_matrix(world: RegisterWorld, _survey: SurveyId) -> Arguments:
    """Write an invented spreadsheet, a ZIP archive as Excel writes one."""
    matrix = world.folder / "matrix_2025.xlsx"
    with zipfile.ZipFile(matrix, "w") as archive:
        archive.writestr("xl/workbook.xml", "<workbook/>")
    return {"register_file": str(matrix)}


def _season_entries(world: RegisterWorld, _survey: SurveyId) -> Arguments:
    rows = world.rows(EpicollectEntryRow)
    return {"entries": {EpicollectEntryId(row.id) for row in rows}}


def _registered_by_the_coordinator(
    world: RegisterWorld, arguments: Arguments, result: object
) -> bool:
    """Read the result: the three entries, each imported by the coordinator at the clock's time."""
    del world
    entries = arguments["entries"]
    assert isinstance(entries, set)
    expected = [
        RegisteredEntry(entry=entry, registered_by=COORDINATOR, registered_at=NOW)
        for entry in entries
    ]
    return isinstance(result, list) and sorted(result, key=repr) == sorted(expected, key=repr)


def _twice_placed(world: RegisterWorld, survey: SurveyId) -> Arguments:
    """Place CAM 302 a second time, with no retrieval between."""
    world.epicollect.add(
        visit_entry(
            41,
            VisitAction.PLACEMENT,
            typed_time(2026, 7, 2, 9, 0),
            camera="CAM 302",
            station="ST43",
        )
    )
    return {"request": request(survey)}


def _missing_retrieval(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    """Read the result: the first deployment of CAM 302 misses its retrieval, and only it."""
    del world, arguments
    return isinstance(result, list) and [d.kind for d in result] == [DoubtKind.MISSING_RETRIEVAL]


def _the_placement(world: RegisterWorld, _survey: SurveyId) -> Arguments:
    (camera,) = world.rows(CameraRow, CameraRow.identifier == "CAM 301")
    (station,) = world.rows(StationRow, StationRow.code == "ST41")
    return {
        "camera": CameraId(uuid.UUID(camera.id)),
        "station": StationId(uuid.UUID(station.id)),
        "day": dt.date(2026, 3, 2),
        "action": VisitAction.PLACEMENT,
    }


def _registered_placement(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    """Read the result: the placement, which the coordinator imported, and no other entry."""
    del arguments
    return result == ExistingRegistration(
        registered_visit=visit_of(world, VisitAction.PLACEMENT),
        registered_by=COORDINATOR,
        registered_at=NOW,
        entry_not_registered=None,
    )


def _changed_revision(world: RegisterWorld, survey: SurveyId) -> Arguments:
    """Change the revision in Epicollect: the team now answers that the camera was on."""
    identifier = entry_of(world, VisitAction.REVISION)
    (key,) = [k for k, e in world.epicollect.entries.items() if e.identifier == identifier]
    edited = world.epicollect.entries[key]
    world.epicollect.entries[key] = dataclasses.replace(
        edited, camera_on=True, uploaded_at=edited.uploaded_at + dt.timedelta(days=30)
    )
    return {"request": request(survey)}


def _camera_on_changed(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    """Read the result: the revision's answer on the camera, held «no», now «yes»."""
    del arguments
    return isinstance(result, list) and [
        (c.visit, c.question, c.held_answer, c.epicollect_answer, c.coordinator_answer)
        for c in result
    ] == [(visit_of(world, VisitAction.REVISION), "6_Encendida", "no", "yes", None)]


def _retrieval_deleted(world: RegisterWorld, _survey: SurveyId) -> Arguments:
    deletion = VisitDeletion(
        visit=visit_of(world, VisitAction.RETRIEVAL), delete=True, move_card_to=None
    )
    return {
        "visit_changes": VisitChanges(
            answer_choices=(), visit_deletions=(deletion,), doubt_resolutions=()
        )
    }


def _reopened(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    """Read the result: without its retrieval, the deployment runs on from its placement."""
    del world, arguments
    if not isinstance(result, list) or len(result) != 1:
        return False
    (rebuild,) = result
    assert isinstance(rebuild, DeploymentRebuild)
    placed = dt.datetime(2026, 3, 2, 14, 0, tzinfo=dt.UTC)
    return (rebuild.before.start, rebuild.after.start, rebuild.after.end, rebuild.doubts) == (
        placed,
        placed,
        None,
        (),
    ) and rebuild.before.end is not None


def _form_lists(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    """Read the result: the scene's camera, station and card, and the card's other spelling."""
    del world, arguments
    return isinstance(result, FormLists) and (
        result.cameras,
        result.stations,
        result.cards,
        result.other_card_spellings,
        result.proposed_questions,
    ) == (
        ("CAM 301",),
        ("ST41",),
        ("CAM12_R1",),
        ("cam-012_r1",),
        (VisitAnswerKind.CLOCK_FOUND_WRONG, VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION),
    )


def _revision_gone(world: RegisterWorld, _survey: SurveyId) -> Arguments:
    """Delete the revision's entry from the project."""
    identifier = entry_of(world, VisitAction.REVISION)
    world.epicollect.entries = {
        k: e for k, e in world.epicollect.entries.items() if e.identifier != identifier
    }
    return {}


def _revision_kept(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    """Read the result: no other visit repeats the revision, so PACHA suggests keeping it."""
    del arguments
    return isinstance(result, list) and [
        (s.visit.visit, s.suggestion, s.repeating_visit) for s in result
    ] == [(visit_of(world, VisitAction.REVISION), DeletedEntryAction.KEEP_VISIT, None)]


def _new_placement(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    """Read the result: one new deployment of CAM 302 at ST42, both proposed as new."""
    del world, arguments
    if not isinstance(result, ImportPreview):
        return False
    shown = [(b.camera_label, b.station_label, b.end, b.doubts) for b in result.deployments]
    return (
        shown == [("CAM 302", "ST42", None, ())]
        and [(g.camera, g.proposed_new, g.spellings) for g in result.cameras]
        == [(None, True, frozenset({"CAM 302"}))]
        and [g.proposed_new for g in result.stations] == [True]
    )


def _kept_notes(world: RegisterWorld, _survey: SurveyId) -> Arguments:
    """Keep a typed note with its recording at the revision too."""
    world.kept_answer(
        visit_of(world, VisitAction.REVISION), "Fallen tree", recording=Fingerprint("ab" * 32)
    )
    return {}


def _connection_world(world: RegisterWorld, survey: SurveyId) -> Arguments:
    """Read the project once, at the scene's reading time."""
    world.service.get_import_preview(COORDINATOR, request(survey))
    return {}


BINDINGS: Final = {
    "get_register_file_problem": QueryBinding(
        plain=_a_plain_call(_excel_matrix),
        meets={"P1": coordinator_holds_role},
        result=returns(RegisterFileProblem.EXCEL_MATRIX),
    ),
    "list_registered_entries": QueryBinding(
        plain=_a_plain_call(_season_entries),
        meets={"P1": coordinator_holds_role, "P2": _holds},
        result=_registered_by_the_coordinator,
    ),
    "list_import_doubts": QueryBinding(
        plain=_a_plain_call(_twice_placed, new_question=False),
        meets={"P1": coordinator_holds_role, "P2": _surveys_exist},
        result=_missing_retrieval,
    ),
    "get_existing_registration": QueryBinding(
        plain=_a_plain_call(_the_placement),
        meets={"P1": coordinator_holds_role, "P2": _camera_and_station, "P3": _camera_and_station},
        result=_registered_placement,
    ),
    "list_changed_questions": QueryBinding(
        plain=_a_plain_call(lambda _world, _survey: {"register_file": None}),
        meets={"P1": coordinator_holds_role},
        result=returns([ChangedQuestion(question=NOTES, change=QuestionChange.NEW)]),
    ),
    "get_epicollect_connection": QueryBinding(
        plain=_a_plain_call(_connection_world, new_question=False),
        meets={"P1": coordinator_holds_role},
        result=returns(
            EpicollectConnectionView(
                state=EpicollectConnectionState.CONNECTED,
                project_name=PROJECT,
                last_read_at=READ_AT,
                failure=None,
            )
        ),
    ),
    "list_visit_answer_changes": QueryBinding(
        plain=_a_plain_call(_changed_revision),
        meets={"P1": coordinator_holds_role, "P2": _surveys_exist},
        result=_camera_on_changed,
    ),
    "list_deployment_rebuilds": QueryBinding(
        plain=_a_plain_call(_retrieval_deleted),
        meets={"P1": coordinator_holds_role, "P2": _named_visits_exist},
        result=_reopened,
    ),
    "get_form_lists": QueryBinding(
        plain=_a_plain_call(lambda _world, _survey: {}),
        meets={"P1": coordinator_holds_role},
        result=_form_lists,
    ),
    "list_visits_deleted_in_epicollect": QueryBinding(
        plain=_a_plain_call(_revision_gone),
        meets={"P1": coordinator_holds_role},
        result=_revision_kept,
    ),
    "get_import_preview": QueryBinding(
        plain=_a_plain_call(
            lambda _world, survey: {"request": request(survey)}, new_question=False
        ),
        meets={
            "P1": coordinator_holds_role,
            "P2": _surveys_exist,
            "P3": _holds,
            "P4": _no_changed_question,
        },
        result=_new_placement,
    ),
    "list_form_questions": QueryBinding(
        plain=_a_plain_call(lambda _world, _survey: {}),
        meets={"P1": coordinator_holds_role, "P2": _holds},
        result=returns([*FORM, FormQuestion(position=14, title=NOTES)]),
    ),
    "get_register_erasure_preview": QueryBinding(
        plain=_a_plain_call(_kept_notes),
        meets={"P1": coordinator_holds_role},
        result=returns(RegisterErasurePreview(visits=2, typed_notes=2, recordings=1)),
    ),
}
"""The binding of each import query, by the operation's name."""
