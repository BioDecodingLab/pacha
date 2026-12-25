"""confirm_import records the cameras that a swap or her resolutions name, over the real file.

A swap ends the deployment of the camera taken out and starts that of the camera brought at
the same station, and her resolution of a doubt may name a camera that takes visits
(UC-13 E14.1, D-613, D-649, D-652).
"""

import datetime as dt
import uuid
from collections.abc import Mapping
from pathlib import Path

import pytest

from pacha.field_register.import_views import planned_camera_id
from pacha.field_register.tables import (
    CameraEventRow,
    CameraRow,
    DeploymentRow,
    PeriodWithoutWorkRow,
)
from pacha.shared_kernel.dtos import (
    BuiltDeployment,
    DoubtResolution,
    GroupingCorrection,
    ImportDoubt,
)
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    DeploymentState,
    DoubtKind,
    EndCause,
    VisitAction,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import CameraId, DeploymentId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.epicollect import connected, request, visit_entry
from tests.support.field_register import COORDINATOR, NEAR, RegisterWorld, typed_time
from tests.support.import_confirmation import (
    add_entry,
    at_offset,
    camera_correction,
    codes_of,
    confirm,
    deployment_of,
    recorded_of,
    shown_of,
    visits_of,
)

PLACED = typed_time(2026, 3, 2, 9, 0)
SWAPPED = typed_time(2026, 4, 2, 9, 0)
REVISED = typed_time(2026, 4, 20, 9, 0)

type Answer = tuple[CameraId | None, dt.datetime | None]
"""Her answer to one kind of doubt: the camera she names and the end date she gives."""


def _confirm(
    world: RegisterWorld,
    shown: tuple[BuiltDeployment, ...],
    answers: Mapping[DoubtKind, Answer] | None = None,
    *,
    only: tuple[BuiltDeployment, ...] | None = None,
    corrections: tuple[GroupingCorrection, ...] = (),
) -> None:
    """Confirm deployments of the preview, accepting each fix and giving her answers."""
    given = answers or {}

    def resolved(doubt: ImportDoubt) -> DoubtResolution:
        camera, end = given.get(doubt.kind, (None, None))
        return DoubtResolution(doubt=doubt.doubt, accepted_fix=True, end_date=end, camera=camera)

    resolutions = tuple(resolved(d) for view in shown for d in view.doubts)
    confirm(world, only or shown, resolutions, corrections)


def _state(world: RegisterWorld, camera: CameraId) -> CameraState:
    (row,) = world.rows(CameraRow, CameraRow.id == str(camera))
    return CameraState(row.state)


def _events(world: RegisterWorld, camera: CameraId) -> list[CameraEventKind]:
    rows = world.rows(CameraEventRow, CameraEventRow.camera == str(camera))
    return sorted(CameraEventKind(row.kind) for row in rows)


def _place_both(world: RegisterWorld) -> None:
    """Put CAM 301 at ST41 and CAM 302 at ST43, each with its own placement."""
    add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
    other = visit_entry(
        2, VisitAction.PLACEMENT, typed_time(2026, 3, 1, 9, 0), camera="CAM 302", station="ST43"
    )
    world.epicollect.add(other)


