"""A card folder that cannot be read answers 422, and a card that Media lacks answers 404.

The import screen offers only the card folders that this computer reads and the cards that an
import made, so a call that breaks either is the caller's fault. Each call raises one of the
kernel's two errors, which the local API answers with 422 or 404 in place of a fault of the core
(docs/architecture.md, «Process boundaries»). Each test opens Media over a real SQLite file of
its own and reads a folder that does not exist through the real card-folder adapter.
"""

import contextlib
import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.media.adapters import CardFolder
from pacha.media.service import MediaService
from pacha.shared_kernel.dtos import ArchiveSource, BackupRequest
from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import BackupPlaceId, CardId, MediaId, PersonId
from tests.support.card_queries import plain_request
from tests.support.media_world import (
    DEPLOYMENT,
    RETRIEVAL,
    RETRIEVED_AT,
    MediaWorld,
    jpeg,
    plain_confirmation,
)

CARD_LABEL: Final = "CAM21_R1"
"""The name of the cracked card's folder, which no refusal may repeat."""
NO_SUCH_CARD: Final = CardId(uuid.UUID(int=0x404))
NO_SUCH_PLACE: Final = BackupPlaceId(uuid.UUID(int=0x405))

FolderQuery = Callable[[MediaService, PersonId, str], object]

FOLDER_QUERIES: Final[dict[str, tuple[FolderQuery, str]]] = {
    "count_files_already_imported": (
        lambda service, who, folder: service.count_files_already_imported(who, folder),
        "card_folder",
    ),
    "get_free_space_check": (
        lambda service, who, folder: service.get_free_space_check(who, folder),
        "card_folder",
    ),
    "list_files_in_other_deployment": (
        lambda service, who, folder: service.list_files_in_other_deployment(who, folder),
        "card_folder",
    ),
    "list_files_of_other_camera": (
        lambda service, who, folder: service.list_files_of_other_camera(who, folder, DEPLOYMENT),
        "card_folder",
    ),
    "list_files_outside_period": (
        lambda service, who, folder: service.list_files_outside_period(who, folder, DEPLOYMENT),
        "card_folder",
    ),
    "list_files_to_copy_again": (
        lambda service, who, folder: service.list_files_to_copy_again(who, folder),
        "card_folder",
    ),
    "list_files_without_time": (
        lambda service, who, folder: service.list_files_without_time(who, folder),
        "card_folder",
    ),
    "list_same_name_files": (
        lambda service, who, folder: service.list_same_name_files(who, folder),
        "card_folder",
    ),
    "get_card_import_preview": (
        lambda service, who, folder: service.get_card_import_preview(who, plain_request(folder)),
        "request",
    ),
    "get_arrival_photo_question": (
        lambda service, who, folder: service.get_arrival_photo_question(who, plain_request(folder)),
        "request",
    ),
    "get_clock_check": (
        lambda service, who, folder: service.get_clock_check(who, folder),
        "card",
    ),
}
"""Each query that reads a card folder, with the parameter that carries the folder."""

UNKNOWN_CARD_ACTS: Final[dict[str, Callable[[MediaService, PersonId], object]]] = {
    "correct_clock": lambda service, who: service.correct_clock(who, NO_SUCH_CARD, []),
    "regroup_sequences": lambda service, who: service.regroup_sequences(
        who, NO_SUCH_CARD, dt.timedelta(seconds=30)
    ),
    "get_clock_check": lambda service, who: service.get_clock_check(who, NO_SUCH_CARD),
    "get_card_import_result": lambda service, who: service.get_card_import_result(
        who, CARD_LABEL, RETRIEVAL
    ),
    "list_card_sequences": lambda service, who: service.list_card_sequences(who, NO_SUCH_CARD),
    "list_changed_sequences": lambda service, who: service.list_changed_sequences(
        who, CARD_LABEL, RETRIEVAL
    ),
    "list_sequences_blocking_regroup": lambda service, who: service.list_sequences_blocking_regroup(
        who, NO_SUCH_CARD
    ),
    "get_time_correction_result": lambda service, who: service.get_time_correction_result(
        who, NO_SUCH_CARD
    ),
    "get_media_move_result": lambda service, who: service.get_media_move_result(
        who, {MediaId(uuid.UUID(int=0x406))}, DEPLOYMENT
    ),
    "back_up_media": lambda service, who: service.back_up_media(
        who,
        BackupRequest(
            deployments=frozenset({DEPLOYMENT}),
            cards=frozenset(),
            every_card_not_backed_up=False,
            backup_place=NO_SUCH_PLACE,
            verify_again=False,
            only_what_the_place_lacks=False,
        ),
    ),
    "record_backup_place_lost": lambda service, who: service.record_backup_place_lost(
        who, NO_SUCH_PLACE
    ),
}
"""Each operation whose precondition names a card, a medium or a place that an act recorded."""


