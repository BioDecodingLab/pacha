"""Integration tests of her corrections of a visit and of what a later import then brings.

A revision at «Rio Claro» was registered at 11:53 with CAM 22. The coordinator corrects its time
to 09:53, and the field team then changes its camera to CAM 23 (UC-13 V14, D-656, D-647). CAM 23
and CAM 24 stood at the same station over the same dates.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.domain import Camera, Deployment, Entry, EpicollectEntry, Visit
from pacha.field_register.tables import (
    CameraRow,
    DeploymentRow,
    EpicollectEntryRow,
    KeptAnswerRow,
    VisitRow,
)
from pacha.shared_kernel.dtos import (
    AnswerChoice,
    DeploymentDetail,
    DoubtResolution,
    ImportDoubt,
    QuestionMatch,
    VisitAnswerChange,
    VisitChanges,
    VisitCorrection,
    VisitDeletion,
    VisitView,
)
from pacha.shared_kernel.enumerations import (
    AnswerSource,
    DeploymentState,
    DeploymentWarning,
    DoubtKind,
    EndCause,
    RetrievalResult,
    VisitAction,
    VisitAnswerKind,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, RecordId, VisitId
from pacha.shared_kernel.records import Record, card_named
from tests.contract_bindings.field_register.cameras import deleted
from tests.contract_bindings.field_register.epicollect import (
    MAPPING,
    OFFSET,
    confirm_all,
    one,
    request,
    visit_entry,
)
from tests.contract_bindings.field_register.scenes import change, second_station
from tests.support.bus import arrival
from tests.support.field_register import (
    ANNOTATOR,
    COORDINATOR,
    NOW,
    RegisterWorld,
    card_record,
    new_deployment,
    typed_time,
)

ZONE: Final = dt.timezone(OFFSET)
# The entries of the revisions of CAM 22 and of the retrieval of CAM 22.
MARCH: Final = 2
MAY: Final = 3
RETRIEVAL: Final = 4
QUESTION: Final = {"time": "4_Fecha", "camera": "5_Camara"}


def _season(world: RegisterWorld, mapping: frozenset[QuestionMatch] = MAPPING) -> None:
    """Import the season of CAM 22, CAM 23 and CAM 24 at «Rio Claro»."""
    world.service.save_form_mapping(COORDINATOR, set(mapping))
    placed, ended = typed_time(2025, 2, 27, 9, 0), typed_time(2025, 7, 2, 9, 0)
    rows = [
        (1, VisitAction.PLACEMENT, placed, "CAM 22"),
        (MARCH, VisitAction.REVISION, typed_time(2025, 3, 28, 10, 0), "CAM 22"),
        (MAY, VisitAction.REVISION, typed_time(2025, 5, 7, 11, 53), "CAM 22"),
        (RETRIEVAL, VisitAction.RETRIEVAL, ended, "CAM 22"),
        (11, VisitAction.PLACEMENT, placed, "CAM 23"),
        (12, VisitAction.RETRIEVAL, ended, "CAM 23"),
        (21, VisitAction.PLACEMENT, placed, "CAM 24"),
        (22, VisitAction.RETRIEVAL, ended, "CAM 24"),
    ]
    entries = {
        number: visit_entry(number, action, typed, camera=camera, station="Rio Claro")
        for number, action, typed, camera in rows
    }
    # The revision of May answers both questions on the clock, so that losing either one shows.
    entries[MAY] = dataclasses.replace(
        entries[MAY],
        clock_found_wrong=True,
        camera_time_before_correction=typed_time(2025, 5, 7, 11, 40),
    )
    world.epicollect.add(*entries.values())
    world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset({world.survey()})))


def _change_in_epicollect(world: RegisterWorld, number: int, **answers: object) -> None:
    """Let the field team edit one entry, which Epicollect stamps with a later upload."""
    (entry,) = [
        e for e in world.epicollect.entries.values() if e.identifier.endswith(f"{number + 7000}")
    ]
    edited = dataclasses.replace(entry, uploaded_at=NOW, **answers)  # type: ignore[arg-type]  # Each key is an Entry field.
    world.epicollect.add(edited)


def _visit(world: RegisterWorld, number: int) -> Visit:
    """Give the visit that the entry of an invented number gave."""
    identifier = f"5f1c2e9a-0000-4000-8000-{number + 7000:012d}"
    entry = one(world, EpicollectEntryRow, EpicollectEntry, EpicollectEntryRow.id == identifier)
    return one(world, VisitRow, Visit, VisitRow.id == str(entry.visit))


def _camera(world: RegisterWorld, label: str) -> CameraId:
    return one(world, CameraRow, Camera, CameraRow.identifier == label).id


def _deployment(world: RegisterWorld, label: str) -> Deployment:
    camera = str(_camera(world, label))
    return one(world, DeploymentRow, Deployment, DeploymentRow.camera == camera)


def _camera_of(world: RegisterWorld, number: int) -> str:
    """Give the label of the camera whose deployment holds the visit."""
    deployment = str(_visit(world, number).deployment)
    held = one(world, DeploymentRow, Deployment, DeploymentRow.id == deployment)
    return one(world, CameraRow, Camera, CameraRow.id == str(held.camera)).identifier


def _correction(visit: VisitId, **answers: object) -> VisitCorrection:
    empty = dict.fromkeys(VisitCorrection.model_fields, None)
    return VisitCorrection.model_validate(empty | {"visit": visit} | answers)


def _changes(
    *corrections: VisitCorrection,
    choices: tuple[AnswerChoice, ...] = (),
    resolutions: tuple[DoubtResolution, ...] = (),
    deletions: tuple[VisitDeletion, ...] = (),
) -> VisitChanges:
    return VisitChanges(
        answer_choices=choices,
        visit_deletions=deletions,
        doubt_resolutions=resolutions,
        visit_corrections=corrections,
    )


def _choice(visit: VisitId, answer: str, source: AnswerSource) -> AnswerChoice:
    return AnswerChoice(visit=visit, question=QUESTION[answer], chosen_source=source)


def _listed(world: RegisterWorld, visit: VisitId) -> list[VisitAnswerChange]:
    survey = world.survey(f"Listing {uuid.uuid4()}")
    found = world.service.list_visit_answer_changes(COORDINATOR, request(frozenset({survey})))
    return [change for change in found if change.visit == visit]


def _correct_may_to_0953(world: RegisterWorld) -> None:
    corrected = dt.datetime(2025, 5, 7, 9, 53, tzinfo=ZONE)
    correction = _correction(_visit(world, MAY).id, moment=corrected)
    world.service.confirm_visit_changes(COORDINATOR, _changes(correction))


def _shown(detail: DeploymentDetail, visit: VisitId) -> VisitView:
    (view,) = [v for v in detail.visits if v.visit == visit]
    return view


def test_a_correction_and_an_epicollect_change_show_apart(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        _correct_may_to_0953(world)
        _change_in_epicollect(world, MAY, camera_label="CAM 23")

        rows = _listed(world, _visit(world, MAY).id)

        corrected = "2025-05-07T14:53:00+00:00"
        assert [
            (r.question, r.held_answer, r.epicollect_answer, r.coordinator_answer) for r in rows
        ] == [
            ("4_Fecha", corrected, None, corrected),
            ("5_Camara", "CAM 22", "CAM 23", None),
        ]


def test_an_accepted_camera_moves_the_visit_and_settles_both_answers(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        _correct_may_to_0953(world)
        _change_in_epicollect(world, MAY, camera_label="CAM 23")
        visit = _visit(world, MAY).id
        accepted = _changes(
            choices=(
                _choice(visit, "camera", AnswerSource.EPICOLLECT),
                _choice(visit, "time", AnswerSource.COORDINATOR),
            )
        )
        left, joined = _deployment(world, "CAM 22"), _deployment(world, "CAM 23")
        before = world.snapshot()
        previewed = world.service.list_deployment_rebuilds(COORDINATOR, accepted)
        assert world.snapshot() == before

        world.clock.advance(dt.timedelta(minutes=5))
        world.service.confirm_visit_changes(COORDINATOR, accepted)

        assert {r.deployment for r in previewed} == {left.id, joined.id}
        assert [r.doubts for r in previewed] == [(), ()]
        assert _camera_of(world, MAY) == "CAM 23"
        assert _visit(world, MAY).moment == dt.datetime(2025, 5, 7, 9, 53, tzinfo=ZONE)
        assert _deployment(world, "CAM 22").period == left.period
        assert _deployment(world, "CAM 23").period == joined.period
        assert _listed(world, visit) == []
        member = _shown(world.service.get_deployment(ANNOTATOR, joined.id), visit)
        coordinator = _shown(world.service.get_deployment(COORDINATOR, joined.id), visit)
        assert (member.changed_by, coordinator.changed_by) == (None, COORDINATOR)
        assert coordinator.changed_at == member.changed_at == world.clock.now()
        unchanged = _shown(
            world.service.get_deployment(COORDINATOR, left.id), _visit(world, MARCH).id
        )
        assert (unchanged.changed_by, unchanged.changed_at) == (None, None)


def test_a_refused_change_is_not_listed_again_and_marks_no_one(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        march = _visit(world, MARCH).id
        correction = _correction(march, camera=_camera(world, "CAM 24"))
        world.service.confirm_visit_changes(COORDINATOR, _changes(correction))
        _change_in_epicollect(world, MARCH, camera_label="CAM 23")
        side_by_side = [
            (r.held_answer, r.epicollect_answer, r.coordinator_answer)
            for r in _listed(world, march)
        ]
        confirmed_at = world.service.get_deployment(COORDINATOR, _deployment(world, "CAM 24").id)
        world.clock.advance(dt.timedelta(days=1))

        refused = _choice(march, "camera", AnswerSource.COORDINATOR)
        world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(refused,)))

        assert side_by_side == [("CAM 24", "CAM 23", "CAM 24")]
        assert _camera_of(world, MARCH) == "CAM 24"
        assert _listed(world, march) == []
        now = world.service.get_deployment(COORDINATOR, _deployment(world, "CAM 24").id)
        assert _shown(now, march).changed_at == _shown(confirmed_at, march).changed_at


def test_each_corrected_answer_reaches_the_visit(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        before_correction = dt.datetime(2025, 5, 7, 8, 0, tzinfo=ZONE)
        correction = _correction(
            _visit(world, MAY).id,
            action=VisitAction.RETRIEVAL,
            camera_on=False,
            clock_found_wrong=False,
            camera_time_before_correction=before_correction,
        )

        world.service.confirm_visit_changes(COORDINATOR, _changes(correction))

        visit = _visit(world, MAY)
        assert (visit.action, visit.camera_on, visit.clock_found_wrong) == (
            VisitAction.RETRIEVAL,
            False,
            False,
        )
        assert visit.camera_time_before_correction == before_correction


def test_a_correction_that_restates_the_camera_of_a_visit_moves_nothing(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        placement, deployment = _visit(world, 1), _deployment(world, "CAM 22")
        # The day before the deployment began, so no deployment holds the corrected moment.
        earlier = dt.datetime(2025, 2, 26, 9, 0, tzinfo=ZONE)
        correction = _correction(placement.id, moment=earlier, camera=deployment.camera)

        world.service.confirm_visit_changes(COORDINATOR, _changes(correction))

        assert (_visit(world, 1).deployment, _visit(world, 1).moment) == (deployment.id, earlier)


def test_a_correction_that_gives_what_the_register_holds_marks_no_one(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        march, deployment = _visit(world, MARCH), _deployment(world, "CAM 22")
        correction = _correction(march.id, moment=march.moment, action=march.action)

        world.service.confirm_visit_changes(COORDINATOR, _changes(correction))

        shown = _shown(world.service.get_deployment(COORDINATOR, deployment.id), march.id)
        assert (shown.changed_by, shown.changed_at) == (None, None)


def test_a_retrieval_that_moves_ends_its_new_deployment_without_the_old_event(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        # CAM 23 loses its own retrieval, so its deployment runs on and can take CAM 22's.
        deletion = VisitDeletion(visit=_visit(world, 12).id, delete=True, move_card_to=None)
        world.service.confirm_visit_changes(COORDINATOR, _changes(deletions=(deletion,)))
        correction = _correction(_visit(world, RETRIEVAL).id, camera=_camera(world, "CAM 23"))

        world.service.confirm_visit_changes(COORDINATOR, _changes(correction))

        left, joined = _deployment(world, "CAM 22"), _deployment(world, "CAM 23")
        assert (left.state, left.period.end) == (DeploymentState.ACTIVE, None)
        assert joined.end_cause is EndCause.RETRIEVED_AND_WORKING
        assert joined.ending_event is None


def _running(world: RegisterWorld, label: str, began: dt.datetime) -> DeploymentId:
    """Place a new camera at another station, with a deployment that runs on from a day."""
    surveys = frozenset({world.survey(f"Later {label}")})
    request = new_deployment(world.camera(label), surveys, start=began)
    warned = {"acknowledged_warnings": frozenset(DeploymentWarning)}
    return world.place(request.model_copy(update=warned))


def _move_outside_the_season(world: RegisterWorld, label: str) -> VisitChanges:
    """Move the May revision to a camera whose deployment at «Rio Claro» ends before it."""
    moment = dt.datetime(2025, 7, 20, 9, 0, tzinfo=ZONE)
    visit = _visit(world, MAY).id
    return _changes(_correction(visit, moment=moment, camera=_camera(world, label)))


def test_a_move_no_deployment_holds_waits_for_its_fix_accepted(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        began = dt.datetime(2025, 7, 10, 9, 0, tzinfo=ZONE)
        running = _running(world, "CAM 90", began)
        moved = _move_outside_the_season(world, "CAM 90")
        (rebuild,) = [
            r for r in world.service.list_deployment_rebuilds(COORDINATOR, moved) if r.doubts
        ]
        (doubt,) = rebuild.doubts
        refused = [
            DoubtResolution(doubt=doubt.doubt, accepted_fix=False, end_date=None, camera=None),
            DoubtResolution(
                doubt=doubt.doubt,
                accepted_fix=True,
                end_date=None,
                camera=_camera(world, "CAM 23"),
            ),
        ]
        before = world.snapshot()
        for resolutions in [(), *[(r,) for r in refused]]:
            with pytest.raises(InvalidInputError, match="fix of its doubt accepted"):
                world.service.confirm_visit_changes(
                    COORDINATOR, moved.model_copy(update={"doubt_resolutions": resolutions})
                )
        assert world.snapshot() == before

        accept = DoubtResolution(doubt=doubt.doubt, accepted_fix=True, end_date=None, camera=None)
        world.service.confirm_visit_changes(
            COORDINATOR, moved.model_copy(update={"doubt_resolutions": (accept,)})
        )

        assert (doubt.kind, doubt.built_deployment) == (
            DoubtKind.VISIT_WITHOUT_DEPLOYMENT,
            running,
        )
        assert rebuild.deployment == _deployment(world, "CAM 22").id
        assert doubt.visit == _visit(world, MAY).id
        assert _visit(world, MAY).deployment == running


def _ended_before(_world: RegisterWorld) -> str:
    """Name a camera whose only deployment ended before the visit."""
    return "CAM 23"


def _began_after(world: RegisterWorld) -> str:
    _running(world, "CAM 91", dt.datetime(2025, 8, 1, 9, 0, tzinfo=ZONE))
    return "CAM 91"


def _ended_elsewhere(world: RegisterWorld) -> str:
    """Name a camera whose ended deployment at another station holds the visit's moment."""
    second_station(world, "CAM 92")
    deployment = _deployment(world, "CAM 92")
    world.service.update_deployment(
        COORDINATOR,
        deployment.id,
        change(
            start=dt.datetime(2025, 6, 1, 9, 0, tzinfo=ZONE),
            end=dt.datetime(2025, 8, 1, 9, 0, tzinfo=ZONE),
            retrieval_result=RetrievalResult.RETRIEVED_WORKING,
            acknowledged_warnings=frozenset(DeploymentWarning),
        ),
    )
    return "CAM 92"


