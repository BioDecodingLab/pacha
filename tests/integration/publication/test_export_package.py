"""The export of an invented season, over the real SQLite files, DuckDB and destination.

Each test exports the season of ``PublicationWorld`` and reads what reached the destination, the
staging folder, the records and the list of background work (UC-11 main.3, main.4; QA-0, QA-7).
"""

import datetime as dt
import json
import uuid
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import closing
from pathlib import Path

import av
import pytest

from pacha.desktop_shell import store
from pacha.publication import errors
from pacha.publication.checks import validate_package
from pacha.publication.destination import LOCKED_SUFFIX, SIDECAR, key_for, read_locked
from pacha.publication.exporting import contributors_of
from pacha.publication.gps import holds_gps
from pacha.publication.metadata import Contributor, PackageMetadata
from pacha.publication.records import RecordType
from pacha.publication.rows import BoxRow, PackageSources
from pacha.publication.staging import FileCopy, StagedExport, StagedPackage
from pacha.shared_kernel.copied_tables import CopiedTables
from pacha.shared_kernel.dtos import ExportRequest, Position
from pacha.shared_kernel.enumerations import (
    ContributorKind,
    ExportPurpose,
    FieldReaders,
    FieldState,
    MediaContent,
    MediaKind,
    SamplingDesign,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import SurveyId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.values import Interval
from tests.support.clip_samples import PLACE, PLACE_TAGS, Recording, recorded_clip
from tests.support.export_fakes import FakeDestination, ParkedApart, ScriptedWork
from tests.support.media_samples import INVENTED_POSITION, exif, photo
from tests.support.publication import RULE_VERSION, PublicationWorld, arrange_earlier_package
from tests.support.publication_season import EAST_PLACE, SEASON, START

PASSWORD = "an invented password"  # noqa: S105  # A test value, never a secret.
EAST_STATION = uuid.UUID(int=11)
WEST_STATION = uuid.UUID(int=12)
SECOND_SURVEY = uuid.UUID(int=2)
EARLIER = uuid.UUID(int=8000)
"""The earlier package of the season's survey, version 1.0 of the simple random design."""


@pytest.fixture
def world(tmp_path: Path) -> Iterator[PublicationWorld]:
    """The season, a rule in force and three accepted record files, in the test's own folder."""
    with PublicationWorld.open(tmp_path / "data") as opened:
        opened.season()
        opened.arrange_export()
        yield opened


def _packages(out: Path) -> list[Path]:
    """List the finished packages of a destination, not the hidden folders."""
    return sorted(path for path in out.iterdir() if not path.name.startswith("."))


def _written(out: Path) -> Path:
    """Give the one package that reached the destination."""
    (package,) = _packages(out)
    return package


def _csv(package: Path, name: str) -> str:
    return (package / name).read_text(encoding="utf-8")


def _credited(package: Path) -> list[str]:
    """Read the names that the descriptor of a package credits as contributors."""
    descriptor = json.loads(_csv(package, "datapackage.json"))
    return [item["title"] for item in descriptor["contributors"]]


def _both_designs(world: PublicationWorld, **changes: object) -> ExportRequest:
    """Add a survey of another design and make the request of a publication of both designs."""
    _arrange_second_survey(world)
    scope = world.request().scope.model_copy(
        update={"surveys": frozenset({SEASON.survey, SECOND_SURVEY})}
    )
    return world.request(scope=scope, purpose=ExportPurpose.PUBLICATION, **changes)


def _tasks(world: PublicationWorld) -> list[tuple[TaskKind, TaskState, str | None]]:
    return [
        (item.kind, item.state, item.failure) for item in store.all_tasks(world.shell.connection)
    ]


def _staging_is_empty(world: PublicationWorld) -> bool:
    folder = world.files.folder / "export-staging"
    return not folder.exists() or not any(folder.iterdir())


def _tables_hold_no_exact_place(package: Path) -> bool:
    """Tell whether no file of the package holds the exact coordinates of either station."""
    exact = ("0.4512", "78.1406", "0.7731", "78.2967")
    return not any(
        text in path.read_text(encoding="utf-8", errors="ignore")
        for path in package.rglob("*")
        if path.is_file()
        for text in exact
    )


def _arrange_second_survey(world: PublicationWorld) -> None:
    """Add a survey of another design that holds the east deployment too (D-766)."""
    files = world.files
    files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {
            "id": SECOND_SURVEY,
            "name": "Canopy 2025",
            "code": "C25",
            "period": Interval(dt.date(2025, 3, 1), dt.date(2025, 3, 31)),
            "sampling_design": SamplingDesign.SYSTEMATIC_RANDOM,
            "organisation": uuid.UUID(int=900),
        },
    )
    files.arrange(
        Module.FIELD_REGISTER,
        "survey_deployments",
        {"survey": SECOND_SURVEY, "deployment": SEASON.east},
    )
    files.arrange(
        Module.FIELD_REGISTER,
        "contributor",
        {
            "name": "Northern Ridge Trust",
            "role": "rightsHolder",
            "kind": ContributorKind.INSTITUTION,
            "survey": SECOND_SURVEY,
        },
    )


