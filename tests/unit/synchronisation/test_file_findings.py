"""The notice of each record file that fails the arrival check: its kind, its details, its audience.

Each test keeps rows of ``received_file`` as the receiving half leaves them, then lets the
findings tell this computer's person (UC-10 E13 to E16, E21, E22; D-591). Rows stand in for the
exchange here; the integration test runs real files through it.
"""

import datetime as dt
import json
import random
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.tables import open_own_file as open_shell_file
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.exchange_store import ExchangeStore, FileState, ReceivedFile
from pacha.synchronisation.file_findings import FileFindings, findings_in
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import START, FakeClock
from tests.support.exchange_world import PERSON
from tests.support.key_registrations import keep_waiting, new_key_file
from tests.support.store_room import KeptNotices, grant_role, make_coordinator

# The name of a file carries the first 16 characters of its key (D-582).
IKER_PREFIX: Final = "ab12cd34ef56ab12"
IKER: Final = ComputerKeyId(IKER_PREFIX + "0" * 48)
EDITED: Final = "a record of the file no longer matches the fingerprint that its author signed"
OTHER_FOLDER: Final = "the file's first line names another folder than the one that holds it"
OTHER_ORGANISATION: Final = "the file's first line names another organisation"
UNREGISTERED: Final = "no registration of the file's key reached this computer within a day"

type Told = dict[NoticeKind, list[dict[str, object]]]


def _path(number: int, folder: str = "shared", day: str = "2030-01-07") -> str:
    # The name that D-582 gives the file, so a row with this path is no misnamed file.
    return f"{folder}/records/{day}/094500-{IKER_PREFIX}-{number:04d}.jsonl"


def _file(
    number: int,
    state: FileState = FileState.ACCEPTED,
    reason: str | None = None,
    folder: str = "shared",
) -> ReceivedFile:
    return ReceivedFile(
        path=_path(number, folder),
        key=IKER,
        folder=folder,
        number=number,
        fingerprint=Fingerprint(f"{number:064x}"),
        state=state,
        reason=reason,
        arrived_at=START if state is FileState.ACCEPTED else None,
        seen_at=START,
        content=None,
    )


@dataclass
class _Computer:
    own: OwnFile
    notices: KeptNotices
    clock: FakeClock = field(default_factory=FakeClock)

    def keep(self, *files: ReceivedFile) -> None:
        for file in files:
            ExchangeStore(self.own).note_file(file)

    def tell(self) -> Told:
        FileFindings(self.own, clock=self.clock, notices=self.notices).tell(PERSON)
        told: Told = {}
        for (_, kind, _), text in self.notices.told.items():
            told.setdefault(kind, []).append(json.loads(text or "null"))
        return told


@contextmanager
def _computer_of(folder: Path, role: Role = Role.COORDINATOR) -> Iterator[_Computer]:
    with open_own_file(folder) as own:
        grant_role(own, PERSON, role)
        yield _Computer(own, KeptNotices())


