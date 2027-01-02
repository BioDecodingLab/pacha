"""The walk follows a swap to the camera it brings, and her resolutions name cameras as they fit.

A swap ends one deployment and starts another at the same station (D-613, D-649), and each doubt
of UC-13 E14.1 takes the resolution that its case needs (D-652).
"""

import dataclasses
import datetime as dt
import uuid

import pytest

from pacha.field_register.domain import Entry
from pacha.field_register.import_doubts import (
    Naming,
    RecordedRun,
    ShownDeployment,
    SwappedIn,
    WalkPlaces,
    proposed_stations,
    walk_import,
)
from pacha.field_register.import_views import STATION_JOIN_DEFAULTS, planned_visit_id
from pacha.field_register.named_cameras import (
    CameraLabels,
    Walked,
    date_the_earlier,
    naming_of,
    refuse_unresolved,
)
from pacha.shared_kernel.dtos import (
    BuiltDeployment,
    DoubtResolution,
    ImportConfirmation,
    ImportDoubt,
    ImportRequest,
)
from pacha.shared_kernel.enumerations import DoubtKind, VisitAction
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, ImportDoubtId, StationId
from tests.contract_bindings.field_register.epicollect import visit_entry
from tests.support.field_register import NEAR, typed_time

_OFFSET = dt.timedelta(hours=-5)
_PLACES = WalkPlaces(stations=(), limits=STATION_JOIN_DEFAULTS, proposed={})


def _entry(
    number: int,
    action: VisitAction,
    day: int,
    camera: str = "CAM 301",
    brought: str | None = None,
) -> Entry:
    typed = typed_time(2026, 3, day, 9, 0)
    return visit_entry(number, action, typed, camera=camera, brought=brought)


def _places(*entries: Entry) -> WalkPlaces:
    """Give the places of a walk over these entries, with the stations that it proposes."""
    proposed = proposed_stations(entries, _OFFSET, _PLACES.stations, _PLACES.limits)
    return dataclasses.replace(_PLACES, proposed=proposed)


def _walk(
    *entries: Entry,
    held: tuple[Entry, ...] = (),
    recorded: dict[str, RecordedRun] | None = None,
) -> list[ShownDeployment]:
    held_ids = [e.identifier for e in held]
    return walk_import(entries, _OFFSET, _places(*entries), recorded or {}, held=held_ids)


def _kinds(shown: ShownDeployment) -> list[DoubtKind]:
    return [doubt.kind for doubt in shown.doubts]


def _visits(shown: ShownDeployment) -> list[str]:
    return [visit.entry.identifier for visit in shown.planned.built.visits]


def test_a_chain_of_swaps_starts_each_camera_where_the_first_one_stood() -> None:
    # CAM 301 is swapped for CAM 100, and CAM 100 later for CAM 301 again, whose label sorts
    # after the camera it replaces.
    placed = _entry(1, VisitAction.PLACEMENT, 2)
    first = _entry(2, VisitAction.SWAP, 5, brought="CAM 100")
    second = _entry(3, VisitAction.SWAP, 9, "CAM 100", brought="CAM 301")
    revised = _entry(4, VisitAction.REVISION, 12)

    shown = _walk(revised, second, first, placed)

    started = {s.follows.entry: s for s in shown if s.follows is not None}
    one, two = started[first.identifier], started[second.identifier]
    old = next(s for s in shown if s.follows is None)
    assert (one.follows, two.follows) == (
        SwappedIn(deployment=old.planned.id, entry=first.identifier),
        SwappedIn(deployment=one.planned.id, entry=second.identifier),
    )
    assert (one.planned.built.camera_label, two.planned.built.camera_label) == (
        "CAM 100",
        "CAM 301",
    )
    assert _visits(one) == [second.identifier]
    assert _visits(two) == [revised.identifier]
    assert [_kinds(s) for s in shown] == [[], [], []]


def test_a_swap_that_the_register_holds_starts_no_deployment() -> None:
    # The register has CAM 302's deployment, which its new revision continues.
    swap = _entry(1, VisitAction.SWAP, 5, brought="CAM 302")
    revised = _entry(2, VisitAction.REVISION, 9, "CAM 302")
    running = RecordedRun(
        deployment=DeploymentId(uuid.uuid4()),
        start=dt.datetime(2026, 3, 5, 9, 0, tzinfo=dt.timezone(_OFFSET)),
        station=StationId(uuid.uuid4()),
        station_code="ST41",
    )

    shown = _walk(swap, revised, held=(swap,), recorded={"CAM 302": running})

    assert [s.follows for s in shown] == [None, None]
    assert shown[1].planned.id == running.deployment


def test_a_swap_that_names_the_camera_it_takes_out_brings_none() -> None:
    swap = _entry(2, VisitAction.SWAP, 5, brought="CAM 301")

    shown = _walk(_entry(1, VisitAction.PLACEMENT, 2), swap)

    assert [_kinds(s) for s in shown] == [[DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT]]


