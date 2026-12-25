"""A cancel that lands after a record file took an import's records and before the file's upload.

Two computers keep their own SQLite files and buses. On a thread of its own, the office's
exchange writes the import's first records into a real record file, and the coordinator cancels
the import before the upload ends. Threading events order the two; no test sleeps (D-1119). The
discarded card must name every record that the file carries, since the other computer receives
them from the file (UC-14 V15.2, E16.1).
"""

import threading
import uuid
from pathlib import Path
from typing import Final

from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.records import Record, decode_record
from pacha.synchronisation.file_parts import record_lines_of
from tests.support.bus import arrival
from tests.support.media_exchange import TwoComputers
from tests.support.media_world import FIRST_PHOTO, SHARED_FOLDER, MediaWorld, RealOutbox, burst
from tests.support.records import signer_for_test

CARD: Final = "/cards/CAM05_R3"
ORGANISATION: Final = OrganisationId(uuid.UUID("1f3e5d7c-9b2a-4c6e-8d0f-a1b2c3d4e5f6"))
# A bound on each wait, so a broken order fails the test instead of hanging the run.
PATIENCE: Final = 30.0


class HeldExchange:
    """The office's exchange on a thread of its own: it writes a file, then waits to upload it.

    The upload waits for the test's event, so the cancel lands between the file and the upload,
    as it may when the exchange's thread runs beside the import (UC-10, UC-14 V15).
    """

    def __init__(self, outbox: RealOutbox, path: Path) -> None:
        """Prepare the exchange over the office's real outbox.

        Args:
            outbox: The office's outbox.
            path: Where the record file goes.
        """
        self._outbox = outbox
        self._path = path
        self.written = threading.Event()
        self.may_upload = threading.Event()
        self.errors: list[BaseException] = []
        self._thread = threading.Thread(target=self._run)

    def start(self) -> None:
        """Start the exchange and return once its record file is whole on disk."""
        self._thread.start()
        assert self.written.wait(PATIENCE), "the exchange wrote no file"

    def finish(self) -> list[Record]:
        """Let the upload end, and wait for the exchange's thread.

        Returns:
            The records that the file carried, which left the office's outbox.
        """
        self.may_upload.set()
        self._thread.join(PATIENCE)
        assert not self._thread.is_alive(), "the exchange never ended"
        assert not self.errors
        return [decode_record(line) for line in record_lines_of(read_locked(self._path))]

    def _run(self) -> None:
        try:
            # Synchronise 5 and 6: list the folder's waiting records, then write exactly those.
            outbox = self._outbox.outbox
            listed = outbox.records_for(SHARED_FOLDER)
            outbox.write_file(SHARED_FOLDER, listed, ORGANISATION, signer_for_test(), self._path)
            self.written.set()
            assert self.may_upload.wait(PATIENCE), "the upload never went ahead"
            # Synchronise 10: the file reached the cloud store, so its records leave the outbox.
            outbox.remove(listed)
        except Exception as error:  # noqa: BLE001  # pylint: disable=broad-exception-caught  # The test reports every failure of the thread.
            self.errors.append(error)
            self.written.set()


def arrive(computers: TwoComputers, records: list[Record]) -> None:
    """Hand the records of one uploaded file to both computers, with a later notary stamp.

    Args:
        computers: The two computers.
        records: The records that the file carries.
    """
    computers.minute += 1
    arrived = [arrival(record, computers.minute) for record in records]
    for world in (computers.office, computers.laptop):
        world.outbox.waiting.history.land(*arrived)
        world.outbox.bus.catch_up()


def discarded_cards(world: MediaWorld) -> list[Record]:
    """List the discarded cards that a computer appended."""
    return [record for record in world.outbox.appended if record.type == "DiscardedCard"]


def test_a_cancel_between_a_file_and_its_upload_names_every_record_that_the_file_carries(
    tmp_path: Path,
) -> None:
    # Arrange: eight photos of one burst. Once the office has recorded the card and three files,
    # its exchange writes them into a record file, and the upload waits.
    with TwoComputers.open(tmp_path, real_outbox=True) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, [10] * 7))
        office, laptop = computers.office, computers.laptop
        assert isinstance(office.outbox, RealOutbox)
        outgoing = tmp_path / "office" / "outgoing"
        outgoing.mkdir()
        exchange = HeldExchange(office.outbox, outgoing / "1.jsonl")
        computers.after_appends(office, 4, exchange.start)
        # Act: the coordinator cancels at the sixth copy, then the upload ends and the files
        # reach both computers, the discarded card's last.
        office.cancel_import_at(6)
        office.import_card(CARD)
        carried = exchange.finish()
        arrive(computers, carried)
        received = len(laptop.card_media())
        computers.synchronise(office)
        # Assert: the discarded card names exactly the records that the file carried.
        [discarded] = discarded_cards(office)
        assert discarded.body["records"] == [str(record.identifier) for record in carried]
        assert [record.type for record in carried] == ["Card", *["CardMedium"] * 3]
        # The laptop recorded the file's three media, then dropped them with the card, and the
        # office removed every copy.
        assert received == 3
        for world in (office, laptop):
            assert (world.media(), world.card_media(), world.cards()) == ([], [], [])
        assert not office.store.copies
        assert office.outbox.outbox.records_for(SHARED_FOLDER) == []
