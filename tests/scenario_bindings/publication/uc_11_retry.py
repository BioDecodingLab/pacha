"""The steps of the flows V2, E6 and E7 of UC-11: a new version, a retry and the cloud store.

Each flow is a table of uc_11_flows.py's shape. A retry goes through the Desktop shell's own
``retry_task``, as the window's button does, and Publication then takes it up.
"""

import json
import re
import uuid
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from typing import Final

from pacha.desktop_shell import store
from pacha.local_api.publication_parts import StoreStanding
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.publication.errors import CloudStoreNotSynchronised
from pacha.publication.gps import without_tags
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import ExportProblemKind, ExportPurpose, MediaContent
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PublishedPackageId
from pacha.shared_kernel.own_lock import open_file
from tests.scenario_bindings.publication.uc_11_flows import Flow, table_of
from tests.scenario_bindings.publication.uc_11_world import ExportWorld
from tests.support.desktop_shell import ShellSetup
from tests.support.exchange_world import Computer, HalfWritingStore, World, world_in
from tests.support.media_samples import photo
from tests.support.publication import arrange_earlier_package
from tests.support.releases import RUNNING

_PHOTOS: Final = ("IMG_0001.JPG", "IMG_0002.JPG", "IMG_0004.JPG", "IMG_0005.JPG")
_GIGABYTE: Final = 1024**3
"""A gigabyte as a drive shows it, the unit that ``no_room_error`` reports (D-593)."""
_MIDWAY: Final = 3
"""The report at which the export stops: after the total and two of its files."""
_JPEG_START: Final = b"\xff\xd8\xff"
_EARLIER: Final = uuid.UUID(int=4_000)
"""The identifier of the published version 1.0 of «Survey 2025»."""


def _files(folder: Path) -> list[Path]:
    return sorted(path for path in folder.rglob("*") if path.is_file())


def _request(world: ExportWorld) -> ExportRequest:
    assert world.request is not None  # A step before asked for the export.
    return world.request


def _at_destination(world: ExportWorld) -> dict[str, bytes]:
    out = Path(_request(world).destination)
    return {path.relative_to(out).as_posix(): path.read_bytes() for path in _files(out)}


def _export(world: ExportWorld) -> None:
    world.failure = None
    try:
        world.publication.service.export_package(world.coordinator, _request(world))
    except OSError as error:  # A full drive, a stop, or a cloud store out of reach.
        world.failure = error


def _says(world: ExportWorld, kind: ExportProblemKind) -> str | None:
    """Give the message of the one problem that the last run lists, when it is of the kind."""
    listed = world.publication.service.list_export_problems(world.coordinator, _request(world))
    return listed[0].message if [item.kind for item in listed] == [kind] else None


# --- V2: a new version of a published dataset ---------------------------------------------------