def test_an_internal_package_of_the_season_validates_and_holds_no_exact_place(
    world: PublicationWorld,
) -> None:
    world.service.export_package(world.coordinator, world.request())

    package = _written(world.out)
    assert validate_package(package) == ()
    assert _tables_hold_no_exact_place(package)
    assert "-0.5" in _csv(package, "deployments.csv")
    # The observations name the rule in force when the export read it, by the job's own version.
    assert "PACHA, regla de consenso v7" in _csv(package, "observations.csv")
    assert json.loads((package / SIDECAR).read_text(encoding="utf-8"))["locked"] is False
    assert _staging_is_empty(world)


def test_the_package_of_a_publication_is_kept_with_its_version_and_the_release_with_its_files(
    world: PublicationWorld,
) -> None:
    request = world.request(purpose=ExportPurpose.PUBLICATION, version="2.0")

    world.service.export_package(world.coordinator, request)

    (kept,) = world.packages()
    assert (kept.version, kept.design, kept.title, kept.earlier) == (
        "2.0",
        SamplingDesign.SIMPLE_RANDOM,
        request.title,
        None,
    )
    assert world.releases() == [(RULE_VERSION, [f"{n:064x}" for n in range(3)])]
    descriptor = json.loads(_csv(_written(world.out), "datapackage.json"))
    assert descriptor["version"] == "2.0"


def test_a_first_publication_takes_1_0_and_a_new_version_of_it_takes_1_1(
    world: PublicationWorld,
) -> None:
    world.service.export_package(
        world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
    )
    (first,) = world.packages()

    world.service.export_package(
        world.coordinator,
        world.request(purpose=ExportPurpose.PUBLICATION, earlier_package=uuid.UUID(first.id)),
    )

    assert [(item.version, item.earlier) for item in world.packages()] == [
        ("1.0", None),
        ("1.1", first.id),
    ]
    # The descriptor of the new version names the first package as the one it follows (UC-11 V2).
    descriptor = json.loads(_csv(_packages(world.out)[1], "datapackage.json"))
    assert descriptor["relatedIdentifiers"] == [
        {
            "relationType": "IsNewVersionOf",
            "relatedIdentifier": f"urn:uuid:{first.id}",
            "relatedIdentifierType": "URN",
        }
    ]


def test_an_internal_package_takes_no_number_and_no_package_record(world: PublicationWorld) -> None:
    world.service.export_package(world.coordinator, world.request())

    assert world.packages() == []
    assert len(world.releases()) == 1


def test_two_designs_make_two_packages_and_two_records_with_their_own_line(
    world: PublicationWorld,
) -> None:
    world.service.export_package(world.coordinator, _both_designs(world))

    simple, systematic = _packages(world.out)
    assert {item.design for item in world.packages()} == {"simpleRandom", "systematicRandom"}
    assert {item.version for item in world.packages()} == {"1.0"}
    assert len(world.releases()) == 1
    # Q5: each package names the surveys of its own design and no others (D-766).
    assert {item.design: item.surveys for item in world.packages()} == {
        "simpleRandom": {str(SEASON.survey)},
        "systematicRandom": {str(SECOND_SURVEY)},
    }
    # The descriptor credits the contributors of the package's own surveys (D-761, D-762).
    assert (_credited(simple), _credited(systematic)) == (
        ["Dana Whitfield"],
        ["Northern Ridge Trust"],
    )


