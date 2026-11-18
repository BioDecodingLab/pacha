"""The contract binding of add_visit_by_hand: visits to «CAM 207», placed at «ST22» on 15 May.

Each guard has its own visit: a revision on 16 June, the same with the camera off or with a card,
a retrieval, a swap that brings «CAM 216», and a relocation to a new station «ST30».
"""

import datetime as dt
import uuid
from typing import Final

from pacha.field_register.tables import (
    CameraEventRow,
    CameraRow,
    DeploymentRow,
    PeriodWithoutWorkRow,
    StationRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import NewStation, NewVisit
from pacha.shared_kernel.enumerations import CameraEventKind, DeploymentState, VisitAction
from pacha.shared_kernel.identifiers import CardId, DeploymentId
from tests.contract_bindings.field_register.table import (
    Arguments,
    Arranger,
    Binding,
    Reading,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import (
    COORDINATOR,
    NEAR,
    ORGANISATION,
    PLACED,
    RegisterWorld,
    new_visit,
)

REVISED: Final = dt.datetime(2026, 6, 16, 15, 0, tzinfo=dt.UTC)
WORKED_UNTIL: Final = dt.datetime(2026, 6, 2, 23, 51, tzinfo=dt.UTC)
CARD: Final = CardId(uuid.UUID(int=41))
WRONG_CLOCK: Final = dt.datetime(2026, 6, 16, 9, 12, tzinfo=dt.UTC)
MOVED: Final = NewStation(code="ST30", location_name="Lower stream", coordinates=NEAR)


def _visit(args: Arguments) -> NewVisit:
    visit = args["visit"]
    assert isinstance(visit, NewVisit)  # Every arrangement below passes one.
    return visit


def _deployment(world: RegisterWorld) -> DeploymentId:
    return world.deployment(world.camera(), frozenset({world.survey()}))


def _with(action: VisitAction, **changes: object) -> Arranger:
    def arrange(world: RegisterWorld) -> Arguments:
        deployment = _deployment(world)
        given = dict(changes)
        # A swap names its camera by label, which becomes the camera's identifier in this world.
        if given.get("camera_brought") == "CAM 216":
            given["camera_brought"] = world.camera("CAM 216")
        world.cards.imported.add(CARD)
        # Media confirmed photos until 2 June, the last moment the camera is known to work.
        world.times.times[deployment] = WORKED_UNTIL
        visit = new_visit(action, REVISED, **given)
        return {"coordinator": COORDINATOR, "deployment": deployment, "visit": visit}

    return arrange


def _busy_camera(world: RegisterWorld) -> Arguments:
    arranged = _with(VisitAction.SWAP)(world)
    elsewhere = world.camera("CAM 216")
    world.deployment(elsewhere, frozenset({world.survey("Monitoring 2026 north")}))
    swap = _visit(arranged).model_copy(update={"camera_brought": elsewhere})
    return {**arranged, "visit": swap}


def _before_placement(world: RegisterWorld) -> Arguments:
    arranged = _with(VisitAction.REVISION)(world)
    early = _visit(arranged).model_copy(update={"moment": PLACED - dt.timedelta(days=14)})
    return {**arranged, "visit": early}


def _same_day(world: RegisterWorld) -> Arguments:
    arranged = _with(VisitAction.REVISION)(world)
    deployment = arranged["deployment"]
    assert isinstance(deployment, uuid.UUID)  # _with passes a DeploymentId.
    morning = new_visit(VisitAction.REVISION, REVISED - dt.timedelta(hours=5))
    world.service.add_visit_by_hand(COORDINATOR, DeploymentId(deployment), morning)
    return arranged


def _ended(world: RegisterWorld, args: Arguments) -> DeploymentRow:
    (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(args["deployment"]))
    return row


def _new_visit(world: RegisterWorld, args: Arguments) -> VisitRow:
    (row,) = world.rows(VisitRow, VisitRow.action == _visit(args).action.value)
    return row


def _period(world: RegisterWorld) -> PeriodWithoutWorkRow:
    (row,) = world.rows(PeriodWithoutWorkRow)
    return row


def _event(world: RegisterWorld) -> CameraEventRow:
    (row,) = world.rows(CameraEventRow, CameraEventRow.kind != CameraEventKind.REGISTERED.value)
    return row


def _started(world: RegisterWorld) -> DeploymentRow:
    (row,) = world.rows(DeploymentRow, DeploymentRow.state == DeploymentState.ACTIVE.value)
    return row


def _new_station(world: RegisterWorld) -> StationRow:
    (row,) = world.rows(StationRow, StationRow.code == "ST30")
    return row


def _camera(world: RegisterWorld, identifier: str) -> str:
    (row,) = world.rows(CameraRow, CameraRow.identifier == identifier)
    return str(row.id)


def _live_deployment(world: RegisterWorld, args: Arguments) -> bool:
    rows = world.rows(DeploymentRow, DeploymentRow.id == str(args["deployment"]))
    return len(rows) == 1 and rows[0].deleted_at is None


def _named_things_exist(world: RegisterWorld, args: Arguments) -> bool:
    visit = _visit(args)
    camera = visit.camera_brought is None or bool(
        world.rows(CameraRow, CameraRow.id == str(visit.camera_brought))
    )
    station = visit.station is None or bool(
        world.rows(StationRow, StationRow.id == str(visit.station))
    )
    return camera and station


def _action_names_its_parts(_world: RegisterWorld, args: Arguments) -> bool:
    visit = _visit(args)
    swap = visit.action is not VisitAction.SWAP or visit.camera_brought is not None
    move = visit.action is not VisitAction.RELOCATION or (
        (visit.station is None) != (visit.new_station is None)
    )
    return swap and move


def _starts_at_visit(world: RegisterWorld, _args: Arguments) -> bool:
    return _started(world).period == (
        f'{{"end":null,"start":"{REVISED.isoformat(timespec="microseconds")}"}}'
    )


_ARRANGED: Final[dict[str, Arranger]] = {
    "X1": _busy_camera,
    "X2": _before_placement,
    "X3": _same_day,
    "Q11": _with(VisitAction.REVISION, clock_found_wrong=True),
    "Q12": _with(VisitAction.REVISION, camera_time_before_correction=WRONG_CLOCK),
    "Q13": _with(VisitAction.REVISION, card_out=CARD),
    "Q14": _with(VisitAction.REVISION, card_in=CARD),
    **dict.fromkeys(
        ("Q1", "Q2", "Q3", "Q4", "Q5"), _with(VisitAction.RELOCATION, new_station=MOVED)
    ),
    **dict.fromkeys(("Q15", "Q16", "Q17", "Q18"), _with(VisitAction.REVISION, camera_on=False)),
    **dict.fromkeys(
        ("Q19", "Q20", "Q21", "Q22", "Q23", "Q24", "Q25"), _with(VisitAction.RETRIEVAL)
    ),
    **dict.fromkeys(
        (f"Q{n}" for n in range(26, 34)), _with(VisitAction.SWAP, camera_brought="CAM 216")
    ),
    **dict.fromkeys(
        (f"Q{n}" for n in range(34, 41)), _with(VisitAction.RELOCATION, new_station=MOVED)
    ),
}

_HOLDS: Final[dict[str, Reading]] = {
    "Q1": lambda world, _args: len(world.rows(StationRow)) == 2,  # ST22 and ST30.
    "Q2": lambda world, _args: _new_station(world).code == "ST30",
    "Q3": lambda world, _args: _new_station(world).organisation == str(ORGANISATION),
    "Q4": lambda world, _args: _new_station(world).location_name == "Lower stream",
    "Q5": lambda world, _args: _new_station(world).position == NEAR.model_dump_json(),
    "Q6": lambda world, args: _new_visit(world, args).added_by_hand,
    "Q7": lambda world, args: (
        _new_visit(world, args).moment == REVISED.isoformat(timespec="microseconds")
    ),
    "Q8": lambda world, args: _new_visit(world, args).action == _visit(args).action.value,
    "Q9": lambda world, args: _new_visit(world, args).deployment == str(args["deployment"]),
    "Q10": lambda world, args: _new_visit(world, args).camera_on is _visit(args).camera_on,
    "Q11": lambda world, args: _new_visit(world, args).clock_found_wrong is True,
    "Q12": lambda world, args: (
        _new_visit(world, args).camera_time_before_correction
        == WRONG_CLOCK.isoformat(timespec="microseconds")
    ),
    "Q13": lambda world, args: _new_visit(world, args).card_taken_out == str(CARD),
    "Q14": lambda world, args: _new_visit(world, args).card_put_in == str(CARD),
    "Q15": lambda world, _args: len(world.rows(PeriodWithoutWorkRow)) == 1,
    "Q16": lambda world, _args: (
        _period(world).period
        == (
            f'{{"end":"{REVISED.isoformat(timespec="microseconds")}",'
            f'"start":"{WORKED_UNTIL.isoformat(timespec="microseconds")}"}}'
        )
    ),
    "Q17": lambda world, args: _period(world).deployment == str(args["deployment"]),
    "Q18": lambda world, args: _period(world).found_at == _new_visit(world, args).id,
    "Q19": lambda world, _args: len(world.rows(CameraEventRow)) == 2,  # With the registration.
    "Q20": lambda world, _args: _event(world).kind == CameraEventKind.RETRIEVED_AND_WORKING.value,
    "Q21": lambda world, _args: _event(world).date == "2026-06-16",
    "Q22": lambda world, _args: _event(world).camera == _camera(world, "CAM 207"),
    "Q23": lambda world, args: _event(world).visit == _new_visit(world, args).id,
    "Q24": lambda world, args: _ended(world, args).ending_event == _event(world).id,
    "Q25": lambda world, args: (
        _ended(world, args).period
        == (
            f'{{"end":"{REVISED.isoformat(timespec="microseconds")}",'
            f'"start":"{PLACED.isoformat(timespec="microseconds")}"}}'
        )
    ),
    "Q26": lambda world, _args: len(world.rows(DeploymentRow)) == 2,  # The old and the new.
    "Q27": lambda world, _args: _started(world).code == "ST22 CAM 216 2026-06-16",
    "Q28": _starts_at_visit,
    "Q29": lambda world, args: _started(world).utc_offset == _ended(world, args).utc_offset,
    "Q30": lambda world, _args: _started(world).camera == _camera(world, "CAM 216"),
    "Q31": lambda world, args: _started(world).station == _ended(world, args).station,
    "Q32": lambda world, args: _started(world).previous == str(args["deployment"]),
    "Q33": lambda world, args: _started(world).starting_visit == _new_visit(world, args).id,
    "Q34": lambda world, _args: len(world.rows(DeploymentRow)) == 2,  # The old and the new.
    "Q35": lambda world, _args: _started(world).code == "ST30 CAM 207 2026-06-16",
    "Q36": _starts_at_visit,
    "Q37": lambda world, args: _started(world).utc_offset == _ended(world, args).utc_offset,
    "Q38": lambda world, _args: _started(world).camera == _camera(world, "CAM 207"),
    "Q39": lambda world, _args: _started(world).station == _new_station(world).id,
    "Q40": lambda world, args: _started(world).starting_visit == _new_visit(world, args).id,
}

open_world = opener(
    Binding(
        plain=_with(VisitAction.REVISION),
        arranged=_ARRANGED,
        meets={
            "P1": coordinator_holds_role,
            "P2": _live_deployment,
            "P3": _named_things_exist,
            "P4": _action_names_its_parts,
        },
        holds=_HOLDS,
    )
)
