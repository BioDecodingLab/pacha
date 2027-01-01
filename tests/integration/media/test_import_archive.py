"""Integration tests of the archive import against the real SQLite file and the record files.

The import reads an archive's tree, finds each card's station and visit, and imports the cards it
confirmed one by one (UC-14 V9). A cancel keeps the finished cards and discards the card in
progress (D-574); a card with a problem copies whole and waits for her answer (D-684). The first
test reads a real folder tree on the disk, copies into the real local store and writes the real
outbox, whose lines a record file carries (D-1056).
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.desktop_shell.domain import BackgroundTask
from pacha.media.adapters import CardFolder, LocalMediaStore
from pacha.media.card_files import CameraTags
from pacha.media.local_copy import stored_paths
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.service import MediaService
from pacha.shared_kernel.dtos import ArchiveSource, CardVisit
from pacha.shared_kernel.enumerations import DeploymentState, TaskKind, TaskState, VisitAction
from pacha.shared_kernel.identifiers import DeploymentId, VisitId
from pacha.shared_kernel.views import Visit
from tests.support.media import deny_reading
from tests.support.media_archive import (
    FOLDERS,
    GPS,
    MAPPED,
    PATTERNED,
    REVISION,
    arrange_archive,
    confirmation,
    mapped_card,
    patterned_card,
)
from tests.support.media_samples import SERIAL_NUMBER
from tests.support.media_world import (
    CAMERA,
    DEPLOYMENT,
    RETRIEVAL,
    SHARED_FOLDER,
    STATION,
    FakeOrganisation,
    MediaWorld,
    deployment_view,
    jpeg,
    local,
)

SECOND_CAMERA: Final = DeploymentId(uuid.UUID(int=32))
"""A second deployment at the station, whose camera stands beside the first (D-683)."""
SECOND_REVISION: Final = VisitId(uuid.UUID(int=54))
EARLY_REVISION: Final = VisitId(uuid.UUID(int=53))
ELSEWHERE: Final = DeploymentId(uuid.UUID(int=33))
"""A deployment at another station, CAM09, whose revisions no card of CAM03 may take."""
ELSEWHERE_REVISION: Final = VisitId(uuid.UUID(int=56))


def _write_tree(top: Path, cards: dict[str, dict[str, bytes]]) -> None:
    """Write the invented archive on the disk, with a hidden file and an empty folder."""
    for folder, files in cards.items():
        card = top / PurePosixPath(folder).relative_to("/archive")
        for path, content in files.items():
            (card / path).parent.mkdir(parents=True, exist_ok=True)
            (card / path).write_bytes(content)
    (top / "Survey 2025" / ".DS_Store").write_bytes(b"hidden")
    (top / "Survey 2025" / "Empty").mkdir()


def _archive_task(world: MediaWorld) -> BackgroundTask:
    """Give the archive import's task as the shell's list keeps it."""
    (task,) = [task for task in world.tasks() if task.kind is TaskKind.ARCHIVE_IMPORT]
    return task


def _taken_out_at(world: MediaWorld) -> dict[str, str | None]:
    """Give the visit that took each imported card out, by the card's label."""
    return {str(card.label): card.taken_out_at for card in world.cards()}


def _visit(visit: VisitId, moment: dt.datetime, deployment: DeploymentId = DEPLOYMENT) -> CardVisit:
    """Make a revision at the station, which takes a card out."""
    return CardVisit(
        visit=visit,
        action=VisitAction.REVISION,
        moment=moment,
        camera=CAMERA,
        deployment=deployment,
        deployment_state=DeploymentState.ACTIVE,
        station="CAM03",
    )


def test_an_archive_on_the_disk_imports_into_the_store_and_the_outbox(tmp_path: Path) -> None:
    """Two card folders on the disk become two cards, their files copied and their records kept."""
    top = tmp_path / "archive"
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        cards = arrange_archive(world, add_cards=False)
        _write_tree(top, cards)

        store = LocalMediaStore(tmp_path / "store", stored_paths(world.own))
        ports = dataclasses.replace(world.ports, source=CardFolder(workers=2), store=store)
        service = MediaService(world.own, ports)
        source = ArchiveSource(location="this computer", top_folder=str(top))
        tree = CardFolder().read_tree(source)
        service.import_archive(world.coordinator, confirmation(source=source))
        outbox = world.outbox.outbox  # type: ignore[union-attr]  # The test opens the real outbox.
        types = [record.type for record in outbox.records_for(SHARED_FOLDER)]
        # A medium that joins another medium's sequence gets a second record, so the test counts
        # media by identifier (MI20).
        media = {
            str(record.body["id"])
            for record in outbox.records_for(SHARED_FOLDER)
            if record.type == "CardMedium"
        }
        labels = {card.label for card in world.cards()}
        copies = sorted(path.name for path in (tmp_path / "store").rglob("*.*"))

    assert [(f.name, f.parents, f.file_count) for f in tree.folders] == [
        ("CAM03_R4", ("Survey 2025", "Valley"), 5),
        ("ODD_7", ("Survey 2025", "Valley"), 2),
    ]
    assert tree.folders[1].first_photo_time == local(2025, 11, 3, 8, 0)
    assert tree.folders[1].size_bytes == sum(len(c) for c in cards[MAPPED].values())
    assert labels == {"CAM03_R4", "ODD_7"}
    assert types.count("Card") == 2
    assert len(media) == 7
    assert types[0] == "FolderNamePattern"
    assert "FolderMapping" in types
    assert len([name for name in copies if name.startswith(("IMG", "MOV"))]) == 7


