"""The restricted folders of UC-44: who reads them, and PACHA's own lock on their copies (D-880).

The world's exchange moves the shared folder alone, so a When step lands the restricted folders
with ``copy_restricted_folders``. A Then step then reads the laptop's files with
``check_own_lock``.
"""

import sqlite3
import uuid
from collections.abc import Mapping, Sequence
from contextlib import closing
from typing import Final

import pytest

from pacha.local_api.data_folder_lock import kept_key
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.files import FILE_SUFFIX, Module
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.views import OwnerFile, PeopleView
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS, ThisComputersKey
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.records import RecordMaker
from pacha.synchronisation.restricted_fields import OBSERVATION_FIELD
from pacha.synchronisation.role_folders import RoleFolders
from tests.scenario_bindings.synchronisation.uc_44_world import CELIA, ROOT, SignUpWorld
from tests.support.founding import FoundingWorld
from tests.support.key_registrations import keep_arrived_in_file
from tests.support.moved_answers import FieldRows
from tests.support.plain_copies import contents_in_the_clear
from tests.support.synchronisation import FakeOrganisationFolders

RESTRICTED_TEXTS: Final[Mapping[FolderKind, str]] = {
    FolderKind.COORDINATORS_FOLDER: "Quebrada del Nido Viejo",
    FolderKind.THIRD_FOLDER: "Nido con dos huevos bajo el puente",
}
"""A text that only one restricted folder carries: a station's place, which coordinators alone read
(D-874), and the value of a restricted field (D-955). Both are invented."""


class _FieldVersion(FrozenModel):
    """The keys of a field's version that Synchronisation reads, as Annotation writes them."""

    field: ObservationFieldId
    version: int
    readers: FieldReaders


def open_a_field_to_experts(world: SignUpWorld) -> None:
    """Save Celia's act that opens a restricted field to experts and specialists (UC-43 V5.1).

    The organisation has its third folder only once such an act exists (D-955). This world runs no
    Annotation, so the function makes the record that ``restrict_observation_field`` would make.
    """
    office = world.office
    act = RecordMaker(office.clock, world.celia_key).make(
        OBSERVATION_FIELD,
        _FieldVersion(
            field=ObservationFieldId(uuid.uuid4()),
            # The first version created the field, before anyone restricted it.
            version=2,
            readers=FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS,
        ),
        author=world.people[CELIA],
    )
    office.outbox.append(act)
    office.bus.hand_on_waiting([act])


def folders_read_on(laptop: FoundingWorld) -> Sequence[SharedFolder]:
    """List the folders that a computer's exchange copies, by the roles of its person.

    The running core gives its exchange this same plan (``local_api/running.py``), while the
    world's exchange moves the shared folder alone. ``FieldRows`` stands in for Annotation's view
    and counts Celia's act.
    """
    people = PeopleView(OwnerFile.of(laptop.folder, Module.SYNCHRONISATION), laptop.clock)
    computer = ThisComputersKey(laptop.own, laptop.secrets)
    kept = FakeOrganisationFolders(WholeFolder(ROOT))
    return RoleFolders(kept, laptop.own, FieldRows(), people, computer).readable()


class _RestrictedBody(FrozenModel):
    """The one key of a restricted record that the scenarios read."""

    text: str


def copy_restricted_folders(world: SignUpWorld, laptop: FoundingWorld) -> None:
    """Keep one record of each restricted folder that the person's role opens on her laptop.

    Args:
        world: The world, whose coordinator made the records.
        laptop: The laptop, which knows its person's role.
    """
    maker = RecordMaker(world.office.clock, world.celia_key)
    opened = folders_read_on(laptop)
    for kind, text in RESTRICTED_TEXTS.items():
        if ORGANISATION_FOLDERS[kind] in opened:
            body = _RestrictedBody(text=text)
            record = maker.make(f"Restricted{kind}", body, author=world.people[CELIA])
            keep_arrived_in_file(laptop.own, record, world.celia_key)


def check_own_lock(laptop: FoundingWorld, *read: FolderKind) -> None:
    """Check that a laptop keeps its restricted copies and that no file opens without the key.

    Args:
        laptop: The laptop.
        read: The restricted folders that the laptop copied.

    Raises:
        AssertionError: When the key store holds no key, a file opens without it, a text of a
            folder lies in the clear, or the laptop holds no copy of a folder.
    """
    assert kept_key(laptop.folder, laptop.secrets) is not None
    databases = list(laptop.folder.glob(f"*{FILE_SUFFIX}"))
    assert databases
    for path in databases:
        with closing(sqlite3.connect(path)) as plain, pytest.raises(sqlite3.DatabaseError):
            plain.execute("SELECT name FROM sqlite_schema").fetchall()
    on_disk = [path.read_bytes() for path in laptop.folder.rglob("*") if path.is_file()]
    with_key = contents_in_the_clear(laptop.folder).values()
    for folder in read:
        text = RESTRICTED_TEXTS[folder].encode()
        # The copy exists, so the search of the raw bytes below cannot pass for want of the text.
        assert any(text in content for content in with_key)
        assert not any(text in content for content in on_disk)