def test_a_swap_given_to_the_camera_that_it_brings_brings_none() -> None:
    swap = _entry(2, VisitAction.SWAP, 5, brought="CAM 302")

    naming = Naming(cameras={swap.identifier: "CAM 302"})

    assert naming.brought_by(swap) is None


def test_a_camera_brought_while_its_deployment_is_open_misses_that_retrieval() -> None:
    other = _entry(1, VisitAction.PLACEMENT, 1, "CAM 302")
    swap = _entry(3, VisitAction.SWAP, 5, brought="CAM 302")

    shown = _walk(other, _entry(2, VisitAction.PLACEMENT, 2), swap)

    open_one = next(s for s in shown if _visits(s) == [other.identifier])
    assert open_one.planned.missing_retrieval


def test_a_move_after_a_swap_measures_from_the_swaps_reading() -> None:
    swap = _entry(2, VisitAction.SWAP, 5, brought="CAM 302")
    far = dataclasses.replace(_entry(3, VisitAction.RELOCATION, 9, "CAM 302"), gps_reading=NEAR)

    shown = _walk(_entry(1, VisitAction.PLACEMENT, 2), swap, far)

    assert _kinds(shown[-1]) == [DoubtKind.MOVE_TO_NEW_STATION]


def _doubt(kind: DoubtKind, entry: str | None = None) -> ImportDoubt:
    return ImportDoubt(
        doubt=ImportDoubtId(uuid.uuid4()),
        kind=kind,
        reason="An invented reason.",
        proposed_fix="An invented fix.",
        built_deployment=DeploymentId(uuid.uuid4()),
        visit=None if entry is None else planned_visit_id(entry),
    )


def _view(shown: ShownDeployment, *doubts: ImportDoubt) -> BuiltDeployment:
    built = shown.planned.built
    return BuiltDeployment(
        built_deployment=shown.planned.id,
        camera_label=built.camera_label,
        station_label=shown.planned.station_label,
        start=built.start,
        end=built.end,
        visits=(),
        doubts=doubts,
    )


def _confirmation(
    ids: frozenset[DeploymentId], *resolutions: DoubtResolution
) -> ImportConfirmation:
    return ImportConfirmation(
        request=ImportRequest(
            period=None, register_file=None, utc_offset=_OFFSET, surveys=frozenset()
        ),
        grouping_corrections=(),
        confirmed_deployments=ids,
        doubt_resolutions=resolutions,
    )


def _answer(
    doubt: ImportDoubt,
    camera: CameraId | None = None,
    end: dt.datetime | None = None,
    *,
    accepted: bool = True,
) -> DoubtResolution:
    return DoubtResolution(doubt=doubt.doubt, accepted_fix=accepted, end_date=end, camera=camera)


_CAMERA = CameraId(uuid.uuid4())
_OTHER_CAMERA = CameraId(uuid.uuid4())
_DATE = dt.datetime(2026, 4, 1, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    ("kind", "camera", "end", "accepted", "refusal"),
    [
        (DoubtKind.MISSING_RETRIEVAL, _CAMERA, None, True, "takes no camera"),
        (DoubtKind.MOVE_TO_NEW_STATION, _CAMERA, None, True, "takes no camera"),
        (DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL, None, None, True, "needs the camera"),
        (DoubtKind.SAME_CAMERA_AT_TWO_PLACES, None, None, True, "one of the two"),
        (DoubtKind.SAME_CAMERA_AT_TWO_PLACES, _CAMERA, _DATE, True, "one of the two"),
        (DoubtKind.VISIT_WITHOUT_DEPLOYMENT, None, None, False, "only with its proposed fix"),
        (DoubtKind.PLACEMENT_NOT_IN_REGISTER, None, None, False, "only with its proposed fix"),
        (DoubtKind.VISIT_WITHOUT_DEPLOYMENT, _CAMERA, None, False, None),
        (DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT, None, None, False, None),
        (DoubtKind.SAME_CAMERA_AT_TWO_PLACES, None, _DATE, False, None),
    ],
)
def test_each_case_takes_the_resolution_that_it_needs(
    kind: DoubtKind,
    camera: CameraId | None,
    end: dt.datetime | None,
    accepted: bool,  # noqa: FBT001  # A row of the table of cases.
    refusal: str | None,
) -> None:
    (shown,) = _walk(_entry(1, VisitAction.PLACEMENT, 2))
    doubt = _doubt(kind)
    confirmation = _confirmation(
        frozenset({shown.planned.id}), _answer(doubt, camera, end, accepted=accepted)
    )

    if refusal is None:
        refuse_unresolved([_view(shown, doubt)], confirmation)
    else:
        with pytest.raises(ValueError, match=refusal):
            refuse_unresolved([_view(shown, doubt)], confirmation)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ((_CAMERA, None), (None, _DATE)),
        ((None, _DATE), (None, _DATE + dt.timedelta(days=1))),
        ((_CAMERA, None), (_OTHER_CAMERA, None)),
    ],
    ids=["a camera and a date", "two dates", "two cameras"],
)
def test_two_answers_to_one_case_of_two_places_are_refused(
    one: tuple[CameraId | None, dt.datetime | None],
    other: tuple[CameraId | None, dt.datetime | None],
) -> None:
    revised = _entry(2, VisitAction.REVISION, 5)
    (shown,) = _walk(_entry(1, VisitAction.PLACEMENT, 2), revised)
    first = _doubt(DoubtKind.SAME_CAMERA_AT_TWO_PLACES, revised.identifier)
    second = _doubt(DoubtKind.SAME_CAMERA_AT_TWO_PLACES, revised.identifier)
    walked = Walked(shown=[shown], views={shown.planned.id: _view(shown, first, second)})
    confirmation = _confirmation(
        frozenset({shown.planned.id}), _answer(first, *one), _answer(second, *other)
    )
    labels = CameraLabels(named={_CAMERA: "CAM 302", _OTHER_CAMERA: "CAM 303"}, known={})

    with pytest.raises(ValueError, match="take one answer"):
        naming_of(walked, confirmation, labels, _PLACES)


