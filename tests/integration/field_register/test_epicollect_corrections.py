"""Integration tests of what she corrects in an Epicollect import and in its later changes.

The scenes group a typed label to a listed camera or station, end a camera's deployment whose
retrieval never reached Epicollect, refuse two deployments of one camera that overlap (I-06), and
retype a visit's action in the form (UC-13 V9.3, V14, E14, D-647, D-649, D-652).
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.domain import (
    Camera,
    CameraEvent,
    CameraSpelling,
    Deployment,
    EpicollectEntry,
    Visit,
)
from pacha.field_register.imports import doubt_id, plan_import
from pacha.field_register.records import RecordWriter
from pacha.field_register.tables import (
    CameraRow,
    CameraSpellingRow,
    DeploymentRow,
    EpicollectEntryRow,
    StationRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import (
    AnswerChoice,
    DoubtResolution,
    GroupingCorrection,
    QuestionMatch,
    VisitChanges,
    VisitDeletion,
)
from pacha.shared_kernel.enumerations import (
    AnswerSource,
    CameraEventKind,
    DeploymentState,
    DoubtKind,
    EndCause,
    GroupingKind,
    VisitAction,
    VisitAnswerKind,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import CameraId, CardId, DeploymentId, SurveyId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.cameras import deleted
from tests.contract_bindings.field_register.epicollect import (
    MAPPING,
    OFFSET,
    confirm_all,
    one,
    season,
    visit_entry,
)
from tests.support.field_register import COORDINATOR, KEY, RegisterWorld, typed_time

MISSPELT: Final = "Cam-216"
END_DATE: Final = dt.datetime(2026, 7, 1, 17, 0, tzinfo=dt.UTC)
REVISED_AT: Final = dt.datetime(2026, 3, 20, 15, 0, tzinfo=dt.UTC)
CARD: Final = CardId(uuid.UUID(int=41))
PLACED_EARLIER: Final = dt.datetime(2026, 3, 2, 13, 0, tzinfo=dt.UTC)
AUGUST: Final = dt.datetime(2026, 8, 1, 14, 0, tzinfo=dt.UTC)


def _confirm(
    world: RegisterWorld,
    survey: SurveyId,
    *corrections: GroupingCorrection,
    resolutions: tuple[DoubtResolution, ...] = (),
) -> None:
    """Confirm every planned deployment that no earlier import registered, as she corrects it."""
    confirmation = confirm_all(world, frozenset({survey}))
    registered = {row.id for row in world.rows(EpicollectEntryRow)}
    plan = plan_import(world.epicollect.read_entries(confirmation.request), OFFSET)
    new = [b.id for b in plan if all(str(v.entry.id) not in registered for v in b.built.visits)]
    changes = {
        "confirmed_deployments": frozenset(new),
        "grouping_corrections": corrections,
        "doubt_resolutions": resolutions,
    }
    world.service.confirm_import(COORDINATOR, confirmation.model_copy(update=changes))


def _to_camera(label: str, camera: CameraId, *, as_new: bool = False) -> GroupingCorrection:
    return GroupingCorrection(
        kind=GroupingKind.CAMERA,
        typed_label=label,
        camera=None if as_new else camera,
        station=None,
        memory_card=None,
        confirmed_as_new=as_new,
        restore_deleted_camera=False,
    )


def _later_season(world: RegisterWorld) -> None:
    """Put a second season of the misspelt camera in the project, from June to July."""
    world.epicollect.add(
        visit_entry(41, VisitAction.PLACEMENT, typed_time(2026, 6, 2, 9, 0), camera=MISSPELT),
        visit_entry(42, VisitAction.RETRIEVAL, typed_time(2026, 7, 15, 9, 0), camera=MISSPELT),
    )


def _deployments(world: RegisterWorld, label: str) -> list[Deployment]:
    """Give the deployments of the camera with this label, by start."""
    camera = one(world, CameraRow, Camera, CameraRow.identifier == label)
    rows = world.rows(DeploymentRow, DeploymentRow.camera == str(camera.id))
    found = [one(world, DeploymentRow, Deployment, DeploymentRow.id == row.id) for row in rows]
    return sorted(found, key=lambda deployment: deployment.period.start)


def _visit_of(world: RegisterWorld, number: int) -> Visit:
    """Give the visit that the entry of an invented number gave."""
    (entry,) = [e for e in world.epicollect.entries.values() if e.identifier.endswith(f"{number}")]
    found = one(world, EpicollectEntryRow, EpicollectEntry, EpicollectEntryRow.id == entry.id)
    return one(world, VisitRow, Visit, VisitRow.id == str(found.visit))


def test_a_station_label_she_groups_to_a_listed_station_joins_that_station(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        listed = world.station_of(world.deployment(world.camera("CAM 100"), frozenset({survey})))
        season(world, station="St 22")
        correction = GroupingCorrection(
            kind=GroupingKind.STATION,
            typed_label="St 22",
            camera=None,
            station=listed,
            memory_card=None,
            confirmed_as_new=False,
            restore_deleted_camera=False,
        )

        _confirm(world, survey, correction)

        (deployment,) = _deployments(world, "CAM 301")
        assert deployment.station == listed
        assert not world.rows(StationRow, StationRow.code == "St 22")


def test_a_spelling_she_corrected_once_serves_every_later_import(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey, camera = world.survey(), world.camera("CAM 216")
        season(world, 21, camera=MISSPELT)
        _confirm(world, survey, _to_camera(MISSPELT, camera))
        _later_season(world)

        _confirm(world, survey)

        assert len(_deployments(world, "CAM 216")) == 2
        assert not world.rows(CameraRow, CameraRow.identifier == MISSPELT)


def test_a_spelt_label_she_confirms_as_new_becomes_a_new_camera(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey, camera = world.survey(), world.camera("CAM 216")
        season(world, 21, camera=MISSPELT)
        _confirm(world, survey, _to_camera(MISSPELT, camera))
        _later_season(world)

        _confirm(world, survey, _to_camera(MISSPELT, camera, as_new=True))

        assert len(_deployments(world, "CAM 216")) == 1
        (new,) = _deployments(world, MISSPELT)
        assert new.period.start == dt.datetime(2026, 6, 2, 14, 0, tzinfo=dt.UTC)


def test_a_label_spelt_already_gains_no_second_spelling(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey, camera = world.survey(), world.camera("CAM 216")
        season(world, 21, camera=MISSPELT)
        _confirm(world, survey, _to_camera(MISSPELT, camera))
        _later_season(world)
        made = len(world.outbox.waiting.made)

        _confirm(world, survey, _to_camera(MISSPELT, camera))

        later = world.outbox.waiting.made[made:]
        assert [r.type for r in later if r.type == "CameraSpelling"] == []
        assert len(world.rows(CameraSpellingRow)) == 1


def test_the_spelling_of_a_deleted_camera_names_no_camera(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey, camera = world.survey(), deleted(world, "CAM 216")
        gone = one(world, CameraRow, Camera, CameraRow.id == str(camera))
        RecordWriter(world.outbox, world.clock, KEY, world.own).append(
            COORDINATOR, CameraSpelling.create(MISSPELT, gone)
        )
        season(world, 21, camera=MISSPELT)

        _confirm(world, survey)

        assert not world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
        assert len(_deployments(world, MISSPELT)) == 1


def _placed_twice(world: RegisterWorld) -> DeploymentId:
    """Place CAM 21 in February and again in July with no retrieval between (UC-13 E14)."""
    world.epicollect.add(
        visit_entry(51, VisitAction.PLACEMENT, typed_time(2026, 2, 24, 9, 0), camera="CAM 21"),
        visit_entry(
            52, VisitAction.PLACEMENT, typed_time(2026, 7, 22, 9, 0), camera="CAM 21", station="S60"
        ),
    )
    plan = plan_import(world.epicollect.entries.values(), OFFSET)
    return plan[0].id


def _missing_retrieval(
    deployment: DeploymentId, end_date: dt.datetime | None
) -> tuple[DoubtResolution, ...]:
    doubt = doubt_id(DoubtKind.MISSING_RETRIEVAL, deployment)
    return (DoubtResolution(doubt=doubt, accepted_fix=True, end_date=end_date, camera=None),)


def test_a_camera_placed_twice_in_one_import_ends_its_first_deployment_on_her_date(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey, first = world.survey(), _placed_twice(world)

        _confirm(world, survey, resolutions=_missing_retrieval(first, END_DATE))

        ended, running = _deployments(world, "CAM 21")
        assert (ended.period.end, ended.state, ended.end_cause) == (
            END_DATE,
            DeploymentState.ENDED,
            None,
        )
        assert (running.period.end, running.state) == (None, DeploymentState.ACTIVE)


def _running_since_may(world: RegisterWorld, survey: SurveyId) -> DeploymentId:
    """Place CAM 207 at ST22 on 15 May 2026, and give its next placement in August."""
    deployment = world.deployment(world.camera(), frozenset({survey}))
    world.epicollect.add(
        visit_entry(61, VisitAction.PLACEMENT, typed_time(2026, 8, 1, 9, 0), camera="CAM 207")
    )
    return deployment


@pytest.mark.parametrize("recorded", [True, False])
def test_a_resolution_that_gives_no_end_and_finds_no_confirmed_medium_is_refused(
    tmp_path: Path, *, recorded: bool
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        open_one = _running_since_may(world, survey) if recorded else _placed_twice(world)
        before = world.snapshot()

        with pytest.raises(ValueError, match="gives no end to a deployment"):
            _confirm(world, survey, resolutions=_missing_retrieval(open_one, None))

        assert world.snapshot() == before


def test_an_accepted_fix_ends_a_recorded_deployment_at_its_last_confirmed_medium(
    tmp_path: Path,
) -> None:
    last_photo = dt.datetime(2026, 7, 20, 22, 0, tzinfo=dt.UTC)
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        running = _running_since_may(world, survey)
        world.times.times[running] = last_photo

        _confirm(world, survey, resolutions=_missing_retrieval(running, None))

        ended, placed = _deployments(world, "CAM 207")
        assert (ended.id, ended.period.end, ended.state) == (
            running,
            last_photo,
            DeploymentState.ENDED,
        )
        assert placed.state is DeploymentState.ACTIVE


def test_an_older_season_of_a_camera_leaves_its_running_deployment_open(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        running = world.deployment(world.camera(), frozenset({survey}))
        season(world, camera="CAM 207", station="ST50")

        _confirm(world, survey)

        older, current = _deployments(world, "CAM 207")
        assert (current.id, current.period.end, current.state) == (
            running,
            None,
            DeploymentState.ACTIVE,
        )
        assert older.state is DeploymentState.ENDED


def test_an_older_season_leaves_the_running_deployment_to_the_next_placement(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        running = _running_since_may(world, survey)
        season(world, camera="CAM 207", station="ST50")

        _confirm(world, survey, resolutions=_missing_retrieval(running, END_DATE))

        older, ended, placed = _deployments(world, "CAM 207")
        assert older.period.end == dt.datetime(2026, 4, 15, 16, 0, tzinfo=dt.UTC)
        assert (ended.id, ended.period.end, ended.state) == (
            running,
            END_DATE,
            DeploymentState.ENDED,
        )
        assert (placed.period.start, placed.state) == (AUGUST, DeploymentState.ACTIVE)


def _placed_before_may(world: RegisterWorld, survey: SurveyId) -> DeploymentId:
    """Run CAM 207 at ST22 from 15 May, and import its placement of 2 March at ST50 alone."""
    world.deployment(world.camera(), frozenset({survey}))
    placement = visit_entry(
        91, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0), camera="CAM 207", station="ST50"
    )
    world.epicollect.add(placement)
    return plan_import([placement], OFFSET)[0].id


def test_an_imported_deployment_that_the_running_one_follows_ends_on_her_date(
    tmp_path: Path,
) -> None:
    her_date = dt.datetime(2026, 5, 1, 17, 0, tzinfo=dt.UTC)
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        imported = _placed_before_may(world, survey)

        _confirm(world, survey, resolutions=_missing_retrieval(imported, her_date))

        older, running = _deployments(world, "CAM 207")
        assert (older.period, older.state) == (
            Interval(dt.datetime(2026, 3, 2, 14, 0, tzinfo=dt.UTC), her_date),
            DeploymentState.ENDED,
        )
        assert (running.period.end, running.state) == (None, DeploymentState.ACTIVE)


def test_an_imported_deployment_that_the_running_one_follows_needs_her_resolution(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        _placed_before_may(world, survey)
        before = world.snapshot()

        with pytest.raises(ValueError, match="has no resolution"):
            _confirm(world, survey)

        assert world.snapshot() == before


@pytest.mark.parametrize(
    "her_date",
    [None, dt.datetime(2026, 6, 1, 17, 0, tzinfo=dt.UTC)],
    ids=["retrieved after the running placement", "her date after the running placement"],
)
def test_a_deployment_that_would_overlap_the_running_one_is_refused(
    tmp_path: Path, her_date: dt.datetime | None
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        imported = _placed_before_may(world, survey)
        if her_date is None:
            world.epicollect.add(
                visit_entry(
                    92,
                    VisitAction.RETRIEVAL,
                    typed_time(2026, 7, 15, 9, 0),
                    camera="CAM 207",
                    station="ST50",
                )
            )
        before = world.snapshot()

        with pytest.raises(ValueError, match="would overlap in time"):
            _confirm(world, survey, resolutions=_missing_retrieval(imported, her_date))

        assert world.snapshot() == before


def test_an_overlap_that_the_register_already_holds_leaves_an_import_alone(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        running = world.deployment(world.camera(), frozenset({survey}))
        recorded = one(world, DeploymentRow, Deployment, DeploymentRow.id == str(running))
        # Two computers that placed the camera at once leave two Active deployments of it.
        twin = dataclasses.replace(
            recorded, id=DeploymentId(uuid.uuid4()), code=f"{recorded.code}-B", record=None
        )
        RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, twin)
        season(world, camera="CAM 207", station="ST50")

        _confirm(world, survey)

        assert len(_deployments(world, "CAM 207")) == 3


def test_a_deleted_deployment_neither_runs_on_nor_overlaps_an_import(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        running = _running_since_may(world, survey)
        world.service.delete_deployment(
            COORDINATOR, running, reopen_replaced_deployment=False, warning_confirmed=True
        )
        as_deleted = one(world, DeploymentRow, Deployment, DeploymentRow.id == str(running))
        world.epicollect.add(
            visit_entry(
                91,
                VisitAction.PLACEMENT,
                typed_time(2026, 3, 2, 9, 0),
                camera="CAM 207",
                station="ST50",
            ),
            visit_entry(
                92,
                VisitAction.RETRIEVAL,
                typed_time(2026, 7, 15, 9, 0),
                camera="CAM 207",
                station="ST50",
            ),
        )

        _confirm(world, survey)

        imported, kept, placed = _deployments(world, "CAM 207")
        assert kept == as_deleted
        assert (imported.period, imported.state) == (
            Interval(
                dt.datetime(2026, 3, 2, 14, 0, tzinfo=dt.UTC),
                dt.datetime(2026, 7, 15, 14, 0, tzinfo=dt.UTC),
            ),
            DeploymentState.ENDED,
        )
        assert (placed.period.start, placed.state) == (AUGUST, DeploymentState.ACTIVE)


def test_her_end_date_wins_over_the_last_confirmed_medium(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = world.survey()
        running = _running_since_may(world, survey)
        world.times.times[running] = dt.datetime(2026, 7, 20, 22, 0, tzinfo=dt.UTC)

        _confirm(world, survey, resolutions=_missing_retrieval(running, END_DATE))

        ended, _placed = _deployments(world, "CAM 207")
        assert (ended.id, ended.period.end) == (running, END_DATE)


def _imported(world: RegisterWorld, *, retrieved: bool = True) -> None:
    """Save the mapping, then import CAM 301's season, with or without its retrieval."""
    world.service.save_form_mapping(COORDINATOR, set(MAPPING))
    entries = season(world)
    if not retrieved:
        del world.epicollect.entries[entries[-1].id]
    _confirm(world, world.survey())


