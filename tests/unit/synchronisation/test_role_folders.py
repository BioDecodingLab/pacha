"""The folders that a computer reads follow its person's roles in force (D-354, D-955)."""

import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FolderKind, Role, StorageKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.synchronisation import role_folders
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS
from pacha.synchronisation.folder_paths import FolderPaths, LoneFolders, WholeFolder
from pacha.synchronisation.ports import TimeSourceError
from pacha.synchronisation.role_folders import RoleFolders
from pacha.synchronisation.tables import open_own_file

ROOT = "PACHA · Ridge"
KEY = ComputerKeyId("k" * 64)
OLGA = PersonId(uuid.UUID("0b8f6c1e-0000-4000-8000-000000000001"))
FOLDERS = ORGANISATION_FOLDERS
WHOLE = WholeFolder(ROOT)


@dataclass
class _Kept:
    paths: FolderPaths | None = WHOLE

    def last(self) -> FolderPaths | None:
        return self.paths

    def keep(
        self, paths: FolderPaths, storage: StorageKind, founder_key: bytes | None = None
    ) -> None:
        del storage, founder_key  # The plan reads the paths alone.
        self.paths = paths

    def forget(self) -> None:
        self.paths = None


@dataclass
class _People:
    roles: set[Role] = field(default_factory=set)
    person: PersonId | None = OLGA
    no_time: bool = False

    def person_of(self, key: ComputerKeyId) -> PersonId | None:
        return self.person if key == KEY else None

    def roles_in_force(self, person: PersonId) -> set[Role]:
        if self.no_time:
            message = "no source of the time answers"
            raise TimeSourceError(message)
        return self.roles if person == OLGA else set()


class _Fields:
    def version_counts(self, version: object) -> bool:
        del version
        return True


@pytest.fixture
def own(tmp_path: Path) -> Iterator[OwnFile]:
    with open_own_file(tmp_path) as opened:
        yield opened


@pytest.fixture
def third_held(monkeypatch: pytest.MonkeyPatch) -> None:
    def held(*_: object) -> Mapping[FolderKind, SharedFolder]:
        return FOLDERS

    monkeypatch.setattr(role_folders, "folders_held", held)


def _plan(own: OwnFile, people: _People, kept: _Kept | None = None) -> RoleFolders:
    class _Computer:
        def key(self) -> ComputerKeyId | None:
            return KEY

    return RoleFolders(kept or _Kept(), own, _Fields(), people, _Computer())


@pytest.mark.usefixtures("third_held")
@pytest.mark.parametrize(
    ("roles", "read"),
    [
        (set(), [FolderKind.SHARED_FOLDER]),
        ({Role.ANNOTATOR}, [FolderKind.SHARED_FOLDER]),
        ({Role.EXPERT}, [FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER]),
        ({Role.SPECIALIST}, [FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER]),
        (
            {Role.COORDINATOR},
            [FolderKind.SHARED_FOLDER, FolderKind.COORDINATORS_FOLDER, FolderKind.THIRD_FOLDER],
        ),
    ],
)
def test_each_role_reads_its_folders_and_every_member_the_shared_one(
    own: OwnFile, roles: set[Role], read: list[FolderKind]
) -> None:
    plan = _plan(own, _People(roles=roles))

    assert list(plan.readable()) == [FOLDERS[kind] for kind in read]


@pytest.mark.usefixtures("third_held")
@pytest.mark.parametrize(
    ("paths", "reached"),
    [
        (LoneFolders("d/1"), [FolderKind.SHARED_FOLDER]),
        (LoneFolders("d/1", third="d/3"), [FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER]),
        (LoneFolders("d/1", "d/2", "d/3"), list(FolderKind)),
    ],
    ids=["shared alone", "shared and third", "all three"],
)
def test_a_role_opens_only_the_lone_folders_that_the_computer_reaches(
    own: OwnFile, paths: LoneFolders, reached: list[FolderKind]
) -> None:
    plan = _plan(own, _People(roles={Role.COORDINATOR}), _Kept(paths))

    assert plan.readable() == plan.written() == tuple(FOLDERS[kind] for kind in reached)


def test_an_expert_reads_no_third_folder_before_the_store_holds_it(own: OwnFile) -> None:
    plan = _plan(own, _People(roles={Role.EXPERT, Role.COORDINATOR}))

    assert list(plan.readable()) == [
        FOLDERS[FolderKind.SHARED_FOLDER],
        FOLDERS[FolderKind.COORDINATORS_FOLDER],
    ]


@pytest.mark.usefixtures("third_held")
def test_a_computer_whose_person_is_not_yet_known_reads_the_shared_folder(own: OwnFile) -> None:
    plan = _plan(own, _People(roles={Role.COORDINATOR}, person=None))

    assert list(plan.readable()) == [FOLDERS[FolderKind.SHARED_FOLDER]]


@pytest.mark.usefixtures("third_held")
def test_without_a_time_the_computer_reads_the_shared_folder_alone(own: OwnFile) -> None:
    plan = _plan(own, _People(roles={Role.COORDINATOR}, no_time=True))

    assert list(plan.readable()) == [FOLDERS[FolderKind.SHARED_FOLDER]]


def test_a_computer_of_no_organisation_reads_and_writes_nothing(own: OwnFile) -> None:
    plan = _plan(own, _People(roles={Role.COORDINATOR}), _Kept(None))

    assert (plan.readable(), plan.written()) == ((), ())


@pytest.mark.usefixtures("third_held")
def test_a_coordinator_writes_every_folder_that_she_reads(own: OwnFile) -> None:
    plan = _plan(own, _People(roles={Role.COORDINATOR}))

    # A copy of a restricted answer waits for the folder of the field's readers, so a computer
    # that wrote the shared folder alone would never send it (UC-43 V7.4).
    assert list(plan.written()) == [
        FOLDERS[FolderKind.SHARED_FOLDER],
        FOLDERS[FolderKind.COORDINATORS_FOLDER],
        FOLDERS[FolderKind.THIRD_FOLDER],
    ]
