"""The import's previews over the register's real SQLite file, with rows that the tests arrange.

Each preview reads the register's own file beside the fake Epicollect project, and none changes
either (UC-13 V6, V16, E15, UC-51 V6, D-1057).
"""

import dataclasses
import datetime as dt
import math
import uuid
from pathlib import Path

import pytest

from pacha.field_register.rules import EARTH_RADIUS_KM
from pacha.field_register.tables import (
    CameraRow,
    CameraSpellingRow,
    DeploymentRow,
    EpicollectEntryRow,
    StationRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import FormQuestion, Position, VisitChanges, VisitDeletion
from pacha.shared_kernel.enumerations import (
    DeletedEntryAction,
    DoubtKind,
    RegisterNotesAnswer,
    SuggestionReason,
    VisitAction,
    VisitAnswerKind,
)
from pacha.shared_kernel.identifiers import (
    CameraId,
    DeploymentId,
    EpicollectEntryId,
    StationId,
    VisitId,
)
from pacha.shared_kernel.records import card_named
from tests.contract_bindings.field_register.epicollect import (
    MAPPING,
    OFFSET,
    confirm_all,
    connected,
    request,
    season,
    visit_entry,
)
from tests.support.field_register import (
    COORDINATOR,
    HERE,
    NEAR,
    RegisterWorld,
    card_record,
    typed_time,
)


def _imported(world: RegisterWorld) -> None:
    connected(world)
    season(world)
    world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))


def _north_of_st41(metres: float) -> Position:
    """Give the point this many metres north of ST41, which stands at the season's reading."""
    degrees = math.degrees(metres / (EARTH_RADIUS_KM * 1000))
    return Position(latitude=HERE.latitude + degrees, longitude=HERE.longitude)


def _placement(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per answer a test sets.
    world: RegisterWorld,
    number: int,
    typed: dt.datetime,
    *,
    camera: str,
    station: str,
    reading: Position,
) -> None:
    placed = visit_entry(number, VisitAction.PLACEMENT, typed, camera=camera, station=station)
    world.epicollect.add(dataclasses.replace(placed, gps_reading=reading))


