"""The queries of the export's screen over the real files: the preview, the problems, the lists.

Each test reads the invented season of ``PublicationWorld`` through the real SQLite files and
DuckDB, with the real destination unless the test says that the drive fails (UC-11 main.1, main.2,
E1, E3, E4, E6, E8).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Final

import pytest

from pacha.publication.staging import Staging
from pacha.shared_kernel.dtos import (
    AnalysisInputFile,
    AnalysisInputs,
    AnalysisInputsRequest,
    ExportProblem,
    ExportScope,
    Period,
    ReleaseRecord,
)
from pacha.shared_kernel.enumerations import (
    AnalysisInputKind,
    AnalysisInputsChoice,
    EvidenceLevel,
    ExportLeftOutReason,
    ExportProblemKind,
    ExportPurpose,
    MediaContent,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    PersonId,
    PublishedPackageId,
    SpeciesId,
    SurveyId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.values import Interval
from tests.support.export_fakes import FakeDestination, ScriptedWork
from tests.support.export_scope import SURVEY, WEST
from tests.support.publication import PublicationWorld, arrange_earlier_package
from tests.support.publication_season import SEASON, moment

_KIND = ExportProblemKind
EAST_STATION = uuid.UUID(int=11)
WEST_STATION = uuid.UUID(int=12)
EARLIER = uuid.UUID(int=8000)
SEASON_DAY = dt.date(2025, 3, 3)
"""The day of the first sequence, 09:00 at the season's offset."""
SEASON_PERIOD = Interval(dt.date(2025, 3, 1), dt.date(2025, 3, 31))
START_TEXT = moment(20)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[PublicationWorld]:
    """The season, a rule in force and three accepted record files, in the test's own folder."""
    with PublicationWorld.open(tmp_path / "data") as opened:
        opened.season()
        opened.arrange_export()
        yield opened


_CHOICES: Final = {
    "allows_clip_sound": 'UPDATE "organisation" SET "allows_clip_sound" = 1',
    "includes_people_media": 'UPDATE "organisation" SET "includes_people_media" = 1',
}
PASSWORD: Final = "an invented password"  # noqa: S105  # A test value, never a secret.


def _organisation_allows(world: PublicationWorld, choice: str) -> None:
    """Sign one of the organisation's two choices, as the arrival of its record would."""
    with closing(open_file(world.files.path(Module.SYNCHRONISATION))) as connection:
        connection.execute(_CHOICES[choice])
        connection.commit()


def _counts(world: PublicationWorld, **changes: object) -> dict[ExportLeftOutReason, int]:
    preview = world.service.get_export_preview(world.coordinator, world.request(**changes))
    return {item.reason: item.count for item in preview.left_out}


def _without_room(staging: Staging) -> FakeDestination:
    return FakeDestination(staging, full=True)


def _problems(world: PublicationWorld, **changes: object) -> list[ExportProblem]:
    return world.service.list_export_problems(world.coordinator, world.request(**changes))


def test_a_scope_cut_to_one_day_counts_the_media_of_that_day_and_the_media_in_the_bin_of_it(
    world: PublicationWorld,
) -> None:
    day = Period(start=SEASON_DAY, end=SEASON_DAY)
    scope = ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=day)

    preview = world.service.get_export_preview(world.coordinator, world.request(scope=scope))

    (line,) = preview.packages
    left_out = {item.reason: item.count for item in preview.left_out}
    # The first sequence holds two media and a third in «Papelera», all taken on the third.
    assert line.media == 2
    assert left_out[ExportLeftOutReason.MEDIUM_IN_PAPELERA_OR_ERASED] == 1


def test_a_period_before_the_season_leaves_no_package_in_the_preview(
    world: PublicationWorld,
) -> None:
    before = Period(start=dt.date(2024, 1, 1), end=dt.date(2024, 1, 2))
    scope = ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=before)

    preview = world.service.get_export_preview(world.coordinator, world.request(scope=scope))

    assert preview.packages == ()


def test_a_scope_whose_fields_are_none_final_leaves_no_package_in_the_preview(
    world: PublicationWorld,
) -> None:
    # The west deployment holds the silent sequence, whose only field is still open (UC-11 E1).
    scope = ExportScope(surveys=frozenset(), deployments=frozenset({WEST}), period=None)

    preview = world.service.get_export_preview(world.coordinator, world.request(scope=scope))

    assert preview.packages == ()
    assert preview.evidence_level is EvidenceLevel.FINAL_FIELDS