def test_the_contributors_of_every_package_are_read_before_the_first_file_is_copied(
    world: PublicationWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps: list[str] = []
    credited, built = contributors_of, StagedExport.add

    def reading(session: CopiedTables, surveys: Iterable[SurveyId]) -> tuple[Contributor, ...]:
        steps.append("read")
        return credited(session, surveys)

    def building(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The signature of add.
        staged: StagedExport,
        sources: PackageSources,
        metadata: PackageMetadata,
        *,
        copy: FileCopy | None = None,
        exact_places: Iterable[Position] = (),
        restore: Callable[[Path], None] | None = None,
        boxes: Iterable[Sequence[BoxRow]] = (),
    ) -> StagedPackage:
        steps.append("build")
        return built(
            staged,
            sources,
            metadata,
            copy=copy,
            exact_places=exact_places,
            restore=restore,
            boxes=boxes,
        )

    # The service calls the name that it imported, so the patch replaces that name.
    monkeypatch.setattr("pacha.publication.service.contributors_of", reading)
    monkeypatch.setattr(StagedExport, "add", building)

    world.service.export_package(world.coordinator, _both_designs(world))

    # The session that shows the export's one moment closes before the first copy, so a later read
    # would credit a package with people that its rows do not hold (Q8; D-587).
    assert steps == ["read", "read", "build", "build"]


def test_each_design_numbers_its_package_on_its_own_line_after_an_earlier_package(
    world: PublicationWorld,
) -> None:
    arrange_earlier_package(world.files, EARLIER)

    world.service.export_package(world.coordinator, _both_designs(world, earlier_package=EARLIER))

    # The line of version 1.0 holds a package of the simple random design only, so that design
    # takes 1.1 and the systematic random design starts at 1.0 (UC-11 V2.2; D-766).
    made = {item.design: item.version for item in world.packages() if item.id != str(EARLIER)}
    assert made == {"simpleRandom": "1.1", "systematicRandom": "1.0"}


def test_the_records_of_one_export_join_the_outbox_in_one_act_with_the_release_last(
    world: PublicationWorld,
) -> None:
    request = _both_designs(world)
    before = len(world.outbox.made)

    world.service.export_package(world.coordinator, request)

    made = world.outbox.made[before:]
    assert [record.type for record in made] == [
        RecordType.PACKAGE,
        RecordType.PACKAGE,
        RecordType.RELEASE,
    ]
    assert {record.author for record in made} == {world.coordinator}


def test_a_package_names_only_the_tags_that_its_own_observations_carry(
    world: PublicationWorld,
) -> None:
    extra = uuid.UUID(int=2999)
    world.files.arrange(
        Module.ANNOTATION,
        "observation_field",
        {"id": extra, "has_standard_column": False, "readers": FieldReaders.EVERY_MEMBER},
    )
    world.files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {"field": extra, "sequence": uuid.UUID(int=4999), "state": FieldState.OPEN},
    )

    world.service.export_package(
        world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
    )

    (kept,) = world.packages()
    assert kept.tags == {str(SEASON.fields["Coat"])}


def test_a_package_that_fails_validation_leaves_nothing_and_shows_where_it_broke(
    world: PublicationWorld,
) -> None:
    world.change(Module.FIELD_REGISTER, "deployment", SEASON.east, camera_tilt=120.0)
    before = len(world.outbox.made)

    with pytest.raises(errors.PackageFailsValidation, match=r"deployments.csv, row 2.*cameraTilt"):
        world.service.export_package(world.coordinator, world.request())

    assert not world.out.exists() or not any(world.out.iterdir())
    assert _staging_is_empty(world)
    assert len(world.outbox.made) == before
    ((kind, state, failure),) = _tasks(world)
    assert (kind, state) == (TaskKind.EXPORT, TaskState.FAILED)
    assert failure is not None
    assert "cameraTilt" in failure


def test_an_exact_coordinate_in_a_station_name_stops_the_export_and_is_never_named(
    world: PublicationWorld,
) -> None:
    world.change(
        Module.FIELD_REGISTER, "station", EAST_STATION, location_name="Cerca de -0.4512, -78.1406"
    )

    with pytest.raises(errors.ExactCoordinateFound) as stopped:
        world.service.export_package(world.coordinator, world.request())

    assert "deployments.csv" in str(stopped.value)
    assert "0.4512" not in str(stopped.value)
    assert not world.out.exists() or not any(world.out.iterdir())
    assert _staging_is_empty(world)
    assert world.releases() == []


