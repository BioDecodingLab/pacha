"""The list of media that this computer lacks, over Media's real rows and a fake store (UC-11 E5.1).

The season's media sit in Media's file, and the store's copies say which files lie here. The
scope's period and the media in «Papelera» decide which media the list may name (D-764, D-956).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import pytest

from pacha.shared_kernel.dtos import ExportScope, Period
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.periods import period_window
from tests.support.export_scope import EAST, WEST, season_scope, update
from tests.support.media_world import MediaWorld
from tests.support.module_files import ModuleFiles
from tests.support.publication_season import OFFSET, arrange_season

_FIRST_DAY = dt.date(2025, 3, 3)
"""The day of the first sequence's three media, one of them in «Papelera»."""
_NEXT_DAY = _FIRST_DAY + dt.timedelta(days=1)


def _media(*numbers: int) -> list[MediaId]:
    return [MediaId(uuid.UUID(int=number)) for number in numbers]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[tuple[MediaWorld, ModuleFiles]]:
    """Media's module with the season in its file and no file in the store."""
    with MediaWorld.open(tmp_path) as opened:
        files = ModuleFiles(tmp_path / "media")
        arrange_season(files)
        opened.reads.scope_offsets = {EAST: OFFSET, WEST: OFFSET}
        yield opened, files


def _missing(opened: MediaWorld, scope: ExportScope) -> list[MediaId]:
    return opened.service.list_media_not_on_this_computer(opened.coordinator, scope)


def test_every_medium_that_a_package_may_name_is_missing_while_the_store_is_empty(
    world: tuple[MediaWorld, ModuleFiles],
) -> None:
    opened, _ = world

    # The medium in «Papelera» goes into no package, so nobody misses its file. The others come
    # in the order of their moments.
    assert _missing(opened, season_scope()) == _media(1101, 1102, 1106, 1104, 1105)


def test_a_file_in_the_store_is_no_longer_missing(world: tuple[MediaWorld, ModuleFiles]) -> None:
    opened, _ = world
    opened.store.copies[PurePosixPath("cards/IMG_0001.JPG")] = b"a photo"

    assert _missing(opened, season_scope()) == _media(1102, 1106, 1104, 1105)


def test_a_period_leaves_out_the_media_that_it_cuts_away(
    world: tuple[MediaWorld, ModuleFiles],
) -> None:
    opened, _ = world
    first_day = Period(start=_FIRST_DAY, end=_FIRST_DAY)

    assert _missing(opened, season_scope(period=first_day)) == _media(1101, 1102)


def test_a_period_cuts_at_the_midnights_of_the_deployment_s_own_clock(
    world: tuple[MediaWorld, ModuleFiles],
) -> None:
    opened, files = world
    # 03:00 UTC on 4 March is 22:00 of 3 March at the deployment's offset of -5 hours.
    late = dt.datetime(2025, 3, 4, 3, 0, tzinfo=dt.UTC)
    update(files, Module.MEDIA, "card_medium", uuid.UUID(int=1102), timestamp=late)
    first_day = Period(start=_FIRST_DAY, end=_FIRST_DAY)
    next_day = Period(start=_NEXT_DAY, end=_NEXT_DAY)

    assert 1102 in [medium.int for medium in _missing(opened, season_scope(period=first_day))]
    assert _missing(opened, season_scope(period=next_day)) == []


@pytest.mark.parametrize(
    ("edge", "shift", "counted"),
    [(0, 0, 1), (0, -1, 0), (1, 0, 1), (1, 1, 0)],
    ids=[
        "the first instant",
        "one microsecond before",
        "the last instant",
        "one microsecond after",
    ],
)
def test_a_medium_counts_from_the_first_instant_of_the_period_to_its_last(
    world: tuple[MediaWorld, ModuleFiles], edge: int, shift: int, counted: int
) -> None:
    opened, files = world
    first_day = Period(start=_FIRST_DAY, end=_FIRST_DAY)
    taken = period_window(first_day, OFFSET)[edge] + dt.timedelta(microseconds=shift)
    update(files, Module.MEDIA, "card_medium", uuid.UUID(int=1102), timestamp=taken)

    listed = [medium.int for medium in _missing(opened, season_scope(period=first_day))]

    assert listed.count(1102) == counted


def test_an_erased_file_is_no_one_s_concern(world: tuple[MediaWorld, ModuleFiles]) -> None:
    opened, files = world
    update(files, Module.MEDIA, "media", uuid.UUID(int=1102), file_state="erased")

    assert 1102 not in [medium.int for medium in _missing(opened, season_scope())]


def test_a_scope_that_reaches_no_deployment_lists_nothing(
    world: tuple[MediaWorld, ModuleFiles],
) -> None:
    opened, _ = world
    opened.reads.scope_offsets = {}

    assert _missing(opened, season_scope()) == []


def test_the_list_changes_no_file_and_makes_no_record(
    world: tuple[MediaWorld, ModuleFiles],
) -> None:
    opened, _ = world
    before = opened.snapshot()

    _missing(opened, season_scope())

    assert opened.snapshot() == before
