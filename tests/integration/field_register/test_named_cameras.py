"""confirm_import records the cameras that a swap or her resolutions name, over the real file.

A swap ends the deployment of the camera taken out and starts that of the camera brought at
the same station, and her resolution of a doubt may name a camera that takes visits
(UC-13 E14.1, D-613, D-649, D-652).
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.field_register.errors import EntryAlreadyRegistered
from pacha.field_register.import_views import planned_camera_id
from pacha.field_register.tables import (
    CameraEventRow,
    DeploymentRow,
    PeriodWithoutWorkRow,
)
from pacha.shared_kernel.dtos import BuiltDeployment, GroupingCorrection, ImportDoubt
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    DeploymentState,
    DoubtKind,
    EndCause,
    GroupingKind,
    VisitAction,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import CameraId, DeploymentId
from tests.contract_bindings.field_register.epicollect import connected, request, visit_entry
from tests.support.field_register import COORDINATOR, NEAR, RegisterWorld, typed_time
from tests.support.import_confirmation import (
    add_entry,
    at_offset,
    camera_correction,
    codes_of,
    confirm,
    deployment_of,
    grouping_correction,
    recorded_of,
    shown_of,
    visits_of,
)
from tests.support.named_scenes import (
    PLACED,
    REVISED,
    SWAPPED,
    Answer,
    add,
    apr,
    confirm_answers,
    events_of,
    held_by,
    mar,
    place_both,
    recorded_before,
    resolved,
    state_of,
)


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

        confirm_answers(world, (old, new))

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
        assert state_of(world, brought) is CameraState.DEPLOYED
        assert codes_of(world) == ["ST41"]


def test_a_swap_that_no_placement_opens_still_starts_the_camera_brought(tmp_path: Path) -> None:
    # The swap of CAM 301 is its first visit, so both deployments start at its moment, and the
    # label CAM 100 sorts before the label of the camera taken out.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.epicollect.add(visit_entry(1, VisitAction.SWAP, SWAPPED, brought="CAM 100"))
        world.epicollect.add(visit_entry(2, VisitAction.REVISION, REVISED, camera="CAM 100"))

        confirm_answers(world, shown_of(world))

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


@pytest.mark.parametrize("typed", [None, "CAM 301"], ids=["no camera", "the camera taken out"])
def test_a_swap_resolved_by_a_named_camera_takes_that_cameras_later_visits(
    tmp_path: Path, typed: str | None
) -> None:
    # The swap of 2 April names no camera brought, and CAM 302's revision of 20 April has no
    # placement. She names CAM 302 for the swap, so the revision joins the deployment that the
    # swap starts.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        world.epicollect.add(visit_entry(2, VisitAction.SWAP, SWAPPED, brought=typed))
        world.epicollect.add(visit_entry(3, VisitAction.REVISION, REVISED, camera="CAM 302"))
        shown = shown_of(world)

        confirm_answers(world, shown, {DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT: (camera, None)})

        ended = recorded_of(world, shown[0])
        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
        assert (row.previous, row.state) == (str(ended.id), DeploymentState.ACTIVE.value)
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [VisitAction.REVISION]
        assert ended.period.end == at_offset(SWAPPED)
        assert state_of(world, camera) is CameraState.DEPLOYED


def test_a_swap_with_no_camera_named_records_only_the_end_of_the_old_deployment(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        add_entry(world, 2, VisitAction.SWAP, SWAPPED)
        (shown,) = shown_of(world)

        confirm_answers(world, (shown,))

        assert len(world.rows(DeploymentRow)) == 1
        ended = recorded_of(world, shown)
        assert (ended.end_cause, ended.period.end) == (EndCause.SWAPPED, at_offset(SWAPPED))
        assert events_of(world, ended.camera) == [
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
        recorded = recorded_before(world, placement)
        world.epicollect.add(visit_entry(2, VisitAction.SWAP, SWAPPED, brought="CAM 302"))

        confirm_answers(world, shown_of(world))

        brought = world.camera_id("CAM 302")
        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(brought))
        assert (row.previous, row.utc_offset) == (
            str(recorded.id),
            world.rows(DeploymentRow, DeploymentRow.id == str(recorded.id))[0].utc_offset,
        )
        assert deployment_of(world, recorded.id).end_cause is EndCause.SWAPPED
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
        confirm_answers(world, (there,))
        add_entry(world, 2, VisitAction.PLACEMENT, PLACED)
        world.epicollect.add(visit_entry(3, VisitAction.SWAP, SWAPPED, brought="CAM 302"))
        old, new = shown_of(world)
        end = at_offset(typed_time(2026, 3, 30, 9, 0))

        confirm_answers(world, (old, new), {DoubtKind.MISSING_RETRIEVAL: (None, end)})

        assert [d.kind for d in new.doubts] == [DoubtKind.MISSING_RETRIEVAL]
        assert recorded_of(world, there).period.end == end
        assert state_of(world, camera) is CameraState.DEPLOYED


@pytest.mark.parametrize("side", [0, 1])
def test_one_side_of_a_swap_is_refused(tmp_path: Path, side: int) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        world.epicollect.add(visit_entry(2, VisitAction.SWAP, SWAPPED, brought="CAM 302"))
        shown = shown_of(world)
        before = world.snapshot()

        with pytest.raises(ValueError, match="confirm both or neither"):
            confirm_answers(world, shown, only=(shown[side],))

        assert world.snapshot() == before


@pytest.mark.parametrize("station", ["ST43", "ST44"])
def test_a_visit_without_deployment_goes_to_the_named_cameras_deployment(
    tmp_path: Path, station: str
) -> None:
    # CAM 301 is revised away from ST41, and she names CAM 302, which stands at ST43. A visit
    # typed ST44 stands away from CAM 302 too, and her choice of the camera decides it.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        place_both(world)
        add_entry(world, 3, VisitAction.REVISION, REVISED, station, NEAR)
        first, second = shown_of(world)

        confirm_answers(
            world, (first, second), {DoubtKind.VISIT_WITHOUT_DEPLOYMENT: (camera, None)}
        )

        assert visits_of(world, recorded_of(world, first).id) == [VisitAction.PLACEMENT]
        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
        ]


def test_an_entry_without_a_label_goes_among_the_named_cameras_visits(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 301")
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        world.epicollect.add(visit_entry(2, VisitAction.REVISION, REVISED, camera=""))
        shown = shown_of(world)

        confirm_answers(world, shown, {DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL: (camera, None)})

        (row,) = world.rows(DeploymentRow)
        assert row.camera == str(camera)
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
        ]


@pytest.mark.parametrize("typed_as", ["CAMCT5", "CAM  5"])
def test_a_camera_named_for_an_entry_without_a_label_joins_its_grouping(
    tmp_path: Path, typed_as: str
) -> None:
    # Her correction names the typed text, which the register reads as «CAM 5», and she names
    # CAM 77 for the visit without a label, so all three visits are CAM 77's (D-620). The form
    # with two spaces sorts before «CAM 5», so it would take that label's place if it counted.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 77")
        for number, action, when, label in (
            (1, VisitAction.PLACEMENT, PLACED, "CAM 5"),
            (2, VisitAction.REVISION, REVISED, ""),
            (3, VisitAction.RETRIEVAL, REVISED + dt.timedelta(days=9), "CAM 5"),
        ):
            found = visit_entry(number, action, when, camera=label)
            typed = typed_as if label else None
            world.epicollect.add(dataclasses.replace(found, camera_typed=typed))
        grouping = grouping_correction(GroupingKind.CAMERA, typed_as, camera=camera)
        shown = shown_of(world)

        confirm_answers(
            world,
            shown,
            {DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL: (camera, None)},
            corrections=(grouping,),
        )

        (row,) = world.rows(DeploymentRow)
        assert len(visits_of(world, DeploymentId(uuid.UUID(row.id)))) == 3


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
            confirm_answers(
                world, (shown,), {DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT: (camera, None)}
            )

        assert world.snapshot() == before


@pytest.mark.parametrize(
    ("choice", "refusal", "message"),
    [
        ("unknown", UnknownIdentifierError, "no camera"),
        ("deleted", ValueError, "is deleted"),
        ("deleted and grouped", ValueError, "is deleted"),
        ("own", ValueError, "another camera"),
    ],
)
def test_a_camera_that_no_resolution_may_name_is_refused(
    tmp_path: Path, choice: str, refusal: type[Exception], message: str
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = CameraId(uuid.uuid4())
        corrections: tuple[GroupingCorrection, ...] = ()
        if choice.startswith("deleted"):
            camera = world.camera("CAM 302")
            world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)
        if choice == "deleted and grouped":
            # A correction that groups a label to the camera restores it only when she says so.
            corrections = (camera_correction("CAM 302", camera),)
        if choice == "own":
            camera = world.camera("CAM 301")
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        add_entry(world, 2, VisitAction.SWAP, SWAPPED)
        (shown,) = shown_of(world)
        before = world.snapshot()

        with pytest.raises(refusal, match=message):
            confirm_answers(
                world,
                (shown,),
                {DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT: (camera, None)},
                corrections=corrections,
            )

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

        confirm_answers(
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
        shown = preview.deployments
        old = next(view for view in shown if view.camera_label == "CAM 301")
        assert {d.built_deployment for view in shown for d in view.doubts} == {old.built_deployment}
        confirm_answers(world, shown)
        assert held_by(world, "CAM 301")[0][0] == held_by(world, "CAM 302")[0][0] == "ST22-2"


@pytest.mark.parametrize("new", [False, True], ids=["grouped elsewhere", "confirmed as new"])
def test_a_camera_whose_label_her_grouping_gives_to_another_is_refused(
    tmp_path: Path,
    new: bool,  # noqa: FBT001  # The scene of the parameter.
) -> None:
    # The import types «CAM 302» for a camera that she groups to CAM 207, or confirms as new,
    # and she names the registered CAM 302 for the swap of CAM 301.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera, other = world.camera("CAM 302"), world.camera("CAM 207")
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.PLACEMENT, mar(1), "ST43", camera="CAM 302")
        add(world, 3, VisitAction.SWAP, apr(2))
        correction = camera_correction("CAM 302", other)
        if new:
            correction = correction.model_copy(update={"camera": None, "confirmed_as_new": True})
        before = world.snapshot()

        with pytest.raises(ValueError, match="gives the label CAM 302 to another camera"):
            confirm_answers(
                world,
                shown_of(world),
                {DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT: (camera, None)},
                corrections=(correction,),
            )

        assert world.snapshot() == before


def test_a_camera_that_her_correction_restores_may_be_named(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.SWAP, apr(2))

        confirm_answers(
            world,
            shown_of(world),
            {DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT: (camera, None)},
            corrections=(camera_correction("CAM 302", camera, restore=True),),
        )

        assert held_by(world, "CAM 302") == [("ST41", [])]
        assert state_of(world, camera) is CameraState.DEPLOYED


@pytest.mark.parametrize("unlabelled", [True, False], ids=["no label", "another camera"])
def test_a_named_camera_that_meets_registered_entries_is_refused(
    tmp_path: Path,
    unlabelled: bool,  # noqa: FBT001  # The scene of the parameter.
) -> None:
    # She confirms the placement of CAM 302 first, and then names that camera for a revision at
    # its station. The revision of CAM 303 beside its registered placement stays out.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.camera("CAM 304")
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.PLACEMENT, mar(1), "ST43", camera="CAM 302")
        add(world, 3, VisitAction.PLACEMENT, mar(1), "ST45", camera="CAM 303")
        confirm_answers(world, tuple(b for b in shown_of(world) if b.camera_label != "CAM 301"))
        camera = world.camera_id("CAM 302")
        label = "" if unlabelled else "CAM 301"
        add(world, 4, VisitAction.REVISION, apr(20), "ST43", camera=label)
        add(world, 5, VisitAction.REVISION, apr(20), "ST45", camera="CAM 303")
        add(world, 6, VisitAction.PLACEMENT, mar(3), "ST43", camera="CAM 304")
        shown = tuple(b for b in shown_of(world) if b.camera_label != "CAM 303")
        kind = (
            DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL
            if unlabelled
            else DoubtKind.VISIT_WITHOUT_DEPLOYMENT
        )
        before = world.snapshot()

        with pytest.raises(EntryAlreadyRegistered):
            confirm_answers(world, shown, {kind: (camera, None)})

        assert world.snapshot() == before
        confirm_answers(world, shown, {kind: (world.camera_id("CAM 304"), None)})
        assert held_by(world, "CAM 304")


@pytest.mark.parametrize("third", ["CAM 301", "CAM 100"])
def test_two_swaps_typed_with_one_time_preview_and_record_their_chain(
    tmp_path: Path, third: str
) -> None:
    # CAM 301 is swapped for CAM 302, which is swapped at once for CAM 301 again or for
    # CAM 100, whose label sorts before both.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.SWAP, apr(2), brought="CAM 302")
        add(world, 3, VisitAction.SWAP, apr(2), camera="CAM 302", brought=third)

        confirm_answers(world, shown_of(world))

        rows = world.rows(DeploymentRow)
        assert len(rows) == 3  # The deployment placed and one for each swap.
        assert len({r.previous for r in rows} - {None}) == 2  # A chain.


@pytest.mark.parametrize(
    "scene", ["the deployment ended", "the deployment started", "the end of a chain"]
)
def test_every_side_of_a_swap_shows_the_doubts_of_all_sides(tmp_path: Path, scene: str) -> None:
    # CAM 303 is clean. Confirming every deployment without a doubt records it alone, since the
    # sides of the swap of CAM 301 show the doubt that one of them has.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        if scene != "the deployment ended":
            add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.SWAP, apr(2), brought="CAM 302")
        if scene == "the deployment started":
            add(world, 3, VisitAction.REVISION, apr(20), "ST44", camera="CAM 302")
        if scene == "the end of a chain":
            add(world, 3, VisitAction.SWAP, apr(10), camera="CAM 302", brought="CAM 304")
            add(world, 4, VisitAction.REVISION, apr(20), "ST44", camera="CAM 304")
        add(world, 5, VisitAction.PLACEMENT, mar(1), "ST45", camera="CAM 303")

        shown = shown_of(world)
        clean = tuple(view for view in shown if not view.doubts)
        sides = [view for view in shown if view.camera_label != "CAM 303"]

        assert [view.camera_label for view in clean] == ["CAM 303"]
        assert len({frozenset(d.doubt for d in view.doubts) for view in sides}) == 1
        confirm_answers(world, clean)
        assert len(world.rows(DeploymentRow)) == 1


def test_unlabelled_visits_of_two_cameras_each_go_to_their_own(tmp_path: Path) -> None:
    # CAM 302 stands at ST41 and CAM 303 at ST43, and each has one revision without a label.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        first, second = world.camera("CAM 302"), world.camera("CAM 303")
        add(world, 1, VisitAction.PLACEMENT, mar(1), camera="CAM 302")
        add(world, 2, VisitAction.PLACEMENT, mar(1), "ST43", camera="CAM 303")
        add(world, 3, VisitAction.REVISION, apr(20), camera="")
        add(world, 4, VisitAction.REVISION, apr(25), "ST43", camera="")
        answers: dict[DoubtKind, Answer] = {
            DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL: (first, None),
            DoubtKind.VISIT_WITHOUT_DEPLOYMENT: (second, None),
        }

        confirm_answers(world, shown_of(world), answers)

        visits = [VisitAction.PLACEMENT, VisitAction.REVISION]
        assert held_by(world, "CAM 302") == [("ST41", visits)]
        assert held_by(world, "CAM 303") == [("ST43", visits)]


def test_a_camera_for_a_missing_label_that_gets_no_visit_is_refused(tmp_path: Path) -> None:
    # The one entry is a move without a label, whose two doubts each take a camera.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        first, second = world.camera("CAM 302"), world.camera("CAM 304")
        add(world, 1, VisitAction.RELOCATION, mar(2), camera="")
        answers: dict[DoubtKind, Answer] = {
            DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL: (first, None),
            DoubtKind.VISIT_WITHOUT_DEPLOYMENT: (second, None),
        }
        shown = shown_of(world)
        before = world.snapshot()

        with pytest.raises(ValueError, match="for its missing label"):
            confirm_answers(world, shown, answers)

        assert world.snapshot() == before


def test_a_visit_goes_to_the_recorded_deployment_of_a_camera_that_no_entry_types(
    tmp_path: Path,
) -> None:
    # CAM 303 stands at ST43 since 2 March, outside the second import's entries.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        placed = add(world, 1, VisitAction.PLACEMENT, mar(2), "ST43", camera="CAM 303")
        confirm_answers(world, shown_of(world))
        del world.epicollect.entries[placed.id]
        add(world, 2, VisitAction.PLACEMENT, mar(5))
        add(world, 3, VisitAction.REVISION, apr(20), "ST43")
        camera = world.camera_id("CAM 303")

        confirm_answers(
            world, shown_of(world), {DoubtKind.VISIT_WITHOUT_DEPLOYMENT: (camera, None)}
        )

        assert held_by(world, "CAM 303") == [
            ("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION])
        ]


def test_a_visit_moved_into_a_recorded_deployment_keeps_her_answers_to_it(
    tmp_path: Path,
) -> None:
    # CAM 302 stands at ST41 in the register. Her camera puts a revision without a label before
    # the revision that the preview showed first, and a later placement leaves it open.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        placed = add(world, 1, VisitAction.PLACEMENT, mar(2), camera="CAM 302")
        recorded = recorded_before(world, placed)
        add(world, 2, VisitAction.REVISION, apr(2), camera="")
        add(world, 3, VisitAction.REVISION, apr(20), camera="CAM 302")
        add(world, 4, VisitAction.PLACEMENT, apr(25), "ST43", camera="CAM 302")
        camera = world.camera_id("CAM 302")
        shown = shown_of(world)

        def named(_: BuiltDeployment, doubt: ImportDoubt) -> Answer:
            return camera if doubt.kind is DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL else None, None

        confirm(world, shown, resolved(shown, {recorded.id: at_offset(apr(22))}, named))

        assert deployment_of(world, recorded.id).period.end == at_offset(apr(22))


def test_a_later_import_joins_the_camera_that_a_registered_swap_brought(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.SWAP, apr(2), brought="CAM 302")
        shown = shown_of(world)
        assert shown[0].visits[1].camera_brought == camera
        confirm_answers(world, shown)
        add(world, 3, VisitAction.REVISION, apr(20), camera="CAM 302")

        confirm_answers(world, shown_of(world))

        assert held_by(world, "CAM 302") == [("ST41", [VisitAction.REVISION])]


def test_a_camera_brought_by_a_swap_may_be_moved_later(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.SWAP, apr(2), brought="CAM 302")
        add(world, 3, VisitAction.RELOCATION, apr(20), "ST43", camera="CAM 302")

        confirm_answers(world, shown_of(world))

        assert held_by(world, "CAM 302") == [
            ("ST41", []),
            ("ST43", [VisitAction.RELOCATION]),
        ]


def test_the_camera_brought_stands_where_the_camera_taken_out_stood(tmp_path: Path) -> None:
    # The swap of CAM 301 at ST41 types ST43, and CAM 302 is revised at ST41.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.SWAP, apr(2), "ST43", brought="CAM 302")
        add(world, 3, VisitAction.REVISION, apr(20), camera="CAM 302")

        shown = shown_of(world)
        started = next(view for view in shown if view.camera_label == "CAM 302")
        old = next(view for view in shown if view.camera_label == "CAM 301")
        # The swap typed at ST43 is in doubt on the deployment it ends, and nothing else is.
        assert started.station_label == "ST41"
        assert {d.built_deployment for d in started.doubts} == {old.built_deployment}
        confirm_answers(world, shown)

        assert held_by(world, "CAM 302") == [("ST41", [VisitAction.REVISION])]