def test_a_package_that_carries_exact_places_by_choice_is_locked_and_marked(
    world: PublicationWorld,
) -> None:
    request = world.request(exact_places=True, password=PASSWORD)

    world.service.export_package(world.coordinator, request)

    package = _written(world.out)
    assert package.name.endswith("-interno-coordenadas-exactas")
    assert not [path for path in package.iterdir() if not path.name.endswith(LOCKED_SUFFIX)][1:]
    locked = package / f"deployments.csv{LOCKED_SUFFIX}"
    plain = read_locked(locked, key_for(locked, PASSWORD)).decode()
    assert "-0.4512" in plain
    assert all(
        str(EAST_PLACE.longitude) not in path.read_text(errors="ignore")
        for path in package.iterdir()
        if path.suffix != LOCKED_SUFFIX
    )
    assert world.releases() != []


def test_a_package_for_publication_that_asks_for_exact_places_carries_them_rounded(
    world: PublicationWorld,
) -> None:
    request = world.request(purpose=ExportPurpose.PUBLICATION, exact_places=True, password=PASSWORD)

    world.service.export_package(world.coordinator, request)

    package = _written(world.out)
    assert not package.name.endswith("coordenadas-exactas")
    assert _tables_hold_no_exact_place(package)


def test_a_publication_that_asks_for_exact_places_is_scanned_for_a_typed_coordinate(
    world: PublicationWorld,
) -> None:
    world.change(
        Module.FIELD_REGISTER, "station", EAST_STATION, location_name="Cerca de -0.4512, -78.1406"
    )
    request = world.request(purpose=ExportPurpose.PUBLICATION, exact_places=True, password=PASSWORD)

    # The package carries its places rounded, so a coordinate typed into a name is the one exact
    # place that could still leave: the scan must run for this package as for any other (QA-0).
    with pytest.raises(errors.ExactCoordinateFound):
        world.service.export_package(world.coordinator, request)

    assert not world.out.exists() or not any(world.out.iterdir())
    assert world.packages() == []


def test_a_running_deployment_ends_when_the_export_is_made(world: PublicationWorld) -> None:
    world.change(Module.FIELD_REGISTER, "deployment", SEASON.east, period=Interval(START, None))
    moment = world.founding.clock.now()

    world.service.export_package(world.coordinator, world.request())

    package = _written(world.out)
    assert validate_package(package) == ()
    at_the_offset = moment.astimezone(dt.timezone(dt.timedelta(hours=-5)))
    assert at_the_offset.strftime("%Y-%m-%dT%H:%M:%S") in _csv(package, "deployments.csv")


def test_a_scope_that_reaches_no_design_is_refused_by_the_call_and_listed_as_failed(
    tmp_path: Path,
) -> None:
    apart = ParkedApart()
    with PublicationWorld.open(tmp_path / "data", apart=apart) as world:
        world.season()
        world.arrange_export()
        world.change(Module.FIELD_REGISTER, "survey", SEASON.survey, sampling_design=None)

        with pytest.raises(InvalidInputError, match="sampling design"):
            world.service.export_package(world.coordinator, world.request())

        # The work never went apart, so the call itself found it (UC-11 main.3).
        assert not apart.parked
        ((kind, state, _),) = _tasks(world)
        assert (kind, state) == (TaskKind.EXPORT, TaskState.FAILED)
        assert world.releases() == []


def test_a_typed_version_that_is_no_number_is_refused_by_the_call_before_any_file_is_written(
    tmp_path: Path,
) -> None:
    apart = ParkedApart()
    with PublicationWorld.open(tmp_path / "data", apart=apart) as world:
        world.season()
        world.arrange_export()
        request = world.request(purpose=ExportPurpose.PUBLICATION, version="second")

        with pytest.raises(InvalidInputError) as refused:
            world.service.export_package(world.coordinator, request)

        assert refused.value.location == "version"
        assert not apart.parked
        assert not world.out.exists()
        assert world.packages() == []


def test_a_publication_that_holds_a_protected_station_without_its_code_is_refused(
    world: PublicationWorld,
) -> None:
    world.change(Module.FIELD_REGISTER, "station", WEST_STATION, random_code=None)

    with pytest.raises(InvalidInputError, match="code"):
        world.service.export_package(
            world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
        )

    assert not world.out.exists()
    assert world.releases() == []


