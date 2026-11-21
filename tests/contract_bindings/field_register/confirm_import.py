"""The contract binding of confirm_import: the deployments of an Epicollect import are recorded.

The plain scene imports one season of an invented camera, CAM 301, at a new station, ST41: a
placement that answers every optional question, a revision that found the camera off and a
retrieval. The arranged scenes restore a deleted camera, group a misspelt label to its camera,
and end an open deployment on the date she gave (UC-13 V9, E14, D-647, D-652, D-789).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable
from typing import Final

from pacha.field_register.domain import (
    Camera,
    CameraEvent,
    Carcass,
    ControlPhoto,
    Deployment,
    EpicollectEntry,
    KeptAnswer,
    PeriodWithoutWork,
    Purpose,
    Station,
    Visit,
)
from pacha.field_register.imports import doubt_id, plan_import
from pacha.field_register.tables import (
    CameraEventRow,
    CameraRow,
    CameraSpellingRow,
    CarcassRow,
    ControlPhotoRow,
    DeploymentRow,
    EpicollectEntryRow,
    KeptAnswerRow,
    PeriodWithoutWorkRow,
    PurposeRow,
    PurposeVisitsRow,
    StationRow,
    SurveyDeploymentsRow,
    SurveyRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import DoubtResolution, GroupingCorrection, ImportConfirmation
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    ControlPhotoSource,
    DeploymentState,
    DoubtKind,
    GroupingKind,
    VisitAction,
)
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, SurveyId
from tests.contract_bindings.field_register.cameras import deleted
from tests.contract_bindings.field_register.epicollect import (
    NOTES,
    OFFSET,
    confirm_all,
    one,
    season,
    visit_entry,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    Reading,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, NOW, ORGANISATION, RegisterWorld, typed_time

LABEL: Final = "CAM 301"
STATION: Final = "ST41"
PLACED_AT: Final = dt.datetime(2026, 3, 2, 14, 0, tzinfo=dt.UTC)
REVISED_AT: Final = dt.datetime(2026, 3, 20, 15, 0, tzinfo=dt.UTC)
RETRIEVED_AT: Final = dt.datetime(2026, 4, 15, 16, 0, tzinfo=dt.UTC)
MISSPELT: Final = "Cam-216"
END_DATE: Final = dt.datetime(2026, 7, 1, 17, 0, tzinfo=dt.UTC)


def _call(world: RegisterWorld) -> Arguments:
    season(world)
    return {"coordinator": COORDINATOR, "confirmation": confirm_all(world, _surveys(world))}


def _surveys(world: RegisterWorld) -> frozenset[SurveyId]:
    rows = world.rows(SurveyRow)
    return frozenset(SurveyId(uuid.UUID(row.id)) for row in rows) or frozenset({world.survey()})


def _with(arguments: Arguments, **changes: object) -> Arguments:
    confirmation = arguments["confirmation"]
    assert isinstance(confirmation, ImportConfirmation)  # Every arrangement passes one.
    return {**arguments, "confirmation": confirmation.model_copy(update=changes)}


def _registered_already(world: RegisterWorld) -> Arguments:
    arguments = _call(world)
    confirmation = arguments["confirmation"]
    assert isinstance(confirmation, ImportConfirmation)  # _call passes one.
    world.service.confirm_import(COORDINATOR, confirmation)
    return arguments


def _restoring(world: RegisterWorld) -> Arguments:
    camera = deleted(world, "CAM 302")
    season(world, 11, camera="CAM 302", station="ST42")
    correction = GroupingCorrection(
        kind=GroupingKind.CAMERA,
        typed_label="CAM 302",
        camera=camera,
        station=None,
        memory_card=None,
        confirmed_as_new=False,
        restore_deleted_camera=True,
    )
    arguments = {"coordinator": COORDINATOR, "confirmation": confirm_all(world, _surveys(world))}
    return _with(arguments, grouping_corrections=(correction,))


def _grouping(world: RegisterWorld) -> Arguments:
    camera = world.camera("CAM 216")
    season(world, 21, camera=MISSPELT, station="ST43")
    correction = GroupingCorrection(
        kind=GroupingKind.CAMERA,
        typed_label=MISSPELT,
        camera=camera,
        station=None,
        memory_card=None,
        confirmed_as_new=False,
        restore_deleted_camera=False,
    )
    arguments = {"coordinator": COORDINATOR, "confirmation": confirm_all(world, _surveys(world))}
    return _with(arguments, grouping_corrections=(correction,))


def _ending_open(world: RegisterWorld) -> Arguments:
    # CAM 207 runs at ST22 since 15 May 2026, and the register places it at ST50 in August
    # with no retrieval between: a missing retrieval that she resolves with an end date.
    camera = world.camera()
    world.deployment(camera, frozenset({world.survey()}))
    placement = visit_entry(31, VisitAction.PLACEMENT, typed_time(2026, 8, 1, 9, 0))
    world.epicollect.add(
        dataclasses.replace(placement, camera_label="CAM 207", station_name="ST50")
    )
    resolution = DoubtResolution(
        doubt=doubt_id(DoubtKind.MISSING_RETRIEVAL, _open_of(world, camera).id),
        accepted_fix=True,
        end_date=END_DATE,
        camera=None,
    )
    arguments = {"coordinator": COORDINATOR, "confirmation": confirm_all(world, _surveys(world))}
    return _with(arguments, doubt_resolutions=(resolution,))


def _open_of(world: RegisterWorld, camera: CameraId) -> Deployment:
    return one(world, DeploymentRow, Deployment, DeploymentRow.camera == str(camera))


def _confirmation(arguments: Arguments) -> ImportConfirmation:
    confirmation = arguments["confirmation"]
    assert isinstance(confirmation, ImportConfirmation)  # Every arrangement passes one.
    return confirmation


def _scene_holds(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2: the surveys and corrected objects exist, and each deployment is planned."""
    confirmation = _confirmation(arguments)
    surveys = {uuid.UUID(row.id) for row in world.rows(SurveyRow, SurveyRow.deleted_at.is_null())}
    cameras = {uuid.UUID(row.id) for row in world.rows(CameraRow)}
    plan = plan_import(world.epicollect.read_entries(confirmation.request), OFFSET)
    return (
        set(confirmation.request.surveys) <= surveys
        and all(g.camera in cameras for g in confirmation.grouping_corrections if g.camera)
        and confirmation.confirmed_deployments <= {b.id for b in plan}
    )


