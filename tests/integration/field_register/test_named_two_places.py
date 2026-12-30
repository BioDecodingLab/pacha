"""confirm_import records her answer to one camera at two places, over the real file.

She names a second camera, which takes what follows the placement or swap that split the
visits, or she keeps one camera and gives the end date of the earlier deployment
(UC-13 E14.1, D-652).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.field_register.tables import (
    DeploymentRow,
)
from pacha.shared_kernel.dtos import (
    BuiltDeployment,
    DoubtResolution,
    ImportDoubt,
)
from pacha.shared_kernel.enumerations import (
    DeploymentState,
    DoubtKind,
    VisitAction,
)
from pacha.shared_kernel.identifiers import DeploymentId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.epicollect import connected, visit_entry
from tests.support.field_register import NEAR, RegisterWorld, typed_time
from tests.support.import_confirmation import (
    add_entry,
    at_offset,
    confirm,
    deployment_of,
    recorded_of,
    shown_of,
    station_code_of,
    visits_of,
)
from tests.support.named_scenes import (
    PLACED,
    REVISED,
    SWAPPED,
    Answer,
    Held,
    add,
    apr,
    confirm_answers,
    held_by,
    mar,
    place_both,
    recorded_before,
    resolved,
    two_places,
)


def test_a_camera_named_for_two_places_takes_the_later_placement(tmp_path: Path) -> None:
    # CAM 302 takes the placement at ST43, so CAM 301 stays at ST41 with its revision of
    # 20 April and misses no retrieval.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        shown = two_places(world)

        confirm_answers(world, shown, {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (camera, None)})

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
        shown = two_places(world)
        end = at_offset(typed_time(2026, 4, 1, 9, 0))

        confirm_answers(world, shown, {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (None, end)})

        earlier, later = (recorded_of(world, one) for one in shown)
        assert (earlier.state, earlier.period.end) == (DeploymentState.ENDED, end)
        assert earlier.camera == later.camera
        assert visits_of(world, later.id) == [VisitAction.PLACEMENT, VisitAction.REVISION]


def test_an_end_date_for_two_places_needs_the_earlier_deployment(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        shown = two_places(world)
        end = at_offset(typed_time(2026, 4, 1, 9, 0))
        before = world.snapshot()

        with pytest.raises(ValueError, match="confirm that deployment too"):
            confirm_answers(
                world,
                shown,
                {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (None, end)},
                only=(shown[1],),
            )

        assert world.snapshot() == before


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


def test_a_visit_at_a_third_place_stays_in_the_deployment_that_showed_it(
    tmp_path: Path,
) -> None:
    # CAM 301 stands at ST41, is placed at ST43 and is revised at ST41 and at ST44. CAM 302,
    # named for its two places, takes the later placement with the visit at ST44, which the
    # preview showed there. She leaves out the deployment of CAM 303 and its doubt.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        add_entry(world, 2, VisitAction.PLACEMENT, SWAPPED, "ST43", NEAR)
        add_entry(world, 3, VisitAction.REVISION, REVISED)
        add_entry(world, 4, VisitAction.REVISION, typed_time(2026, 4, 25, 9, 0), "ST44", NEAR)

        other = visit_entry(5, VisitAction.REVISION, PLACED, camera="CAM 303", station="ST45")
        world.epicollect.add(other)
        kept = tuple(b for b in shown_of(world) if b.camera_label == "CAM 301")

        confirm_answers(world, kept, {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (camera, None)})

        (row,) = world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
        assert visits_of(world, DeploymentId(uuid.UUID(row.id))) == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
        ]
        cameras = {r.camera for r in world.rows(DeploymentRow)}
        assert cameras == {str(world.camera_id("CAM 301")), str(camera)}


def test_a_visit_moved_to_a_deployment_that_she_left_out_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        place_both(world)
        add_entry(world, 3, VisitAction.REVISION, REVISED, "ST43", NEAR)
        first, second = shown_of(world)
        before = world.snapshot()

        with pytest.raises(ValueError, match="confirm them too"):
            confirm_answers(
                world,
                (first, second),
                {DoubtKind.VISIT_WITHOUT_DEPLOYMENT: (camera, None)},
                only=(first,),
            )

        assert world.snapshot() == before


@pytest.mark.parametrize("moved", [False, True], ids=["revised", "moved, then revised"])
def test_an_end_date_for_two_places_ends_the_recorded_deployment(
    tmp_path: Path,
    moved: bool,  # noqa: FBT001  # The scene of the parameter.
) -> None:
    # The register holds CAM 301 at ST41. A later import places it at ST43 without a
    # retrieval, moves it to ST44 in one case, and then revises it at ST41.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        placement = add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
        recorded = recorded_before(world, placement)
        add_entry(world, 2, VisitAction.PLACEMENT, SWAPPED, "ST43", NEAR)
        add_entry(world, 3, VisitAction.REVISION, REVISED)
        if moved:
            add(world, 4, VisitAction.RELOCATION, typed_time(2026, 4, 10, 9, 0), "ST44")
        later = shown_of(world)
        end = at_offset(typed_time(2026, 4, 1, 9, 0))
        answers = {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (None, end)}
        if moved:
            # The placement that leaves the recorded deployment open shows its doubt.
            with pytest.raises(ValueError, match="confirm that deployment too"):
                confirm_answers(world, later, answers, only=later[1:])

        confirm_answers(world, later, answers)

        ended = deployment_of(world, recorded.id)
        assert (ended.state, ended.period.end) == (DeploymentState.ENDED, end)


@pytest.mark.parametrize("revised_at_the_station", [False, True])
def test_a_camera_named_for_two_places_takes_the_deployment_that_a_swap_started(
    tmp_path: Path,
    revised_at_the_station: bool,  # noqa: FBT001  # The scene of the parameter.
) -> None:
    # CAM 302 is placed at ST43. A swap brings CAM 302 to ST41, where CAM 301 stood, and CAM 302
    # is revised at ST43 again. So CAM 303, not CAM 302, is the camera that the swap brought.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 303")
        add(world, 1, VisitAction.PLACEMENT, mar(1), "ST43", camera="CAM 302")
        add(world, 2, VisitAction.PLACEMENT, mar(2))
        add(world, 3, VisitAction.SWAP, apr(2), brought="CAM 302")
        add(world, 4, VisitAction.REVISION, apr(20), "ST43", camera="CAM 302")
        if revised_at_the_station:
            add(world, 5, VisitAction.REVISION, apr(25), camera="CAM 302")

        confirm_answers(
            world, shown_of(world), {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (camera, None)}
        )

        later = [VisitAction.REVISION] if revised_at_the_station else []
        assert held_by(world, "CAM 302") == [
            ("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION])
        ]
        assert held_by(world, "CAM 303") == [("ST41", later)]


@pytest.mark.parametrize(
    ("after", "first", "second"),
    [
        (
            [(VisitAction.RETRIEVAL, 20, "ST41"), (VisitAction.REVISION, 25, "ST43")],
            [("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
            [("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION])],
        ),
        (
            [(VisitAction.RELOCATION, 10, "ST44"), (VisitAction.REVISION, 20, "ST41")],
            [("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION])],
            [("ST43", [VisitAction.PLACEMENT]), ("ST44", [VisitAction.RELOCATION])],
        ),
    ],
    ids=["retrieved and revised", "moved and revised"],
)
def test_a_camera_named_for_two_places_takes_all_that_follows_its_placement(
    tmp_path: Path, after: list[tuple[VisitAction, int, str]], first: Held, second: Held
) -> None:
    # CAM 301 is placed at ST41 and then at ST43, and CAM 302 is the camera at ST43.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.PLACEMENT, apr(2), "ST43")
        for number, (action, day, station) in enumerate(after, start=3):
            add(world, number, action, apr(day), station)

        confirm_answers(
            world, shown_of(world), {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: (camera, None)}
        )

        assert (held_by(world, "CAM 301"), held_by(world, "CAM 302")) == (first, second)


@pytest.mark.parametrize(
    ("placements", "missing", "ended", "recorded"),
    [
        (
            [(VisitAction.PLACEMENT, apr(2), "ST43"), (VisitAction.PLACEMENT, apr(10), "ST44")],
            {"ST41": apr(1)},
            "ST43",
            False,
        ),
        (
            [(VisitAction.RELOCATION, mar(20), "ST43"), (VisitAction.PLACEMENT, apr(2), "ST45")],
            {},
            "ST43",
            False,
        ),
        (
            [(VisitAction.PLACEMENT, apr(2), "ST43"), (VisitAction.PLACEMENT, apr(25), "ST44")],
            {"ST43": apr(24)},
            "ST41",
            False,
        ),
        (
            [
                (VisitAction.PLACEMENT, typed_time(2026, 2, 1, 9, 0), "ST40"),
                (VisitAction.PLACEMENT, apr(2), "ST43"),
            ],
            {"ST43": apr(1)},
            "ST40",
            True,
        ),
    ],
    ids=["the third place", "after a move", "the second place", "before the recorded one"],
)
def test_an_end_date_for_two_places_ends_the_deployment_that_its_placement_left_open(
    tmp_path: Path,
    placements: list[tuple[VisitAction, dt.datetime, str]],
    missing: dict[str, dt.datetime],
    ended: str,
    recorded: bool,  # noqa: FBT001  # The scene of the parameter.
) -> None:
    # CAM 301 is placed at ST41 on 2 March, then as the case says, and is revised on 20 April
    # at the place of the deployment left open. ``missing`` dates the other missing retrievals,
    # by the station of the deployment that shows the doubt.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        placed = add(world, 1, VisitAction.PLACEMENT, mar(2))
        if recorded:
            confirm_answers(world, shown_of(world))
            del world.epicollect.entries[placed.id]
        for number, (action, typed, station) in enumerate(placements, start=2):
            add(world, number, action, typed, station)
        add(world, 9, VisitAction.REVISION, apr(20), ended)
        shown = shown_of(world)
        # Before the split, she gives a date of 1 March for the case that keeps a recorded one.
        end = at_offset(mar(1) if recorded else apr(1))
        resolutions = tuple(
            DoubtResolution(
                doubt=doubt.doubt,
                accepted_fix=True,
                end_date=end
                if doubt.kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES
                else at_offset(missing[view.station_label])
                if doubt.kind is DoubtKind.MISSING_RETRIEVAL and view.station_label in missing
                else None,
                camera=None,
            )
            for view in shown
            for doubt in view.doubts
        )

        confirm(world, shown, resolutions)

        (row,) = (
            d
            for d in (
                deployment_of(world, DeploymentId(uuid.UUID(r.id)))
                for r in world.rows(DeploymentRow)
            )
            if station_code_of(world, d.station) == ended
        )
        assert row.period.end == end


@pytest.mark.parametrize("split", [False, True], ids=["visit away", "two places"])
def test_two_missing_retrievals_on_one_deployment_keep_their_own_dates(
    tmp_path: Path,
    split: bool,  # noqa: FBT001  # The scene of the parameter.
) -> None:
    # The register holds CAM 301 at ST41. The import places it at ST43, revises it and places it
    # at ST45, so the deployment at ST43 shows its own missing retrieval beside that of the
    # recorded one. The revision is at ST44, for which she names CAM 302, or at ST41, for whose
    # two places she gives the recorded deployment's end.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        placed = add(world, 1, VisitAction.PLACEMENT, mar(2))
        recorded = recorded_before(world, placed)
        add(world, 2, VisitAction.PLACEMENT, apr(2), "ST43")
        add(world, 3, VisitAction.REVISION, apr(20), "ST41" if split else "ST44")
        add(world, 4, VisitAction.PLACEMENT, typed_time(2026, 6, 1, 9, 0), "ST45")
        add(world, 5, VisitAction.PLACEMENT, mar(1), "ST44", camera="CAM 302")
        shown = shown_of(world)
        middle = next(v.built_deployment for v in shown if v.station_label == "ST43")
        ends = {middle: at_offset(typed_time(2026, 5, 30, 9, 0))}
        if not split:
            ends[recorded.id] = at_offset(apr(1))
        named = {DoubtKind.VISIT_WITHOUT_DEPLOYMENT: camera}
        split_end = {DoubtKind.SAME_CAMERA_AT_TWO_PLACES: at_offset(apr(1))}

        confirm(
            world,
            shown,
            resolved(shown, ends, lambda _, d: (named.get(d.kind), split_end.get(d.kind))),
        )

        assert [
            deployment_of(world, DeploymentId(uuid.UUID(r.id))).period.end
            for r in world.rows(DeploymentRow, DeploymentRow.camera == str(recorded.camera))
            if r.state == DeploymentState.ENDED.value
        ] == [at_offset(apr(1)), at_offset(typed_time(2026, 5, 30, 9, 0))]


AT_ST45: list[tuple[VisitAction, dt.datetime, str]] = [
    (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45"),
    (VisitAction.RETRIEVAL, typed_time(2026, 5, 3, 9, 0), "ST45"),
]


@pytest.mark.parametrize(
    ("entries", "away_answer", "expected"),
    [
        (
            [
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45"),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43"),
            ],
            "her fix",
            {
                "CAM 301": [("ST45", [VisitAction.PLACEMENT, VisitAction.REVISION])],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                (VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0), "ST45"),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 5, 9, 0), "ST43"),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 7, 9, 0), "ST45"),
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43"),
            ],
            "her camera",
            {
                "CAM 301": [
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST43", [VisitAction.REVISION]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
            },
        ),
        (
            [
                *AT_ST45,
                (VisitAction.RELOCATION, typed_time(2026, 5, 5, 9, 0), "ST43"),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 10, 9, 0), "ST43"),
            ],
            "her fix",
            {
                "CAM 301": [
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
                    ("ST43", [VisitAction.RELOCATION, VisitAction.RETRIEVAL]),
                ],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
            },
        ),
        (
            [
                *AT_ST45,
                (VisitAction.RELOCATION, typed_time(2026, 5, 5, 9, 0), "ST43"),
                (VisitAction.RETRIEVAL, typed_time(2026, 5, 10, 9, 0), "ST43"),
            ],
            "her camera",
            {
                "CAM 301": [("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
                "CAM 302": [
                    ("ST43", [VisitAction.PLACEMENT]),
                    ("ST43", [VisitAction.RELOCATION, VisitAction.RETRIEVAL]),
                ],
            },
        ),
        (
            [
                *AT_ST45,
                (VisitAction.REVISION, typed_time(2026, 5, 10, 9, 0), "ST43"),
                (VisitAction.REVISION, typed_time(2026, 5, 12, 9, 0), "ST44"),
            ],
            "her camera",
            {
                "CAM 301": [("ST45", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])],
                "CAM 302": [
                    (
                        "ST43",
                        [VisitAction.PLACEMENT, VisitAction.REVISION, VisitAction.REVISION],
                    )
                ],
            },
        ),
    ],
    ids=[
        "her fix",
        "her camera for a retrieval",
        "a move there that she accepts",
        "a move there that she gives the second camera",
        "a later visit away that she gives the second camera",
    ],
)
def test_a_visit_away_goes_to_the_second_camera_only_by_her_answer(
    tmp_path: Path,
    entries: list[tuple[VisitAction, dt.datetime, str]],
    away_answer: str,
    expected: dict[str, Held],
) -> None:
    # CAM 301 is placed at ST41 and at ST43, retrieved at ST41 and then as the case says. She
    # names CAM 302 for the two places. ``away_answer`` says whether she accepts the fix of the
    # visit away or names CAM 302 for it.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.PLACEMENT, apr(2), "ST43")
        add(world, 3, VisitAction.RETRIEVAL, apr(20))
        for number, (action, typed, station) in enumerate(entries, start=4):
            add(world, number, action, typed, station)
        shown = shown_of(world)

        def answer(_: BuiltDeployment, doubt: ImportDoubt) -> Answer:
            two = doubt.kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES
            away = doubt.kind is DoubtKind.VISIT_WITHOUT_DEPLOYMENT
            away = away and away_answer == "her camera"
            return (camera if two or away else None), None

        confirm(world, shown, resolved(shown, {}, answer))

        first = {"CAM 301": [("ST41", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL])]}
        assert {label: held_by(world, label) for label in expected} == {
            label: first.get(label, []) + held for label, held in expected.items()
        }


def test_a_move_that_the_first_camera_stays_through_leaves_the_second_its_placement(
    tmp_path: Path,
) -> None:
    # CAM 301 is placed at ST41 and at ST43, revised at ST41, moved within ST41, retrieved at
    # ST43 and placed at ST45. She names CAM 302 for both doubts that take a camera.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.PLACEMENT, apr(2), "ST43")
        add(world, 3, VisitAction.REVISION, apr(5))
        add(world, 4, VisitAction.RELOCATION, apr(8))
        add(world, 5, VisitAction.RETRIEVAL, apr(10), "ST43")
        add(world, 6, VisitAction.PLACEMENT, apr(20), "ST45")
        shown = shown_of(world)
        takes = {DoubtKind.SAME_CAMERA_AT_TWO_PLACES, DoubtKind.VISIT_WITHOUT_DEPLOYMENT}

        confirm(
            world,
            shown,
            resolved(shown, {}, lambda _, d: (camera if d.kind in takes else None, None)),
        )

        assert held_by(world, "CAM 301") == [
            ("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION]),
            ("ST41", [VisitAction.RELOCATION]),
        ]
        assert held_by(world, "CAM 302") == [
            ("ST43", [VisitAction.PLACEMENT, VisitAction.RETRIEVAL]),
            ("ST45", [VisitAction.PLACEMENT]),
        ]


@pytest.mark.parametrize(
    ("answers", "expected", "ended"),
    [
        (
            {"CAM 301": ("CAM 302", None), "CAM 303": ("CAM 304", None)},
            {
                "CAM 301": [("ST41", [VisitAction.PLACEMENT, VisitAction.REVISION])],
                "CAM 302": [("ST43", [VisitAction.PLACEMENT])],
                "CAM 303": [("ST44", [VisitAction.PLACEMENT, VisitAction.REVISION])],
                "CAM 304": [("ST45", [VisitAction.PLACEMENT])],
            },
            {},
        ),
        (
            {"CAM 301": (None, apr(1)), "CAM 303": (None, mar(20))},
            {
                "CAM 301": [
                    ("ST41", [VisitAction.PLACEMENT]),
                    ("ST43", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                ],
                "CAM 303": [
                    ("ST44", [VisitAction.PLACEMENT]),
                    ("ST45", [VisitAction.PLACEMENT, VisitAction.REVISION]),
                ],
            },
            {"ST41": apr(1), "ST44": mar(20)},
        ),
    ],
    ids=["two cameras", "two dates"],
)
def test_two_cameras_at_two_places_each_take_their_own_answer(
    tmp_path: Path,
    answers: dict[str, tuple[str | None, dt.datetime | None]],
    expected: dict[str, Held],
    ended: dict[str, dt.datetime],
) -> None:
    # CAM 301 and CAM 303 are each placed at one station, placed again at another and revised
    # at the first. ``answers`` is her answer to the two places of each.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        cameras = {label: world.camera(label) for label in ("CAM 302", "CAM 304")}
        scenes = (("CAM 301", "ST41", "ST43"), ("CAM 303", "ST44", "ST45"))
        for number, (camera, first, second) in enumerate(scenes):
            add(world, 3 * number + 1, VisitAction.PLACEMENT, mar(2), first, camera=camera)
            add(world, 3 * number + 2, VisitAction.PLACEMENT, apr(2), second, camera=camera)
            add(world, 3 * number + 3, VisitAction.REVISION, apr(20), first, camera=camera)
        shown = shown_of(world)

        def answer(view: BuiltDeployment, doubt: ImportDoubt) -> Answer:
            if doubt.kind is not DoubtKind.SAME_CAMERA_AT_TWO_PLACES:
                return None, None
            named, end = answers[view.camera_label]
            return cameras.get(named or ""), None if end is None else at_offset(end)

        confirm(world, shown, resolved(shown, {}, answer))

        assert {label: held_by(world, label) for label in expected} == expected
        assert {
            station_code_of(world, d.station): d.period.end
            for d in (
                deployment_of(world, DeploymentId(uuid.UUID(row.id)))
                for row in world.rows(DeploymentRow)
            )
            if d.period.end is not None
        } == {station: at_offset(end) for station, end in ended.items()}


def test_two_places_on_both_sides_of_a_move_take_one_answer(tmp_path: Path) -> None:
    # CAM 301 is placed at ST43, revised at ST41, moved to ST44 and revised at ST41 again. She
    # names CAM 302 for the first revision and keeps one camera for the second.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        camera = world.camera("CAM 302")
        add(world, 1, VisitAction.PLACEMENT, mar(2))
        add(world, 2, VisitAction.PLACEMENT, apr(2), "ST43")
        add(world, 3, VisitAction.REVISION, apr(5))
        add(world, 4, VisitAction.RELOCATION, apr(10), "ST44")
        add(world, 5, VisitAction.REVISION, apr(20))
        shown = shown_of(world)

        def answer(view: BuiltDeployment, doubt: ImportDoubt) -> Answer:
            if doubt.kind is not DoubtKind.SAME_CAMERA_AT_TWO_PLACES:
                return None, None
            return (camera, None) if view.station_label == "ST43" else (None, at_offset(apr(1)))

        with pytest.raises(ValueError, match="take one answer"):
            confirm(world, shown, resolved(shown, {}, answer))