@pytest.mark.parametrize("label", ["CAM 302", "CAM 100"])
def test_a_swap_that_names_the_camera_brought_starts_its_deployment_at_the_station(
    tmp_path: Path, label: str
) -> None:
    # CAM 301 is placed at ST41 on 2 March. On 2 April the team swaps it, found off, for
    # another camera, which they revise there on 20 April. The label CAM 100 sorts before the
    # label of the camera taken out, and its deployment still follows that one.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        swap = visit_entry(2, VisitAction.SWAP, SWAPPED, camera_on=False, brought=label)
        world.epicollect.add(swap)
        world.epicollect.add(visit_entry(3, VisitAction.REVISION, REVISED, camera=label))
        shown = shown_of(world)
        old = next(b for b in shown if b.camera_label == "CAM 301")
        new = next(b for b in shown if b.camera_label == label)

        _confirm(world, (old, new))

        ended, started = (
            recorded_of(world, old),
            world.rows(DeploymentRow, DeploymentRow.state == DeploymentState.ACTIVE.value),
        )
        (row,) = started
        brought = world.camera_id(label)
        move = at_offset(SWAPPED)
        assert [old.visits[1].camera_brought, new.visits[0].camera] == [
            planned_camera_id(label),
            planned_camera_id(label),
        ]
        assert (new.start, new.station_label, new.doubts) == (move, "ST41", ())
        assert (ended.state, ended.end_cause, ended.period.end) == (
            DeploymentState.ENDED,
            EndCause.SWAPPED,
            move,
        )
        assert ended.ending_event is not None
        assert visits_of(world, ended.id) == [VisitAction.PLACEMENT, VisitAction.SWAP]
        new_one = DeploymentId(uuid.UUID(row.id))
        assert visits_of(world, new_one) == [VisitAction.REVISION]
        assert (row.camera, row.station, row.previous) == (
            str(brought),
            str(ended.station),
            str(ended.id),
        )
        (swapping,) = world.rows(CameraEventRow, CameraEventRow.visit == row.starting_visit)
        assert swapping.kind == CameraEventKind.RETRIEVED_AND_FAILED.value
        assert not world.rows(PeriodWithoutWorkRow)
        assert _state(world, brought) is CameraState.DEPLOYED
        assert codes_of(world) == ["ST41"]


def test_a_swap_that_no_placement_opens_still_starts_the_camera_brought(tmp_path: Path) -> None:
    # The swap of CAM 301 is its first visit, so both deployments start at its moment, and the
    # label CAM 100 sorts before the label of the camera taken out.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.epicollect.add(visit_entry(1, VisitAction.SWAP, SWAPPED, brought="CAM 100"))
        world.epicollect.add(visit_entry(2, VisitAction.REVISION, REVISED, camera="CAM 100"))

        _confirm(world, shown_of(world))

        rows = {r.camera: r for r in world.rows(DeploymentRow)}
        old, new = rows[str(world.camera_id("CAM 301"))], rows[str(world.camera_id("CAM 100"))]
        assert new.previous == old.id


def test_a_later_swap_takes_the_offset_of_the_deployment_it_ends(tmp_path: Path) -> None:
    # A later import reads the swap at UTC minus four and chooses another survey than the
    # deployment of CAM 301 joined.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        joined, chosen = world.survey("Base"), world.survey("Fauna")
        placement = add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        first = request(frozenset({joined}))
        (shown,) = world.service.get_import_preview(COORDINATOR, first).deployments
        confirm(world, (shown,), (), asked=first)
        del world.epicollect.entries[placement.id]
        world.epicollect.add(visit_entry(2, VisitAction.SWAP, SWAPPED, brought="CAM 302"))
        offset = dt.timedelta(hours=-4)
        later = request(frozenset({chosen})).model_copy(update={"utc_offset": offset})
        offered = world.service.get_import_preview(COORDINATOR, later).deployments

        confirm(world, offered, (), asked=later)

        (row,) = world.rows(DeploymentRow, DeploymentRow.state == DeploymentState.ACTIVE.value)
        started = deployment_of(world, DeploymentId(uuid.UUID(row.id)))
        assert (started.utc_offset, started.surveys) == (first.utc_offset, frozenset({chosen}))


def test_a_swap_resolved_by_a_named_camera_takes_that_cameras_later_visits(
    tmp_path: Path,
) -> None:
    # The swap of 2 April names no camera brought, and CAM 302's revision of 20 April has no
    # placement. She names CAM 302 for the swap, so the revision joins the deployment that the
    # swap starts.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        add_entry(world, 2, VisitAction.SWAP, SWAPPED)
        world.epicollect.add(visit_entry(3, VisitAction.REVISION, REVISED, camera="CAM 302"))
        shown = shown_of(world)

        _confirm(world, shown, {DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT: (camera, None)})

        ended = recorded_of(world, shown[0])
        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
        assert (row.previous, row.state) == (str(ended.id), DeploymentState.ACTIVE.value)
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [VisitAction.REVISION]
        assert ended.period.end == at_offset(SWAPPED)
        assert _state(world, camera) is CameraState.DEPLOYED


