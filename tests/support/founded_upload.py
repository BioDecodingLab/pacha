"""A founder's computer whose exchange uploads its finished cards, wired as the core wires it.

``founded_uploader`` founds an organisation on a computer of the test's folder and gives its
service of Synchronisation over ``FoundedExchange``, so an exchange that carries media starts the
upload of each finished card and writes the card's ``CardUpload`` record once its files are up
(D-574, UC-10 V3.2). Every card, photo and folder is invented.
"""

# pylint: disable=duplicate-code  # The founder is wired as in test_founding_join_code_exchange.py.

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.work import WorkApart
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.adapters.organisation_folder import KeptOrganisationFolder
from pacha.synchronisation.clock_rule import ClockErrorCheck
from pacha.synchronisation.domain import LocalSettings
from pacha.synchronisation.exchange_sources import (
    ExchangeParts,
    ExchangeServices,
    FolderList,
    FoundedExchange,
)
from pacha.synchronisation.exchange_store import ArrivalHistory
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.media_upload import UploadParts
from pacha.synchronisation.records import CARD_UPLOAD
from pacha.synchronisation.room_ports import StoreRoom
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.waiting_keys import SignUpsToConfirm
from pacha.synchronisation.waiting_records import ThisComputersWaiting
from tests.support.clock import FakeClock
from tests.support.exchange_world import (
    SHARED,
    FakeStampChecker,
    RecordingWork,
    World,
    world_in,
)
from tests.support.founding import (
    DETAILS,
    PLACE,
    FakeActivity,
    FakeLateWork,
    FakeOpenAssignments,
    NoChangedFields,
    access,
)
from tests.support.media_upload import FakeMediaFiles, StoreHashes, note_cards
from tests.support.moved_answers import FieldRows
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.storage_console import NETWORK_FOLDER, ConsoleScript, ScriptedStorage
from tests.support.synchronisation import (
    FakeCloudStore,
    FakeDiskLock,
    FakeInterfaceLocale,
    FakeOrganisationFolders,
)

_ROOT: Final = "Shared drive/PACHA · Ridge Trust"
"""The kept path of the invented organisation's folder, without which no media go up (D-227)."""


@dataclass(frozen=True)
class FoundedUploader[S: FakeCloudStore]:  # pylint: disable=too-many-instance-attributes  # A test reaches each part.
    """The founder's computer: its file, its service, its store, its list of work and its outbox.

    Attributes:
        own: Its Synchronisation file.
        kept: Its kept folder, which a test forgets as an update that rebuilds the file does.
        service: Its service of Synchronisation, whose exchange uploads media.
        store: The cloud store, which the test gave.
        work: Its list of background work.
        outbox: Its outbox.
        world: The world whose clock and notaries the computer uses.
        clock: The trusted clock, which a test advances to the next Monday.
        hashes: The storage's hashes, which a test makes wrong for a path.
        bus: The event bus, to which a test may subscribe another module.
        secrets: The keys that the computer keeps.
    """

    own: OwnFile
    kept: FakeOrganisationFolders
    service: Synchronisation
    store: S
    work: RecordingWork
    outbox: RecordOutbox
    world: World
    clock: FakeClock
    hashes: StoreHashes
    bus: RecordBus
    secrets: FakeComputerKeyStore

    def person(self) -> PersonId:
        """Give the founder, the one person of the organisation."""
        (row,) = self.own.connection.execute('SELECT "id" FROM "person"').fetchall()
        return PersonId(uuid.UUID(row[0]))

    def exchanges(self) -> int:
        """Count the exchanges that the computer ran."""
        (row,) = self.own.connection.execute("SELECT COUNT(*) FROM exchange_log").fetchall()
        return int(row[0])

    def card_uploads(self) -> list[Record]:
        """List the ``CardUpload`` records that wait in the outbox, in the order written."""
        return [record for record in self.outbox.records_for(SHARED) if record.type == CARD_UPLOAD]


@contextmanager
def founded_uploader[S: FakeCloudStore](  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # A test sets the room or the clock's check by keyword.
    folder: Path,
    media: FakeMediaFiles,
    apart: WorkApart,
    store: S,
    *,
    room: StoreRoom | None = None,
    clock_error: ClockErrorCheck | None = None,
    on_drive: bool = False,
    shared_copy_of: Callable[[bytes], bytes | None] = lambda _content: None,
) -> Iterator[FoundedUploader[S]]:
    """Found an organisation on a computer whose exchange uploads the fake's finished cards.

    Args:
        folder: The test's own folder.
        media: Media's view of the finished cards; each of its cards is noted as changed.
        apart: Where the files go up.
        store: The cloud store, which also computes the storage's hashes.
        room: The reading of the store's room (D-891); None for a store that gives none, whose
            writes alone tell that it is full.
        clock_error: The check of the computer's clock, with which the founder, a coordinator,
            witnesses the files that wait for their stamps (D-908); None witnesses none.
        on_drive: Whether the founder picks a network drive, on which she confirms each sign-up
            that waits (UC-44 E2.4); a storage with accounts otherwise.
        shared_copy_of: Makes the copy without tags of a photo with GPS; None for no copy.

    Yields:
        The founder's computer, once its founding is saved.
    """
    secrets = FakeComputerKeyStore()
    folders = FolderList((SHARED,))
    work = RecordingWork()
    hashes = StoreHashes(store)
    kept = FakeOrganisationFolders(WholeFolder(_ROOT))
    with (
        world_in(folder / "world", store) as world,
        open_own_file(folder) as own,
        RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED)) as outbox,
    ):
        sign_ups = SignUpsToConfirm(own, outbox, world.clock, FakeStampChecker())
        waiting = ThisComputersWaiting(own, outbox, folders, sign_ups)
        bus = RecordBus(ArrivalHistory(own), waiting)
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        # Media's records of the card's files would note the card, as in the composed core.
        note_cards(own, media)
        services = ExchangeServices(
            cloud=store,
            folders=folders,
            notary=NotaryList(world.notaries, world.stopwatch),
            stamps=FakeStampChecker(),
            # The founder's computer knows the keys of the world's computers, as their
            # countersignatures would make them trusted (D-954), so a test can send it their
            # files. The world holds no computer until a test adds one.
            extra_keys=world.registry,
            time=world.clock,
            hashes=hashes,
            kept=kept,
            room=room,
            clock_error=clock_error,
        )
        parts = ExchangeParts(
            own,
            outbox,
            bus,
            work,
            world.clock,
            secrets,
            services,
            folder / "outgoing",
            FieldRows(),
            UploadParts(media=media, shared_copy_of=shared_copy_of, apart=apart),
        )
        service = Synchronisation(
            own,
            Collaborators(
                storage=ScriptedStorage(
                    FakeCloudStore(), ConsoleScript(), kept=KeptOrganisationFolder(own)
                ),
                secrets=secrets,
                clock=world.clock,
                settings=LocalSettings(FakeInterfaceLocale("en_US")),
                outbox=outbox,
                bus=bus,
                assignments=FakeOpenAssignments(),
                disk_lock=FakeDiskLock(),
                exchange=FoundedExchange(parts),
                activity=FakeActivity(),
                waiting=ThisComputersWaiting(own, outbox, folders),
                annotation=FakeLateWork(),
                people_read=SeenVersions.following(bus),
                fields=NoChangedFields(),
            ),
        )
        place = NETWORK_FOLDER.place if on_drive else PLACE
        service.found_organisation(access(with_client=not on_drive), place, DETAILS)
        yield FoundedUploader(
            own, kept, service, store, work, outbox, world, world.clock, hashes, bus, secrets
        )
