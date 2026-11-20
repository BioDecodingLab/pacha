"""The contract binding of register_deployment_from_entries: three entries of a new camera.

The plain call registers CAM 207 at station ST22 from three entries: its placement, a revision that
found the camera off, and its retrieval with the camera working. That call meets the guard of every
postcondition, so each clause reads it.
"""

import datetime as dt
from typing import Final

from pacha.field_register.domain import Deployment, EpicollectEntry, PeriodWithoutWork, Visit
from pacha.field_register.records import entity_of
from pacha.field_register.tables import (
    CameraEventRow,
    CameraRow,
    DeploymentRow,
    EpicollectEntryRow,
    PeriodWithoutWorkRow,
    StationRow,
    VisitRow,
)
from pacha.shared_kernel.enumerations import CameraEventKind, VisitAction
from pacha.shared_kernel.identifiers import EpicollectEntryId, StationId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import (
    COORDINATOR,
    NOW,
    ORGANISATION,
    UTC_MINUS_5,
    RegisterWorld,
    entry,
    typed_time,
)

PLACED: Final = typed_time(2026, 2, 27, 9, 15)
REVISED: Final = typed_time(2026, 3, 28, 10, 0)
RETRIEVED: Final = typed_time(2026, 7, 2, 11, 30)
ENTRIES: Final = (
    entry(1, VisitAction.PLACEMENT, PLACED),
    entry(2, VisitAction.REVISION, REVISED, camera_on=False),
    entry(3, VisitAction.RETRIEVAL, RETRIEVED),
)


def _at(moment: dt.datetime) -> dt.datetime:
    return moment.replace(tzinfo=dt.timezone(UTC_MINUS_5))


def _arrange(world: RegisterWorld) -> tuple[StationId, set[EpicollectEntryId]]:
    # Another camera's deployment adds the station ST22 and gives the offset of UTC minus five.
    surveys = frozenset({world.survey()})
    station = world.station_of(world.deployment(world.camera("CAM 301"), surveys))
    return station, world.epicollect.add(*ENTRIES)


def _call(world: RegisterWorld) -> Arguments:
    station, entries = _arrange(world)
    return {"coordinator": COORDINATOR, "station": station, "entries": entries}


def _registered(world: RegisterWorld) -> Arguments:
    station, entries = _arrange(world)
    world.service.register_deployment_from_entries(COORDINATOR, station, entries)
    return {"coordinator": COORDINATOR, "station": station, "entries": entries}


def _camera(world: RegisterWorld) -> CameraRow:
    (row,) = world.rows(CameraRow, CameraRow.identifier == "CAM 207")
    return row


def _deployment(world: RegisterWorld) -> Deployment:
    (row,) = world.rows(DeploymentRow, DeploymentRow.camera == _camera(world).id)
    # A deployment reads its surveys from their link table, so the file must be bound.
    with world.own.bound():
        return entity_of(Deployment, row)


def _visits(world: RegisterWorld) -> list[Visit]:
    rows = world.rows(VisitRow, VisitRow.deployment == str(_deployment(world).id))
    return sorted((entity_of(Visit, row) for row in rows), key=lambda visit: visit.moment)


def _entries(world: RegisterWorld) -> list[EpicollectEntry]:
    rows = world.rows(EpicollectEntryRow)
    return sorted((entity_of(EpicollectEntry, row) for row in rows), key=lambda e: e.identifier)


def _period(world: RegisterWorld) -> PeriodWithoutWorkRow:
    (row,) = world.rows(PeriodWithoutWorkRow)
    return row


def _event(world: RegisterWorld, kind: CameraEventKind) -> CameraEventRow:
    (row,) = world.rows(
        CameraEventRow,
        CameraEventRow.camera == _camera(world).id,
        CameraEventRow.kind == kind.value,
    )
    return row


def _retrieval(world: RegisterWorld) -> CameraEventRow:
    return _event(world, CameraEventKind.RETRIEVED_AND_WORKING)


def _registration(world: RegisterWorld) -> CameraEventRow:
    return _event(world, CameraEventKind.REGISTERED)


def _station_exists(world: RegisterWorld, args: Arguments) -> bool:
    return bool(world.rows(StationRow, StationRow.id == str(args["station"])))


def _entries_exist(world: RegisterWorld, args: Arguments) -> bool:
    chosen = args["entries"]
    return isinstance(chosen, set) and all(
        EpicollectEntryId(key) in world.epicollect.entries for key in chosen
    )