def test_a_swap_with_no_camera_named_records_only_the_end_of_the_old_deployment(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        add_entry(world, 2, VisitAction.SWAP, SWAPPED)
        (shown,) = shown_of(world)

        _confirm(world, (shown,))

        assert len(world.rows(DeploymentRow)) == 1
        ended = recorded_of(world, shown)
        assert (ended.end_cause, ended.period.end) == (EndCause.SWAPPED, at_offset(SWAPPED))
        assert _events(world, ended.camera) == [
            CameraEventKind.REGISTERED,
            CameraEventKind.RETRIEVED_AND_WORKING,
        ]


def test_a_swap_that_a_later_import_reads_ends_the_recorded_deployment_and_opens_no_other(
    tmp_path: Path,
) -> None:
    # The first import records CAM 301 at ST41. The second reads a later period with only the
    # swap for CAM 302. Reading both periods then offers nothing, because the register holds
    # what the swap started.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        placement = add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        (first,) = shown_of(world)
        _confirm(world, (first,))
        recorded = recorded_of(world, first)
        del world.epicollect.entries[placement.id]
        world.epicollect.add(visit_entry(2, VisitAction.SWAP, SWAPPED, brought="CAM 302"))

        _confirm(world, shown_of(world))

        brought = world.camera_id("CAM 302")
        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(brought))
        assert (row.previous, row.utc_offset) == (
            str(recorded.id),
            world.rows(DeploymentRow, DeploymentRow.id == str(recorded.id))[0].utc_offset,
        )
        assert recorded_of(world, first).end_cause is EndCause.SWAPPED
        world.epicollect.add(placement)
        assert shown_of(world) == ()