def test_a_season_already_registered_is_not_offered_again(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        before = world.snapshot()
        shown = world.service.get_import_preview(COORDINATOR, request(frozenset()))
        assert shown.deployments == ()
        assert world.snapshot() == before


def test_a_placement_typed_by_hand_meets_the_entry_that_holds_it(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        (camera,) = world.rows(CameraRow)
        (station,) = world.rows(StationRow)
        key = (
            CameraId(uuid.UUID(camera.id)),
            StationId(uuid.UUID(station.id)),
            dt.date(2026, 3, 9),
            VisitAction.PLACEMENT,
        )
        world.epicollect.found[key] = EpicollectEntryId("entry-99")
        shown = world.service.get_existing_registration(COORDINATOR, *key)
        assert shown is not None
        assert (shown.registered_visit, shown.entry_not_registered) == (None, "entry-99")
        assert (
            world.service.get_existing_registration(
                COORDINATOR, *key[:2], dt.date(2026, 3, 10), VisitAction.PLACEMENT
            )
            is None
        )


def test_a_visit_repeated_by_another_is_suggested_for_deletion(tmp_path: Path) -> None:
    # The revision's entry leaves Epicollect. Alone, the visit is kept; with a second revision of
    # the same camera, station, day and action, PACHA suggests deleting it (D-678).
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        (revision,) = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
        gone = world.epicollect.read_chosen_entries(set(world.epicollect.entries))[1]
        del world.epicollect.entries[gone.id]
        (alone,) = world.service.list_visits_deleted_in_epicollect(COORDINATOR)
        assert (alone.suggestion, alone.reason, alone.repeating_visit) == (
            DeletedEntryAction.KEEP_VISIT,
            SuggestionReason.NOT_REPEATED_BY_ANY_VISIT,
            None,
        )
        twin = str(uuid.uuid4())
        with world.own.bound():
            VisitRow.create(**{**revision.__data__, "id": twin})
        (repeated,) = world.service.list_visits_deleted_in_epicollect(COORDINATOR)
        assert (repeated.visit.visit, repeated.suggestion, repeated.repeating_visit) == (
            VisitId(uuid.UUID(revision.id)),
            DeletedEntryAction.DELETE_VISIT,
            VisitId(uuid.UUID(twin)),
        )


def test_the_erasure_preview_leaves_out_notes_already_in_the_bin(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        assert world.service.get_register_erasure_preview(COORDINATOR).typed_notes == 1
        world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)
        shown = world.service.get_register_erasure_preview(COORDINATOR)
        assert (shown.visits, shown.typed_notes, shown.recordings) == (0, 0, 0)


def test_each_placement_of_one_name_is_grouped_by_its_own_reading(tmp_path: Path) -> None:
    # UC-13 V9.2 in V9's figures: ST41 typed 400 m and 150 m away proposes two new stations, each
    # with its own doubt, while ST41 typed 60 m away and ST4l typed 20 m away join ST41.
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        (st41,) = world.rows(StationRow)
        for number, camera, station, metres in [
            (50, "CAM 310", "ST41", 400),
            (51, "CAM 311", "ST41", 60),
            (52, "CAM 312", "ST4l", 20),
            (53, "CAM 313", "ST41", 150),
        ]:
            when = typed_time(2026, 1, number - 40, 9, 0)
            reading = _north_of_st41(metres)
            _placement(world, number, when, camera=camera, station=station, reading=reading)
        shown = world.service.get_import_preview(COORDINATOR, request(frozenset()))
        doubts = {d.camera_label: [x.kind for x in d.doubts] for d in shown.deployments}
        far = [DoubtKind.NEW_STATION_FAR_FROM_NAME]
        assert doubts == {"CAM 310": far, "CAM 311": [], "CAM 312": [], "CAM 313": far}
        apart = {d.built_deployment for d in shown.deployments if d.doubts}
        groups = [
            (g.station, g.proposed_new, g.spellings, g.doubt and g.doubt.built_deployment)
            for g in shown.stations
        ]
        assert groups[0] == (
            StationId(uuid.UUID(st41.id)),
            False,
            frozenset({"ST41", "ST4l"}),
            None,
        )
        assert sorted(map(str, groups[1:])) == sorted(
            str((None, True, frozenset({"ST41"}), deployment)) for deployment in apart
        )


def test_an_entry_without_a_camera_label_is_a_doubt_of_its_deployment(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        when = typed_time(2026, 5, 2, 9, 0)
        _placement(world, 53, when, camera=" ", station="ST42", reading=NEAR)
        (shown,) = world.service.get_import_preview(COORDINATOR, request(frozenset())).deployments
        assert [d.kind for d in shown.doubts] == [DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL]
        listed = world.service.list_import_doubts(COORDINATOR, request(frozenset()))
        assert [(d.kind, d.built_deployment) for d in listed] == [
            (DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL, shown.built_deployment)
        ]


def test_a_deployment_that_mixes_registered_and_new_entries_is_offered(tmp_path: Path) -> None:
    # A second revision of CAM 301 joins the registered season, so confirm_import can name the
    # deployment as already registered (UC-13 V6.1, E11, D-654).
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        revision = visit_entry(60, VisitAction.REVISION, typed_time(2026, 4, 1, 10, 0))
        world.epicollect.add(revision)
        (shown,) = world.service.get_import_preview(COORDINATOR, request(frozenset())).deployments
        assert (shown.camera_label, len(shown.visits)) == ("CAM 301", 4)


def test_a_camera_placed_again_shows_its_registered_deployment_without_retrieval(
    tmp_path: Path,
) -> None:
    # CAM 301 stands at ST41 in the register since 2 March; its placement at ST42 on 2 May shows
    # that the retrieval never reached Epicollect (D-652, UC-13 E14).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.epicollect.add(visit_entry(1, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0)))
        world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))
        (running,) = world.rows(DeploymentRow)
        when = typed_time(2026, 5, 2, 9, 0)
        _placement(world, 61, when, camera="CAM 301", station="ST42", reading=NEAR)
        (shown,) = world.service.get_import_preview(COORDINATOR, request(frozenset())).deployments
        assert [(d.kind, d.built_deployment) for d in shown.doubts] == [
            (DoubtKind.MISSING_RETRIEVAL, DeploymentId(uuid.UUID(running.id)))
        ]


def test_an_answer_changes_in_epicollect_only_with_a_later_upload(tmp_path: Path) -> None:
    # Epicollect stamps an entry's upload anew when the team edits it, so the same answer with
    # the same upload is no change of Epicollect's (D-656).
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        (revision,) = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
        stored = world.epicollect.read_chosen_entries(set(world.epicollect.entries))[1]
        moved = typed_time(2026, 3, 20, 12, 0)
        world.epicollect.entries[stored.id] = dataclasses.replace(stored, typed_moment=moved)
        assert world.service.list_visit_answer_changes(COORDINATOR, request(frozenset())) == []
        later = stored.uploaded_at + dt.timedelta(hours=2)
        world.epicollect.entries[stored.id] = dataclasses.replace(
            stored, typed_moment=moved, uploaded_at=later
        )
        (change,) = world.service.list_visit_answer_changes(COORDINATOR, request(frozenset()))
        assert (change.visit, change.question) == (
            VisitId(uuid.UUID(revision.id)),
            VisitAnswerKind.DATE_AND_TIME.value,
        )


def test_a_moved_card_rebuilds_the_deployment_that_receives_it(tmp_path: Path) -> None:
    # The revision of CAM 301 is deleted and its card moves to the revision of CAM 302, so both
    # deployments are rebuilt (UC-13 V16.3, D-678).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        season(world)
        season(world, 10, camera="CAM 302", station="ST42")
        world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))
        gone, receiver = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
        deletion = VisitDeletion(
            visit=VisitId(uuid.UUID(gone.id)),
            delete=True,
            move_card_to=VisitId(uuid.UUID(receiver.id)),
        )
        changes = VisitChanges(answer_choices=(), visit_deletions=(deletion,), doubt_resolutions=())
        card = card_named("ST41_R1")
        world.outbox.append(card_record(world, "ST41_R1", deletion.visit))
        shown = world.service.list_deployment_rebuilds(COORDINATOR, changes)
        cards = {r.deployment: (r.before.cards, r.after.cards) for r in shown}
        assert cards == {
            DeploymentId(uuid.UUID(gone.deployment)): (frozenset({str(card)}), frozenset()),
            DeploymentId(uuid.UUID(receiver.deployment)): (frozenset(), frozenset({str(card)})),
        }


