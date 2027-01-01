"""The import and the arrival-photo rule on real cards, kept out of the repository.

The test reads the folder that PACHA_PRIVATE_DATA names and skips without it, so it runs only in
the nightly run on the node (D-1107, D-1119). The rule of the arrival photo ships only after a
test on real cards (D-1094), and the import must record every file of each card once and cut the
card into the sequences that the grouping interval gives (D-260). The test checks the rule
against what the private field-register form knows of each card: the time of the visit that took
the card out. Nothing of the cards or of the form is copied or quoted: the test reads the bytes
into memory and compares counts and positions. The test finds each column of the form by what its
values hold, so that no heading of the form sits in the repository. The test knows the form's
answers for a visit's action only by the SHA-256 of their first letters, as the names check keeps
its forbidden names (D-1082), so that no answer of the form sits in the repository either.
"""

import csv
import dataclasses
import datetime as dt
import functools
import hashlib
import io
import itertools
import os
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.media.adapters import CardFolder
from pacha.media.card_files import CardFile
from pacha.media.readers import PHOTO_READERS
from pacha.media.rules import (
    find_arrival_photo,
    first_visit_taking_out,
)
from pacha.shared_kernel.dtos import CardVisit
from pacha.shared_kernel.enumerations import (
    DeploymentState,
    FilesWithoutTimeChoice,
    MediaKind,
    VisitAction,
)
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, VisitId
from pacha.shared_kernel.numbering import (
    natural_key,
)
from pacha.shared_kernel.values import Interval
from tests.conftest import PRIVATE_DATA
from tests.support.media_world import MediaWorld, deployment_view

pytestmark = pytest.mark.private_data

_ANY_TIME = Interval(dt.datetime(2000, 1, 1, tzinfo=dt.UTC), dt.datetime(2100, 1, 1, tzinfo=dt.UTC))
_TOLERANCE = dt.timedelta(minutes=30)
_LOCAL = dt.timezone(dt.timedelta(hours=-5))
"""The offset that the private cards and form use."""

# A form's answer for a visit's action is known by the SHA-256 of its first letters and the number
# of those letters, so that no word of the form enters the repository (D-1107, C23 of D-1066).
_ACTION_STARTS = {
    (8, "3b52e3daff2e64da1ee437d3a24ccf42bec54f30182c72fc1a8682ef409baf8e"): VisitAction.PLACEMENT,
    (6, "ef714d95c936a327fce51ebba2da4c458257b2566b49b725c49eade5717c0804"): VisitAction.REVISION,
    (6, "f8b07550dcdef99b4dd82370f2092cac190c4edbfe8d3077d064cb4d56e9802b"): VisitAction.RETRIEVAL,
    (6, "69db2fdfc57c2a569dfb70ac26c1005e7305eb55efab8ba024278fa655f11c80"): VisitAction.SWAP,
    (9, "f36240f5f1f119a0221a4d2892f0fe40d087c698659c2a52b07a54fd7d6580ad"): VisitAction.RELOCATION,
}


def _action_of(answer: str) -> VisitAction | None:
    """Name the action that a form's answer starts with, or None for any other answer."""
    text = answer.strip().lower()
    return next(
        (
            action
            for (length, digest), action in _ACTION_STARTS.items()
            if hashlib.sha256(text[:length].encode()).hexdigest() == digest
        ),
        None,
    )


def _station_key(name: str) -> str:
    """Normalise a station's name so that «Ab 03» and «AB03» meet."""
    return name.replace(" ", "").upper()


def _station_of(folder: Path) -> str:
    """Give the station that a card folder's name starts with, without a «copy» prefix."""
    return _station_key(folder.name.split()[-1].split("_")[0])


def _card_folders() -> list[Path]:
    """List the folders of real photos; a folder of loose clips is no card (UC-14 E4)."""
    root = Path(os.environ.get(PRIVATE_DATA, "/nonexistent"))
    return sorted({path.parent for path in root.rglob("*") if path.suffix.lower() in PHOTO_READERS})