def test_a_camera_brought_while_it_is_still_recorded_elsewhere_misses_that_retrieval(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        other = visit_entry(
            1, VisitAction.PLACEMENT, typed_time(2026, 3, 1, 9, 0), camera="CAM 302", station="ST43"
        )
        world.epicollect.add(other)
        (there,) = shown_of(world)
        _confirm(world, (there,))
        add_entry(world, 2, VisitAction.PLACEMENT, PLACED)
        world.epicollect.add(visit_entry(3, VisitAction.SWAP, SWAPPED, brought="CAM 302"))
        old, new = shown_of(world)
        end = at_offset(typed_time(2026, 3, 30, 9, 0))

        _confirm(world, (old, new), {DoubtKind.MISSING_RETRIEVAL: (None, end)})

        assert [d.kind for d in new.doubts] == [DoubtKind.MISSING_RETRIEVAL]
        assert recorded_of(world, there).period.end == end
        assert _state(world, camera) is CameraState.DEPLOYED


@pytest.mark.parametrize("side", [0, 1])
def test_one_side_of_a_swap_is_refused(tmp_path: Path, side: int) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        world.epicollect.add(visit_entry(2, VisitAction.SWAP, SWAPPED, brought="CAM 302"))
        shown = shown_of(world)
        before = world.snapshot()

        with pytest.raises(ValueError, match="confirm both or neither"):
            _confirm(world, shown, only=(shown[side],))

        assert world.snapshot() == before


def _two_places(world: RegisterWorld) -> tuple[BuiltDeployment, ...]:
    """Show CAM 301 placed at ST41, placed again at ST43 and then revised at ST41."""
    add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
    add_entry(world, 2, VisitAction.PLACEMENT, SWAPPED, "ST43", NEAR)
    add_entry(world, 3, VisitAction.REVISION, REVISED)
    return shown_of(world)


def test_a_camera_named_for_two_places_takes_the_later_placement(tmp_path: Path) -> None:
    # CAM 302 takes the placement at ST43, so CAM 301 stays at ST41 with its revision of
    # 20 April and misses no retrieval.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        shown = _two_places(world)

        _confirm(world, shown, {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (camera, None)})

        earlier = recorded_of(world, shown[0])
        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
        assert (earlier.state, earlier.period) == (
            DeploymentState.ACTIVE,
            Interval(at_offset(PLACED), None),
        )
        assert visits_of(world, earlier.id) == [VisitAction.PLACEMENT, VisitAction.REVISION]
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [VisitAction.PLACEMENT]
        assert row.state == DeploymentState.ACTIVE.value


def test_an_end_date_for_two_places_ends_the_earlier_deployment_of_one_camera(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        shown = _two_places(world)
        end = at_offset(typed_time(2026, 4, 1, 9, 0))

        _confirm(world, shown, {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (None, end)})

        earlier, later = (recorded_of(world, one) for one in shown)
        assert (earlier.state, earlier.period.end) == (DeploymentState.ENDED, end)
        assert earlier.camera == later.camera
        assert visits_of(world, later.id) == [VisitAction.PLACEMENT, VisitAction.REVISION]


def test_an_end_date_for_two_places_needs_the_earlier_deployment(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        shown = _two_places(world)
        end = at_offset(typed_time(2026, 4, 1, 9, 0))
        before = world.snapshot()

        with pytest.raises(ValueError, match="confirm that deployment too"):
            _confirm(
                world,
                shown,
                {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (None, end)},
                only=(shown[1],),
            )

        assert world.snapshot() == before


@pytest.mark.parametrize("station", ["ST43", "ST44"])
def test_a_visit_without_deployment_goes_to_the_named_cameras_deployment(
    tmp_path: Path, station: str
) -> None:
    # CAM 301 is revised away from ST41, and she names CAM 302, which stands at ST43. A visit
    # typed ST44 stands away from CAM 302 too, and her choice of the camera settles it.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        _place_both(world)
        add_entry(world, 3, VisitAction.REVISION, REVISED, station, NEAR)
        first, second = shown_of(world)

        _confirm(world, (first, second), {DoubtKind.VISIT_WITHOUT_DEPLOYMENT: (camera, None)})

        assert visits_of(world, recorded_of(world, first).id) == [VisitAction.PLACEMENT]
        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
        ]


def test_a_deployment_that_she_leaves_out_needs_no_answer_to_its_doubts(tmp_path: Path) -> None:
    # CAM 301 stands at two places, and she confirms only the deployment of CAM 303.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        add_entry(world, 2, VisitAction.PLACEMENT, SWAPPED, "ST43", NEAR)
        add_entry(world, 3, VisitAction.REVISION, REVISED)
        clean = visit_entry(4, VisitAction.PLACEMENT, PLACED, camera="CAM 303", station="ST45")
        world.epicollect.add(clean)
        (only,) = (b for b in shown_of(world) if b.camera_label == "CAM 303")

        confirm(world, (only,), ())

        (row,) = world.rows(DeploymentRow)
        assert row.camera == str(world.camera_id("CAM 303"))


def test_a_visit_at_a_third_place_stays_with_the_first_camera(tmp_path: Path) -> None:
    # CAM 301 stands at ST41, is placed at ST43 and is revised at ST41 and at ST44. CAM 302,
    # named for its two places, takes the later placement, and the visit at ST44 does not
    # belong to that place. She leaves out the deployment of CAM 303.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        add_entry(world, 2, VisitAction.PLACEMENT, SWAPPED, "ST43", NEAR)
        add_entry(world, 3, VisitAction.REVISION, REVISED)
        add_entry(world, 4, VisitAction.REVISION, typed_time(2026, 4, 25, 9, 0), "ST44", NEAR)

        clean = visit_entry(5, VisitAction.PLACEMENT, PLACED, camera="CAM 303", station="ST45")
        world.epicollect.add(clean)
        shown = shown_of(world)
        kept = tuple(b for b in shown if b.camera_label == "CAM 301")

        _confirm(world, shown, {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (camera, None)}, only=kept)

        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [VisitAction.PLACEMENT]
        cameras = {r.camera for r in world.rows(DeploymentRow)}
        assert cameras == {str(world.camera_id("CAM 301")), str(camera)}


def test_a_visit_moved_to_a_deployment_that_she_left_out_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        _place_both(world)
        add_entry(world, 3, VisitAction.REVISION, REVISED, "ST43", NEAR)
        first, second = shown_of(world)
        before = world.snapshot()

        with pytest.raises(ValueError, match="confirm them too"):
            _confirm(
                world,
                (first, second),
                {DoubtKind.VISIT_WITHOUT_DEPLOYMENT: (camera, None)},
                only=(first,),
            )

        assert world.snapshot() == before


def test_an_entry_without_a_label_goes_among_the_named_cameras_visits(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 301")
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        world.epicollect.add(visit_entry(2, VisitAction.REVISION, REVISED, camera=""))
        shown = shown_of(world)

        _confirm(world, shown, {DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL: (camera, None)})

        (row,) = world.rows(DeploymentRow)
        assert row.camera == str(camera)
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
        ]


def test_a_named_camera_that_gives_an_unseen_doubt_is_refused(tmp_path: Path) -> None:
    # CAM 302 already stands somewhere else, so naming it for the swap would leave that
    # deployment without its retrieval, which the preview never showed.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        world.deployment(camera, frozenset({world.survey()}))
        add_entry(world, 1, VisitAction.PLACEMENT, typed_time(2026, 11, 2, 9, 0))
        add_entry(world, 2, VisitAction.SWAP, typed_time(2026, 11, 20, 9, 0))
        (shown,) = shown_of(world)
        before = world.snapshot()

        with pytest.raises(ValueError, match="the preview did not show"):
            _confirm(world, (shown,), {DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT: (camera, None)})

        assert world.snapshot() == before


@pytest.mark.parametrize(
    ("choice", "refusal", "message"),
    [
        ("unknown", UnknownIdentifierError, "no camera"),
        ("deleted", ValueError, "is deleted"),
        ("own", ValueError, "another camera"),
    ],
)
def test_a_camera_that_no_resolution_may_name_is_refused(
    tmp_path: Path, choice: str, refusal: type[Exception], message: str
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = CameraId(uuid.uuid4())
        if choice == "deleted":
            camera = world.camera("CAM 302")
            world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)
        if choice == "own":
            camera = world.camera("CAM 301")
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        add_entry(world, 2, VisitAction.SWAP, SWAPPED)
        (shown,) = shown_of(world)
        before = world.snapshot()

        with pytest.raises(refusal, match=message):
            _confirm(world, (shown,), {DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT: (camera, None)})

        assert world.snapshot() == before


def test_a_named_camera_takes_the_label_that_her_correction_gave_it(tmp_path: Path) -> None:
    # The register types CAM 302 as «C302», which she groups to that camera in the same
    # confirmation, and she names CAM 302 for the revision of CAM 301 at ST43.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        other = visit_entry(
            2, VisitAction.PLACEMENT, typed_time(2026, 3, 1, 9, 0), camera="C302", station="ST43"
        )
        world.epicollect.add(other)
        add_entry(world, 3, VisitAction.REVISION, REVISED, "ST43", NEAR)
        correction = camera_correction("C302", camera)

        _confirm(
            world,
            shown_of(world),
            {DoubtKind.VISIT_WITHOUT_DEPLOYMENT: (camera, None)},
            corrections=(correction,),
        )

        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
        ]