@pytest.mark.parametrize("camera", [_ended_before, _began_after, _ended_elsewhere])
def test_a_move_to_a_camera_with_no_deployment_that_fits_is_refused(
    tmp_path: Path, camera: Callable[[RegisterWorld], str]
) -> None:
    """A camera whose open deployment began after the visit, or with none open, takes no visit."""
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        label = camera(world)
        moved = _move_outside_the_season(world, label)
        doubts = [
            d for r in world.service.list_deployment_rebuilds(COORDINATOR, moved) for d in r.doubts
        ]
        accepted = tuple(
            DoubtResolution(doubt=d.doubt, accepted_fix=True, end_date=None, camera=None)
            for d in doubts
        )

        with pytest.raises(InvalidInputError, match="no open deployment"):
            world.service.confirm_visit_changes(
                COORDINATOR, moved.model_copy(update={"doubt_resolutions": accepted})
            )

        assert _camera_of(world, MAY) == "CAM 22"


def test_a_correction_asks_epicollect_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)

        def unreachable(_entries: object) -> list[object]:
            message = "Epicollect does not answer"
            raise ConnectionError(message)

        monkeypatch.setattr(world.epicollect, "read_chosen_entries", unreachable)

        _correct_may_to_0953(world)

        assert _visit(world, MAY).moment == dt.datetime(2025, 5, 7, 9, 53, tzinfo=ZONE)