@pytest.mark.parametrize(
    "refused",
    [(GPS[0],), (*GPS, "DCIM/100MEDIA/IMG_0003.JPG")],
    ids=["the first photo", "every photo"],
)
def test_an_archive_imports_a_card_whose_photos_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refused: tuple[str, ...]
) -> None:
    # Arrange: CAM03_R4 holds photos that give no bytes, so its next file that reads places it.
    top = tmp_path / "archive"
    with MediaWorld.open(tmp_path / "live") as world:
        cards = arrange_archive(world, add_cards=False)
        _write_tree(top, cards)
        for file in refused:
            deny_reading(monkeypatch, top / "Survey 2025" / "Valley" / "CAM03_R4" / file)
        store = LocalMediaStore(tmp_path / "store", stored_paths(world.own))
        ports = dataclasses.replace(world.ports, source=CardFolder(), store=store)
        service = MediaService(world.own, ports)
        source = ArchiveSource(location="this computer", top_folder=str(top))
        # Act
        service.import_archive(world.coordinator, confirmation(source=source))
        result = service.get_archive_import_result(world.coordinator, source)
        # Assert
        by_missing = {
            tuple(f.file for f in card.missing_files): card.media_recorded
            for card in result.imported_cards
        }
        assert by_missing == {refused: len(cards[PATTERNED]) - len(refused), (): len(cards[MAPPED])}


def test_a_cancel_keeps_the_finished_card_and_discards_the_card_in_progress(
    tmp_path: Path,
) -> None:
    """She cancels during the second card: the first stays and counts as done (D-574)."""
    with MediaWorld.open(tmp_path, real_outbox=True) as world:
        arrange_archive(world)
        first_card = len(patterned_card())

        def cancel(copied: int) -> None:
            if copied == first_card + 1:
                (task,) = [t for t in world.tasks() if t.state is TaskState.RUNNING]
                world.shell.service.cancel_task(world.coordinator, task.task)

        world.store.after_copy = cancel
        world.service.import_archive(world.coordinator, confirmation())
        labels = {card.label for card in world.cards()}
        names = {row.file_name for row in world.card_media()}
        task = _archive_task(world)

    assert labels == {"CAM03_R4"}
    assert names == {Path(path).name for path in patterned_card()}
    assert task.state is TaskState.CANCELLED
    assert (task.progress.units_done, task.progress.units_total) == (1, 2)


def test_an_archive_imported_again_imports_only_the_cards_it_lacks(tmp_path: Path) -> None:
    """After a cancel, the second import hides the finished card and imports the other."""
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.service.import_archive(
            world.coordinator, confirmation(skipped_folders=frozenset({MAPPED}))
        )
        first = {card.label for card in world.cards()}
        world.service.import_archive(world.coordinator, confirmation(folder_mappings=()))
        second = {card.label for card in world.cards()}
        media = len(world.card_media())

    assert first == {"CAM03_R4"}
    # The first import saved the mapping of ODD_7, so the second finds its station without one.
    assert second == {"CAM03_R4", "ODD_7"}
    assert media == len(patterned_card()) + len(mapped_card())


def test_a_card_that_leaves_under_2_gb_free_stops_the_import_before_it(tmp_path: Path) -> None:
    """The first card fits and stays; the second would leave one byte short, so the import fails.

    The import stops before the second card and copies nothing of it (MI25).
    """
    with MediaWorld.open(tmp_path) as world:
        cards = arrange_archive(world)
        first = sum(len(content) for content in cards[PATTERNED].values())
        second = sum(len(content) for content in cards[MAPPED].values())
        world.store.free_bytes = MINIMUM_FREE_BYTES + first + second - 1

        def spend(copied: int) -> None:
            if copied == len(patterned_card()):
                world.store.free_bytes -= first

        world.store.after_copy = spend
        world.service.import_archive(world.coordinator, confirmation())
        labels = {card.label for card in world.cards()}
        state = _archive_task(world).state

    assert labels == {"CAM03_R4"}
    assert state is TaskState.FAILED


