"""Two computers that import one card at once, each with its own data folder, sharing records.

Each computer is a MediaWorld over its own SQLite files and its own bus. A synchronise sends a
computer's waiting records in one record file, which then arrives on both computers with a later
notary stamp, and each bus hands the records on in arrival order (D-1056, D-1091). The exchange
therefore needs no cloud store. A test interleaves the two imports through the hooks of the
store and the outbox, since each import is one call that copies the files one after another.
"""

import contextlib
import dataclasses
import uuid
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Final

from pacha.media.domain import Sequence
from pacha.shared_kernel.dtos import MediaSelection
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import CardId, ComputerKeyId, MediaId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Fingerprint
from tests.support.bus import arrival
from tests.support.media_world import MediaWorld

LAPTOP_KEY: Final = ComputerKeyId("c" * 64)
"""The key of the field laptop; the office computer keeps KEY, the default of MediaWorld.open."""


@dataclasses.dataclass
class TwoComputers:
    """The office computer and the field laptop of one coordinator, as UC-14 E16 tells them.

    Attributes:
        office: The computer that starts the import first.
        laptop: The computer that imports the same card a minute later.
        minute: The minute of the last record file's notary stamp, after the clock's start.
    """

    office: MediaWorld
    laptop: MediaWorld
    minute: int = 0

    @classmethod
    @contextlib.contextmanager
    def open(cls, folder: Path, *, real_outbox: bool = False) -> Iterator["TwoComputers"]:
        """Open both computers, each in a data folder of its own, and close them at the end.

        Args:
            folder: A folder of the test's own.
            real_outbox: Whether each computer keeps its records in the kernel's real outbox.

        Yields:
            The two computers.
        """
        with (
            MediaWorld.open(folder / "office", real_outbox=real_outbox) as office,
            MediaWorld.open(folder / "laptop", real_outbox=real_outbox, key=LAPTOP_KEY) as laptop,
        ):
            yield cls(office, laptop)

    def add_card(self, card_folder: str, files: Mapping[str, bytes]) -> None:
        """Give both computers the same card folder, byte for byte.

        Args:
            card_folder: The card folder's path.
            files: The bytes of each file, by its path inside the card folder.
        """
        for world in (self.office, self.laptop):
            world.source.add_card(card_folder, files)

    def synchronise(self, sender: MediaWorld) -> list[Record]:
        """Send a computer's waiting records, which then arrive on both computers.

        Args:
            sender: The computer whose records leave in one record file.

        Returns:
            The records sent.
        """
        sent = sender.outbox.send(len(sender.outbox.waiting.made))
        self.minute += 1
        arrived = [arrival(record, self.minute) for record in sent]
        for world in (self.office, self.laptop):
            world.outbox.waiting.history.land(*arrived)
            world.outbox.bus.catch_up()
        return sent

    @staticmethod
    def after_appends(world: MediaWorld, count: int, act: Callable[[], object]) -> None:
        """Run an act once, right after a computer has appended a number of records in all.

        Args:
            world: The computer whose outbox the act follows.
            count: The number of records appended when the act runs, the card's included.
            act: What happens on either computer at that moment.
        """
        append = world.outbox.append
        done = False

        def then_act(*records: Record) -> None:
            nonlocal done
            append(*records)
            if not done and len(world.outbox.appended) >= count:
                done = True
                act()

        # The service holds the outbox object, so the act follows each append it makes.
        setattr(world.outbox, "append", then_act)  # noqa: B010  # mypy refuses to assign a method.

    def import_at_once(self, card_folder: str, office_files: int, *, shared: bool = True) -> None:
        """Import one card on both computers, the laptop starting while the office copies.

        The office records some files, then stalls on its next copy while the laptop imports the
        card whole; the office then goes on. With ``shared``, the office's records reach the
        laptop once the laptop has recorded its card, so the laptop meets them (UC-14 E16.1).

        Args:
            card_folder: The card folder's path.
            office_files: How many files the office records before the laptop starts.
            shared: Whether a synchronise of the office reaches the laptop before its copies.
        """
        started: list[bool] = []

        def laptop_imports(copied: int) -> None:
            if copied != office_files + 1:
                return
            started.append(True)
            if shared:
                self.after_appends(self.laptop, 1, lambda: self.synchronise(self.office))
            self.laptop.import_card(card_folder)
            self.synchronise(self.laptop)

        self.office.store.after_copy = laptop_imports
        self.office.import_card(card_folder)
        self.office.store.after_copy = None
        if not started:
            # The office recorded the whole card before the laptop started.
            self.synchronise(self.office)
            self.laptop.import_card(card_folder)
        self.synchronise(self.office)
        self.synchronise(self.laptop)

    def cancel_office_while_laptop_copies(
        self, card_folder: str, sent: int, cancelled_at: int, discard_reaches_laptop_at: int
    ) -> None:
        """Cancel the office's import while the laptop copies the same card (UC-14 E16.1, V15).

        The laptop records its card, and the office then copies the card: a synchronise sends
        the office's card and first files, which the laptop meets, and the coordinator cancels
        the office's import later. The office's discarded card reaches the laptop while the
        laptop still copies.

        Args:
            card_folder: The card folder's path.
            sent: How many files the office records before its records leave.
            cancelled_at: The office's copy at which the coordinator cancels.
            discard_reaches_laptop_at: The number of records that the laptop has appended when
                the office's discarded card reaches it.
        """

        def office_imports() -> None:
            self.after_appends(self.office, 1 + sent, lambda: self.synchronise(self.office))
            self.office.cancel_import_at(cancelled_at)
            self.office.import_card(card_folder)
            self.office.store.after_copy = None

        self.after_appends(self.laptop, 1, office_imports)
        self.after_appends(
            self.laptop, discard_reaches_laptop_at, lambda: self.synchronise(self.office)
        )
        self.laptop.import_card(card_folder)
        self.synchronise(self.laptop)
        self.synchronise(self.office)


def change_photo(
    world: MediaWorld, file_name: str, state: FileState, reason: str | None = None
) -> None:
    """Give one photo's file a state as the coordinator, a minute after the computer's last act.

    Args:
        world: The computer that signs the act.
        file_name: The name of the photo's card file.
        state: The state that the file takes.
        reason: Her reason; a restore from «Papelera» takes none.
    """
    world.shell.later()
    medium = MediaId(uuid.UUID(world.media_by_name()[file_name].id))
    selection = MediaSelection(media=frozenset({medium}), card=None, deployment=None)
    world.service.change_file_state(world.coordinator, selection, state, reason)


def fingerprints_recorded(records: list[Record]) -> list[str]:
    """List the fingerprint of each file that a computer recorded, in the order of its records.

    A file's first record names the sequence that the medium would open; the grouping's records
    of a medium that joins another sequence are no recording of the file and stay out.

    Args:
        records: Records that one computer appended.

    Returns:
        The fingerprints, a file recorded twice appearing twice.
    """
    return [
        str(record.body["fingerprint"])
        for record in records
        if record.type == "CardMedium"
        and record.body["sequence"]
        == str(
            Sequence.id_of(
                CardId(uuid.UUID(str(record.body["card"]))),
                Fingerprint(str(record.body["fingerprint"])),
            )
        )
    ]