def _codes_unique(world: RegisterWorld) -> bool:
    codes = [row.code for row in world.rows(DeploymentRow, DeploymentRow.deleted_at.is_null())]
    return len(codes) == len(set(codes)) == 2 and _deployment(world).code.startswith("ST22")


def _visit_of(world: RegisterWorld, action: VisitAction) -> Visit:
    (visit,) = [visit for visit in _visits(world) if visit.action is action]
    return visit


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": _registered},
        meets={
            "P1": coordinator_holds_role,
            "P2": _station_exists,
            "P3": _entries_exist,
        },
        holds={
            "Q1": lambda world, _args: len(world.rows(CameraRow)) == 2,
            "Q2": lambda world, _args: _camera(world).identifier == "CAM 207",
            "Q3": lambda world, _args: _camera(world).organisation == str(ORGANISATION),
            "Q4": lambda world, _args: _registration(world).visit is None,
            "Q5": lambda world, _args: (
                _registration(world).kind == CameraEventKind.REGISTERED.value
            ),
            "Q6": lambda world, _args: _registration(world).date == NOW.date().isoformat(),
            "Q7": lambda world, _args: _registration(world).camera == _camera(world).id,
            "Q8": lambda world, _args: len(world.rows(DeploymentRow)) == 2,
            "Q9": lambda world, _args: _codes_unique(world),
            "Q10": lambda world, _args: (
                _deployment(world).period.start == _at(PLACED)
                and _deployment(world).period.end == _at(RETRIEVED)
            ),
            "Q11": lambda world, _args: _deployment(world).utc_offset == UTC_MINUS_5,
            "Q12": lambda world, _args: str(_deployment(world).camera) == _camera(world).id,
            "Q13": lambda world, args: _deployment(world).station == args["station"],
            "Q14": lambda world, _args: len(_visits(world)) == len(ENTRIES),
            "Q15": lambda world, _args: (
                [visit.moment for visit in _visits(world)]
                == [_at(PLACED), _at(REVISED), _at(RETRIEVED)]
            ),
            "Q16": lambda world, _args: (
                [visit.action for visit in _visits(world)]
                == [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.RETRIEVAL]
            ),
            "Q17": lambda world, _args: all(
                visit.deployment == _deployment(world).id for visit in _visits(world)
            ),
            "Q18": lambda world, _args: (
                [visit.camera_on for visit in _visits(world)] == [True, False, True]
            ),
            "Q19": lambda world, _args: len(_entries(world)) == len(ENTRIES),
            "Q20": lambda world, _args: (
                [e.identifier for e in _entries(world)] == [e.identifier for e in ENTRIES]
            ),
            "Q21": lambda world, _args: (
                [e.created_at for e in _entries(world)] == [e.created_at for e in ENTRIES]
            ),
            "Q22": lambda world, _args: (
                [e.uploaded_at for e in _entries(world)] == [e.uploaded_at for e in ENTRIES]
            ),
            "Q23": lambda world, _args: all(e.imported_at == NOW for e in _entries(world)),
            "Q24": lambda world, _args: all(
                e.station_name == "Upper lookout" for e in _entries(world)
            ),
            "Q25": lambda world, _args: (
                [e.visit for e in _entries(world)] == [visit.id for visit in _visits(world)]
            ),
            "Q26": lambda world, _args: all(e.imported_by == COORDINATOR for e in _entries(world)),
            "Q27": lambda world, _args: len(world.rows(PeriodWithoutWorkRow)) == 1,
            "Q28": lambda world, _args: (
                entity_of(PeriodWithoutWork, _period(world)).period
                == Interval(_at(PLACED), _at(REVISED))
            ),
            "Q29": lambda world, _args: _period(world).deployment == str(_deployment(world).id),
            "Q30": lambda world, _args: (
                _period(world).found_at == str(_visit_of(world, VisitAction.REVISION).id)
            ),
            "Q31": lambda world, _args: _retrieval(world).camera == _camera(world).id,
            "Q32": lambda world, _args: (
                _retrieval(world).kind == CameraEventKind.RETRIEVED_AND_WORKING.value
            ),
            "Q33": lambda world, _args: _retrieval(world).date == RETRIEVED.date().isoformat(),
            "Q34": lambda world, _args: _retrieval(world).camera == _camera(world).id,
            "Q35": lambda world, _args: (
                _retrieval(world).visit == str(_visit_of(world, VisitAction.RETRIEVAL).id)
            ),
            "Q36": lambda world, _args: (
                str(_deployment(world).ending_event) == _retrieval(world).id
            ),
        },
    )
)