def test_a_card_that_fits_to_the_byte_is_imported(tmp_path: Path) -> None:
    """The boundary of the room rule: exactly 2 GB left after the card is enough."""
    with MediaWorld.open(tmp_path) as world:
        cards = arrange_archive(world)
        size = sum(len(content) for content in cards[MAPPED].values())
        world.store.free_bytes = MINIMUM_FREE_BYTES + size
        world.service.import_archive(
            world.coordinator, confirmation(skipped_folders=frozenset({PATTERNED}))
        )
        labels = {card.label for card in world.cards()}

    assert labels == {"ODD_7"}


def test_a_card_with_a_problem_copies_whole_and_the_next_card_goes_on(tmp_path: Path) -> None:
    """A clock that disagrees and files outside the period ask nothing during the copy (D-684)."""
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        ended = dt.datetime(2025, 11, 2, 16, 0, tzinfo=dt.UTC)
        world.reads.deployment = deployment_view(
            dataclasses.replace(world.reads.deployment.period, end=ended)
        )
        world.reads.visits = {REVISION: _visit_with_wrong_clock()}
        world.service.import_archive(world.coordinator, confirmation())
        labels = {card.label for card in world.cards()}
        media = len(world.card_media())
        unconfirmed = {r.file_name for r in world.card_media() if not r.time_confirmed}
        state = _archive_task(world).state

    assert labels == {"CAM03_R4", "ODD_7"}
    assert media == len(patterned_card()) + len(mapped_card())
    assert unconfirmed
    assert state is TaskState.FINISHED


def test_a_folder_that_matches_no_station_stays_out(tmp_path: Path) -> None:
    """Without the mapping, ODD_7 matches nothing, and only CAM03_R4 is imported."""
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.service.import_archive(world.coordinator, confirmation(folder_mappings=()))
        labels = {card.label for card in world.cards()}

    assert labels == {"CAM03_R4"}


@pytest.mark.parametrize("confirmed", [frozenset(), frozenset({"another deployment"})])
def test_an_unconfirmed_deployment_imports_nothing(
    tmp_path: Path, confirmed: frozenset[str]
) -> None:
    """Only the deployments she confirmed import their cards (UC-14 V9.3)."""
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.service.import_archive(
            world.coordinator, confirmation(confirmed_deployments=confirmed)
        )
        cards = world.cards()
        state = _archive_task(world).state

    assert not cards
    assert state is TaskState.FINISHED


def _visit_with_wrong_clock() -> Visit:
    """Make the revision's answer that the camera's clock was found an hour fast (D-1036)."""
    return Visit(
        moment=dt.datetime(2025, 11, 2, 23, 0, tzinfo=dt.UTC),
        action=VisitAction.REVISION,
        camera_found=True,
        camera_on=True,
        photo_dates=None,
        clock_found_wrong=True,
        camera_time_before_correction=None,
        added_by_hand=False,
        clock_disagrees=True,
        clock_offset_on_arrival=dt.timedelta(hours=1),
        card_taken_out=None,
        card_put_in=None,
    )


def test_every_card_takes_the_organisation_grouping_interval(tmp_path: Path) -> None:
    """The organisation groups by 60 seconds, so each archive card records 60 seconds (D-260)."""
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        organisation = FakeOrganisation(grouping_interval=dt.timedelta(seconds=60))
        service = MediaService(
            world.own, dataclasses.replace(world.ports, organisations=organisation)
        )
        service.import_archive(world.coordinator, confirmation())
        intervals = {card.grouping_interval for card in world.cards()}

    assert intervals == {60_000_000}


def test_the_first_photo_reads_at_the_deployment_offset(tmp_path: Path) -> None:
    """The photo of 10:00 at UTC-5 is 15:00 in UTC, so a revision at 12:00 in UTC came before it."""
    early = _visit(EARLY_REVISION, dt.datetime(2025, 11, 2, 12, 0, tzinfo=dt.UTC))
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.reads.station_visits[STATION].append(early)
        world.service.import_archive(world.coordinator, confirmation())
        taken = _taken_out_at(world)

    assert taken["CAM03_R4"] == str(REVISION)


