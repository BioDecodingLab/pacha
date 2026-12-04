"""The contract binding of synchronise: one computer sends, another receives, over a fake store.

Each clause gets a world of its own with two or three computers that share one cloud store, two
notaries and one clock (D-583). P1 holds for the person who opened PACHA, since the view of the
people that would read it is not filled yet, and P2 holds because the world has its store. The
exception X1 restores a computer from a backup: it keeps its key and loses the memory of the
file that it sent (UC-10 E12). For Q4, a founder sends an answer and a record of a type that no
operation writes, and a second computer, which runs the arrival check of acts, refuses that record
as unreadable (UC-10 E23, D-370). For Q5, a founder whose exchange uploads media, wired as the core
wires it, holds a finished card of two photos; once they are up, the card's CardUpload record
waits in the outbox for the next record file (UC-10 V3.2).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import (
    RefusedActReason,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import CardId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.file_parts import last_line_of, record_lines_of
from pacha.synchronisation.records import CardUploadBody, read_body
from pacha.synchronisation.stamps import decode_stamp
from tests.contracts.operations.contract import Call, Clause
from tests.support.exchange_world import PERSON, SHARED, Computer, World, world_in
from tests.support.founded_upload import FoundedUploader, founded_uploader
from tests.support.media_upload import FakeMediaFiles, InlineApart, medium_file
from tests.support.membership import found, grant, person_of, put
from tests.support.synchronisation import FakeCloudStore

_RECORDS: Final = 2
_CARD: Final = CardId(uuid.UUID(int=10))


class SynchroniseWorld:
    """A world with a sender and a reader, read before and after the call."""

    def __init__(self, world: World) -> None:
        """Keep the world and add the two computers that every clause uses.

        Args:
            world: The world that the binding opened.
        """
        self.world = world
        self.sender: Computer = world.computer("sender")
        self.reader: Computer = world.computer("reader")
        self.caller: Computer = self.sender
        self.sent: list[Record] = []
        self.store = world.store
        self.uploader: FoundedUploader[FakeCloudStore] | None = None

    def arrange(self, clause: Clause) -> Call:
        """Build the state of one clause and return the call to make.

        Args:
            clause: The clause to arrange.

        Returns:
            The service of the computer that makes the call, with its arguments.
        """
        trigger = SynchronisationTrigger.REQUEST
        if clause.identifier == "Q5":
            uploader = self._founder_with_a_finished_card()
            return Call(
                uploader.service,
                {
                    "member": uploader.person(),
                    "trigger": trigger,
                    "scope": SynchronisationScope.RECORDS_AND_MEDIA,
                },
            )
        if clause.identifier == "X1":
            self.caller = self._restored_from_a_backup()
        elif clause.identifier == "Q4":
            self._send_a_record_of_no_known_type()
            self.world.advance()
            self.caller = self.reader
        else:
            self.sent = self.sender.append(_RECORDS)
        return Call(
            self.caller.service,
            {
                "member": PERSON,
                "trigger": trigger,
                "scope": SynchronisationScope.RECORDS_AND_MEDIA,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 and P2 in the arranged state."""
        return {
            "P1": call.arguments["member"] == self._member(),
            "P2": isinstance(
                self.world.cloud if self.uploader is None else self.uploader.store, FakeCloudStore
            ),
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q5 after the call."""
        del call  # The call's arguments say nothing that the stored files do not.
        return (
            result is None
            and {
                "Q1": self._one_file_with_the_sent_records,
                "Q2": self._the_file_carries_two_stamps,
                "Q3": self._the_outbox_is_empty,
                "Q4": self._the_refused_record_stays_marked,
                "Q5": self._the_card_s_record_waits_for_the_next_file,
            }[clause.identifier]()
        )

    def snapshot(self) -> bytes:
        """Digest every computer's file, outbox and local files, and the store's files."""
        return self.world.digest()

    def _restored_from_a_backup(self) -> Computer:
        self.sender.append()
        self.sender.synchronise()
        restored = self.world.computer("restored", signer=self.sender.signer)
        restored.append()
        return restored

    def _send_a_record_of_no_known_type(self) -> None:
        # The computers made before this clause count every act, so the founder and the
        # receiver are new computers of a world that runs the arrival check of acts.
        self.world.acts = MembershipCheck()
        founder = self.world.computer("founder", author=person_of("founder"))
        self.reader = self.world.computer("receiver", author=person_of("receiver"))
        found(founder)
        grant(founder, founder.author, Role.ANNOTATOR, self.world.clock.now())
        founder.synchronise()
        # A request sends at most once a minute (D-589).
        self.world.advance()
        self.sent = [*founder.append(), put(founder, "InventedType", {"value": 1})]
        founder.synchronise()

    def _member(self) -> PersonId:
        return PERSON if self.uploader is None else self.uploader.person()

    def _founder_with_a_finished_card(self) -> FoundedUploader[FakeCloudStore]:
        media = FakeMediaFiles()
        for number in (1, 2):
            content = f"invented photo {number}".encode()
            path = f"CAM03_R1/DCIM/0515{number:04}.JPG"
            media.add(medium_file(_CARD, path, content), content)
        folder = self.world.root / "uploader"
        folder.mkdir(parents=True)
        self.uploader = self.world.stack.enter_context(
            founded_uploader(folder, media, InlineApart(), FakeCloudStore())
        )
        return self.uploader

    def _the_card_s_record_waits_for_the_next_file(self) -> bool:
        if self.uploader is None:
            return False
        written = [
            (record.author, read_body(CardUploadBody, record).card)
            for record in self.uploader.card_uploads()
        ]
        return written == [(self._member(), _CARD)]

    def _one_file_with_the_sent_records(self) -> bool:
        ((_, content),) = self.store.files.items()
        sent = {record.identifier for record in self.sent}
        return (
            len(record_lines_of(content)) == len(sent)
            and {arrival.record.identifier for arrival in self.sender.arrived()} == sent
        )

    def _the_file_carries_two_stamps(self) -> bool:
        ((_, content),) = self.store.files.items()
        stamps = [decode_stamp(text) for text in last_line_of(content).stamps]
        arrival = {arrival.key.stamp for arrival in self.sender.arrived()}
        return len({stamp.notary for stamp in stamps}) == 2 and arrival == {
            max(stamp.stamped_at for stamp in stamps)
        }

    def _the_outbox_is_empty(self) -> bool:
        return self.sender.outbox.records_for(SHARED) == []

    def _the_refused_record_stays_marked(self) -> bool:
        verdicts = {arrival.record.identifier: arrival.record for arrival in self.reader.arrived()}
        answer, unknown = (verdicts[record.identifier] for record in self.sent)
        refused = self.reader.own.connection.execute(
            "SELECT record, reason FROM refused_act"
        ).fetchall()
        return (
            unknown.verdict is Verdict.NOT_COUNTED
            and bool(unknown.reason)
            and refused == [(str(unknown.identifier), RefusedActReason.UNREADABLE.value)]
            and answer.verdict is Verdict.COUNTS
        )


@contextmanager
def open_world(folder: Path) -> Iterator[SynchroniseWorld]:
    """Open a world in the folder."""
    with world_in(folder) as world:
        yield SynchroniseWorld(world)