_FOLDERS = _card_folders()
# A card's name would name the organisation's locality in a test report, so each test names its
# card by its place in the sorted list (D-1082).
_IDS = [f"card-{number}" for number, _ in enumerate(_FOLDERS, start=1)]
_CARD_STATIONS = frozenset(_station_of(folder) for folder in _FOLDERS)


@pytest.mark.parametrize("folder", _FOLDERS, ids=_IDS)
def test_a_real_card_imports_whole_and_cuts_into_the_sequences_of_its_interval(
    folder: Path, tmp_path: Path
) -> None:
    # Arrange: the card's bytes in memory behind the fake card folder, and a deployment that
    # holds every date, since the test checks the import, not the period.
    files = CardFolder().files(str(folder)).files
    contents = {file.file: (folder / file.file).read_bytes() for file in files}
    with MediaWorld.open(tmp_path) as world:
        world.reads.deployment = deployment_view(_ANY_TIME)
        world.source.add_card(f"/cards/{folder.name.replace(' ', '_')}", contents)
        # Act
        world.import_card(
            f"/cards/{folder.name.replace(' ', '_')}",
            files_without_time=FilesWithoutTimeChoice.IMPORT_WITH_FILE_SYSTEM_DATE,
        )
        # Assert: one medium for each distinct file, and the cuts of the interval.
        distinct = {file.fingerprint for file in files}
        media = world.card_media()
        assert len(media) == len(distinct)
        assert len(world.store.copies) == len(distinct)
        stamps = sorted(dt.datetime.fromisoformat(row.timestamp) for row in media)
        cuts = 1 + sum(
            later - earlier >= dt.timedelta(seconds=30)
            for earlier, later in itertools.pairwise(stamps)
        )
        # A clip is longer than an instant, so its end can bridge a gap that two starts leave.
        assert len(world.sequences()) <= cuts


@dataclasses.dataclass(frozen=True)
class _Columns:
    """The headings of the four columns of the form that a visit is read from."""

    date: str
    time: str
    station: str
    action: str


def _parses(text: str, form: str) -> bool:
    """Tell whether a text reads as a date or a time of the given form."""
    try:
        dt.datetime.strptime(text, form)  # noqa: DTZ007  # Only the shape counts, not the zone.
    except ValueError:
        return False
    return True


def _best_column(rows: list[dict[str, str]], fits: Callable[[str], bool]) -> str | None:
    """Find the column whose values fit in the most rows; None when no value of any column fits.

    The form's headings are private, so a column is known by what its values hold. A column that
    only some rows fill, such as the date of a card's first photo, loses to the column that every
    row fills.
    """
    counts = {
        heading: sum(1 for row in rows if row[heading] and fits(row[heading]))
        for heading in rows[0]
    }
    best = max(counts, key=lambda heading: counts[heading])
    return best if counts[best] else None


def _columns_of(rows: list[dict[str, str]]) -> _Columns | None:
    """Find the date, time, station and action columns of an entry list; None for another file."""
    date = _best_column(rows, lambda value: _parses(value, "%d/%m/%Y"))
    time = _best_column(rows, lambda value: _parses(value, "%H:%M"))
    station = _best_column(rows, lambda value: _station_key(value) in _CARD_STATIONS)
    action = _best_column(rows, lambda value: _action_of(value) is not None)
    if date is None or time is None or station is None or action is None:
        return None
    return _Columns(date, time, station, action)


@functools.cache
def _field_visits() -> dict[str, list[CardVisit]]:
    """Read the visits of the private field-register form, by station; empty without the form."""
    root = Path(os.environ.get(PRIVATE_DATA, "/nonexistent"))
    visits: dict[str, list[CardVisit]] = {}
    for archive in sorted(root.rglob("*.zip")):
        with zipfile.ZipFile(archive) as zipped:
            for name in (n for n in zipped.namelist() if n.endswith(".csv")):
                with zipped.open(name) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig") as text:
                    rows = list(csv.DictReader(text))
                columns = _columns_of(rows) if rows else None
                if columns is None:
                    continue
                for number, row in enumerate(rows):
                    visit = _visit_of(row, columns, number)
                    if visit is not None:
                        visits.setdefault(_station_key(row[columns.station]), []).append(visit)
    return visits