def test_a_card_takes_no_revision_of_another_station(tmp_path: Path) -> None:
    """A revision at CAM09 falls between the photo and REVISION, and CAM03_R4 takes REVISION.

    The folder's name gives the station CAM03, and only the deployments at CAM03 offer a visit
    (UC-14 V9.2, MI26). By time alone, the revision of 20:00 in UTC comes first after the photo
    of 15:00 in UTC.
    """
    elsewhere = _visit(
        ELSEWHERE_REVISION, dt.datetime(2025, 11, 2, 20, 0, tzinfo=dt.UTC), ELSEWHERE
    ).model_copy(update={"station": "CAM09"})
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.reads.moments[elsewhere.visit] = elsewhere
        world.service.import_archive(world.coordinator, confirmation())
        taken = _taken_out_at(world)

    assert taken["CAM03_R4"] == str(REVISION)


@pytest.mark.parametrize(
    ("earlier", "later"), [("CAM03_R9", "CAM03_R10"), ("CAM03_R1", "CAM03_R2")]
)
def test_of_two_folders_that_claim_one_visit_the_earlier_photo_takes_it(
    tmp_path: Path, earlier: str, later: str
) -> None:
    """Both first photos precede the revision, so the earlier card takes the visit (D-651).

    The later card gets no visit, since one visit takes one card. The folders' paths sort
    CAM03_R10 before CAM03_R9, against the order of their photos.
    """
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world, add_cards=False)
        world.source.add_card(f"{FOLDERS}/{earlier}", {"IMG_0001.JPG": jpeg(local(2025, 11, 2, 8))})
        world.source.add_card(f"{FOLDERS}/{later}", {"IMG_0001.JPG": jpeg(local(2025, 11, 2, 9))})
        world.service.import_archive(world.coordinator, confirmation())
        taken = _taken_out_at(world)

    assert taken == {earlier: str(REVISION)}


def test_a_folder_whose_visit_an_imported_card_holds_gets_no_visit(tmp_path: Path) -> None:
    """A copy imported alone holds the revision, so the archive's CAM03_R4 stays out (D-651)."""
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.source.add_card("/cards/Copia CAM03_R4", patterned_card())
        world.import_card("/cards/Copia CAM03_R4", visit=REVISION)
        before = set(_taken_out_at(world))
        world.service.import_archive(world.coordinator, confirmation())
        taken = _taken_out_at(world)

    assert {label: taken[label] for label in set(taken) - before} == {"ODD_7": str(RETRIEVAL)}


@pytest.mark.parametrize(
    ("serials", "expected"),
    [
        ({DEPLOYMENT: "SN0007", SECOND_CAMERA: SERIAL_NUMBER}, (SECOND_REVISION, SECOND_CAMERA)),
        ({DEPLOYMENT: SERIAL_NUMBER, SECOND_CAMERA: "SN0007"}, (REVISION, DEPLOYMENT)),
        ({}, None),
    ],
)
def test_the_serial_in_the_first_photo_picks_one_of_two_cameras(
    tmp_path: Path,
    serials: dict[DeploymentId, str],
    expected: tuple[VisitId, DeploymentId] | None,
) -> None:
    """Revisions of two cameras follow the photo; the photo's serial decides, else none (D-683).

    The second camera's revision comes 20 minutes after the first's, so time alone would give
    the first camera's revision. The card and its media follow the chosen visit's deployment.
    """
    second = _visit(SECOND_REVISION, dt.datetime(2025, 11, 2, 23, 20, tzinfo=dt.UTC), SECOND_CAMERA)
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world, add_cards=False)
        world.source.add_card(PATTERNED, patterned_card())
        world.reads.station_visits[STATION].append(second)
        world.reads.moments[second.visit] = second
        world.reads.visit_deployments[second.visit] = deployment_view()
        world.reads.cameras.update({d: CameraTags(serial_number=s) for d, s in serials.items()})
        both = frozenset({str(DEPLOYMENT), str(SECOND_CAMERA)})
        world.service.import_archive(world.coordinator, confirmation(confirmed_deployments=both))
        cards = [(card.taken_out_at, card.deployment) for card in world.cards()]
        media = {row.deployment for row in world.card_media()}

    if expected is None:
        assert cards == []
    else:
        assert cards == [(str(expected[0]), str(expected[1]))]
        assert media == {str(expected[1])}


def test_the_task_counts_each_finished_card(tmp_path: Path) -> None:
    """Two cards imported: the shell's list shows two of two cards done (UC-14 V10.2, QA-9)."""
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.service.import_archive(world.coordinator, confirmation())
        (task,) = [t for t in world.tasks() if t.kind is TaskKind.ARCHIVE_IMPORT]

    assert (task.progress.units_done, task.progress.units_total) == (2, 2)