def _retyped(world: RegisterWorld, number: int, action: VisitAction) -> VisitChanges:
    """Retype one entry's action in the form, and give her acceptance of it (UC-13 V14)."""
    (entry,) = [e for e in world.epicollect.entries.values() if e.identifier.endswith(f"{number}")]
    world.epicollect.add(dataclasses.replace(entry, action=action))
    return _accepted(world, number, "3_Accion")


def test_a_deployment_whose_retrieval_the_team_retyped_as_a_revision_runs_on(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)

        world.service.confirm_visit_changes(
            COORDINATOR, _retyped(world, 7003, VisitAction.REVISION)
        )

        (deployment,) = _deployments(world, "CAM 301")
        assert deployment.state is DeploymentState.ACTIVE
        assert (deployment.period.end, deployment.end_cause, deployment.ending_event) == (
            None,
            None,
            None,
        )


def test_her_end_date_ends_a_deployment_that_lost_its_retrieval(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        changes = _retyped(world, 7003, VisitAction.REVISION)
        # The team also typed the placement an hour earlier, which she accepts.
        (placement,) = [
            e for e in world.epicollect.entries.values() if e.identifier.endswith("7001")
        ]
        world.epicollect.add(
            dataclasses.replace(placement, typed_moment=typed_time(2026, 3, 2, 8, 0))
        )
        moved = _accepted(world, 7001, "4_Fecha").answer_choices
        (deployment,) = _deployments(world, "CAM 301")
        ending = _missing_retrieval(deployment.id, END_DATE)
        update = {"answer_choices": changes.answer_choices + moved, "doubt_resolutions": ending}

        world.service.confirm_visit_changes(COORDINATOR, changes.model_copy(update=update))

        (rebuilt,) = _deployments(world, "CAM 301")
        assert (rebuilt.period.start, rebuilt.period.end) == (PLACED_EARLIER, END_DATE)
        assert (rebuilt.state, rebuilt.end_cause, rebuilt.ending_event) == (
            DeploymentState.ENDED,
            None,
            None,
        )


def test_a_revision_the_team_retyped_as_a_retrieval_ends_its_deployment(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world, retrieved=False)

        world.service.confirm_visit_changes(
            COORDINATOR, _retyped(world, 7002, VisitAction.RETRIEVAL)
        )

        (deployment,) = _deployments(world, "CAM 301")
        # The revision found the camera off, so the retrieval failed (D-666).
        assert (deployment.period.end, deployment.state, deployment.end_cause) == (
            REVISED_AT,
            DeploymentState.ENDED,
            EndCause.RETRIEVED_AND_FAILED,
        )
        assert deployment.ending_event is None


@pytest.mark.parametrize(
    ("question", "label", "refusal"),
    [
        pytest.param("5_Camara", "CAM 302", "no camera carries the label CAM 302", id="camera"),
        pytest.param("2_Estacion", "CAM 301", "changes the visit's StationName", id="station"),
    ],
)
def test_a_form_answer_that_no_visit_can_take_is_refused(
    tmp_path: Path, question: str, label: str, refusal: str
) -> None:
    """A new camera is recorded first, and no contract records a visit's move of station."""
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        station = QuestionMatch(question="2_Estacion", meaning=VisitAnswerKind.STATION_NAME)
        world.service.save_form_mapping(COORDINATOR, {*MAPPING, station})
        (revision,) = [
            e for e in world.epicollect.entries.values() if e.identifier.endswith("7002")
        ]
        world.epicollect.add(dataclasses.replace(revision, camera_label=label))
        choice = AnswerChoice(
            visit=_visit_of(world, 7002).id,
            question=question,
            chosen_source=AnswerSource.EPICOLLECT,
        )
        before = world.snapshot()

        with pytest.raises(InvalidInputError, match=refusal):
            world.service.confirm_visit_changes(
                COORDINATOR,
                VisitChanges(answer_choices=(choice,), visit_deletions=(), doubt_resolutions=()),
            )

        assert world.snapshot() == before


def test_a_kept_visit_whose_entry_stays_in_epicollect_is_not_marked(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        placement = _visit_of(world, 7001)
        kept = VisitDeletion(visit=placement.id, delete=False, move_card_to=None)

        world.service.confirm_visit_changes(
            COORDINATOR,
            VisitChanges(answer_choices=(), visit_deletions=(kept,), doubt_resolutions=()),
        )

        where = EpicollectEntryRow.visit == str(placement.id)
        assert not one(world, EpicollectEntryRow, EpicollectEntry, where).no_longer_in_epicollect


def _accepted(world: RegisterWorld, number: int, question: str) -> VisitChanges:
    """Give her acceptance of the form's answer to one question of one entry."""
    choice = AnswerChoice(
        visit=_visit_of(world, number).id, question=question, chosen_source=AnswerSource.EPICOLLECT
    )
    return VisitChanges(answer_choices=(choice,), visit_deletions=(), doubt_resolutions=())


@pytest.mark.parametrize(
    ("card", "state"), [(None, DeploymentState.ENDED), (CARD, DeploymentState.INGESTED)]
)
def test_a_deployment_that_keeps_its_retrieval_keeps_its_event_and_state(
    tmp_path: Path, card: CardId | None, state: DeploymentState
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        (imported,) = _deployments(world, "CAM 301")
        # The retrieval's card makes the deployment Ingested, which the rebuild keeps (D-679).
        carded = dataclasses.replace(_visit_of(world, 7003), card_taken_out=card)
        RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, carded)
        (retrieval,) = [
            e for e in world.epicollect.entries.values() if e.identifier.endswith("7003")
        ]
        world.epicollect.add(
            dataclasses.replace(retrieval, typed_moment=typed_time(2026, 4, 15, 12, 0))
        )

        world.service.confirm_visit_changes(COORDINATOR, _accepted(world, 7003, "4_Fecha"))

        (rebuilt,) = _deployments(world, "CAM 301")
        assert (rebuilt.period.end, rebuilt.state, rebuilt.end_cause) == (
            dt.datetime(2026, 4, 15, 17, 0, tzinfo=dt.UTC),
            state,
            EndCause.RETRIEVED_AND_WORKING,
        )
        assert imported.ending_event is not None
        assert rebuilt.ending_event == imported.ending_event


def test_an_end_she_gave_at_the_import_stays_when_a_change_touches_the_deployment(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.service.save_form_mapping(COORDINATOR, set(MAPPING))
        first = _placed_twice(world)
        _confirm(world, world.survey(), resolutions=_missing_retrieval(first, END_DATE))
        (placement,) = [
            e for e in world.epicollect.entries.values() if e.identifier.endswith("7051")
        ]
        world.epicollect.add(dataclasses.replace(placement, camera_on=False))

        world.service.confirm_visit_changes(COORDINATOR, _accepted(world, 7051, "6_Encendida"))

        ended, _running = _deployments(world, "CAM 21")
        assert (ended.period.end, ended.state) == (END_DATE, DeploymentState.ENDED)


def test_the_last_of_two_retrievals_ends_the_deployment_with_its_event(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world)
        (imported,) = _deployments(world, "CAM 301")

        world.service.confirm_visit_changes(
            COORDINATOR, _retyped(world, 7002, VisitAction.RETRIEVAL)
        )

        (rebuilt,) = _deployments(world, "CAM 301")
        assert (rebuilt.period.end, rebuilt.ending_event) == (
            imported.period.end,
            imported.ending_event,
        )


def test_an_end_that_no_visit_gave_stays_when_a_change_touches_the_deployment(
    tmp_path: Path,
) -> None:
    ended_at = dt.datetime(2026, 4, 1, 15, 0, tzinfo=dt.UTC)
    with RegisterWorld.open(tmp_path) as world:
        _imported(world, retrieved=False)
        (running,) = _deployments(world, "CAM 301")
        camera = one(world, CameraRow, Camera, CameraRow.identifier == "CAM 301")
        # An event that no visit gave ends the deployment, as a retrieval typed by hand does.
        event = CameraEvent.create(CameraEventKind.RETRIEVED_AND_WORKING, ended_at.date(), camera)
        ended = dataclasses.replace(
            running,
            period=Interval(running.period.start, ended_at),
            state=DeploymentState.ENDED,
            end_cause=EndCause.RETRIEVED_AND_WORKING,
            ending_event=event.id,
        )
        RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, event, ended)
        (revision,) = [
            e for e in world.epicollect.entries.values() if e.identifier.endswith("7002")
        ]
        world.epicollect.add(dataclasses.replace(revision, camera_on=True))

        world.service.confirm_visit_changes(COORDINATOR, _accepted(world, 7002, "6_Encendida"))

        (rebuilt,) = _deployments(world, "CAM 301")
        assert (rebuilt.period.end, rebuilt.state, rebuilt.ending_event) == (
            ended_at,
            DeploymentState.ENDED,
            event.id,
        )


def test_a_kept_retrieval_that_found_the_camera_off_keeps_its_failed_cause(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.service.save_form_mapping(COORDINATOR, set(MAPPING))
        retrieval = visit_entry(
            82, VisitAction.RETRIEVAL, typed_time(2026, 4, 15, 11, 0), camera_on=False
        )
        world.epicollect.add(
            visit_entry(81, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0)), retrieval
        )
        _confirm(world, world.survey())
        (imported,) = _deployments(world, "CAM 301")
        world.epicollect.add(
            dataclasses.replace(retrieval, typed_moment=typed_time(2026, 4, 15, 12, 0))
        )

        world.service.confirm_visit_changes(COORDINATOR, _accepted(world, 7082, "4_Fecha"))

        (rebuilt,) = _deployments(world, "CAM 301")
        assert imported.end_cause is EndCause.RETRIEVED_AND_FAILED
        assert (rebuilt.end_cause, rebuilt.ending_event) == (
            EndCause.RETRIEVED_AND_FAILED,
            imported.ending_event,
        )


@pytest.mark.parametrize(
    ("action", "cause"),
    [(VisitAction.SWAP, EndCause.SWAPPED), (VisitAction.RELOCATION, EndCause.RELOCATED)],
)
def test_a_revision_retyped_as_a_swap_or_a_relocation_gives_the_end_its_cause(
    tmp_path: Path, action: VisitAction, cause: EndCause
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world, retrieved=False)

        world.service.confirm_visit_changes(COORDINATOR, _retyped(world, 7002, action))

        (deployment,) = _deployments(world, "CAM 301")
        assert (deployment.period.end, deployment.state, deployment.end_cause) == (
            REVISED_AT,
            DeploymentState.ENDED,
            cause,
        )


def test_deleting_the_swap_that_ended_a_deployment_without_an_event_reopens_it(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _imported(world, retrieved=False)
        world.service.confirm_visit_changes(COORDINATOR, _retyped(world, 7002, VisitAction.SWAP))
        swap = VisitDeletion(visit=_visit_of(world, 7002).id, delete=True, move_card_to=None)

        world.service.confirm_visit_changes(
            COORDINATOR,
            VisitChanges(answer_choices=(), visit_deletions=(swap,), doubt_resolutions=()),
        )

        (deployment,) = _deployments(world, "CAM 301")
        assert (deployment.period.end, deployment.state, deployment.end_cause) == (
            None,
            DeploymentState.ACTIVE,
            None,
        )


def test_two_deployments_of_one_camera_and_day_take_two_codes(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.epicollect.add(
            visit_entry(71, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 9, 0)),
            visit_entry(72, VisitAction.RETRIEVAL, typed_time(2026, 3, 2, 10, 0)),
            visit_entry(73, VisitAction.PLACEMENT, typed_time(2026, 3, 2, 11, 0)),
        )

        _confirm(world, world.survey())

        codes = {deployment.code for deployment in _deployments(world, "CAM 301")}
        assert len(codes) == 2