def _visit_of(row: dict[str, str], columns: _Columns, number: int) -> CardVisit | None:
    """Make the visit that one entry of the form records, or None when it lacks a time or action."""
    text = f"{row[columns.date]} {row[columns.time]}"
    try:
        moment = dt.datetime.strptime(text, "%d/%m/%Y %H:%M").replace(
            tzinfo=_LOCAL
        )  # The form's local time takes the deployments' offset.
    except ValueError:
        return None
    action = _action_of(row[columns.action])
    if action is None:
        return None
    return CardVisit(
        visit=VisitId(uuid.UUID(int=number)),
        action=action,
        moment=moment,
        camera=CameraId(uuid.UUID(int=1)),
        deployment=DeploymentId(uuid.UUID(int=1)),
        deployment_state=DeploymentState.ACTIVE,
        station=_station_key(row[columns.station]),
    )


@functools.cache
def _read(folder: Path) -> list[CardFile]:
    """Read a real card once for every test that needs it."""
    return list(CardFolder().files(str(folder)).files)


def _local(time: dt.datetime) -> dt.datetime:
    """Give a camera's time its deployment's offset."""
    return time.replace(tzinfo=_LOCAL)


def _card_at_its_visit(folder: Path) -> tuple[CardVisit, list[CardFile], CardFile] | None:
    """Find the visit that took a card out and the photos the team took there, from the form.

    The visit is the first one after the card's first photo that took a card out (D-683). The
    control photo is the last still within the tolerance of the visit's time, since the team
    takes it after it corrects the clock (D-1036). A card without a photo at its visit, or without
    a visit in the form, gives None: its control photo lies elsewhere.
    """
    files = sorted(_read(folder), key=lambda file: natural_key(file.file))
    timed = [file for file in files if file.time is not None]
    station = _station_of(folder)
    if not timed or station not in _field_visits():
        return None
    visit = first_visit_taking_out(
        _local(min(file.time for file in timed if file.time)), _field_visits()[station]
    )
    if visit is None:
        return None
    at_visit = [
        file
        for file in timed
        if file.reading.kind is MediaKind.STILL
        and file.time is not None
        and abs(_local(file.time) - visit.moment) <= _TOLERANCE
    ]
    return None if not at_visit else (visit, files, at_visit[-1])


def test_the_private_folder_holds_a_card_with_photos_at_its_visit() -> None:
    # The rule of the arrival photo cannot be tested on real cards without such a card.
    assert any(_card_at_its_visit(folder) is not None for folder in _FOLDERS)


@pytest.mark.parametrize("folder", _FOLDERS, ids=_IDS)
def test_the_arrival_photo_rule_picks_the_last_file_before_the_control_photo_of_a_real_card(
    folder: Path,
) -> None:
    # Arrange: the visit and the control photo that the form and the card give, and the photos
    # that the team took at the visit, which show a clock that was right.
    found = _card_at_its_visit(folder)
    if found is None:
        pytest.skip("no photo of this card lies at its visit, so its control photo is elsewhere")
    visit, files, control = found
    position = files.index(control)
    # Act
    pick = find_arrival_photo(
        files, control_photo=control.file, controls_from_phone=False, tolerance=_TOLERANCE
    )
    # Assert: with the clock right, the pick is the file just before the control photo, and when
    # the team took more than one photo at the visit, it lies within the tolerance of the visit.
    assert (pick is None) == (position == 0)
    if position > 0:
        assert pick is not None
        assert pick.file == files[position - 1].file
        team_photos = [
            f
            for f in files
            if f.time is not None and abs(_local(f.time) - visit.moment) <= _TOLERANCE
        ]
        if len(team_photos) > 1:
            assert pick.time is not None
            assert abs(_local(pick.time) - visit.moment) <= _TOLERANCE


@pytest.mark.parametrize("folder", _FOLDERS, ids=_IDS)
def test_the_arrival_photo_of_a_card_with_phone_controls_is_its_last_file(folder: Path) -> None:
    files = _read(folder)
    last = max(files, key=lambda file: natural_key(file.file))

    from_phone = find_arrival_photo(
        files, control_photo=None, controls_from_phone=True, tolerance=_TOLERANCE
    )

    assert from_phone is not None
    assert from_phone.file == last.file