def test_the_files_of_media_showing_people_are_counted_when_the_package_asks_for_files(
    world: PublicationWorld,
) -> None:
    asked = world.request(media_content=MediaContent.FILES)

    preview = world.service.get_export_preview(world.coordinator, asked)

    counts = {item.reason: item.count for item in preview.left_out}
    # The third sequence holds a person, so its one medium stays out of an internal package.
    assert counts[ExportLeftOutReason.MEDIA_SHOWING_PEOPLE] == 1


def test_the_files_of_people_that_the_organisation_allows_leave_the_preview_and_the_problems(
    world: PublicationWorld,
) -> None:
    asked = {"media_content": MediaContent.FILES, "people_files": True, "password": PASSWORD}
    refused = _counts(world, **asked)
    named = [item.field for item in _problems(world, **asked)]

    _organisation_allows(world, "includes_people_media")

    assert refused[ExportLeftOutReason.MEDIA_SHOWING_PEOPLE] == 1
    assert named == ["people files"]
    assert ExportLeftOutReason.MEDIA_SHOWING_PEOPLE not in _counts(world, **asked)
    assert _problems(world, **asked) == []


def test_a_clip_with_its_sound_that_the_organisation_allows_is_no_file_left_out_of_a_publication(
    world: PublicationWorld,
) -> None:
    asked = {"purpose": ExportPurpose.PUBLICATION, "media_content": MediaContent.FILES}
    silenced = _counts(world, **asked)

    _organisation_allows(world, "allows_clip_sound")

    assert silenced[ExportLeftOutReason.CLIP_SOUND] == 1
    assert ExportLeftOutReason.CLIP_SOUND not in _counts(world, **asked)


def test_a_protected_station_without_a_random_code_stops_the_preview_of_a_publication(
    world: PublicationWorld,
) -> None:
    world.change(Module.FIELD_REGISTER, "station", WEST_STATION, random_code=None)

    with pytest.raises(InvalidInputError, match="random code"):
        world.service.get_export_preview(
            world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
        )


def test_the_preview_changes_no_file_and_makes_no_record(world: PublicationWorld) -> None:
    before = world.snapshot()

    world.service.get_export_preview(world.coordinator, world.request())

    assert world.snapshot() == before
    assert not world.out.exists()


def test_a_survey_without_a_contributor_is_named_before_any_file_is_built(
    world: PublicationWorld,
) -> None:
    world.files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {
            "id": uuid.UUID(int=2),
            "name": "Carrion survey 2025",
            "sampling_design": "simpleRandom",
            "period": SEASON_PERIOD,
        },
    )
    scope = ExportScope(
        surveys=frozenset({SURVEY, SurveyId(uuid.UUID(int=2))}),
        deployments=frozenset(),
        period=None,
    )

    problems = _problems(world, scope=scope)

    assert [(item.kind, item.field) for item in problems] == [
        (_KIND.METADATA_INCOMPLETE, "contributors")
    ]
    assert "Carrion survey 2025" in problems[0].message
    assert not world.out.exists()


def _carrion_survey(world: PublicationWorld, **columns: object) -> SurveyId:
    """Add a survey without a contributor, which the check names while it counts."""
    survey = SurveyId(uuid.UUID(int=2))
    world.files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {
            "id": survey,
            "name": "Carrion survey 2025",
            "sampling_design": "simpleRandom",
            "period": SEASON_PERIOD,
            **columns,
        },
    )
    return survey


def test_a_deleted_survey_is_not_checked_for_its_contributors(world: PublicationWorld) -> None:
    deleted = _carrion_survey(world, deleted_at=START_TEXT)
    scope = ExportScope(surveys=frozenset({SURVEY, deleted}), deployments=frozenset(), period=None)

    assert _problems(world, scope=scope) == []


def test_a_scope_of_a_deployment_checks_the_survey_that_holds_it(world: PublicationWorld) -> None:
    # No survey is chosen, only the west deployment, which the carrion survey holds as well.
    carrion = _carrion_survey(world)
    world.files.arrange(
        Module.FIELD_REGISTER, "survey_deployments", {"survey": carrion, "deployment": WEST}
    )
    scope = ExportScope(surveys=frozenset(), deployments=frozenset({WEST}), period=None)

    problems = _problems(world, scope=scope)

    assert [(item.kind, item.field) for item in problems] == [
        (_KIND.METADATA_INCOMPLETE, "contributors")
    ]
    assert "Carrion survey 2025" in problems[0].message