def test_the_export_is_listed_as_background_work_and_finishes(world: PublicationWorld) -> None:
    world.service.export_package(world.coordinator, world.request())

    ((kind, state, failure),) = _tasks(world)
    assert (kind, state, failure) == (TaskKind.EXPORT, TaskState.FINISHED, None)


def test_the_files_that_leave_are_copied_without_their_tags_and_counted_as_progress(
    tmp_path: Path,
) -> None:
    work = ScriptedWork()
    with PublicationWorld.open(tmp_path / "data", work=lambda _: work) as world:
        world.season()
        world.arrange_export()
        cards = world.files.folder / "media" / "cards"
        cards.mkdir(parents=True)
        for name in ("IMG_0001.JPG", "IMG_0002.JPG"):
            (cards / name).write_bytes(photo("JPEG", tags=exif(position=INVENTED_POSITION)))
        request = world.request(media_content=MediaContent.FILES)

        world.service.export_package(world.coordinator, request)

        package = _written(world.out)
        kept = sorted(path.name for path in (package / "media").iterdir())
        assert len(kept) == 2
        assert not any(holds_gps(path.read_bytes()) for path in (package / "media").iterdir())
        (report,) = work.reports
        # Four files leave by the plan, two of them absent from the store and kept as references,
        # and the package itself is the fifth unit.
        assert (report.state, report.done, report.total) == ("finished", 5, 5)
        assert _tables_hold_no_exact_place(package)


def test_a_cancelled_export_leaves_no_file_at_the_destination_or_in_staging(
    tmp_path: Path,
) -> None:
    work = ScriptedWork(stop_after=1)
    with PublicationWorld.open(tmp_path / "data", work=lambda _: work) as world:
        world.season()
        world.arrange_export()
        before = len(world.outbox.made)

        world.service.export_package(world.coordinator, world.request())

        assert not world.out.exists() or not any(world.out.iterdir())
        assert _staging_is_empty(world)
        assert len(world.outbox.made) == before
        (report,) = work.reports
        # A cancel is no failure, so the list never shows the export as failed (UC-50 E2).
        assert (report.state, report.failure) == ("stopped", None)