def _doubts_resolved(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P3: each planned doubt, and each open deployment of a placed camera, has its answer."""
    confirmation = _confirmation(arguments)
    resolved = {r.doubt for r in confirmation.doubt_resolutions}
    plan = plan_import(world.epicollect.read_entries(confirmation.request), OFFSET)
    doubts = {b.doubt() for b in plan if b.id in confirmation.confirmed_deployments}
    labels = {b.built.camera_label for b in plan}
    for row in world.rows(DeploymentRow, DeploymentRow.state == DeploymentState.ACTIVE.value):
        (camera,) = world.rows(CameraRow, CameraRow.id == row.camera)
        if camera.identifier in labels:
            doubts.add(doubt_id(DoubtKind.MISSING_RETRIEVAL, DeploymentId(uuid.UUID(row.id))))
    return doubts - {None} <= resolved


def _camera(world: RegisterWorld) -> Camera:
    return one(world, CameraRow, Camera, CameraRow.identifier == LABEL)


def _deployment(world: RegisterWorld) -> Deployment:
    camera = _camera(world).id
    return one(world, DeploymentRow, Deployment, DeploymentRow.camera == str(camera))


def _visit(world: RegisterWorld, action: VisitAction) -> Visit:
    deployment = _deployment(world).id
    where = (VisitRow.deployment == str(deployment)) & (VisitRow.action == action.value)
    return one(world, VisitRow, Visit, where)


def _placement(world: RegisterWorld) -> Visit:
    return _visit(world, VisitAction.PLACEMENT)


def _entries(world: RegisterWorld) -> list[EpicollectEntry]:
    deployment = str(_deployment(world).id)
    visits = {row.id for row in world.rows(VisitRow, VisitRow.deployment == deployment)}
    with world.own.bound():
        rows = [row for row in world.rows(EpicollectEntryRow) if row.visit in visits]
    return [
        one(world, EpicollectEntryRow, EpicollectEntry, EpicollectEntryRow.id == r.id) for r in rows
    ]


def _registration(world: RegisterWorld) -> CameraEvent:
    where = (CameraEventRow.camera == str(_camera(world).id)) & (
        CameraEventRow.kind == CameraEventKind.REGISTERED.value
    )
    return one(world, CameraEventRow, CameraEvent, where)


def _retrieval_event(world: RegisterWorld) -> CameraEvent:
    where = (CameraEventRow.camera == str(_camera(world).id)) & (
        CameraEventRow.kind == CameraEventKind.RETRIEVED_AND_WORKING.value
    )
    return one(world, CameraEventRow, CameraEvent, where)


def _station(world: RegisterWorld) -> Station:
    return one(world, StationRow, Station, StationRow.code == STATION)


def _period(world: RegisterWorld) -> PeriodWithoutWork:
    where = PeriodWithoutWorkRow.deployment == str(_deployment(world).id)
    return one(world, PeriodWithoutWorkRow, PeriodWithoutWork, where)


def _purpose(world: RegisterWorld) -> Purpose:
    return one(world, PurposeRow, Purpose, PurposeRow.name == "Cebo")


def _carcass(world: RegisterWorld) -> Carcass:
    return one(world, CarcassRow, Carcass, CarcassRow.visit == str(_placement(world).id))


def _kept(world: RegisterWorld) -> KeptAnswer:
    return one(world, KeptAnswerRow, KeptAnswer, KeptAnswerRow.visit == str(_placement(world).id))


def _photos(world: RegisterWorld) -> list[ControlPhoto]:
    rows = world.rows(ControlPhotoRow)
    return [one(world, ControlPhotoRow, ControlPhoto, ControlPhotoRow.id == r.id) for r in rows]


def _reads(read: Callable[[RegisterWorld], bool]) -> Reading:
    return lambda world, _args: read(world)


def _code_alone(world: RegisterWorld) -> bool:
    deployment = _deployment(world)
    codes = [row.code for row in world.rows(DeploymentRow, DeploymentRow.deleted_at.is_null())]
    return bool(deployment.code) and codes.count(deployment.code) == 1


def _visits_kept(world: RegisterWorld) -> bool:
    moments = {
        action: _visit(world, action).moment
        for action in (VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL)
    }
    return moments == {
        VisitAction.PLACEMENT: PLACED_AT,
        VisitAction.REVISION: REVISED_AT,
        VisitAction.RETRIEVAL: RETRIEVED_AT,
    }


def _entry_fields(world: RegisterWorld) -> set[tuple[str, dt.datetime, dt.datetime]]:
    return {(e.identifier, e.created_at, e.uploaded_at) for e in _entries(world)}


def _entries_read(world: RegisterWorld) -> bool:
    wanted = {
        (entry.identifier, entry.created_at, entry.uploaded_at)
        for entry in world.epicollect.entries.values()
    }
    return _entry_fields(world) == wanted


_HOLDS: Final[dict[str, Callable[[RegisterWorld], bool]]] = {
    "Q1": lambda world: len(world.rows(CameraRow, CameraRow.identifier == LABEL)) == 1,
    "Q2": lambda world: _camera(world).identifier == LABEL,
    "Q3": lambda world: _camera(world).organisation == ORGANISATION,
    "Q4": lambda world: _registration(world).camera == _camera(world).id,
    "Q5": lambda world: _registration(world).kind is CameraEventKind.REGISTERED,
    "Q6": lambda world: _registration(world).date == NOW.date(),
    "Q7": lambda world: _registration(world).camera == _camera(world).id,
    "Q8": lambda world: len(world.rows(StationRow, StationRow.code == STATION)) == 1,
    "Q9": lambda world: _station(world).code == STATION,
    "Q10": lambda world: _station(world).organisation == ORGANISATION,
    "Q11": lambda world: _deployment(world).camera == _camera(world).id,
    "Q12": _code_alone,
    "Q13": lambda world: (
        _deployment(world).period.start == PLACED_AT
        and _deployment(world).period.end == RETRIEVED_AT
    ),
    "Q14": lambda world: _deployment(world).utc_offset == OFFSET,
    "Q15": lambda world: _deployment(world).camera == _camera(world).id,
    "Q16": lambda world: _deployment(world).station == _station(world).id,
    "Q17": lambda world: (
        {
            row.survey
            for row in world.rows(SurveyDeploymentsRow)
            if row.deployment == str(_deployment(world).id)
        }
        == {row.id for row in world.rows(SurveyRow)}
    ),
    "Q18": lambda world: (
        len(world.rows(VisitRow, VisitRow.deployment == str(_deployment(world).id)))
        == len(world.epicollect.entries)
    ),
    "Q19": _visits_kept,
    "Q20": _visits_kept,
    "Q21": lambda world: _placement(world).deployment == _deployment(world).id,
    "Q22": lambda world: _visit(world, VisitAction.REVISION).camera_on is False,
    "Q23": lambda world: _placement(world).clock_found_wrong is True,
    "Q24": lambda world: (
        _placement(world).camera_time_before_correction == PLACED_AT - dt.timedelta(minutes=20)
    ),
    "Q25": lambda world: len(_entries(world)) == len(world.epicollect.entries),
    "Q26": _entries_read,
    "Q27": _entries_read,
    "Q28": _entries_read,
    "Q29": lambda world: {e.imported_at for e in _entries(world)} == {NOW},
    "Q30": lambda world: {e.station_name for e in _entries(world)} == {STATION},
    "Q31": lambda world: (
        {e.visit for e in _entries(world)}
        == {
            uuid.UUID(row.id)
            for row in world.rows(VisitRow, VisitRow.deployment == str(_deployment(world).id))
        }
    ),
    "Q32": lambda world: {e.imported_by for e in _entries(world)} == {COORDINATOR},
    "Q33": lambda world: _period(world).found_at == _visit(world, VisitAction.REVISION).id,
    "Q34": lambda world: (
        _period(world).period.start == PLACED_AT and _period(world).period.end == REVISED_AT
    ),
    "Q35": lambda world: _period(world).deployment == _deployment(world).id,
    "Q36": lambda world: _period(world).found_at == _visit(world, VisitAction.REVISION).id,
    "Q37": lambda world: _retrieval_event(world).camera == _camera(world).id,
    "Q38": lambda world: _retrieval_event(world).kind is CameraEventKind.RETRIEVED_AND_WORKING,
    "Q39": lambda world: _retrieval_event(world).date == dt.date(2026, 4, 15),
    "Q40": lambda world: _retrieval_event(world).camera == _camera(world).id,
    "Q41": lambda world: _retrieval_event(world).visit == _visit(world, VisitAction.RETRIEVAL).id,
    "Q42": lambda world: (
        _deployment(world).ending_event == _retrieval_event(world).id
        and _deployment(world).state is DeploymentState.ENDED
    ),
    "Q43": lambda world: (
        [(row.purpose, row.visit) for row in world.rows(PurposeVisitsRow)]
        == [(str(_purpose(world).id), str(_placement(world).id))]
    ),
    "Q44": lambda world: len(world.rows(PurposeRow)) == 1,
    "Q45": lambda world: _purpose(world).name == "Cebo",
    "Q46": lambda world: _purpose(world).organisation == ORGANISATION,
    "Q47": lambda world: len(world.rows(CarcassRow)) == 1,
    "Q48": lambda world: _carcass(world).supplied is True,
    "Q49": lambda world: _carcass(world).visit == _placement(world).id,
    "Q50": lambda world: _carcass(world).animal == "goat",
    "Q51": lambda world: _carcass(world).weight == 12.5,
    "Q52": lambda world: _carcass(world).state == "fresh",
    "Q53": lambda world: len(world.rows(KeptAnswerRow)) == 1,
    "Q54": lambda world: _kept(world).question == NOTES,
    "Q55": lambda world: _kept(world).visit == _placement(world).id,
    "Q56": lambda world: _kept(world).text == "Heavy rain all week",
    # The placement's entry names its two control photos (UC-13 V9.2, D-1036).
    "Q57": lambda world: len(_photos(world)) == 2,
    "Q58": lambda world: {p.source for p in _photos(world)} == {ControlPhotoSource.VISIT_ENTRY},
    "Q59": lambda world: {p.visit for p in _photos(world)} == {_placement(world).id},
}


def _restored(world: RegisterWorld) -> bool:
    (row,) = world.rows(CameraRow, CameraRow.identifier == "CAM 302")
    deployments = world.rows(DeploymentRow, DeploymentRow.camera == row.id)
    return row.deleted_at is None and len(deployments) == 1


def _spelt(world: RegisterWorld) -> bool:
    (camera,) = world.rows(CameraRow, CameraRow.identifier == "CAM 216")
    spellings = [(row.text, row.camera) for row in world.rows(CameraSpellingRow)]
    deployments = world.rows(DeploymentRow, DeploymentRow.camera == camera.id)
    return spellings == [(MISSPELT, camera.id)] and len(deployments) == 1


def _ended_on_her_date(world: RegisterWorld) -> bool:
    (camera,) = world.rows(CameraRow, CameraRow.identifier == "CAM 207")
    rows = world.rows(DeploymentRow, DeploymentRow.camera == camera.id)
    with world.own.bound():
        periods = sorted(
            (d.period.start, d.period.end)
            for d in (one(world, DeploymentRow, Deployment, DeploymentRow.id == r.id) for r in rows)
        )
    return [end for _start, end in periods] == [END_DATE, None]


open_world = opener(
    Binding(
        plain=_call,
        arranged={
            "X1": _registered_already,
            "Q60": _restoring,
            "Q61": _grouping,
            "Q62": _grouping,
            "Q63": _grouping,
            "Q64": _ending_open,
        },
        meets={"P1": coordinator_holds_role, "P2": _scene_holds, "P3": _doubts_resolved},
        holds={
            **{code: _reads(read) for code, read in _HOLDS.items()},
            "Q60": _reads(_restored),
            "Q61": _reads(_spelt),
            "Q62": _reads(_spelt),
            "Q63": _reads(_spelt),
            "Q64": _reads(_ended_on_her_date),
        },
    )
)