def test_a_survey_without_a_sampling_design_is_named_by_the_check_of_the_metadata(
    world: PublicationWorld,
) -> None:
    bare = _carrion_survey(world, sampling_design=None)
    scope = ExportScope(surveys=frozenset({SURVEY, bare}), deployments=frozenset(), period=None)

    problems = _problems(world, scope=scope)

    assert [item.field for item in problems] == ["sampling design", "contributors"]


def test_the_surveys_that_lack_something_are_named_in_the_order_of_their_names(
    world: PublicationWorld,
) -> None:
    second = _carrion_survey(world, name="Carrion survey B")
    first = SurveyId(uuid.UUID(int=3))
    world.files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {
            "id": first,
            "name": "Carrion survey A",
            "sampling_design": "simpleRandom",
            "period": SEASON_PERIOD,
        },
    )
    scope = ExportScope(surveys=frozenset({second, first}), deployments=frozenset(), period=None)

    problems = _problems(world, scope=scope)

    assert "Carrion survey A" in problems[0].message
    assert "Carrion survey B" in problems[1].message


def test_a_removed_contributor_no_longer_counts_as_listed(world: PublicationWorld) -> None:
    world.files.arrange(
        Module.FIELD_REGISTER, "contributor", {"survey": SEASON.survey, "role": "contributor"}
    )
    (named, anonymous) = [
        row[0]
        for row in world.files.owner_file(Module.FIELD_REGISTER).rows(
            'SELECT "id" FROM "contributor" ORDER BY "name" DESC NULLS LAST'
        )
    ]
    assert _problems(world) == []

    for identifier in (named, anonymous):
        world.change(Module.FIELD_REGISTER, "contributor", identifier, removed_at=START_TEXT)

    assert [item.field for item in _problems(world)] == ["contributors"]


def test_a_licence_that_gbif_does_not_accept_is_named_for_a_publication(
    world: PublicationWorld,
) -> None:
    problems = _problems(world, purpose=ExportPurpose.PUBLICATION, data_licence="CC BY-SA 4.0")

    assert [(item.kind, item.field) for item in problems] == [
        (_KIND.LICENCE_NOT_ACCEPTED, "data licence")
    ]


def test_an_export_that_fails_the_validation_lists_the_error_until_the_next_run_passes(
    world: PublicationWorld,
) -> None:
    # Camtrap DP allows a tilt from -90 to 90 degrees, so 120 fails the validation (UC-11 E3).
    world.change(Module.FIELD_REGISTER, "deployment", SEASON.east, camera_tilt=120.0)
    request = world.request()
    with pytest.raises(Exception, match="cameraTilt"):
        world.service.export_package(world.coordinator, request)

    listed = world.service.list_export_problems(world.coordinator, request)

    assert [(item.kind, item.file, item.field) for item in listed] == [
        (_KIND.VALIDATION_ERROR, "deployments.csv", "cameraTilt")
    ]
    assert not world.out.exists() or not any(world.out.iterdir())
    world.change(Module.FIELD_REGISTER, "deployment", SEASON.east, camera_tilt=10.0)
    world.service.export_package(world.coordinator, request)
    assert world.service.list_export_problems(world.coordinator, request) == []


def test_an_exact_coordinate_that_the_scan_finds_is_listed_with_its_file(
    world: PublicationWorld,
) -> None:
    world.change(
        Module.FIELD_REGISTER, "station", EAST_STATION, location_name="Near -0.4512, -78.1406"
    )
    request = world.request()
    with pytest.raises(Exception, match="exact coordinate"):
        world.service.export_package(world.coordinator, request)

    listed = world.service.list_export_problems(world.coordinator, request)

    assert {item.kind for item in listed} == {_KIND.EXACT_COORDINATE_FOUND}
    assert "deployments.csv" in {item.file for item in listed}


def test_a_destination_without_room_is_listed_for_the_request_that_met_it(tmp_path: Path) -> None:
    with PublicationWorld.open(tmp_path / "data", destination=_without_room) as world:
        world.season()
        world.arrange_export()
        request = world.request()
        with pytest.raises(OSError, match="no room"):
            world.service.export_package(world.coordinator, request)

        listed = world.service.list_export_problems(world.coordinator, request)
        other = world.service.list_export_problems(world.coordinator, world.request(title="Other"))

        assert [item.kind for item in listed] == [_KIND.DESTINATION_LACKS_ROOM]
        assert other == []