def test_a_destination_without_room_keeps_what_a_retry_needs_here_and_writes_no_record(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with PublicationWorld.open(
        tmp_path / "data", destination=lambda staging: FakeDestination(staging, full=True)
    ) as world:
        world.season()
        world.arrange_export()
        before = len(world.outbox.made)

        with pytest.raises(OSError, match="no room"):
            world.service.export_package(
                world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
            )

        (kept,) = list((world.files.folder / "export-staging" / "kept").iterdir())
        assert not caplog.records
        assert (kept / "export.locked").is_file()
        assert len(world.outbox.made) == before
        ((_, state, failure),) = _tasks(world)
        assert state is TaskState.FAILED
        assert failure is not None
        assert "no room" in failure


def test_an_outbox_that_fails_shows_in_the_list_of_work_and_not_as_a_finished_export(
    world: PublicationWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    message = "the outbox cannot be written"

    def refuses(*_: object) -> None:
        raise OSError(message)

    monkeypatch.setattr(world.outbox, "append", refuses)

    with pytest.raises(OSError, match="outbox"):
        world.service.export_package(
            world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION)
        )

    ((_, state, failure),) = _tasks(world)
    assert state is TaskState.FAILED
    assert failure == message


def test_a_package_that_needs_a_lock_asks_the_destination_for_it(tmp_path: Path) -> None:
    holder: list[FakeDestination] = []

    def make(staging: object) -> FakeDestination:
        holder.append(FakeDestination(staging))  # type: ignore[arg-type]  # The world passes its staging folder.
        return holder[0]

    with PublicationWorld.open(tmp_path / "data", destination=make) as world:
        world.season()
        world.arrange_export()

        world.service.export_package(world.coordinator, world.request())
        world.service.export_package(
            world.coordinator, world.request(exact_places=True, password=PASSWORD)
        )

    assert [request.exact_places for request in holder[0].locked] == [True]


def test_the_organisations_two_choices_reach_the_files_that_leave(tmp_path: Path) -> None:
    with PublicationWorld.open(tmp_path / "data") as world:
        world.season()
        world.arrange_export()
        cards = world.files.folder / "media" / "cards"
        cards.mkdir(parents=True)
        for name in ("IMG_0001.JPG", "IMG_0002.JPG", "IMG_0005.JPG"):
            (cards / name).write_bytes(photo("JPEG", tags=exif()))
        with closing(open_file(world.files.path(Module.SYNCHRONISATION))) as connection:
            connection.execute('UPDATE "organisation" SET "includes_people_media" = 1')
            connection.commit()
        request = world.request(
            media_content=MediaContent.FILES, people_files=True, password=PASSWORD
        )

        world.service.export_package(world.coordinator, request)

        package = _written(world.out)
        assert package.name.endswith("-interno-personas")
        locked = package / f"media.csv{LOCKED_SUFFIX}"
        media = read_locked(locked, key_for(locked, PASSWORD)).decode()
        assert str(SEASON.media[SEASON.person][0]) in media
        assert len(list((package / "media").iterdir())) == 3


@pytest.mark.parametrize(
    ("purpose", "allowed", "has_sound"),
    [
        (ExportPurpose.PUBLICATION, False, False),
        (ExportPurpose.PUBLICATION, True, True),
        (ExportPurpose.INTERNAL, False, True),
    ],
    ids=["publication, sound not allowed", "publication, sound allowed", "internal"],
)
def test_a_clip_goes_into_a_package_with_its_sound_only_where_the_rules_allow_it(
    tmp_path: Path, purpose: ExportPurpose, *, allowed: bool, has_sound: bool
) -> None:
    with PublicationWorld.open(tmp_path / "data") as world:
        world.season()
        world.arrange_export()
        cards = world.files.folder / "media" / "cards"
        cards.mkdir(parents=True)
        recorded = recorded_clip(Recording("mp4", tags=PLACE_TAGS))
        (cards / "CLIP_0001.MP4").write_bytes(recorded)
        # The first medium of the season becomes a clip that Media says holds a position.
        medium = uuid.UUID(int=1101)
        world.change(Module.MEDIA, "media", medium, kind=MediaKind.CLIP)
        world.change(
            Module.MEDIA,
            "card_medium",
            medium,
            file_name="CLIP_0001.MP4",
            store_path="cards/CLIP_0001.MP4",
            carries_gps=True,
        )
        with closing(open_file(world.files.path(Module.SYNCHRONISATION))) as connection:
            connection.execute('UPDATE "organisation" SET "allows_clip_sound" = ?', (int(allowed),))
            connection.commit()
        request = world.request(purpose=purpose, media_content=MediaContent.FILES)

        world.service.export_package(world.coordinator, request)

        package = _written(world.out)
        leaving = package / "media" / f"{medium}.mp4"
        with av.open(leaving) as clip:
            assert bool(clip.streams.audio) is has_sound
            assert "location" not in clip.metadata
        assert PLACE.encode() not in leaving.read_bytes()
        assert validate_package(package) == ()
        assert (cards / "CLIP_0001.MP4").read_bytes() == recorded


def test_the_package_credits_the_named_contributors_of_its_surveys_in_the_order_of_their_names(
    world: PublicationWorld,
) -> None:
    survey = SEASON.survey
    removed = dt.datetime(2025, 5, 1, tzinfo=dt.UTC)
    contributors: list[dict[str, object]] = [
        {"name": "Zoe Park", "role": "contact", "kind": ContributorKind.PERSON},
        {"name": "Aaron Reed", "role": "contact", "kind": ContributorKind.PERSON},
        {
            "name": "Old Hand",
            "role": "contact",
            "kind": ContributorKind.PERSON,
            "removed_at": removed,
        },
        {"name": None, "role": "contact", "kind": ContributorKind.PERSON},
    ]
    for row in contributors:
        world.files.arrange(Module.FIELD_REGISTER, "contributor", {"survey": survey, **row})

    world.service.export_package(world.coordinator, world.request())

    descriptor = json.loads(_csv(_written(world.out), "datapackage.json"))
    assert [item["title"] for item in descriptor["contributors"]] == [
        "Aaron Reed",
        "Dana Whitfield",
        "Zoe Park",
    ]


def test_an_empty_typed_version_takes_the_next_number_like_none(world: PublicationWorld) -> None:
    world.service.export_package(
        world.coordinator, world.request(purpose=ExportPurpose.PUBLICATION, version="")
    )

    (kept,) = world.packages()
    assert kept.version == "1.0"