def test_two_cameras_for_one_visit_are_refused() -> None:
    # The placement at ST43 has no label, so the whole deployment takes one camera, while her
    # answer for the two places of that unlabelled camera names another for the same visit.
    placed = _entry(1, VisitAction.PLACEMENT, 2, "")
    again = dataclasses.replace(
        _entry(2, VisitAction.PLACEMENT, 5, ""), station_name="ST43", gps_reading=None
    )
    revised = _entry(3, VisitAction.REVISION, 9, "")
    earlier, later = _walk(placed, again, revised)
    other = CameraId(uuid.uuid4())
    unlabelled = _doubt(DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL)
    two = _doubt(DoubtKind.SAME_CAMERA_AT_TWO_PLACES, revised.identifier)
    views = {earlier.planned.id: _view(earlier), later.planned.id: _view(later, unlabelled, two)}
    walked = Walked(shown=[earlier, later], views=views)
    confirmation = _confirmation(
        frozenset(views), _answer(unlabelled, _CAMERA), _answer(two, other)
    )
    labels = CameraLabels(named={_CAMERA: "CAM 302", other: "CAM 303"}, known={})

    with pytest.raises(ValueError, match="takes two cameras"):
        naming_of(walked, confirmation, labels, _places(placed, again, revised))


def test_a_swap_cannot_bring_the_camera_that_it_takes_out() -> None:
    swap = _entry(2, VisitAction.SWAP, 5, "")
    (shown,) = _walk(_entry(1, VisitAction.PLACEMENT, 2, ""), swap)
    unlabelled = _doubt(DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL)
    nameless = _doubt(DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT, swap.identifier)
    walked = Walked(shown=[shown], views={shown.planned.id: _view(shown, unlabelled, nameless)})
    confirmation = _confirmation(
        frozenset({shown.planned.id}), _answer(unlabelled, _CAMERA), _answer(nameless, _CAMERA)
    )
    labels = CameraLabels(named={_CAMERA: "CAM 302"}, known={})

    with pytest.raises(ValueError, match="takes out"):
        naming_of(walked, confirmation, labels, _PLACES)


def test_a_date_for_the_missing_retrieval_wins_over_the_date_for_two_places() -> None:
    placed = _entry(1, VisitAction.PLACEMENT, 2)
    again = _entry(2, VisitAction.PLACEMENT, 5)
    earlier, later = _walk(placed, again)
    missing = _doubt(DoubtKind.MISSING_RETRIEVAL)
    missing = missing.model_copy(update={"doubt": _own_doubt(earlier)})
    two = _doubt(DoubtKind.SAME_CAMERA_AT_TWO_PLACES, again.identifier)
    walked = Walked(
        shown=[earlier, later],
        views={
            earlier.planned.id: _view(earlier, missing),
            later.planned.id: _view(later, two),
        },
    )
    chosen = _DATE - dt.timedelta(days=1)
    confirmation = _confirmation(
        frozenset({earlier.planned.id, later.planned.id}),
        _answer(missing, end=chosen),
        _answer(two, end=_DATE),
    )

    dated = date_the_earlier(walked, confirmation)

    assert {r.doubt: r.end_date for r in dated.doubt_resolutions}[missing.doubt] == chosen


def _own_doubt(shown: ShownDeployment) -> ImportDoubtId:
    found = shown.planned.doubt()
    assert found is not None
    return found