def test_the_problems_of_the_metadata_come_before_those_that_the_last_run_met(
    tmp_path: Path,
) -> None:
    with PublicationWorld.open(tmp_path / "data", destination=_without_room) as world:
        world.season()
        world.arrange_export()
        # The request asks for exact places and gives no password, which the check of the
        # metadata names and the fake destination does not mind before it runs out of room.
        request = world.request(exact_places=True)
        with pytest.raises(OSError, match="no room"):
            world.service.export_package(world.coordinator, request)

        listed = world.service.list_export_problems(world.coordinator, request)

        assert [(item.kind, item.field) for item in listed] == [
            (_KIND.METADATA_INCOMPLETE, "password"),
            (_KIND.DESTINATION_LACKS_ROOM, None),
        ]


def test_an_export_that_stops_is_listed_as_stopped(tmp_path: Path) -> None:
    with PublicationWorld.open(
        tmp_path / "data", work=lambda _: ScriptedWork(stop_after=1)
    ) as world:
        world.season()
        world.arrange_export()
        request = world.request()

        world.service.export_package(world.coordinator, request)

        listed = world.service.list_export_problems(world.coordinator, request)
        assert [item.kind for item in listed] == [_KIND.EXPORT_STOPPED]


def test_the_next_version_follows_the_earlier_package_of_the_line(world: PublicationWorld) -> None:
    arrange_earlier_package(world.files, EARLIER)

    version = world.service.get_next_package_version(world.coordinator, PublishedPackageId(EARLIER))

    assert version == "1.1"


def test_the_next_version_of_a_package_that_does_not_exist_is_refused(
    world: PublicationWorld,
) -> None:
    with pytest.raises(UnknownIdentifierError):
        world.service.get_next_package_version(
            world.coordinator, PublishedPackageId(uuid.UUID(int=999))
        )


def test_the_licences_that_no_coordinator_set_are_empty_texts(world: PublicationWorld) -> None:
    licences = world.service.get_default_licences(world.coordinator)

    assert (licences.data_licence, licences.media_licence) == ("", "")


def test_the_input_files_of_a_species_that_annotation_does_not_hold_are_refused(
    world: PublicationWorld,
) -> None:
    asked = AnalysisInputsRequest(
        scope=ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=None),
        evidence_level=EvidenceLevel.FINAL_FIELDS,
        kind=AnalysisInputsChoice.DETECTION_HISTORIES,
        species=SpeciesId(uuid.UUID(int=999)),
        occasion_length=7,
        covariates=frozenset(),
        exact_places=False,
        password=None,
        destination="exports",
    )

    with pytest.raises(UnknownIdentifierError):
        world.service.get_analysis_input_files(world.coordinator, asked)


def test_the_input_files_of_a_scope_that_names_what_does_not_exist_are_refused(
    world: PublicationWorld,
) -> None:
    asked = AnalysisInputsRequest(
        scope=_named(survey=uuid.UUID(int=999)),
        evidence_level=EvidenceLevel.FINAL_FIELDS,
        kind=AnalysisInputsChoice.CAMTRAP_R_TABLES,
        species=None,
        occasion_length=7,
        covariates=frozenset(),
        exact_places=False,
        password=None,
        destination="exports",
    )

    with pytest.raises(UnknownIdentifierError, match="no survey or deployment has"):
        world.service.get_analysis_input_files(world.coordinator, asked)


def test_a_folder_that_holds_no_analysis_file_is_refused_for_the_analysis_inputs(
    world: PublicationWorld,
) -> None:
    with pytest.raises(InvalidInputError, match="no analysis input file"):
        world.service.get_analysis_inputs(world.coordinator, str(world.out))


def test_a_folder_that_holds_no_package_lists_none(world: PublicationWorld) -> None:
    assert world.service.list_exported_packages(world.coordinator, str(world.out)) == []


_KEPT = AnalysisInputFile(
    name="detection-history-tapirus.csv",
    kind=AnalysisInputKind.DETECTION_HISTORY,
    evidence_level=EvidenceLevel.FINAL_FIELDS,
    script="library(unmarked)",
)
_SIGNED = ReleaseRecord(
    consensus_rule_version=7,
    record_files_read=3,
    last_cloud_connection=dt.datetime(2026, 11, 2, 9, 30, tzinfo=dt.UTC),
    signed_by=PersonId(uuid.UUID(int=77)),
)


