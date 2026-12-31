"""Unit tests of the backups that may still hold a person's files (UC-36 Update, Delete, D-958).

The first tests read when her two files were erased, and the others which backup places a run has
not cleaned since. Each test arranges the notes of erasure in Synchronisation's file and the
places in Media's, and reads them through the kernel's read-only views (D-1038, D-1057).
"""

import datetime as dt
import json
import uuid
from typing import Final

import pytest

from pacha.shared_kernel.backup_holdings import holdings_text
from pacha.shared_kernel.dtos import BackupHeld
from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BackupPlaceId, PersonId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.views import BackupView, DeploymentView, PeopleView
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles

_SHE: Final = PersonId(uuid.UUID(int=91))
_ANOTHER: Final = PersonId(uuid.UUID(int=92))
_ERASED_AT: Final = dt.datetime(2030, 10, 22, 9, 30, tzinfo=dt.UTC)
_AN_HOUR: Final = dt.timedelta(hours=1)
_NAMES: Final = FolderKind.SHARED_FOLDER
_CONTACT: Final = FolderKind.COORDINATORS_FOLDER


def _note(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of a note.
    files: ModuleFiles,
    folder: FolderKind,
    arrived_at: dt.datetime,
    *,
    person: PersonId = _SHE,
    verdict: Verdict = Verdict.COUNTS,
    record_type: str = "PersonFileErasure",
) -> None:
    """Keep the note that erases one of a person's files, as the arrival check left it."""
    note = {
        "type": record_type,
        "body": json.dumps({"person": str(person), "folder": folder.value}),
        "verdict": verdict,
        "arrived_at": arrived_at,
    }
    files.arrange(Module.SYNCHRONISATION, "record", note)


def _people(files: ModuleFiles) -> PeopleView:
    return PeopleView(files.owner_file(Module.SYNCHRONISATION), FakeClock())


def test_her_files_are_erased_once_the_note_of_the_second_arrives(
    module_files: ModuleFiles,
) -> None:
    _note(module_files, _NAMES, _ERASED_AT - _AN_HOUR)
    _note(module_files, _CONTACT, _ERASED_AT)

    assert _people(module_files).person_files_erased_at(_SHE) == _ERASED_AT


def test_a_second_note_of_one_file_moves_no_erasure(module_files: ModuleFiles) -> None:
    for arrived_at in (_ERASED_AT + _AN_HOUR, _ERASED_AT, _ERASED_AT + 2 * _AN_HOUR):
        _note(module_files, _NAMES, arrived_at)
        _note(module_files, _CONTACT, arrived_at)

    assert _people(module_files).person_files_erased_at(_SHE) == _ERASED_AT


def test_a_person_without_a_note_keeps_her_files(module_files: ModuleFiles) -> None:
    for folder in (_NAMES, _CONTACT):
        _note(module_files, folder, _ERASED_AT, person=_ANOTHER)

    assert _people(module_files).person_files_erased_at(_SHE) is None


def test_a_record_of_another_type_erases_no_file(module_files: ModuleFiles) -> None:
    for folder in (_NAMES, _CONTACT):
        _note(module_files, folder, _ERASED_AT, record_type="AccessNote")

    assert _people(module_files).person_files_erased_at(_SHE) is None


def test_two_notes_of_one_file_leave_the_other_file(module_files: ModuleFiles) -> None:
    for arrived_at in (_ERASED_AT, _ERASED_AT + _AN_HOUR):
        _note(module_files, _NAMES, arrived_at)

    assert _people(module_files).person_files_erased_at(_SHE) is None


@pytest.mark.parametrize("verdict", [each for each in Verdict if each is not Verdict.COUNTS])
def test_a_note_that_does_not_count_erases_no_file(
    module_files: ModuleFiles, verdict: Verdict
) -> None:
    _note(module_files, _NAMES, _ERASED_AT)
    _note(module_files, _CONTACT, _ERASED_AT, verdict=verdict)

    assert _people(module_files).person_files_erased_at(_SHE) is None


def _erase(files: ModuleFiles) -> None:
    _note(files, _NAMES, _ERASED_AT - _AN_HOUR)
    _note(files, _CONTACT, _ERASED_AT)


def _place(
    files: ModuleFiles, name: str, last_run_at: dt.datetime | None, *, lost: bool = False
) -> BackupPlaceId:
    row = {"name": name, "last_run_at": last_run_at, "lost": lost}
    return BackupPlaceId(uuid.UUID(files.arrange(Module.MEDIA, "backup_place", row)[0]))


