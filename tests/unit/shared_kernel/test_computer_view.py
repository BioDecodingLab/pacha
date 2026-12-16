"""Unit tests of the view that tells Media whose computer a key signs for, and who lost access.

Each test arranges Synchronisation's rows in its own data folder, as its subscriber writes them,
and reads them through the kernel's read-only view (D-1038, D-1057). Media serves an assignment
on its holder's computers and erases the copy of a person deleted or set inactive there (UC-07
main.4, D-769). Annotation reads a key's person through the people view, which asks this view
(UC-05 V4.1). Every person and key is invented.
"""

import uuid

from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.shared_kernel.enumerations import PersonStatus
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.views import ComputerView, PeopleView
from tests.support.module_files import ModuleFiles

NORA = PersonId(uuid.UUID(int=8201))
OSCAR = PersonId(uuid.UUID(int=8202))
PIA = PersonId(uuid.UUID(int=8203))
NORA_S_KEY = ComputerKeyId("1" * 64)
REVOKED_KEY = ComputerKeyId("2" * 64)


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
    assert _view(module_files).person_of(ComputerKeyId("3" * 64)) is None


def test_the_people_view_names_a_keys_person_without_reading_the_time(
    module_files: ModuleFiles,
) -> None:
    _view(module_files)
    # A clock that refuses proves that the answer never dates anything, since Annotation asks it
    # before it writes PACHA's hand-back at a time limit (UC-05 V4.1).
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), NoTrustedTime())

    assert people.person_of(NORA_S_KEY) == NORA
    assert people.person_of(ComputerKeyId("3" * 64)) is None


def test_only_a_person_whose_removal_arrived_is_removed(module_files: ModuleFiles) -> None:
    view = _view(module_files)

    assert view.is_removed(OSCAR)
    assert not view.is_removed(NORA)


def test_a_person_s_status_reads_as_her_row_holds_it(module_files: ModuleFiles) -> None:
    module_files.arrange(
        Module.SYNCHRONISATION,
        "person",
        {"id": NORA, "status": PersonStatus.ACTIVE},
        {"id": PIA, "status": PersonStatus.INACTIVE},
    )

    view = _view(module_files)

    assert view.status_of(NORA) is PersonStatus.ACTIVE
    assert view.status_of(PIA) is PersonStatus.INACTIVE


def test_a_person_without_a_row_has_no_status(module_files: ModuleFiles) -> None:
    # Oscar's removal dropped his row, and nobody's record named the third person yet.
    view = _view(module_files)

    assert view.status_of(OSCAR) is None
    assert view.status_of(PersonId(uuid.UUID(int=8204))) is None