def _revision_gone(world: RegisterWorld) -> VisitRow:
    """Import the season, then remove its revision's entry from the project (UC-13 V16)."""
    _imported(world)
    (revision,) = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
    gone = world.epicollect.read_chosen_entries(set(world.epicollect.entries))[1]
    del world.epicollect.entries[gone.id]
    return revision


def test_the_daily_check_leaves_out_a_kept_visit_and_a_deleted_deployment(
    tmp_path: Path,
) -> None:
    # A visit she kept is marked as no longer in Epicollect and is not offered again (Q10 of
    # confirm_visit_changes, D-678), and a deleted deployment offers no visit (D-671).
    with RegisterWorld.open(tmp_path) as world:
        revision = _revision_gone(world)
        assert len(world.service.list_visits_deleted_in_epicollect(COORDINATOR)) == 1
        with world.own.bound():
            EpicollectEntryRow.update(no_longer_in_epicollect=True).where(
                EpicollectEntryRow.visit == revision.id
            ).execute()
        assert world.service.list_visits_deleted_in_epicollect(COORDINATOR) == []
        with world.own.bound():
            EpicollectEntryRow.update(no_longer_in_epicollect=False).where(
                EpicollectEntryRow.visit == revision.id
            ).execute()
            DeploymentRow.update(deleted_at="2026-04-20T00:00:00+00:00").where(
                DeploymentRow.id == revision.deployment
            ).execute()
        assert world.service.list_visits_deleted_in_epicollect(COORDINATOR) == []


def test_a_placement_on_the_same_day_does_not_repeat_a_deleted_revision(tmp_path: Path) -> None:
    # Only a visit with the same camera, station, day and action repeats it (D-678).
    with RegisterWorld.open(tmp_path) as world:
        revision = _revision_gone(world)
        with world.own.bound():
            placed = {**revision.__data__, "id": str(uuid.uuid4())}
            VisitRow.create(**{**placed, "action": VisitAction.PLACEMENT.value})
        (alone,) = world.service.list_visits_deleted_in_epicollect(COORDINATOR)
        assert (alone.suggestion, alone.repeating_visit) == (DeletedEntryAction.KEEP_VISIT, None)