def _numbered_place(files: ModuleFiles, name: str, number: int, last_run_at: dt.datetime) -> None:
    """Add a place whose number gives its identifier, so a test sets the order of both."""
    row = {"id": uuid.UUID(int=number), "name": name, "last_run_at": last_run_at}
    files.arrange(Module.MEDIA, "backup_place", row)


def _copy(  # pylint: disable=too-many-arguments  # One keyword per fact of a copy.
    files: ModuleFiles,
    place: BackupPlaceId,
    code: str,
    *,
    counts: bool = True,
    state: FileState = FileState.AVAILABLE,
) -> None:
    """Keep the copy of one medium of a new deployment on a place."""
    [deployment] = files.arrange(Module.FIELD_REGISTER, "deployment", {"code": code})
    [medium] = files.arrange(Module.MEDIA, "media", {"file_state": state})
    files.arrange(Module.MEDIA, "card_medium", {"id": medium, "deployment": deployment})
    copy = {"media": medium, "backup_place": place, "counts_as_verified": counts}
    files.arrange(Module.MEDIA, "verified_copy", copy)


def _holding(files: ModuleFiles) -> list[BackupHeld]:
    view = BackupView(
        files.owner_file(Module.MEDIA),
        _people(files),
        DeploymentView(files.owner_file(Module.FIELD_REGISTER)),
    )
    return view.holding_person_files(_SHE)


@pytest.fixture(name="files")
def _files(module_files: ModuleFiles) -> ModuleFiles:
    # A core that runs has made every file, also the ones without a row.
    for module in (Module.MEDIA, Module.SYNCHRONISATION, Module.FIELD_REGISTER):
        module_files.create(module)
    return module_files


def test_a_place_holds_her_files_until_a_run_ends_at_or_after_their_erasure(
    files: ModuleFiles,
) -> None:
    _erase(files)
    _place(files, "before", _ERASED_AT - dt.timedelta(microseconds=1))
    _place(files, "at the instant", _ERASED_AT)
    _place(files, "after", _ERASED_AT + _AN_HOUR)

    assert [held.place for held in _holding(files)] == ["before"]


def test_every_place_that_a_run_reached_holds_the_files_of_a_person_who_keeps_them(
    files: ModuleFiles,
) -> None:
    _place(files, "COPIA-B7", _ERASED_AT + _AN_HOUR)
    _place(files, "COPIA-C1", None)

    assert [held.place for held in _holding(files)] == ["COPIA-B7"]


def test_the_places_come_by_name_and_two_of_one_name_by_identifier(files: ModuleFiles) -> None:
    # Neither the last runs nor the identifiers follow the order of the names, and the two places of
    # one name share their last run, so only the identifier tells them apart.
    _numbered_place(files, "COPIA-B7", 1, _ERASED_AT)
    _numbered_place(files, "COPIA-A4", 3, _ERASED_AT + _AN_HOUR)
    _numbered_place(files, "COPIA-A4", 2, _ERASED_AT + _AN_HOUR)
    _numbered_place(files, "COPIA-C1", 4, _ERASED_AT + 2 * _AN_HOUR)

    assert [(held.place, held.backup.int) for held in _holding(files)] == [
        ("COPIA-A4", 2),
        ("COPIA-A4", 3),
        ("COPIA-B7", 1),
        ("COPIA-C1", 4),
    ]


def test_a_listed_place_shows_the_deployments_with_a_copy_that_counts_and_its_last_run(
    files: ModuleFiles,
) -> None:
    place = _place(files, "COPIA-A4", _ERASED_AT - _AN_HOUR)
    other = _place(files, "COPIA-B7", _ERASED_AT - _AN_HOUR)
    for code in ("LOM07", "LOM03"):
        _copy(files, place, code)
    _copy(files, place, "LOM11", counts=False)
    _copy(files, place, "LOM12", state=FileState.ERASED)
    _copy(files, other, "LOM13")

    assert _holding(files) == [
        BackupHeld(
            backup=place, place="COPIA-A4", holds="LOM03, LOM07", backed_up_on=_ERASED_AT.date()
        ),
        BackupHeld(backup=other, place="COPIA-B7", holds="LOM13", backed_up_on=_ERASED_AT.date()),
    ]


def test_a_lost_place_stays_listed_with_nothing_held(files: ModuleFiles) -> None:
    place = _place(files, "COPIA-A4", _ERASED_AT, lost=True)
    _copy(files, place, "LOM07")

    assert [(held.place, held.holds) for held in _holding(files)] == [("COPIA-A4", "")]


def test_what_a_place_holds_is_its_deployments_in_order_without_repeats() -> None:
    assert holdings_text(["LOM07", "LOM03", "LOM07"]) == "LOM03, LOM07"
    assert not holdings_text([])