def _missing_visit(_world: RegisterWorld) -> tuple[VisitChanges, type[Exception], str]:
    correction = _correction(VisitId(uuid.UUID(int=9)), camera_on=False)
    return _changes(correction), UnknownIdentifierError, "no visit"


def _deleted_camera(world: RegisterWorld) -> tuple[VisitChanges, type[Exception], str]:
    gone = deleted(world, "CAM 30")
    correction = _correction(_visit(world, MAY).id, camera=gone)
    return _changes(correction), InvalidInputError, "deleted camera"


@pytest.mark.parametrize("case", [_missing_visit, _deleted_camera])
def test_a_correction_that_breaks_a_rule_changes_nothing(
    tmp_path: Path,
    case: Callable[[RegisterWorld], tuple[VisitChanges, type[Exception], str]],
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        changes, error, message = case(world)
        before = world.snapshot()

        for operation in (
            world.service.list_deployment_rebuilds,
            world.service.confirm_visit_changes,
        ):
            with pytest.raises(error, match=message):
                operation(COORDINATOR, changes)

        assert world.snapshot() == before


def test_a_changed_entry_of_a_deleted_visit_is_not_listed(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        visit = _visit(world, MARCH).id
        deletion = VisitDeletion(visit=visit, delete=True, move_card_to=None)
        world.service.confirm_visit_changes(COORDINATOR, _changes(deletions=(deletion,)))
        _change_in_epicollect(world, MARCH, camera_label="CAM 23")

        assert _listed(world, visit) == []


@pytest.mark.parametrize(("reworded", "marked"), [(" (seen again)", str(COORDINATOR)), ("", None)])
def test_a_new_kept_answer_marks_who_confirmed_it(
    tmp_path: Path, reworded: str, marked: str | None
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        entry = _imported_placement(world)
        answers = tuple(
            dataclasses.replace(answer, text=f"{answer.text}{reworded}")
            for answer in entry.kept_answers
        )
        _change_in_epicollect(world, 1, kept_answers=answers)
        visit = _visit(world, 1).id
        choice = AnswerChoice(
            visit=visit,
            question=entry.kept_answers[0].question,
            chosen_source=AnswerSource.EPICOLLECT,
        )

        world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(choice,)))

        (row,) = world.rows(VisitRow, VisitRow.id == str(visit))
        assert row.changed_by == marked


def test_a_note_that_the_form_no_longer_holds_is_emptied(tmp_path: Path) -> None:
    # The new value is empty, so only a comparison with the row tells it from a column that this
    # computer never read, which writes no record for coordinators (Q6 of
    # confirm_visit_changes, D-1114).
    with RegisterWorld.open(tmp_path) as world:
        entry = _imported_placement(world)
        _change_in_epicollect(world, 1, kept_answers=())
        question = entry.kept_answers[0].question
        (kept,) = world.rows(KeptAnswerRow, KeptAnswerRow.question == question)
        choice = AnswerChoice(
            visit=VisitId(uuid.UUID(kept.visit)),
            question=question,
            chosen_source=AnswerSource.EPICOLLECT,
        )

        world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(choice,)))

        (row,) = world.rows(KeptAnswerRow, KeptAnswerRow.id == kept.id)
    assert (kept.text is not None, row.text) == (True, None)