@pytest.mark.parametrize(("files", "record"), [([_KEPT], None), ([], _SIGNED), ([], None)])
def test_a_folder_without_the_files_or_without_their_signed_record_is_refused(
    tmp_path: Path, files: list[AnalysisInputFile], record: ReleaseRecord | None
) -> None:
    def holding(staging: Staging) -> FakeDestination:
        return FakeDestination(staging, analysis=files, release=record)

    with (
        PublicationWorld.open(tmp_path / "data", destination=holding) as world,
        pytest.raises(InvalidInputError, match="no analysis input file"),
    ):
        world.service.get_analysis_inputs(world.coordinator, str(world.out))


def test_the_analysis_inputs_of_a_folder_hold_its_files_and_the_record_that_signs_them(
    tmp_path: Path,
) -> None:
    def holding(staging: Staging) -> FakeDestination:
        return FakeDestination(staging, analysis=[_KEPT], release=_SIGNED)

    with PublicationWorld.open(tmp_path / "data", destination=holding) as world:
        inputs = world.service.get_analysis_inputs(world.coordinator, str(world.out))

    assert inputs == AnalysisInputs(files=(_KEPT,), release_record=_SIGNED)


def _named(survey: uuid.UUID | None = None, deployment: uuid.UUID | None = None) -> ExportScope:
    return ExportScope(
        surveys=frozenset() if survey is None else frozenset({SurveyId(survey)}),
        deployments=frozenset() if deployment is None else frozenset({DeploymentId(deployment)}),
        period=None,
    )


@pytest.mark.parametrize("operation", ["get_export_preview", "list_export_problems"])
@pytest.mark.parametrize(
    "scope",
    [_named(survey=uuid.UUID(int=999)), _named(deployment=uuid.UUID(int=999))],
    ids=["a survey", "a deployment"],
)
def test_a_scope_that_names_what_does_not_exist_is_refused_before_any_file_is_read(
    world: PublicationWorld, operation: str, scope: ExportScope
) -> None:
    ask = getattr(world.service, operation)

    with pytest.raises(UnknownIdentifierError, match="no survey or deployment has"):
        ask(world.coordinator, world.request(scope=scope))


@pytest.mark.parametrize(
    ("survey", "deployment", "named"),
    [(3, 999, 3), (999, 3, 3)],
    ids=["the survey comes first", "the deployment comes first"],
)
def test_a_scope_that_names_two_missing_things_names_the_one_with_the_least_identifier(
    world: PublicationWorld, survey: int, deployment: int, named: int
) -> None:
    scope = ExportScope(
        surveys=frozenset({SurveyId(uuid.UUID(int=survey))}),
        deployments=frozenset({DeploymentId(uuid.UUID(int=deployment))}),
        period=None,
    )

    with pytest.raises(UnknownIdentifierError, match=str(uuid.UUID(int=named))):
        world.service.get_export_preview(world.coordinator, world.request(scope=scope))


@pytest.mark.parametrize("operation", ["get_export_preview", "list_export_problems"])
def test_an_earlier_package_that_does_not_exist_is_refused(
    world: PublicationWorld, operation: str
) -> None:
    ask = getattr(world.service, operation)
    asked = world.request(earlier_package=PublishedPackageId(uuid.UUID(int=999)))

    with pytest.raises(UnknownIdentifierError):
        ask(world.coordinator, asked)


def test_a_survey_without_a_sampling_design_gives_an_empty_preview(
    world: PublicationWorld,
) -> None:
    world.change(Module.FIELD_REGISTER, "survey", SEASON.survey, sampling_design=None)

    preview = world.service.get_export_preview(world.coordinator, world.request())

    assert (preview.packages, preview.left_out) == ((), ())


def test_a_scope_that_reaches_no_design_gives_an_empty_preview_and_reads_no_file(
    world: PublicationWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuses(*_: object, **__: object) -> None:
        message = "the preview read the files of a scope that reaches no design"
        raise AssertionError(message)

    monkeypatch.setattr("pacha.publication.service.read_packages", refuses)
    world.change(Module.FIELD_REGISTER, "survey", SEASON.survey, sampling_design=None)

    preview = world.service.get_export_preview(world.coordinator, world.request())

    assert preview.packages == ()


def test_a_scope_that_names_nothing_has_no_survey_to_check_and_reads_no_file(
    world: PublicationWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuses(*_: object) -> None:
        message = "the check read the surveys of a scope that names none"
        raise AssertionError(message)

    monkeypatch.setattr("pacha.publication.service.read_surveys", refuses)
    scope = ExportScope(surveys=frozenset(), deployments=frozenset(), period=None)

    problems = world.service.list_export_problems(world.coordinator, world.request(scope=scope))

    assert problems == []