def test_an_edited_file_tells_the_coordinator_its_path_computer_number_and_reason(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        computer.keep(_file(1, FileState.REJECTED, EDITED))

        told = computer.tell()

        assert told == {
            NoticeKind.RECORD_FILE_REJECTED: [
                {
                    "path": _path(1),
                    "computer_key": IKER,
                    "folder": "shared",
                    "number": 1,
                    "reason": EDITED,
                }
            ]
        }


def test_two_files_whose_first_lines_do_not_read_are_told_apart_by_their_paths(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        damaged = replace(
            _file(1, FileState.REJECTED, "the file is not UTF-8 text"),
            key=None,
            folder=None,
            number=None,
            fingerprint=None,
        )
        computer.keep(damaged, replace(damaged, path=_path(2)))

        told = computer.tell()

        # Without a first line, only the path names a damaged file (UC-10 E13).
        assert sorted(str(each["path"]) for each in told[NoticeKind.RECORD_FILE_REJECTED]) == [
            _path(1),
            _path(2),
        ]


def test_a_copy_that_names_another_folder_or_organisation_is_a_misplaced_file(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        for number, reason in enumerate((OTHER_FOLDER, OTHER_ORGANISATION), start=1):
            copy = _file(number, FileState.REJECTED, reason)
            computer.keep(replace(copy, path=_path(number, "coordinators")))

        told = computer.tell()

        # Each notice names the folder of the first line, where the file belongs (UC-10 E22.1).
        assert list(told) == [NoticeKind.MISPLACED_FILE]
        misplaced = told[NoticeKind.MISPLACED_FILE]
        assert sorted((each["folder"], each["reason"]) for each in misplaced) == [
            ("shared", OTHER_FOLDER),
            ("shared", OTHER_ORGANISATION),
        ]


def test_each_gap_in_a_series_is_a_missing_file_named_by_its_computer_and_number(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        computer.keep(_file(1), _file(3), _file(5))

        told = computer.tell()

        assert told == {
            NoticeKind.RECORD_FILE_MISSING: [
                {"computer_key": IKER, "folder": "shared", "number": 2},
                {"computer_key": IKER, "folder": "shared", "number": 4},
            ]
        }


def test_each_folder_keeps_its_own_series_of_rejected_and_missing_files(tmp_path: Path) -> None:
    with _computer_of(tmp_path) as computer:
        for folder in ("shared", "coordinators"):
            computer.keep(_file(1, folder=folder), _file(4, folder=folder))
            computer.keep(_file(6, FileState.REJECTED, EDITED, folder))
        computer.keep(_file(2, FileState.REJECTED, EDITED))

        told = computer.tell()

        # A key numbers one series in each folder, so file 2 of the shared folder fills no place
        # of the coordinators' folder, and each folder's files 3 and 6 are files apart (D-581).
        named = {
            kind: sorted((str(each["folder"]), int(str(each["number"]))) for each in notices)
            for kind, notices in told.items()
        }
        assert named == {
            NoticeKind.RECORD_FILE_MISSING: [
                ("coordinators", 2),
                ("coordinators", 3),
                ("shared", 3),
            ],
            NoticeKind.RECORD_FILE_REJECTED: [("coordinators", 6), ("shared", 2), ("shared", 6)],
        }


def test_a_file_whose_key_nobody_registered_is_rejected_once_it_waited_a_day(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        registered, first_file = new_key_file(PERSON, computer.clock)
        keep_waiting(computer.own, registered, first_file, computer.clock)
        computer.keep(_file(3, FileState.WAITING_FOR_KEY, "waits for its key"))
        computer.clock.advance(dt.timedelta(days=1) - dt.timedelta(seconds=1))
        before_a_day = computer.tell()
        computer.clock.advance(dt.timedelta(seconds=1))

        told = computer.tell()

        # The key's registration may still be on its way until a day has passed (UC-10 E5.1).
        # The file whose registration waits keeps waiting for its countersignature (E15.2).
        assert not before_a_day
        assert told == {
            NoticeKind.RECORD_FILE_REJECTED: [
                {
                    "path": _path(3),
                    "computer_key": IKER,
                    "folder": "shared",
                    "number": 3,
                    "reason": UNREGISTERED,
                }
            ]
        }


def test_a_rejected_file_renamed_after_its_notice_lists_no_second_notice(tmp_path: Path) -> None:
    with _computer_of(tmp_path) as computer:
        edited = _file(1, FileState.REJECTED, EDITED)
        computer.keep(edited)
        computer.tell()
        computer.keep(replace(edited, path="shared/records/2030-01-08/renamed.jsonl"))

        told = computer.tell()

        # The renamed copy is a new path in the store, yet the same file of the same series.
        assert [each["path"] for each in told[NoticeKind.RECORD_FILE_REJECTED]] == [_path(1)]


def test_a_rejected_file_in_its_place_is_named_once_and_a_misplaced_copy_leaves_the_gap(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        computer.keep(_file(1), _file(3), _file(5))
        computer.keep(_file(2, FileState.REJECTED, EDITED))
        copy = _file(4, FileState.REJECTED, OTHER_FOLDER)
        computer.keep(replace(copy, path=_path(4, "coordinators")))

        told = computer.tell()

        # File 2 lies in its place, so its rejection alone names it. The copy of file 4 lies in
        # another folder, so the shared folder still lacks file 4 (UC-10 E13.1, E14.1, E22.1).
        assert [each["number"] for each in told[NoticeKind.RECORD_FILE_REJECTED]] == [2]
        assert [each["number"] for each in told[NoticeKind.MISPLACED_FILE]] == [4]
        assert [each["number"] for each in told[NoticeKind.RECORD_FILE_MISSING]] == [4]


def test_a_renamed_file_is_a_name_mismatch_with_its_path_and_first_line(tmp_path: Path) -> None:
    with _computer_of(tmp_path) as computer:
        renamed = "shared/records/2030-01-07/renamed.jsonl"
        computer.keep(replace(_file(1), path=renamed))

        told = computer.tell()

        assert told == {
            NoticeKind.FILE_NAME_MISMATCH: [
                {"path": renamed, "computer_key": IKER, "folder": "shared", "number": 1}
            ]
        }


def test_two_new_names_of_one_file_give_the_first_name_whichever_this_computer_accepted(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        first, second = (f"shared/records/2030-01-07/renamed-{letter}.jsonl" for letter in "ab")
        computer.keep(
            replace(_file(1), path=second), replace(_file(1, FileState.REPEATED), path=first)
        )

        told = computer.tell()

        # A computer that read the other name first accepted that one, and still names this one,
        # so the notice reads the same on every computer (D-370).
        assert told == {
            NoticeKind.FILE_NAME_MISMATCH: [
                {"path": first, "computer_key": IKER, "folder": "shared", "number": 1}
            ]
        }


def test_a_repeated_copy_and_a_waiting_file_are_no_findings(tmp_path: Path) -> None:
    with _computer_of(tmp_path) as computer:
        computer.keep(
            _file(1),
            replace(_file(1, FileState.REPEATED, "repeated"), path=_path(1, day="2030-01-08")),
            _file(2, FileState.WAITING_FOR_STAMPS, "waits for stamps"),
            _file(3, FileState.WAITING_FOR_KEY, "waits for its key"),
        )

        told = computer.tell()

        assert not told


def test_an_annotators_computer_tells_no_one_of_the_files(tmp_path: Path) -> None:
    with _computer_of(tmp_path, Role.ANNOTATOR) as computer:
        computer.keep(_file(1, FileState.REJECTED, EDITED), _file(3))

        told = computer.tell()

        # The findings concern the coordinators only (UC-10 E13.1, E14.1).
        assert not told


_FATES: Final = ("counted", "renamed", "edited", "misplaced", "repeated", "unread")


def _row(number: int, fate: str, day: str) -> ReceivedFile:
    # Each row lies on a day of its own, so no two rows share a path, and two rows may still
    # name one place of the series, as an original and its copy do.
    counted = replace(_file(number), path=_path(number, day=day))
    rejected = replace(counted, state=FileState.REJECTED, arrived_at=None)
    rows = {
        "counted": counted,
        "renamed": replace(counted, path=f"shared/records/{day}/renamed-{number}.jsonl"),
        "edited": replace(rejected, reason=EDITED),
        "misplaced": replace(rejected, reason=OTHER_FOLDER, path=_path(number, "other", day)),
        "repeated": replace(counted, state=FileState.REPEATED, reason="repeated"),
        "unread": replace(rejected, key=None, folder=None, number=None, reason="unreadable"),
    }
    return rows[fate]


@st.composite
def _rows(draw: st.DrawFn) -> list[ReceivedFile]:
    """Draw the rows of one computer: up to eight files over five places of one series."""
    fates = draw(st.lists(st.tuples(st.integers(1, 5), st.sampled_from(_FATES)), max_size=8))
    return [_row(number, fate, f"day-{day}") for day, (number, fate) in enumerate(fates)]


def _listed(own: OwnFile) -> set[tuple[str, str, str | None]]:
    rows = own.connection.execute("SELECT id, kind, text FROM notice").fetchall()
    return {
        (str(notice), str(kind), None if text is None else str(text)) for notice, kind, text in rows
    }


def _told_after(
    folder: Path, rows: Sequence[ReceivedFile], readings: int
) -> tuple[int, set[tuple[str, str, str | None]]]:
    """Keep the rows in the given order, read them, and give the findings and the notices."""
    clock = FakeClock()
    with open_own_file(folder) as own, open_shell_file(folder) as shell:
        make_coordinator(own, PERSON)
        for row in rows:
            ExchangeStore(own).note_file(row)
        notices = ShellStoreNotices(shell, clock)
        for _ in range(readings):
            FileFindings(own, clock=clock, notices=notices).tell(PERSON)
        found = {(each.kind, each.occasion) for each in findings_in(own, clock.now())}
        return len(found), _listed(shell)


@settings(max_examples=25, deadline=None)  # Each example opens four SQLite files.
@given(rows=_rows(), shuffle=st.randoms(use_true_random=False), readings=st.integers(1, 4))
def test_reading_the_same_findings_in_any_order_any_number_of_times_lists_each_notice_once(
    rows: list[ReceivedFile], shuffle: random.Random, readings: int
) -> None:
    shuffled = list(rows)
    shuffle.shuffle(shuffled)

    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        findings, listed = _told_after(Path(first), shuffled, readings)
        _, listed_once = _told_after(Path(second), rows, 1)

    # One notice for each kind and file, whatever the order of the rows and the readings: a
    # second exchange or a replay adds nothing (C52 of D-1079).
    assert len(listed) == findings
    assert listed == listed_once