def _imported_placement(world: RegisterWorld) -> Entry:
    """Import one placement of CAM 22 whose entry holds the answers kept as written."""
    world.service.save_form_mapping(COORDINATOR, set(MAPPING))
    placed = typed_time(2025, 2, 27, 9, 0)
    entry = visit_entry(1, VisitAction.PLACEMENT, placed, camera="CAM 22", rich=True)
    world.epicollect.add(entry)
    world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset({world.survey()})))
    return entry


def _rows(world: RegisterWorld) -> list[str]:
    return sorted(
        repr(row)
        for model in (VisitRow, DeploymentRow, EpicollectEntryRow)
        for row in world.rows(model)
    )


def _apply(world: RegisterWorld, records: list[Record]) -> None:
    """Let a computer receive the records in this order."""
    world.outbox.waiting.history.land(*[arrival(r, minute) for minute, r in enumerate(records)])
    world.outbox.bus.catch_up()


def test_a_second_computer_rebuilds_the_corrections_from_the_records(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        _season(author)
        _correct_may_to_0953(author)
        _change_in_epicollect(author, MAY, camera_label="CAM 23")
        accepted = _choice(_visit(author, MAY).id, "camera", AnswerSource.EPICOLLECT)
        author.service.confirm_visit_changes(COORDINATOR, _changes(choices=(accepted,)))
        records = list(author.outbox.waiting.made)
        _apply(author, records)
        with RegisterWorld.open(tmp_path / "reader") as reader:
            _apply(reader, records)

            assert _rows(reader) == _rows(author)


# The attributes of an entry that its first version lacks.
_NEW_COLUMNS: Final = tuple(
    field.name
    for field in dataclasses.fields(EpicollectEntry)
    if field.name.startswith("imported_") and field.name not in {"imported_at", "imported_by"}
)


def _first_version(record: Record) -> Record:
    """Give a record as an earlier PACHA wrote it, without the keys that came later."""
    if record.type not in {"Visit", "EpicollectEntryForCoordinators"}:
        return record
    later = {*_NEW_COLUMNS, "change_confirmed"}
    body = {name: value for name, value in record.body.items() if name not in later}
    return record.model_copy(update={"version": 1, "body": body})


@pytest.mark.parametrize("entries_first", [False, True])
def test_an_earlier_version_takes_the_registered_answers_as_imported(
    tmp_path: Path, *, entries_first: bool
) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        _season(author)
        records = [_first_version(r) for r in author.outbox.waiting.made]
        if entries_first:
            records.sort(key=lambda r: r.type != "EpicollectEntryForCoordinators")
        with RegisterWorld.open(tmp_path / "reader") as reader:
            _apply(reader, records)

            where = EpicollectEntryRow.visit == str(_visit(author, MAY).id)
            taken = one(reader, EpicollectEntryRow, EpicollectEntry, where)
            wrote = one(author, EpicollectEntryRow, EpicollectEntry, where)
            assert (taken.imported_answers(), taken.imported_utc_offset) == (
                wrote.imported_answers(),
                wrote.imported_utc_offset,
            )


def test_a_later_record_of_the_first_version_leaves_the_imported_answers(tmp_path: Path) -> None:
    """A computer not yet updated changes the visit and its entry without the imported answers."""
    with RegisterWorld.open(tmp_path / "author") as author:
        _season(author)
        records = [_first_version(r) for r in author.outbox.waiting.made]
        where = EpicollectEntryRow.visit == str(_visit(author, MAY).id)
        wrote = one(author, EpicollectEntryRow, EpicollectEntry, where).imported_answers()
        moved = dict(
            one(author, VisitRow, Visit, VisitRow.id == str(_visit(author, MAY).id)).__dict__
        )
        visit, entry = (
            next(r for r in records if r.type == kind and r.body["id"] == identifier)
            for kind, identifier in [
                ("Visit", str(moved["id"])),
                ("EpicollectEntryForCoordinators", "5f1c2e9a-0000-4000-8000-000000007003"),
            ]
        )
        later = [
            visit.model_copy(
                update={
                    "identifier": RecordId(uuid.UUID(int=901)),
                    "body": {**visit.body, "moment": "2025-05-07T14:53:00+00:00"},
                }
            ),
            entry.model_copy(
                update={
                    "identifier": RecordId(uuid.UUID(int=902)),
                    "body": {**entry.body, "no_longer_in_epicollect": True},
                }
            ),
        ]
        with RegisterWorld.open(tmp_path / "reader") as reader:
            _apply(reader, records + later)

            kept = one(reader, EpicollectEntryRow, EpicollectEntry, where)
            assert (kept.imported_answers(), kept.no_longer_in_epicollect) == (wrote, True)


def test_a_deleted_visit_stays_deleted_whatever_its_correction_says(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        visit = _visit(world, MAY).id
        correction = _correction(visit, camera=_camera(world, "CAM 23"))
        deletion = VisitDeletion(visit=visit, delete=True, move_card_to=None)

        world.service.confirm_visit_changes(
            COORDINATOR, _changes(correction, deletions=(deletion,))
        )

        assert not world.rows(VisitRow, VisitRow.id == str(visit))


def _move(world: RegisterWorld, label: str, moment: dt.datetime) -> VisitChanges:
    """Move the May revision to a camera and a moment."""
    visit = _visit(world, MAY).id
    return _changes(_correction(visit, moment=moment, camera=_camera(world, label)))


def _doubts(world: RegisterWorld, changes: VisitChanges) -> list[ImportDoubt]:
    shown = world.service.list_deployment_rebuilds(COORDINATOR, changes)
    return [doubt for rebuild in shown for doubt in rebuild.doubts]


def test_a_deleted_deployment_takes_no_moved_visit(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        world.service.delete_deployment(
            COORDINATOR,
            _deployment(world, "CAM 23").id,
            reopen_replaced_deployment=False,
            warning_confirmed=True,
        )

        doubts = _doubts(world, _move(world, "CAM 23", _visit(world, MAY).moment))

        assert [d.kind for d in doubts] == [DoubtKind.VISIT_WITHOUT_DEPLOYMENT]


@pytest.mark.parametrize(
    "moment",
    [dt.datetime(2025, 2, 27, 9, 0, tzinfo=ZONE), dt.datetime(2025, 7, 2, 9, 0, tzinfo=ZONE)],
)
def test_a_deployment_holds_the_moments_of_its_start_and_its_end(
    tmp_path: Path, moment: dt.datetime
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)

        assert _doubts(world, _move(world, "CAM 23", moment)) == []


def test_a_visit_at_the_moment_two_deployments_meet_joins_the_later_one(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        earlier = _deployment(world, "CAM 23")
        meeting = dt.datetime(2025, 7, 2, 9, 0, tzinfo=ZONE)
        surveys = frozenset({world.survey("Later")})
        request = new_deployment(
            _camera(world, "CAM 23"), surveys, start=meeting, station=earlier.station
        )
        warned = {"acknowledged_warnings": frozenset(DeploymentWarning)}
        later = world.place(request.model_copy(update=warned))

        world.service.confirm_visit_changes(COORDINATOR, _move(world, "CAM 23", meeting))

        assert _visit(world, MAY).deployment == later


def test_a_fix_accepted_for_one_visit_and_camera_moves_no_other(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        began = dt.datetime(2025, 7, 10, 9, 0, tzinfo=ZONE)
        _running(world, "CAM 90", began)
        _running(world, "CAM 91", began)
        moved = _move_outside_the_season(world, "CAM 90")
        (doubt,) = _doubts(world, moved)
        accept = DoubtResolution(doubt=doubt.doubt, accepted_fix=True, end_date=None, camera=None)
        may = moved.visit_corrections[0]
        march = may.model_copy(update={"visit": _visit(world, MARCH).id})
        another_visit = _changes(may, march, resolutions=(accept,))
        to_another = _move_outside_the_season(world, "CAM 91").model_copy(
            update={"doubt_resolutions": (accept,)}
        )

        for changes in (another_visit, to_another):
            with pytest.raises(InvalidInputError, match="fix of its doubt accepted"):
                world.service.confirm_visit_changes(COORDINATOR, changes)


def test_a_previewed_move_shows_the_card_in_the_deployment_it_joins(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        visit = _visit(world, MAY).id
        world.outbox.append(card_record(world, "CAM22_R1", visit))
        left, joined = _deployment(world, "CAM 22"), _deployment(world, "CAM 23")
        moved = _changes(_correction(visit, camera=_camera(world, "CAM 23")))

        rebuilds = world.service.list_deployment_rebuilds(COORDINATOR, moved)

        card = frozenset({str(card_named("CAM22_R1"))})
        assert {r.deployment: (r.before.cards, r.after.cards) for r in rebuilds} == {
            left.id: (card, frozenset()),
            joined.id: (frozenset(), card),
        }


def test_a_change_of_every_compared_answer_is_listed(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        _change_in_epicollect(
            world,
            MAY,
            typed_moment=typed_time(2025, 5, 7, 12, 0),
            action=VisitAction.RETRIEVAL,
            camera_on=False,
            clock_found_wrong=False,
            camera_time_before_correction=typed_time(2025, 5, 7, 11, 0),
            camera_label="CAM 23",
        )

        rows = _listed(world, _visit(world, MAY).id)

        assert [(r.question, r.epicollect_answer) for r in rows] == [
            ("4_Fecha", "2025-05-07T17:00:00+00:00"),
            ("3_Accion", VisitAction.RETRIEVAL.value),
            ("6_Encendida", "no"),
            ("7_Reloj", "no"),
            ("8_Hora_camara", "2025-05-07T16:00:00+00:00"),
            ("5_Camara", "CAM 23"),
        ]


def test_an_answer_no_line_maps_is_listed_and_accepted_by_its_meaning(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        unmapped = frozenset(m for m in MAPPING if m.meaning is not VisitAnswerKind.CAMERA_ON)
        _season(world, unmapped)
        _change_in_epicollect(world, MAY, camera_on=False)
        visit = _visit(world, MAY).id
        (row,) = _listed(world, visit)
        accepted = AnswerChoice(
            visit=visit, question=row.question, chosen_source=AnswerSource.EPICOLLECT
        )

        world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(accepted,)))

        assert row.question == VisitAnswerKind.CAMERA_ON.value
        assert _visit(world, MAY).camera_on is False


_EPICOLLECT: Final = AnswerSource.EPICOLLECT
_COORDINATOR: Final = AnswerSource.COORDINATOR
_TYPED: Final = dt.datetime(2025, 5, 7, 12, 0, tzinfo=ZONE)


@pytest.mark.parametrize(
    ("question", "answers", "source"),
    [
        ("4_Fecha", {"moment": _TYPED}, _COORDINATOR),
        ("4_Fecha", {"moment": _TYPED}, _EPICOLLECT),
        ("3_Accion", {"action": VisitAction.RETRIEVAL}, _COORDINATOR),
        ("6_Encendida", {"camera_on": False}, _COORDINATOR),
        ("7_Reloj", {"clock_found_wrong": False}, _COORDINATOR),
        ("8_Hora_camara", {"camera_time_before_correction": _TYPED}, _COORDINATOR),
        ("5_Camara", {"camera": "CAM 23"}, _COORDINATOR),
        ("5_Camara", {"camera": "CAM 23"}, _EPICOLLECT),
    ],
)
def test_an_answer_that_a_choice_names_takes_no_correction(
    tmp_path: Path, question: str, answers: dict[str, object], source: AnswerSource
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        visit = _visit(world, MAY).id
        given = {
            name: _camera(world, str(value)) if name == "camera" else value
            for name, value in answers.items()
        }
        choice = AnswerChoice(visit=visit, question=question, chosen_source=source)
        before = world.snapshot()

        with pytest.raises(InvalidInputError, match="both name the"):
            world.service.confirm_visit_changes(
                COORDINATOR, _changes(_correction(visit, **given), choices=(choice,))
            )

        assert world.snapshot() == before


def test_she_accepts_a_camera_and_corrects_the_time_in_one_act(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        _change_in_epicollect(world, MAY, camera_label="CAM 23")
        may, march = _visit(world, MAY).id, _visit(world, MARCH).id
        choices = (
            _choice(may, "camera", AnswerSource.EPICOLLECT),
            _choice(march, "time", AnswerSource.COORDINATOR),
        )
        corrected = dt.datetime(2025, 5, 7, 9, 53, tzinfo=ZONE)

        world.service.confirm_visit_changes(
            COORDINATOR, _changes(_correction(may, moment=corrected), choices=choices)
        )

        assert (_camera_of(world, MAY), _visit(world, MAY).moment) == ("CAM 23", corrected)


def _leaves_epicollect(world: RegisterWorld, number: int) -> None:
    """Let the field team remove one entry from the project."""
    (gone,) = [k for k in world.epicollect.entries if k.endswith(f"{number + 7000}")]
    del world.epicollect.entries[gone]


def _imported_of(world: RegisterWorld, number: int) -> object:
    where = EpicollectEntryRow.visit == str(_visit(world, number).id)
    entry = one(world, EpicollectEntryRow, EpicollectEntry, where)
    return entry.imported_answers(), entry.imported_utc_offset


def test_a_visit_whose_entry_left_epicollect_keeps_her_answer_and_takes_none(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        visit, imported = _visit(world, MAY).id, _imported_of(world, MAY)
        _leaves_epicollect(world, MAY)
        hers = _choice(visit, "camera", AnswerSource.COORDINATOR)
        theirs = _choice(visit, "camera", AnswerSource.EPICOLLECT)

        world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(hers,)))
        with pytest.raises(InvalidInputError, match="no Epicollect entry"):
            world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(theirs,)))

        assert _imported_of(world, MAY) == imported


def test_an_accepted_camera_that_no_camera_carries_asks_her_to_record_it(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        _change_in_epicollect(world, MAY, camera_label="CAM 99")
        accepted = _choice(_visit(world, MAY).id, "camera", AnswerSource.EPICOLLECT)

        with pytest.raises(InvalidInputError, match="record it first"):
            world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(accepted,)))


def test_an_entry_without_imported_answers_still_lists_what_epicollect_changed(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        visit = _visit(world, MAY).id
        with world.own.bound():
            EpicollectEntryRow.update(imported_action=None, imported_utc_offset=None).where(
                EpicollectEntryRow.visit == str(visit)
            ).execute()
        _change_in_epicollect(world, MAY, camera_label="CAM 23")

        rows = _listed(world, visit)

        assert [(r.question, r.held_answer, r.epicollect_answer) for r in rows] == [
            ("5_Camara", "CAM 22", "CAM 23")
        ]


def test_a_visit_deleted_in_epicollect_shows_who_changed_it(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        _correct_may_to_0953(world)
        _leaves_epicollect(world, MAY)

        # pylint: disable-next=unbalanced-tuple-unpacking  # Pylint reads the DTO's list as empty.
        (suggestion,) = world.service.list_visits_deleted_in_epicollect(COORDINATOR)

        shown = suggestion.visit
        assert (shown.changed_by, shown.changed_at) == (COORDINATOR, world.clock.now())


def _stand_at_another_offset(world: RegisterWorld, label: str) -> None:
    """Give a camera's deployment a time zone one hour behind the season's."""
    world.service.update_deployment(
        COORDINATOR,
        _deployment(world, label).id,
        change(utc_offset=OFFSET - dt.timedelta(hours=1)),
    )


def test_an_accepted_move_to_another_offset_lists_no_change_of_time(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        _stand_at_another_offset(world, "CAM 23")
        _change_in_epicollect(world, MAY, camera_label="CAM 23")
        visit = _visit(world, MAY).id
        accepted = _choice(visit, "camera", AnswerSource.EPICOLLECT)

        world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(accepted,)))

        assert _listed(world, visit) == []


def test_a_corrected_move_to_another_offset_keeps_the_offset_of_the_typed_times(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        _stand_at_another_offset(world, "CAM 23")
        visit = _visit(world, MAY).id
        moved = _correction(visit, camera=_camera(world, "CAM 23"))
        world.service.confirm_visit_changes(COORDINATOR, _changes(moved))
        _change_in_epicollect(world, MAY, camera_on=False)
        rows = [r.question for r in _listed(world, visit)]
        _change_in_epicollect(world, MAY, typed_moment=typed_time(2025, 5, 7, 12, 0))
        accepted = _choice(visit, "time", AnswerSource.EPICOLLECT)

        world.service.confirm_visit_changes(COORDINATOR, _changes(choices=(accepted,)))

        assert rows == ["6_Encendida", "5_Camara"]
        assert _visit(world, MAY).moment == dt.datetime(2025, 5, 7, 12, 0, tzinfo=ZONE)
        assert _listed(world, visit) == []


def test_a_retyped_retrieval_that_she_types_back_runs_on(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _season(world)
        deletion = VisitDeletion(visit=_visit(world, RETRIEVAL).id, delete=True, move_card_to=None)
        world.service.confirm_visit_changes(COORDINATOR, _changes(deletions=(deletion,)))
        visit = _visit(world, MAY).id
        as_retrieval = _correction(visit, action=VisitAction.RETRIEVAL)
        as_revision = _correction(visit, action=VisitAction.REVISION)

        world.service.confirm_visit_changes(COORDINATOR, _changes(as_retrieval))
        ended = _deployment(world, "CAM 22").state
        world.service.confirm_visit_changes(COORDINATOR, _changes(as_revision))

        assert ended is DeploymentState.ENDED
        assert _deployment(world, "CAM 22").state is DeploymentState.ACTIVE