def _published_as_version_one(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    arrange_earlier_package(world.files, _EARLIER)
    (world.notes["version 1.0"],) = world.publication.packages()


def _exported_an_internal_package(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked()
    _export(world)
    assert world.publication.packages() == [world.notes["version 1.0"]]


def _more_fields_are_final(world: ExportWorld, found: re.Match[str]) -> None:
    # The season's Final fields are in no earlier package: the arranged version 1.0 holds none.
    del world, found


def _names_the_earlier_package(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    earlier = PublishedPackageId(_EARLIER)
    world.asked(purpose=ExportPurpose.PUBLICATION, earlier_package=earlier)
    world.notes["offered"] = world.publication.service.get_next_package_version(
        world.coordinator, earlier
    )


def _keeps_the_offered_version(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    offered = world.notes["offered"]
    assert isinstance(offered, str)  # The When step before asked for it.
    world.request = _request(world).model_copy(update={"version": offered})
    # The window synchronises first; before that exchange completes, the export is refused.
    world.publication.cloud.completed = False
    _export(world)
    world.notes["refused first"] = isinstance(world.failure, CloudStoreNotSynchronised)
    world.publication.cloud.completed = True
    _export(world)


def _new_version(world: ExportWorld) -> str:
    (made,) = [item for item in world.publication.packages() if item != world.notes["version 1.0"]]
    return made.version


def _descriptor(world: ExportWorld) -> str:
    (path,) = _files_named(world, "datapackage.json", holding="IsNewVersionOf")
    return path.read_text(encoding="utf-8")


def _files_named(world: ExportWorld, name: str, *, holding: str = "") -> list[Path]:
    out = Path(_request(world).destination)
    return [path for path in out.rglob(name) if holding in path.read_text(encoding="utf-8")]


def _offers_the_next_version(world: ExportWorld, found: re.Match[str]) -> bool:
    offered = world.publication.service.get_next_package_version(
        world.coordinator, PublishedPackageId(_EARLIER)
    )
    return offered == found["version"]


def _is_one_for_publication(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    # Only a package for publication takes a version number.
    return _new_version(world) == world.notes["offered"]


def _synchronised_first(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    return world.notes["refused first"] is True


def _lists_the_sensitive_species(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    preview = world.publication.service.get_export_preview(world.coordinator, _request(world))
    # The window asks her to confirm the sensitive species among those that the preview lists,
    # before it asks for the export (UC-11 V1).
    species = {name for package in preview.packages for name in package.species}
    return bool(species & {"Mountain tapir", "Tapirus pinchaque"})


def _rounds_every_station(world: ExportWorld, found: re.Match[str]) -> bool:
    places = len(found["degrees"].partition(".")[2])
    (deployments,) = [
        path
        for path in _files_named(world, "deployments.csv")
        if (path.parent / "datapackage.json")
        in _files_named(world, "datapackage.json", holding="IsNewVersionOf")
    ]
    header, *rows = [line.split(",") for line in deployments.read_text("utf-8").splitlines()]
    columns = [header.index("latitude"), header.index("longitude")]
    return bool(rows) and all(
        len(row[column].partition(".")[2]) <= places for row in rows for column in columns
    )


def _names_the_version_and_the_earlier_package(world: ExportWorld, found: re.Match[str]) -> bool:
    descriptor = json.loads(_descriptor(world))
    (related,) = descriptor["relatedIdentifiers"]
    return bool(
        descriptor["version"] == found["version"]
        and related["relationType"] == "IsNewVersionOf"
        and related["relatedIdentifier"] == f"urn:uuid:{_EARLIER}"
    )


def _leaves_version_one(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    return world.notes["version 1.0"] in world.publication.packages()


# --- E6: the destination lacks room, or the export stops ----------------------------------------


def _take_photos(world: ExportWorld) -> set[bytes]:
    """Write a new photo for each medium of the season, and give what a package holds of them."""
    cards = world.files.folder / MEDIA_STORE_FOLDER / "cards"
    cards.mkdir(parents=True, exist_ok=True)
    leaving = set()
    for name in _PHOTOS:
        content = photo("JPEG")
        (cards / name).write_bytes(content)
        leaving.add(without_tags(content) or content)
    return leaving


def _writes_to_the_drive(world: ExportWorld, found: re.Match[str]) -> None:
    world.notes["needed"] = int(found["size"]) * _GIGABYTE
    world.notes["first photos"] = _take_photos(world)
    world.asked(media_content=MediaContent.FILES)


def _drive_has_room_for_less(world: ExportWorld, found: re.Match[str]) -> None:
    needed = world.notes["needed"]
    assert isinstance(needed, int)  # The Given step made it.
    world.drive.room = (round(float(found["room"]) * _GIGABYTE), needed)
    _export(world)


def _stops_and_is_retried(world: ExportWorld, *, protecting: bool) -> None:
    """Stop the export halfway, note what stands then, and retry it as the window does."""
    world.apart.reports_left = _MIDWAY
    _export(world)
    staging = world.files.folder / "export-staging"
    world.notes["kept"] = {
        path.relative_to(staging).parts: path.read_bytes() for path in _files(staging)
    }
    world.notes["on the drive"] = _at_destination(world)
    # New photos in the store, so a file that the retry copies again differs from the first one.
    world.notes["later photos"] = _take_photos(world)
    if protecting:
        with closing(open_file(world.files.path(Module.FIELD_REGISTER))) as own:
            own.execute(
                'UPDATE "station" SET "protected_since" = ?, "random_code" = ?',
                ("2027-01-01", "K7"),
            )
            own.commit()
    task = store.all_tasks(world.publication.shell.connection)[-1].task
    clock = world.publication.founding.clock
    shell = ShellSetup(world.publication.shell, RUNNING, clock=clock).service
    shell.retry_task(world.coordinator, task)
    world.publication.service.stopped.take_up_retries()


def _stops_halfway(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    _stops_and_is_retried(world, protecting=False)


def _stops_and_a_station_is_protected(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    _stops_and_is_retried(world, protecting=True)


def _says_how_much_room_the_drive_has(world: ExportWorld, found: re.Match[str]) -> bool:
    message = _says(world, ExportProblemKind.DESTINATION_LACKS_ROOM)
    return message is not None and f"{found['room']} GB free" in message


def _keeps_the_finished_files_locked(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    kept = world.notes["kept"]
    assert isinstance(kept, dict)  # The When step made it.
    # The retry went through, so the last run of this request lists no problem.
    listed = world.publication.service.list_export_problems(world.coordinator, _request(world))
    locked = all(
        parts[0] == "kept" and _JPEG_START not in content for parts, content in kept.items()
    )
    return not listed and any("media" in parts for parts in kept) and locked


def _leaves_nothing_on_the_drive(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    # A retry writes the package afterwards, so its flows look at the drive as the stop left it.
    return not world.notes.get("on the drive", _at_destination(world))


def _another_drive_can_take_the_package(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    other = _request(world).model_copy(update={"destination": str(world.publication.out / "other")})
    kept = world.files.folder / "export-staging" / "kept"
    problems = world.publication.service.list_export_problems(world.coordinator, other)
    # The export waits on this computer, and a request for another drive meets no problem.
    return kept.is_dir() and any(kept.iterdir()) and problems == []


def _media_written(world: ExportWorld) -> set[bytes]:
    return {content for name, content in _at_destination(world).items() if "/media/" in name}


def _continues_from_the_last_file(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    written, first, later = _media_written(world), *_both_takes(world)
    return bool(written & first) and bool(written & later)


def _starts_again(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    written, first, _ = _media_written(world), *_both_takes(world)
    return bool(written) and not written & first


def _both_takes(world: ExportWorld) -> tuple[set[bytes], set[bytes]]:
    first, later = world.notes["first photos"], world.notes["later photos"]
    assert isinstance(first, set)  # The Given step made it.
    assert isinstance(later, set)  # The When step made it.
    return first, later


# --- E7: a package for publication needs the cloud store ----------------------------------------


def _computer(world: ExportWorld) -> Computer:
    computer = world.notes["computer"]
    assert isinstance(computer, Computer)  # The Given step made it.
    return computer


def _a_day_later(world: ExportWorld, *, reachable: bool) -> None:
    exchange = world.notes["exchange"]
    assert isinstance(exchange, World)  # The Given step made it.
    cloud = exchange.cloud
    assert isinstance(cloud, HalfWritingStore)  # The exchange world opens with it.
    cloud.unreachable = not reachable
    exchange.advance(minutes=24 * 60)


def _works_with_no_connection(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    folder = world.files.folder.parent / "exchange"
    folder.mkdir()
    exchange = world.open_until_the_end(world_in(folder))
    world.notes["exchange"] = exchange
    world.notes["computer"] = exchange.computer("greta")
    # Publication reads how the computer stands from Synchronisation's own files.
    world.publication.cloud.behind = StoreStanding(folder / "greta")
    _a_day_later(world, reachable=False)


def _asks_for_a_publication(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked(purpose=ExportPurpose.PUBLICATION)
    world.notes["before"] = _at_destination(world)
    # The window synchronises first, as step 1 of UC-11 V1 says.
    _computer(world).synchronise()
    _export(world)


def _exports_an_internal_package(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked()
    _export(world)


def _publishes_from_the_office(world: ExportWorld, found: re.Match[str]) -> None:
    del found
    world.asked(purpose=ExportPurpose.PUBLICATION)
    # Before the window's exchange completes, the export is refused.
    _export(world)
    world.notes["refused first"] = isinstance(world.failure, CloudStoreNotSynchronised)
    _a_day_later(world, reachable=True)
    _computer(world).synchronise()
    _export(world)


def _the_connection_drops(world: ExportWorld, found: re.Match[str]) -> None:
    _a_day_later(world, reachable=False)
    _asks_for_a_publication(world, found)


def _says_it_needs_the_cloud_store(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    message = _says(world, ExportProblemKind.CLOUD_STORE_UNREACHABLE)
    return isinstance(world.failure, CloudStoreNotSynchronised) and message == str(world.failure)


def _writes_nothing(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    return _at_destination(world) == world.notes["before"]


def _writes_the_internal_package(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    return world.failure is None and bool(_files_named(world, "datapackage.json"))


def _synchronised_before_building(world: ExportWorld, found: re.Match[str]) -> bool:
    del found
    return world.notes["refused first"] is True and len(world.publication.packages()) == 1


RETRY_FLOWS: Final[Mapping[str, Flow]] = {
    "V2": Flow(
        given=table_of(
            (
                r"the package of «Survey 2025» .* was published as version 1\.0",
                _published_as_version_one,
            ),
            (
                r"Greta, a coordinator, exported an internal package .*",
                _exported_an_internal_package,
            ),
            (r"more fields of «Survey 2025» have become Final .*", _more_fields_are_final),
        ),
        when=table_of(
            (r"in March 2027 Greta exports «Survey 2025» again .*", _names_the_earlier_package),
            (r"Greta keeps version 1\.1 rather than typing 2\.0", _keeps_the_offered_version),
        ),
        then=table_of(
            (
                r"PACHA offers version (?P<version>[\d.]+), the next after 1\.0",
                _offers_the_next_version,
            ),
            (r"PACHA treats the package as one for publication", _is_one_for_publication),
            (r"PACHA synchronises with the cloud store first", _synchronised_first),
            (r"Greta confirms the sensitive species", _lists_the_sensitive_species),
            (
                r"every station goes out rounded to (?P<degrees>[\d.]+) degree, .*",
                _rounds_every_station,
            ),
            (
                r"PACHA writes version (?P<version>[\d.]+) into the metadata, .*",
                _names_the_version_and_the_earlier_package,
            ),
            (r"the published package 1\.0 does not change", _leaves_version_one),
        ),
    ),
    "E6": Flow(
        given=table_of(
            (
                (
                    r"Greta, a coordinator, writes the package of «Survey 2025» with its files, "
                    r"about (?P<size>\d+) GB, to the USB drive E:"
                ),
                _writes_to_the_drive,
            ),
        ),
        when=table_of(
            (r"the drive has (?P<room>\d+\.\d) GB free", _drive_has_room_for_less),
            (r"the export stops halfway", _stops_halfway),
            (
                r"the export stops halfway and a station becomes protected before the retry",
                _stops_and_a_station_is_protected,
            ),
        ),
        then=table_of(
            (
                r"PACHA says that the drive has (?P<room>\d+\.\d) GB free",
                _says_how_much_room_the_drive_has,
            ),
            (r"PACHA keeps the files already finished .*", _keeps_the_finished_files_locked),
            (r"PACHA leaves nothing on E:", _leaves_nothing_on_the_drive),
            (r"Greta can write the package to another drive", _another_drive_can_take_the_package),
            (r"a retry continues from the last file finished", _continues_from_the_last_file),
            (r"a retry starts again from the beginning", _starts_again),
        ),
    ),
    "E7": Flow(
        given=table_of(
            (
                r"Greta, a coordinator, works at a field station with no connection",
                _works_with_no_connection,
            ),
        ),
        when=table_of(
            (
                r"Greta asks to export «Survey 2025» as a package for publication on GBIF",
                _asks_for_a_publication,
            ),
            (
                r"Greta exports an internal package for the team instead",
                _exports_an_internal_package,
            ),
            (r"the next day Greta publishes from the office", _publishes_from_the_office),
            (r"on another day the office connection drops .*", _the_connection_drops),
        ),
        then=table_of(
            (r"PACHA says that a package for publication needs .*", _says_it_needs_the_cloud_store),
            (r"PACHA writes nothing", _writes_nothing),
            (r"PACHA writes the internal package", _writes_the_internal_package),
            (
                r"PACHA synchronises with the cloud store before it builds .*",
                _synchronised_before_building,
            ),
        ),
    ),
}
"""The flows that this module performs, by the flow of the scenario's tag."""