def test_a_kept_visit_rebuilds_no_deployment(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        revision = _revision_gone(world)
        kept = VisitDeletion(visit=VisitId(uuid.UUID(revision.id)), delete=False, move_card_to=None)
        changes = VisitChanges(answer_choices=(), visit_deletions=(kept,), doubt_resolutions=())
        assert not world.service.list_deployment_rebuilds(COORDINATOR, changes)


def test_a_rebuilt_deployment_that_keeps_its_retrieval_carries_no_doubt(tmp_path: Path) -> None:
    # CAM 301 is placed again on 1 May, after its retrieval of 15 April, so the season rebuilt
    # without its revision still ends at that retrieval (UC-13 V16.3, D-652).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        season(world)
        world.epicollect.add(visit_entry(20, VisitAction.PLACEMENT, typed_time(2026, 5, 1, 9, 0)))
        world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))
        (revision,) = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
        gone = VisitDeletion(visit=VisitId(uuid.UUID(revision.id)), delete=True, move_card_to=None)
        changes = VisitChanges(answer_choices=(), visit_deletions=(gone,), doubt_resolutions=())
        rebuilt = world.service.list_deployment_rebuilds(COORDINATOR, changes)
        assert [(r.after.end, r.doubts) for r in rebuilt] == [(rebuilt[0].before.end, ())]


def test_a_spelling_kept_for_the_camera_is_no_change_of_camera(tmp_path: Path) -> None:
    # The register knows the camera as CAM 401, and a coordinator matched the team's «CAM 301»
    # to it once (D-647); the team then edits only the revision's time.
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        (camera,) = world.rows(CameraRow)
        with world.own.bound():
            CameraRow.update(identifier="CAM 401").where(CameraRow.id == camera.id).execute()
            CameraSpellingRow.create(id=str(uuid.uuid4()), text="CAM 301", camera=camera.id)
        stored = world.epicollect.read_chosen_entries(set(world.epicollect.entries))[1]
        world.epicollect.entries[stored.id] = dataclasses.replace(
            stored,
            typed_moment=typed_time(2026, 3, 20, 12, 0),
            uploaded_at=stored.uploaded_at + dt.timedelta(hours=2),
        )
        changes = world.service.list_visit_answer_changes(COORDINATOR, request(frozenset()))
        assert [c.question for c in changes] == [VisitAnswerKind.DATE_AND_TIME.value]


def test_the_preview_places_the_clock_time_at_the_place_offset(tmp_path: Path) -> None:
    # The team types the camera's time on the place's clock, as it types the visit's (D-1036).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        season(world)
        (shown,) = world.service.get_import_preview(COORDINATOR, request(frozenset())).deployments
        assert shown.visits[0].camera_time_before_correction == dt.datetime(
            2026, 3, 2, 8, 40, tzinfo=dt.timezone(OFFSET)
        )


def test_a_matching_entry_that_the_register_holds_is_not_offered(tmp_path: Path) -> None:
    # The project's matching entry is the season's own placement, which PACHA registered, so
    # E15.1 names the registered visit and offers no entry (D-654).
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        (camera,) = world.rows(CameraRow)
        (station,) = world.rows(StationRow)
        (placement,) = world.rows(VisitRow, VisitRow.action == VisitAction.PLACEMENT.value)
        key = (
            CameraId(uuid.UUID(camera.id)),
            StationId(uuid.UUID(station.id)),
            dt.date(2026, 3, 2),
            VisitAction.PLACEMENT,
        )
        world.epicollect.found[key] = next(iter(world.epicollect.entries))
        shown = world.service.get_existing_registration(COORDINATOR, *key)
        assert shown is not None
        assert (shown.registered_visit, shown.entry_not_registered) == (
            VisitId(uuid.UUID(placement.id)),
            None,
        )


def test_a_form_without_the_action_is_refused_before_any_entry_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Without the mapped action PACHA cannot build any deployment (P4, UC-13 E8, D-650).
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.service.save_form_mapping(COORDINATOR, set(MAPPING))
        world.epicollect.questions = [
            FormQuestion(position=int(m.question.split("_")[0]), title=m.question)
            for m in MAPPING
            if m.meaning is not VisitAnswerKind.ACTION
        ]

        def read_nothing(*_: object) -> None:
            raise AssertionError

        monkeypatch.setattr(world.epicollect, "read_entries", read_nothing)
        with pytest.raises(ValueError, match="3_Accion"):
            world.service.get_import_preview(COORDINATOR, request(frozenset()))
        with pytest.raises(ValueError, match="3_Accion"):
            world.service.list_import_doubts(COORDINATOR, request(frozenset()))


def test_the_form_lists_leave_out_a_deleted_camera(tmp_path: Path) -> None:
    # The form's search list offers only the cameras that are not deleted (C1, D-657).
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        (camera,) = world.rows(CameraRow)
        assert world.service.get_form_lists(COORDINATOR).cameras == ("CAM 301",)
        with world.own.bound():
            CameraRow.update(deleted_at="2026-04-20T00:00:00+00:00").where(
                CameraRow.id == camera.id
            ).execute()
        assert world.service.get_form_lists(COORDINATOR).cameras == ()
