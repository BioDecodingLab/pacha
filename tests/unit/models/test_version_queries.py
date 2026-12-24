"""The lists, the summary and the export of dataset versions, through the service over its file.

Each test saves versions through the service, sets what the fake views say, and reads one query.
The contract tests check each query's plain result; these check the rules that shape it: which
begun versions stand, which versions are no longer in use, and what a report names (UC-08, UC-38).
Every person, line and station is invented (D-1082).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import pytest

from pacha.models.datasets import DetectorDrawn
from pacha.models.service import EXPORT_FOLDER
from pacha.shared_kernel.dtos import AbsentMedia, MovedMedia, Period
from pacha.shared_kernel.enumerations import (
    ModelState,
    PeopleMediaChoice,
    SplitNoteKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    DetectorId,
    MediaId,
    ModelId,
    ObservationFieldId,
    RetrainingRequestId,
    SurveyId,
)
from tests.support.datasets import SURVEY, generate, medium_id, scope, station_id
from tests.support.datasets import request as asked
from tests.support.models import COLLEAGUE, COORDINATOR, PRACTITIONER, ModelsWorld
from tests.support.version_scene import BEHAVIOUR, LINE, VersionScene, version_scene

_OTHER_SURVEY = SurveyId(uuid.UUID(int=77))


def _train(world: ModelsWorld, version: DatasetVersionId, state: ModelState) -> ModelId:
    """Make a model of a state that a training run on the version made."""
    return _rest_on(world, version, "trained", state)


def _rest_on(world: ModelsWorld, version: DatasetVersionId, how: str, state: ModelState) -> ModelId:
    """Make a model of a state that trained on a version, was evaluated on it or declares it."""
    model = world.detector(f"Detector {uuid.uuid4().hex[:6]}")
    world.set_state(model, state)
    if how == "trained":
        world.write(
            "training_run",
            id=str(uuid.uuid4()),
            model=str(model),
            dataset_version=str(version),
            configured_at="2026-01-01T00:00:00+00:00",
        )
    elif how == "evaluated":
        world.write(
            "evaluation",
            id=str(uuid.uuid4()),
            model=str(model),
            dataset_version=str(version),
            ran_at="2026-01-02T00:00:00+00:00",
        )
    else:
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE model SET declared_version = ? WHERE id = ?", (str(version), str(model))
            )
    return model


def _shown(
    world: ModelsWorld,
    *,
    survey: SurveyId | None = None,
    period: Period | None = None,
    target_field: ObservationFieldId | None = None,
) -> tuple[list[str], int]:
    """Read the listing and give the names of the versions in use and how many it left out."""
    listing = world.service.get_dataset_version_listing(PRACTITIONER, survey, period, target_field)
    return [report.name for report in listing.versions], listing.versions_left_out


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[tuple[ModelsWorld, VersionScene]]:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        yield world, version_scene(world)


def test_a_begun_version_leaves_the_list_once_its_author_abandons_it(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(world, content=scope())
        world.service.begin_dataset_version(PRACTITIONER, parent, None)
        world.service.begin_dataset_version(COLLEAGUE, parent, None)

        world.service.abandon_dataset_version(PRACTITIONER, parent, None)

        shown = world.service.list_begun_versions(COLLEAGUE, parent, None)
        assert [begun.author for begun in shown] == [COLLEAGUE]


def test_a_begun_version_leaves_the_list_once_its_author_saves_the_version(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(world, content=scope(), line_name="highland-2026")
        world.service.begin_dataset_version(PRACTITIONER, parent, None)
        world.service.begin_dataset_version(COLLEAGUE, parent, None)

        generate(world, member=PRACTITIONER, line_name=None, parent_version=parent)

        (left,) = world.service.list_begun_versions(COLLEAGUE, parent, None)
        # Her colleague's version would take the next number after the one just saved.
        assert (left.author, left.version_name) == (COLLEAGUE, "highland-2026-v3")


def test_the_list_holds_only_the_versions_begun_for_the_request_that_it_names(
    tmp_path: Path,
) -> None:
    request = RetrainingRequestId(uuid.UUID(int=500))
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(world, content=scope())
        world.service.begin_dataset_version(PRACTITIONER, parent, request)
        world.service.begin_dataset_version(COLLEAGUE, parent, None)

        with_request = world.service.list_begun_versions(PRACTITIONER, parent, request)
        without = world.service.list_begun_versions(PRACTITIONER, parent, None)

        assert [begun.author for begun in with_request] == [PRACTITIONER]
        assert [begun.author for begun in without] == [COLLEAGUE]


def test_begun_versions_of_another_parent_stay_out_of_the_list(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(world, content=scope(), line_name="highland-2026")
        other = generate(world, line_name="lowland-2026")
        world.service.begin_dataset_version(PRACTITIONER, other, None)

        assert world.service.list_begun_versions(PRACTITIONER, parent, None) == []


def test_the_list_of_begun_versions_of_a_parent_that_does_not_exist_is_refused(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world, pytest.raises(UnknownIdentifierError):
        world.service.list_begun_versions(PRACTITIONER, DatasetVersionId(uuid.UUID(int=1)), None)


@pytest.mark.parametrize("how", ["trained", "evaluated", "declared"])
@pytest.mark.parametrize(
    ("state", "removed", "stays"),
    [
        (ModelState.CURRENT, False, True),
        (ModelState.ACCEPTED, False, True),
        (ModelState.REGISTERED, False, False),
        (ModelState.SUPERSEDED, False, False),
        (ModelState.REJECTED, False, False),
        (ModelState.CURRENT, True, False),
        (ModelState.ACCEPTED, True, False),
    ],
    ids=[
        "current",
        "accepted",
        "registered",
        "superseded",
        "rejected",
        "current but removed",
        "accepted but removed",
    ],
)
def test_a_version_stays_in_use_while_a_current_or_accepted_model_that_stands_rests_on_it(
    tmp_path: Path,
    how: str,
    state: ModelState,
    *,
    removed: bool,
    stays: bool,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = generate(world, content=scope(), line_name=LINE)
        generate(world, line_name=None, parent_version=first)
        model = _rest_on(world, first, how, state)
        if removed:
            world.write("model_removal", record=str(uuid.uuid4()), model=str(model), counted=1)

        names, left_out = _shown(world)

        assert (f"{LINE}-v1" in names, left_out) == (stays, 0 if stays else 1)


def test_a_version_with_no_newer_version_in_its_line_is_in_use_whatever_trained_on_it(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        only = generate(world, content=scope(), line_name=LINE)
        _train(world, only, ModelState.REJECTED)

        assert _shown(world) == ([f"{LINE}-v1"], 0)


def test_a_fresh_draw_never_makes_the_line_it_replaces_old(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        generate(world, content=scope(), line_name=LINE)
        generate(world, line_name="highland-2027")

        names, left_out = _shown(world)

        assert (sorted(names), left_out) == ([f"{LINE}-v1", "highland-2027-v1"], 0)


def test_a_deleted_version_never_shows_and_no_longer_makes_an_older_version_old(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = generate(world, content=scope(), line_name=LINE)
        second = generate(world, member=COORDINATOR, line_name=None, parent_version=first)
        world.service.delete_dataset_version(COORDINATOR, second)

        assert _shown(world) == ([f"{LINE}-v1"], 0)
        assert world.service.get_last_dataset_version(PRACTITIONER, LINE).version == first


def test_the_listing_counts_only_the_matching_versions_that_it_leaves_out(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = generate(world, content=scope(), line_name=LINE)
        generate(world, line_name=None, parent_version=first)

        assert _shown(world, survey=SURVEY) == ([f"{LINE}-v2"], 1)
        assert _shown(world, survey=_OTHER_SURVEY) == ([], 0)


def test_the_listing_narrows_to_a_target_field_and_to_a_period(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        scope_of = asked().scope.model_copy(
            update={"period": Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 2, 1))}
        )
        generate(world, content=scope(), line_name=LINE, scope=scope_of)

        by_field = _shown(world, target_field=BEHAVIOUR)
        inside = _shown(world, period=Period(start=dt.date(2026, 1, 20), end=dt.date(2026, 3, 1)))
        outside = _shown(world, period=Period(start=dt.date(2026, 3, 1), end=dt.date(2026, 4, 1)))

        assert (by_field, inside, outside) == (([], 0), ([f"{LINE}-v1"], 0), ([], 0))


def test_the_listing_gives_the_newest_version_first_when_two_stay_in_use(
    scene: tuple[ModelsWorld, VersionScene],
) -> None:
    world, scene_ = scene
    _train(world, scene_.first, ModelState.CURRENT)

    assert _shown(world) == ([f"{LINE}-v2", f"{LINE}-v1"], 0)


def test_a_version_that_follows_a_request_names_it_with_the_reasons_she_gave(
    tmp_path: Path,
) -> None:
    request = RetrainingRequestId(uuid.UUID(int=500))
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        world.write("retraining_request", id=str(request), summary="a summary")
        world.write(
            "retraining_scope",
            id="later",
            request=str(request),
            added_at="2026-02-01",
            reasons="later",
        )
        world.write(
            "retraining_scope",
            id="first",
            request=str(request),
            added_at="2026-01-01",
            reasons="first",
        )
        generate(world, content=scope(), line_name=LINE, retraining_request=request)

        (report,) = world.service.get_dataset_version_listing(
            COORDINATOR, None, None, None
        ).versions

        assert report.request is not None
        assert (report.request.request, report.request.reason) == (request, "first")


def test_a_second_fresh_draw_on_a_scope_names_the_line_it_replaces_and_does_not_compare(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        generate(world, content=scope(), line_name=LINE)
        generate(world, line_name="highland-2027")

        reports = world.service.get_dataset_version_listing(COORDINATOR, None, None, None).versions

        replacing = next(report for report in reports if report.line == "highland-2027")
        assert replacing.replaces_line == LINE
        assert SplitNoteKind.FRESH_DRAW_NOT_COMPARABLE in [
            note.kind for note in replacing.split_notes
        ]
        assert all(report.replaces_line is None for report in reports if report.line == LINE)


def test_a_version_with_no_held_back_station_says_so_and_shows_every_station_as_training(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        generate(world, content=scope(2), line_name=LINE, confirmed_without_fair_split=True)

        (report,) = world.service.get_dataset_version_listing(
            COORDINATOR, None, None, None
        ).versions

        assert SplitNoteKind.NO_FAIR_SPLIT in [note.kind for note in report.split_notes]
        assert {part.part.value for part in report.stations} == {"Taught"}
        assert world.service.get_last_dataset_version(COORDINATOR, LINE).no_test_at_new_place


def test_a_version_that_leaves_the_people_out_counts_no_media_showing_people(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        world.versions.people_media = {medium_id(1, 0), medium_id(2, 0)}
        generate(world, content=scope(), line_name=LINE, people_media=PeopleMediaChoice.LEAVE_OUT)
        generate(world, line_name="lowland-2026")

        reports = world.service.get_dataset_version_listing(COORDINATOR, None, None, None).versions

        by_line = {report.line: report.media_showing_people for report in reports}
        assert by_line == {LINE: None, "lowland-2026": 2}


def test_a_report_shows_the_media_that_moved_or_went_missing_and_the_fields_marked_since(
    tmp_path: Path,
) -> None:
    moved = medium_id(3, 0)
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        world.versions.names[BEHAVIOUR] = "Comportamiento"
        generate(world, content=scope(), line_name=LINE)
        world.versions.now[moved] = "ST07"
        world.versions.absent = AbsentMedia(
            awaiting_restore=1, lost=0, in_bin=(), erased=0, retained=0
        )
        world.versions.restricted[BEHAVIOUR] = world.clock.now() + dt.timedelta(days=1)

        (report,) = world.service.get_dataset_version_listing(
            COORDINATOR, None, None, None
        ).versions

        assert report.media_moved == (
            MovedMedia(media=moved, station_then="ST03", station_now="ST07"),
        )
        assert report.absent_media is not None
        assert report.absent_media.awaiting_restore == 1
        assert report.restricted_fields == ("Comportamiento",)


def test_a_report_names_the_detector_that_drew_the_most_sequences(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        small, large = (
            world.detector("Small detector"),
            world.detector("Large detector", size="MDV6-mit-yolov9-e"),
        )
        drawn = (
            DetectorDrawn(DetectorId(small), 0.5, 10),
            DetectorDrawn(DetectorId(large), 0.3, 99),
        )
        content = dataclasses.replace(scope(), detectors=drawn)
        generate(world, content=content, line_name=LINE)

        (report,) = world.service.get_dataset_version_listing(
            COORDINATOR, None, None, None
        ).versions

        assert (report.detector.detector, report.detector.threshold) == ("Large detector", 0.3)
        summary = world.service.get_last_dataset_version(COORDINATOR, LINE)
        assert [use.sequences_drawn for use in summary.detectors] == [99, 10]


def test_a_report_of_a_version_whose_boxes_no_detector_drew_names_no_detector(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        content = dataclasses.replace(scope(), detectors=())
        generate(world, content=content, line_name=LINE)

        (report,) = world.service.get_dataset_version_listing(
            COORDINATOR, None, None, None
        ).versions

        assert (report.detector.detector, report.detector.threshold) == ("", 0.0)


def test_a_report_of_an_extension_names_each_new_station_with_its_draw_and_its_part(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = generate(world, content=scope(12), line_name=LINE)
        generate(world, content=scope(13), line_name=None, parent_version=first)

        reports = world.service.get_dataset_version_listing(COORDINATOR, None, None, None).versions

        extension = next(report for report in reports if report.parent is not None)
        assert extension.changes_from_parent is not None
        (new,) = extension.changes_from_parent.new_stations
        part = next(found.part for found in extension.stations if found.station == "ST13")
        assert (new.station, new.share, 0 <= new.draw < 1) == ("ST13", 0.2, True)
        assert new.to_test is (part.value == "Unseen")


def test_the_export_leaves_out_only_the_excluded_media_when_nothing_else_is_absent(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        version = generate(world, content=scope(), left_out_media=frozenset({medium_id(1, 0)}))

        folder = world.service.get_dataset_export(PRACTITIONER, version, for_publication=False)

        assert (folder.media_left_out, folder.dropped_fields) == (1, frozenset())
        assert folder.folder.startswith(f"{EXPORT_FOLDER}/")


def test_the_copy_for_publication_has_a_folder_of_its_own_beside_the_versions(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        version = generate(world, content=scope(), left_out_media=frozenset({medium_id(1, 0)}))

        own = world.service.get_dataset_export(PRACTITIONER, version, for_publication=False)
        copy = world.service.get_dataset_export(PRACTITIONER, version, for_publication=True)

        assert copy.folder != own.folder
        assert PurePosixPath(copy.folder).parent == PurePosixPath(own.folder).parent
        # The copy keeps a row for each medium, so everything but the folder stays the same
        # (UC-08 V5.2, D-1114).
        assert copy.model_copy(update={"folder": own.folder}) == own


def test_the_export_of_a_version_that_does_not_exist_is_refused(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world, pytest.raises(UnknownIdentifierError):
        world.service.get_dataset_export(
            PRACTITIONER, DatasetVersionId(uuid.UUID(int=1)), for_publication=False
        )


def test_the_summary_of_a_line_that_no_version_carries_is_refused(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world, pytest.raises(UnknownIdentifierError):
        world.service.get_last_dataset_version(PRACTITIONER, "no such line")


def test_the_summary_gives_the_agreement_the_excluded_media_and_the_settings_of_the_version(
    tmp_path: Path,
) -> None:
    field = ObservationFieldId(uuid.UUID(int=44))
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        version = generate(
            world, content=scope(), line_name=LINE, left_out_media=frozenset({medium_id(1, 0)})
        )
        world.write(
            "carried_field",
            id="carried",
            dataset_version=str(version),
            field=str(field),
            is_target=1,
            agreement=0.84,
        )

        summary = world.service.get_last_dataset_version(PRACTITIONER, LINE)

        assert [(found.field, found.alpha) for found in summary.agreement] == [(field, 0.84)]
        assert [found.media for found in summary.media_excluded] == [MediaId(medium_id(1, 0))]
        assert (summary.frames_per_second, summary.crops_per_track) == (1.0, 40)
        assert station_id(1) in {place.station for place in summary.split.station_places}


def test_a_begun_version_for_another_request_stays_when_its_author_saves_a_version_for_none(
    tmp_path: Path,
) -> None:
    request = RetrainingRequestId(uuid.UUID(int=501))
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(world, content=scope(), line_name=LINE)
        world.service.begin_dataset_version(PRACTITIONER, parent, request)

        generate(world, member=PRACTITIONER, line_name=None, parent_version=parent)

        (left,) = world.service.list_begun_versions(PRACTITIONER, parent, request)
        assert left.author == PRACTITIONER


def test_a_version_that_its_author_saved_before_beginning_another_ends_no_begun_version(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(world, content=scope(), line_name=LINE)
        generate(world, member=PRACTITIONER, line_name=None, parent_version=parent)

        world.service.begin_dataset_version(PRACTITIONER, parent, None)

        (stands,) = world.service.list_begun_versions(PRACTITIONER, parent, None)
        assert stands.version_name == f"{LINE}-v3"


def test_a_version_saved_at_the_very_instant_of_the_begin_ends_the_begun_version(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(world, content=scope(), line_name=LINE)
        world.service.begin_dataset_version(PRACTITIONER, parent, None)
        generate(world, member=PRACTITIONER, line_name=None, parent_version=parent)
        # The clock moves a second after each act, so the test sets the two instants equal.
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE begun_version SET began_at = (SELECT saved_at FROM dataset_version"
                " WHERE parent = ? AND generated_by = ?)",
                (str(parent), str(PRACTITIONER)),
            )

        assert world.service.list_begun_versions(PRACTITIONER, parent, None) == []


def test_a_begun_version_does_not_come_back_when_the_version_that_ended_it_is_deleted(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(world, content=scope(), line_name=LINE)
        world.service.begin_dataset_version(PRACTITIONER, parent, None)
        saved = generate(world, member=PRACTITIONER, line_name=None, parent_version=parent)

        world.service.delete_dataset_version(PRACTITIONER, saved)

        assert world.service.list_begun_versions(PRACTITIONER, parent, None) == []


def test_a_version_of_another_parent_leaves_the_begun_version_standing(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(world, content=scope(), line_name=LINE)
        other = generate(world, line_name="lowland-2026")
        world.service.begin_dataset_version(PRACTITIONER, parent, None)

        generate(world, member=PRACTITIONER, line_name=None, parent_version=other)

        (stands,) = world.service.list_begun_versions(PRACTITIONER, parent, None)
        assert stands.author == PRACTITIONER


def test_two_versions_saved_at_one_instant_come_with_the_higher_identifier_first(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = generate(world, content=scope(), line_name=LINE)
        second = generate(world, line_name=None, parent_version=first)
        _train(world, first, ModelState.CURRENT)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE dataset_version SET saved_at = (SELECT saved_at FROM dataset_version"
                " WHERE id = ?)",
                (str(first),),
            )

        names, _ = _shown(world)

        by_name = {first: f"{LINE}-v1", second: f"{LINE}-v2"}
        assert names == [by_name[found] for found in sorted(by_name, key=str, reverse=True)]


def test_the_export_names_the_version_that_was_asked_for_and_refuses_one_that_was_deleted(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = generate(world, content=scope(), line_name=LINE)
        second = generate(world, line_name=None, parent_version=first)
        (kept,) = [
            row[0]
            for row in world.rows("SELECT hash FROM dataset_version WHERE id = ?", str(second))
        ]

        folder = world.service.get_dataset_export(PRACTITIONER, second, for_publication=False)
        world.service.delete_dataset_version(PRACTITIONER, second)

        assert folder.folder.endswith(str(kept))
        with pytest.raises(UnknownIdentifierError):
            world.service.get_dataset_export(PRACTITIONER, second, for_publication=False)


def test_a_version_whose_parent_record_has_not_arrived_names_no_parent_and_no_changes(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = generate(world, content=scope(), line_name=LINE)
        second = generate(world, line_name=None, parent_version=first)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE dataset_version SET parent = ? WHERE id = ?",
                (str(uuid.UUID(int=999)), str(second)),
            )

        reports = world.service.get_dataset_version_listing(COORDINATOR, None, None, None).versions

        (extension,) = [report for report in reports if report.name == f"{LINE}-v2"]
        assert (extension.parent, extension.changes_from_parent) == (None, None)


def test_a_report_shows_the_labels_changed_since_the_save(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        generate(world, content=scope(), line_name=LINE)
        with world.own.transaction() as connection:
            connection.execute("UPDATE dataset_version SET labels_changed_today = 7")

        (report,) = world.service.get_dataset_version_listing(
            COORDINATOR, None, None, None
        ).versions

        assert report.labels_changed == 7


def test_a_report_lists_each_training_run_with_its_model_and_the_state_of_the_model(
    tmp_path: Path,
) -> None:
    trained, waiting = uuid.UUID(int=900), uuid.UUID(int=901)
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        version = generate(world, content=scope(), line_name=LINE)
        model = world.detector("Trained detector")
        world.set_state(model, ModelState.CURRENT)
        world.write(
            "training_run",
            id=str(trained),
            model=str(model),
            dataset_version=str(version),
            configured_at="2026-01-01T00:00:00+00:00",
        )
        world.write(
            "training_run",
            id=str(waiting),
            dataset_version=str(version),
            configured_at="2026-01-02T00:00:00+00:00",
        )

        (report,) = world.service.get_dataset_version_listing(
            COORDINATOR, None, None, None
        ).versions

        assert [(run.run, run.model, run.model_state) for run in report.runs] == [
            (trained, "Trained detector", ModelState.CURRENT),
            (waiting, None, None),
        ]


def test_a_detector_whose_model_left_the_file_is_named_with_an_empty_text(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        version = generate(
            world, content=dataclasses.replace(scope(), detectors=()), line_name=LINE
        )
        world.write(
            "detector_use",
            id="use",
            dataset_version=str(version),
            detector=str(uuid.UUID(int=999)),
            detection_threshold=0.25,
            sequences_drawn=7,
        )

        (report,) = world.service.get_dataset_version_listing(
            COORDINATOR, None, None, None
        ).versions

        assert (report.detector.detector, report.detector.threshold) == ("", 0.25)


def test_the_line_of_a_third_fresh_draw_replaces_the_second_and_not_the_first(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        generate(world, content=scope(), line_name="line-one")
        generate(world, line_name="line-two")
        generate(world, line_name="line-three")

        reports = world.service.get_dataset_version_listing(COORDINATOR, None, None, None).versions

        assert {report.line: report.replaces_line for report in reports} == {
            "line-one": None,
            "line-two": "line-one",
            "line-three": "line-two",
        }


def test_the_kept_stations_of_an_extension_are_those_that_its_parent_held_back(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        first = generate(world, content=scope(12), line_name=LINE)
        held = {
            station_name_of(row[0])
            for row in world.rows(
                'SELECT station FROM station_placement WHERE dataset_version = ? AND "group" = 1',
                str(first),
            )
        }
        generate(world, content=scope(32), line_name=None, parent_version=first)

        reports = world.service.get_dataset_version_listing(COORDINATOR, None, None, None).versions

        changes = next(
            report for report in reports if report.parent is not None
        ).changes_from_parent
        assert changes is not None
        # Some of the twenty new stations draw into the test, and none of them is a kept one.
        assert any(new.to_test for new in changes.new_stations)
        assert set(changes.kept_stations) == held


def station_name_of(identifier: object) -> str:
    """Give the code that the fake views show for a station's identifier."""
    return f"ST{uuid.UUID(str(identifier)).int - 1000:02d}"


def test_the_preview_of_an_extension_of_a_version_that_does_not_exist_is_refused(
    tmp_path: Path,
) -> None:
    unknown = DatasetVersionId(uuid.UUID(int=2))
    with ModelsWorld.open(tmp_path) as world:
        world.sources.content = scope()
        with pytest.raises(UnknownIdentifierError):
            world.service.get_dataset_preview(PRACTITIONER, asked(parent_version=unknown))
        with pytest.raises(UnknownIdentifierError):
            world.service.list_category_proposals(PRACTITIONER, asked(parent_version=unknown))


def test_only_a_version_drawn_afresh_warns_that_the_scope_has_no_fair_split(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        parent = generate(
            world, content=scope(2), line_name=LINE, confirmed_without_fair_split=True
        )

        fresh = world.service.get_dataset_preview(PRACTITIONER, asked())
        extension = world.service.get_dataset_preview(PRACTITIONER, asked(parent_version=parent))

        assert fresh.fair_split_warning is not None
        assert extension.fair_split_warning is None
