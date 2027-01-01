"""Integration tests of the files that another computer recorded, over Media's real SQLite files.

The band of UC-14 E16.1 names the files of a card that another computer recorded, with who
imported them and when. Each test imports an invented card on one computer or on two, each with
its own data folder and key, and reads list_files_recorded_by_other_import on each. A file that
this computer recorded never shows, and a discarded import takes its files away (UC-14 V15.2).
"""

import datetime as dt
from pathlib import Path
from typing import Final

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import FileAlreadyRecorded
from tests.support.media_exchange import TwoComputers, fingerprints_recorded
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst

CARD: Final = "/cards/CAM07_R2"
TWO_BURSTS: Final = [10] * 5 + [90] + [10] * 5
"""The gaps of twelve photos in two bursts of six, in seconds."""


def _listed(world: MediaWorld, card: str = CARD) -> list[FileAlreadyRecorded]:
    """Read the card's files that another computer recorded, as the computer's band shows them."""
    return sorted(
        world.service.list_files_recorded_by_other_import(world.coordinator, card),
        key=lambda item: item.file,
    )


def _paths(world: MediaWorld, prints: set[str]) -> set[str]:
    """Give the paths of the card's files that have one of the fingerprints."""
    return {f.file for f in world.source.files(CARD).files if str(f.fingerprint) in prints}


def _recorded_by(recorder: MediaWorld) -> list[FileAlreadyRecorded]:
    """Give the files that a computer recorded, each as another computer must list it.

    The person and the time come from the recorder's own rows, which its records gave.
    """
    prints = set(fingerprints_recorded(recorder.outbox.appended))
    times = {
        str(row.fingerprint): dt.datetime.fromisoformat(str(row.imported_at))
        for row in recorder.media()
    }
    return sorted(
        (
            FileAlreadyRecorded(
                file=f.file,
                imported_by=recorder.coordinator,
                imported_at=times[str(f.fingerprint)],
            )
            for f in recorder.source.files(CARD).files
            if str(f.fingerprint) in prints
        ),
        key=lambda item: item.file,
    )


def test_a_card_that_this_computer_imported_alone_lists_no_file(tmp_path: Path) -> None:
    # Arrange
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        world.import_card(CARD)

        # Act
        listed = _listed(world)

        # Assert: the twelve media exist, and this computer recorded each of them.
        assert len(world.card_media()) == 12
        assert listed == []


def test_two_computers_that_import_one_card_each_list_the_files_of_the_other(
    tmp_path: Path,
) -> None:
    # Arrange: the laptop starts a minute after the office, so the two imports differ in time.
    with TwoComputers.open(tmp_path) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        office, laptop = computers.office, computers.laptop
        laptop.shell.clock.advance(dt.timedelta(minutes=1))
        computers.import_at_once(CARD, office_files=5)

        # Act
        on_office, on_laptop = _listed(office), _listed(laptop)

        # Assert: the office recorded five files and the laptop the seven others.
        assert (len(on_laptop), len(on_office)) == (5, 7)
        assert on_laptop == _recorded_by(office)
        assert on_office == _recorded_by(laptop)
        assert {item.imported_at for item in on_laptop} != {item.imported_at for item in on_office}


def test_the_files_of_a_discarded_import_leave_the_list(tmp_path: Path) -> None:
    # Arrange: the coordinator cancels the office's import at its seventh copy, after a record
    # file carried the office's card and its first four files to the laptop (UC-14 V15).
    with TwoComputers.open(tmp_path) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        office, laptop = computers.office, computers.laptop
        office.cancel_import_at(7)
        computers.after_appends(office, 5, lambda: computers.synchronise(office))
        office.import_card(CARD)
        before = _listed(laptop)

        # Act: the office's discarded card reaches the laptop (UC-14 V15.2).
        computers.synchronise(office)

        # Assert
        assert [item.file for item in before] == [
            f"DCIM/100MEDIA/IMG_{n:04d}.JPG" for n in (1, 2, 3, 4)
        ]
        assert _listed(laptop) == []


def test_a_card_label_that_no_import_made_lists_no_file(tmp_path: Path) -> None:
    # Arrange
    with TwoComputers.open(tmp_path) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        computers.import_at_once(CARD, office_files=5)

        # Act
        listed = _listed(computers.laptop, "/cards/CAM99_R9")

        # Assert: the laptop lists the office's files of the card it knows, and none for the other.
        assert len(_listed(computers.laptop)) == 5
        assert listed == []


@settings(
    max_examples=12,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(office_files=st.integers(min_value=0, max_value=11), shared=st.booleans())
def test_any_split_of_one_card_lists_on_each_computer_only_the_files_of_the_other(
    tmp_path_factory: pytest.TempPathFactory, office_files: int, *, shared: bool
) -> None:
    # Arrange: without the shared synchronise, both computers may record the same file.
    with TwoComputers.open(tmp_path_factory.mktemp("split")) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        office, laptop = computers.office, computers.laptop
        computers.import_at_once(CARD, office_files=office_files, shared=shared)

        # Act
        on_office, on_laptop = _listed(office), _listed(laptop)

        # Assert: a file that a computer recorded itself never shows on that computer.
        by_office = set(fingerprints_recorded(office.outbox.appended))
        by_laptop = set(fingerprints_recorded(laptop.outbox.appended))
        assert {item.file for item in on_office} == _paths(office, by_laptop - by_office)
        assert {item.file for item in on_laptop} == _paths(laptop, by_office - by_laptop)
        assert all(item.imported_by == office.coordinator for item in on_office + on_laptop)
