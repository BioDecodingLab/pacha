"""A person set inactive loses her laptop's copy of the media at its next start, over real files.

A coordinator's computer and the laptop of Iris, a member, write their acts into signed record
files, and the Rust check accepts each file. At its next start, a computer replays the files into
Synchronisation's own SQLite file, and Media reads that file through ComputerView, opened
read-only (D-1038, C52 of D-1079). Once the coordinator sets Iris inactive, her laptop erases
every held file, and the coordinator's computer keeps its copy. A role granted to her again
before that start makes her active, so her laptop keeps its files (D-769, UC-36 main-update.2,
V3, V10). Every person, card and file is invented.
"""

import contextlib
import dataclasses
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.media.local_copy import LocalCopy
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId, PersonId
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.records import Record, decode_record
from pacha.shared_kernel.views import ComputerView, OwnerFile
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting, arrival
from tests.support.founding import SHARED, FoundingWorld
from tests.support.media_world import MediaWorld, burst, local
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    add_person,
    founded_world,
    grant_of,
    joining_world,
    key_of,
    no_changes,
    organisation_of,
    sign_up_request,
)
from tests.support.record_check import FileVerdict, check_file

CARD = "/cards/CAM12_R3"


@dataclasses.dataclass
class Organisation:
    """The coordinator's computer, Iris's laptop, and the record files that both have sent.

    Attributes:
        office: The coordinator's computer, which acts on Iris.
        coordinator: The founder, who is the one coordinator.
        iris: The member whom the coordinator recorded and who signed up on her laptop.
        keys: The key of the coordinator's computer and the key of Iris's laptop, by person.
        files: The records of each signed file, in the order the files reached the shared folder.
        folder: The test's folder, which holds the record files.
    """

    office: FoundingWorld
    coordinator: PersonId
    iris: PersonId
    keys: dict[PersonId, ComputerKeyId]
    files: list[list[Record]]
    folder: Path

    def send(self, computer: FoundingWorld, author: PersonId) -> None:
        """Write what waits on a computer into its next signed file, as synchronise does."""
        waiting = computer.outbox.records_for(SHARED)
        key = key_of(computer, author)
        path = self.folder / f"file-{len(self.files) + 1}.jsonl"
        signer = computer.secrets.signer_of(key.computer_key)
        written = computer.outbox.write_file(
            SHARED, waiting, organisation_of(computer), signer, path
        )
        assert written is not None
        content = read_locked(path)
        assert check_file(content, key.public_key).verdict is FileVerdict.ACCEPTED
        # The file holds a first line, one line per record and a signed last line.
        self.files.append([decode_record(line) for line in content.splitlines()[1:-1]])
        # Once the file reaches the cloud store, its records leave the outbox (synchronise 10).
        computer.outbox.remove(waiting)

    def change_iris(self, **changes: object) -> None:
        """Let the coordinator change Iris, then send the act's records in a file of its own."""
        fields = {**no_changes(), **changes}
        self.office.service.update_person(
            self.coordinator, self.iris, PersonChanges.model_validate(fields)
        )
        self.send(self.office, self.coordinator)


@pytest.fixture
def organisation(tmp_path: Path) -> Iterator[Organisation]:
    for name in ("office", "laptop"):
        (tmp_path / name).mkdir()
    with founded_world(tmp_path / "office") as (office, coordinator):
        iris = add_person(office, coordinator, IRIS)
        with joining_world(tmp_path / "laptop", office) as laptop:
            laptop.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(laptop)))
            keys = {
                coordinator: key_of(office, coordinator).computer_key,
                iris: key_of(laptop, iris).computer_key,
            }
            result = Organisation(office, coordinator, iris, keys, [], tmp_path)
            result.send(office, coordinator)
            result.send(laptop, iris)
            yield result


def _started(folder: Path, files: list[list[Record]]) -> ComputerView:
    """Start a computer: replay every record file into its own file, and read it as Media does.

    Every computer that replays the same files reaches the same rows, so only its key tells
    whose copy it holds (C52 of D-1079).
    """
    folder.mkdir()
    history = History()
    with open_own_file(folder) as own:
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        records = [record for file in files for record in file]
        history.land(*(arrival(record, minute) for minute, record in enumerate(records)))
        bus.catch_up()
    return ComputerView(OwnerFile.of(folder, Module.SYNCHRONISATION))


@contextlib.contextmanager
def _media_of(
    folder: Path, key: ComputerKeyId, computers: ComputerView
) -> Iterator[tuple[LocalCopy, MediaWorld]]:
    """Open a computer's Media with an imported card, its own key and Synchronisation's view."""
    with MediaWorld.open(folder) as world:
        world.source.add_card(CARD, burst(local(2025, 11, 2, 6, 0), [4, 4, 40, 4]))
        world.import_card(CARD)
        ports = dataclasses.replace(world.ports, key=key, computers=computers)
        yield LocalCopy(world.own, ports), world


def _held(world: MediaWorld) -> list[MediaId]:
    """List the card's media that the local store holds."""
    media = [MediaId(uuid.UUID(row.id)) for row in world.card_media()]
    return [medium for medium in media if world.ports.store.holds(medium)]


def test_a_laptop_erases_its_copy_once_its_person_is_set_inactive_and_another_keeps_its_own(
    organisation: Organisation, tmp_path: Path
) -> None:
    organisation.change_iris(status=PersonStatus.INACTIVE)
    laptop = _started(tmp_path / "laptop-start", organisation.files)
    desk = _started(tmp_path / "desk-start", organisation.files)
    iris_key = organisation.keys[organisation.iris]
    coordinator_key = organisation.keys[organisation.coordinator]

    with (
        _media_of(tmp_path / "laptop-media", iris_key, laptop) as (her_copy, her_world),
        _media_of(tmp_path / "desk-media", coordinator_key, desk) as (desk_copy, desk_world),
    ):
        held = _held(her_world)
        kept = _held(desk_world)
        assert held
        assert kept

        assert her_copy.erase_if_access_lost() == len(held)
        assert desk_copy.erase_if_access_lost() == 0

        assert _held(her_world) == []
        assert _held(desk_world) == kept


def test_a_person_made_active_again_before_her_laptop_starts_keeps_its_copy(
    organisation: Organisation, tmp_path: Path
) -> None:
    organisation.change_iris(status=PersonStatus.INACTIVE)
    # A role granted to her again makes her active (UC-36 V3, Q10 of update_person).
    organisation.change_iris(roles_to_grant=(grant_of(Role.ML_PRACTITIONER),))
    laptop = _started(tmp_path / "laptop-start", organisation.files)
    iris_key = organisation.keys[organisation.iris]

    with _media_of(tmp_path / "laptop-media", iris_key, laptop) as (her_copy, her_world):
        held = _held(her_world)

        assert her_copy.erase_if_access_lost() == 0

        assert held
        assert _held(her_world) == held
        assert not laptop.has_lost_access(iris_key)