def test_an_end_date_for_two_places_ends_the_recorded_deployment(tmp_path: Path) -> None:
    # The register holds CAM 301 at ST41. A later import places it at ST43 without a
    # retrieval, and then revises it at ST41.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        placement = add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        (first,) = shown_of(world)
        _confirm(world, (first,))
        recorded = recorded_of(world, first)
        del world.epicollect.entries[placement.id]
        add_entry(world, 2, VisitAction.PLACEMENT, SWAPPED, "ST43", NEAR)
        add_entry(world, 3, VisitAction.REVISION, REVISED)
        (later,) = shown_of(world)
        end = at_offset(typed_time(2026, 4, 1, 9, 0))

        _confirm(world, (later,), {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (None, end)})

        ended = deployment_of(world, recorded.id)
        assert (ended.state, ended.period.end) == (DeploymentState.ENDED, end)


def test_a_deployment_that_a_swap_starts_adds_no_station_grouping(tmp_path: Path) -> None:
    # The placement typed ST22 stands about 5 km from the listed ST22, so it proposes a new
    # station, which the deployment of the camera brought shares.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.deployment(world.camera("CAM 303"), frozenset({world.survey()}))
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED, "ST22", NEAR)
        world.epicollect.add(visit_entry(2, VisitAction.SWAP, SWAPPED, brought="CAM 302"))

        preview = world.service.get_import_preview(COORDINATOR, request(frozenset()))

        assert [(g.station, g.proposed_new) for g in preview.stations] == [(None, True)]
