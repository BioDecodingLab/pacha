"""Unit tests of the view that tells whose computer a key signs for, and who lost her access.

Each test arranges Synchronisation's rows in its own data folder, as the module writes them, and
reads them through the kernel's read-only view (D-1038, D-1057). Media serves an assignment on
its holder's computers (UC-07 main.4). Media erases its copy, and Synchronisation saves the unsent
answers, once the one rule of lost access holds (D-769, D-929). Annotation reads a key's person
through the people view, which asks this view (UC-05 V4.1). Every person and key is invented.
"""

import uuid
from typing import Final

import pytest

from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.shared_kernel.enumerations import PersonStatus
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.views import ComputerView, PeopleView
from tests.support.module_files import ModuleFiles

NORA = PersonId(uuid.UUID(int=8201))
OSCAR = PersonId(uuid.UUID(int=8202))
NORA_S_KEY = ComputerKeyId("1" * 64)
REVOKED_KEY = ComputerKeyId("2" * 64)
UNREGISTERED_KEY = ComputerKeyId("3" * 64)
ACTIVE: Final = PersonStatus.ACTIVE
INACTIVE: Final = PersonStatus.INACTIVE


def _view(files: ModuleFiles) -> ComputerView:
    files.arrange(
        Module.SYNCHRONISATION,
        "computer_key",
        {"person": NORA, "computer": uuid.uuid4(), "computer_key": NORA_S_KEY, "revoked": False},
        {"person": OSCAR, "computer": uuid.uuid4(), "computer_key": REVOKED_KEY, "revoked": True},
    )
    files.arrange(Module.SYNCHRONISATION, "person_removal", {"id": OSCAR})
    return ComputerView(files.owner_file(Module.SYNCHRONISATION))


def test_a_registered_key_names_its_person_even_once_revoked(module_files: ModuleFiles) -> None:
    view = _view(module_files)

    assert view.person_of(NORA_S_KEY) == NORA
    assert view.person_of(REVOKED_KEY) == OSCAR


def test_a_key_whose_registration_has_not_arrived_names_nobody(
    module_files: ModuleFiles,
) -> None:
    assert _view(module_files).person_of(UNREGISTERED_KEY) is None


def test_the_people_view_names_a_keys_person_without_reading_the_time(
    module_files: ModuleFiles,
) -> None:
    _view(module_files)
    # A clock that refuses proves that the answer never dates anything, since Annotation asks it
    # before it writes PACHA's hand-back at a time limit (UC-05 V4.1).
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), NoTrustedTime())

    assert people.person_of(NORA_S_KEY) == NORA
    assert people.person_of(UNREGISTERED_KEY) is None


@pytest.mark.parametrize(
    ("key", "statuses", "expected"),
    [
        # Oscar's removal arrived and dropped his row, so no status is left to read.
        (REVOKED_KEY, {NORA: ACTIVE}, True),
        # A coordinator set Nora inactive, which ends her access as a removal does.
        (NORA_S_KEY, {NORA: INACTIVE}, True),
        # An active person keeps her access, whatever happened to Oscar.
        (NORA_S_KEY, {NORA: ACTIVE}, False),
        # Her key's registration arrived before any record of hers, so nothing says she left.
        (NORA_S_KEY, {}, False),
        # A key whose registration has not arrived names nobody who lost her access.
        (UNREGISTERED_KEY, {NORA: INACTIVE}, False),
    ],
)
def test_a_person_loses_her_access_once_she_is_deleted_or_inactive(
    module_files: ModuleFiles,
    key: ComputerKeyId,
    statuses: dict[PersonId, PersonStatus],
    *,
    expected: bool,
) -> None:
    rows = [{"id": person, "status": status} for person, status in statuses.items()]
    module_files.arrange(Module.SYNCHRONISATION, "person", *rows)

    assert _view(module_files).has_lost_access(key) is expected


@pytest.mark.parametrize("key", [NORA_S_KEY, UNREGISTERED_KEY])
def test_a_kept_refusal_of_the_shared_folder_takes_her_access_whatever_her_status(
    module_files: ModuleFiles, key: ComputerKeyId
) -> None:
    # The refusal withdraws the folder that would bring her inactive status, so the computer may
    # still hold her as active (D-769).
    module_files.arrange(Module.SYNCHRONISATION, "person", {"id": NORA, "status": ACTIVE})
    module_files.arrange(
        Module.SYNCHRONISATION, "folder_refusal", {"id": 1, "refused_at": "2030-01-07T09:30:00Z"}
    )

    assert _view(module_files).has_lost_access(key)