@contextlib.contextmanager
def _reading_the_disk(folder: Path) -> Iterator[tuple[MediaWorld, MediaService]]:
    """Open Media whose card folders come from the disk through the real adapter."""
    with MediaWorld.open(folder) as world:
        ports = dataclasses.replace(world.ports, source=CardFolder())
        yield world, MediaService(world.own, ports)


@pytest.mark.parametrize(("query", "location"), FOLDER_QUERIES.values(), ids=FOLDER_QUERIES)
def test_a_card_folder_that_cannot_be_read_is_refused_at_the_parameter_that_carries_it(
    tmp_path: Path, query: FolderQuery, location: str
) -> None:
    # Arrange: the card cracked in the field, so its folder holds nothing to read (UC-14 E18).
    cracked = tmp_path / "reader" / CARD_LABEL
    with _reading_the_disk(tmp_path) as (world, service):
        # Act
        with pytest.raises(InvalidInputError, match="get_card_reading_problem") as refused:
            query(service, world.coordinator, str(cracked))

        # Assert
        assert refused.value.location == location
        assert CARD_LABEL not in str(refused.value)
        assert not world.outbox.appended


def test_an_import_whose_card_folder_cannot_be_read_is_refused_at_its_confirmation(
    tmp_path: Path,
) -> None:
    # Arrange: the preview read the card, which then cracked in the reader (UC-14 E18).
    cracked = tmp_path / "reader" / CARD_LABEL
    with _reading_the_disk(tmp_path) as (world, service):
        # Act
        with pytest.raises(InvalidInputError, match="get_card_reading_problem") as refused:
            service.import_card(world.coordinator, plain_confirmation(str(cracked)))

        # Assert
        assert refused.value.location == "confirmation"
        assert CARD_LABEL not in str(refused.value)
        assert not world.outbox.appended
        (task,) = world.tasks()
        assert task.state is TaskState.FAILED
        assert CARD_LABEL not in world.failure_of(task)


def test_a_card_that_no_visit_took_out_is_refused_as_unknown(tmp_path: Path) -> None:
    # Arrange: the register holds no visit yet (UC-14 V11), and the local API answers this
    # error with 404, which the import screen reads as «add the visits first».
    with MediaWorld.open(tmp_path) as world:
        world.reads.registered = False
        world.source.add_card(CARD_LABEL, {"DCIM/0001.JPG": jpeg(RETRIEVED_AT)})

        # Act and assert
        with pytest.raises(UnknownIdentifierError, match="no visit took"):
            world.service.get_card_import_preview(world.coordinator, plain_request(CARD_LABEL))


def test_an_archive_that_cannot_be_read_proposes_no_folder(tmp_path: Path) -> None:
    # Arrange: B1 of get_archive_proposal, a top folder that this computer cannot list.
    source = ArchiveSource(location="disk", top_folder=str(tmp_path / "archive" / "2021"))
    with _reading_the_disk(tmp_path) as (world, service):
        # Act
        proposal = service.get_archive_proposal(world.coordinator, source)

        # Assert
        assert proposal.registered_deployments == ()
        assert proposal.new_deployments == ()
        assert proposal.cards_without_visit == ()
        assert proposal.unmatched_folders == ()


def test_the_result_of_an_archive_that_cannot_be_read_is_refused_at_its_source(
    tmp_path: Path,
) -> None:
    # Arrange: the result reads the folders that its proposal read, so the screen never asks
    # for an archive that cannot be listed.
    source = ArchiveSource(location="disk", top_folder=str(tmp_path / "archive" / "2021"))
    with _reading_the_disk(tmp_path) as (world, service):
        # Act
        with pytest.raises(InvalidInputError, match="get_storage_problem") as refused:
            service.get_archive_import_result(world.coordinator, source)

        # Assert
        assert refused.value.location == "source"
        assert "2021" not in str(refused.value)


@pytest.mark.parametrize("act", UNKNOWN_CARD_ACTS.values(), ids=UNKNOWN_CARD_ACTS)
def test_a_card_a_medium_or_a_place_that_no_act_recorded_names_nothing(
    tmp_path: Path, act: Callable[[MediaService, PersonId], object]
) -> None:
    # Arrange: a Media file in which no import and no backup place was ever recorded.
    with MediaWorld.open(tmp_path) as world:
        # Act
        with pytest.raises(UnknownIdentifierError):
            act(world.service, world.coordinator)

        # Assert
        assert not world.outbox.appended
