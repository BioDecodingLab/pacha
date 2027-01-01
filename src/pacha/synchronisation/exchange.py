"""One exchange with the cloud store, in the six steps of D-583.

The steps run in this order, each said in plain words on screen: pack, send, look at the cloud,
download and check, apply, tell. ``Outgoing`` does the first two and ``Incoming`` the next
three, and this class runs them, refuses to send from a restored backup (UC-10 E12), lists the
exchange as background work that nobody can cancel (D-1059) and keeps one row in the exchange
log. After receiving, it uploads again each held file that the store lost or altered (``repairs``,
D-267). A computer whose outbox holds records of another key receives before it sends and drops
those that the store already holds (UC-10 E12.3). The schedule that decides when an exchange runs
lives apart in ``schedule`` (C15 of D-1066).

Before any step, the exchange reads what the storage said about the shared folder
(``shared_folder_watch``). The local API asks the storage on a thread apart and hands the answer
over (``asked_ahead``); an exchange that got none asks for itself. The answer decides what follows:

- A storage that denies the folder has withdrawn this person's access, so the exchange logs the
  refusal and ends there (D-769).
- A storage that does not answer ends the exchange as ``unreachable`` before it lists, sends or
  removes anything, since each further call would hold the window for minutes (UC-10 E1).
- After any other answer the steps run. A shared folder that is missing ends nothing, since the
  repair uploads its files again.

A failure of the cloud store after that answer stops the exchange halfway, without an error for the
caller (UC-10 E2), and the log keeps its outcome. The records still wait in the outbox, and the next
exchange sends them whole (D-590, D-591). A store that refuses the computer or is full ends the
exchange in the same way. A power cut or an error of the database ends the exchange before it can
log its end. The exchange therefore writes its row before it receives a file, as stopped, and again
at its end.

``RoomWatch`` reads the store's room before the exchange sends and keeps the state that the local
API's enforcement point reads (D-594). ``StoreSilence`` keeps whether the store answered, which the
point reads too (CE-4). Next, the exchange makes the third folder when this computer signed the
first act that admits experts and specialists to a field (``restricted_fields``, D-955). The
exchange then writes the answer copies that a change of a field's readers asks for, and sends them
before an act that takes readers away (``answer_moves``, UC-10 V7). A store that refuses the third
folder holds back only the acts that admit experts and specialists, each with the later records of
its field. A restriction on its way holds back the answers that its signer gave under it, and a
second send of the same exchange takes them along once the restriction arrived (QA-2). While the
store counts as full, the exchange packs only the records of the reserve. While only the reserve is
left, the exchange sends only the files that hold an act of the reserve, and the other files stay
local, so their answers wait in the outbox (D-891). An exchange that ends while only the reserve is
left logs the outcome ``full`` (UC-10 E3.1).

Once the records apply, a coordinator's computer removes each misplaced copy that the arrival check
found and sends the removal at once, as an urgent act (UC-10 E22.1, D-970). At its end,
``FileFindings`` tells a coordinator of each record file that failed the arrival check (UC-10 E13 to
E16, E21, E22), and ``WaitingKeyNotices`` of each new computer key that waits for a countersignature
(UC-10 E12.3, UC-44 V4.1). ``PersonFileReading`` then reads the person files that changed, since no
record carries a full name or a contact (D-770). On a coordinator's computer, ``KeyCheck`` then
countersigns or refuses each new computer key that waits, and the answers go up at once (UC-10 V6).
``AccessCheck`` follows: it reads who can open each folder, removes what the rule removes and alerts
every coordinator (UC-10 E10). While this computer may lack a contact, the access check removes no
account that it cannot name, because that account may be a coordinator's. A coordinator's computer
also witnesses each received file that waits for its stamps while no notary answers, and tells its
coordinator of the files still without their two stamps a day after it first saw them
(``witnesses``, UC-10 E11, D-908). Last, a coordinator's computer hears of each weekly bundle that
no longer matches its record (``bundles``, UC-10 E25). The service then packs every past week not
yet bundled, once ``packs_for`` allows it (UC-10 V4, D-596).
"""

import datetime as dt
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Final

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import RecordFileRef
from pacha.shared_kernel.enumerations import (
    FolderKind,
    StoreWrites,
    SynchronisationScope,
    SynchronisationTrigger,
    TaskKind,
)
from pacha.shared_kernel.identifiers import PersonId, RecordId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.values import SentFile
from pacha.shared_kernel.work import BackgroundWork, TaskProgress
from pacha.synchronisation.access_check import AccessCheck
from pacha.synchronisation.answer_moves import AnswerMover
from pacha.synchronisation.arrival_check import FormatReaders
from pacha.synchronisation.blankings import Blankings
from pacha.synchronisation.bundles import Bundling
from pacha.synchronisation.clock_rule import ClockReminder
from pacha.synchronisation.coordinator_days import CoordinatorDays
from pacha.synchronisation.erased_person_files import ErasedPersonFiles
from pacha.synchronisation.errors import KeyFilesNotRemembered
from pacha.synchronisation.exchange_parts import FolderPlan, SignerSource, ThisComputer
from pacha.synchronisation.exchange_store import (
    ExchangeEntry,
    ExchangeOutcome,
    ExchangeStore,
    FileState,
)
from pacha.synchronisation.file_findings import FileFindings
from pacha.synchronisation.file_parts import HalfSentFileError, sent_file_of
from pacha.synchronisation.incoming import Incoming, Received
from pacha.synchronisation.key_check import CheckedKeys, KeyCheck
from pacha.synchronisation.listings import RecordListing, WholeListings
from pacha.synchronisation.misplaced_copies import CopyRemoval
from pacha.synchronisation.outgoing import Outgoing, Sent
from pacha.synchronisation.person_files import PersonFileReading
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
)
from pacha.synchronisation.repairs import StoreRepair
from pacha.synchronisation.restricted_fields import ThirdFolderMaker
from pacha.synchronisation.room_watch import RoomWatch
from pacha.synchronisation.schedule import ExchangePolicy
from pacha.synchronisation.shared_folder_watch import (
    FolderListed,
    FolderRefused,
    NoAnswer,
    NoWordOnAccess,
    SharedFolderWatch,
)
from pacha.synchronisation.store_silence import StoreSilence, is_silence
from pacha.synchronisation.unsent_acts import UnsentActs
from pacha.synchronisation.waiting_keys import (
    RefusedKeyNotices,
    SignUpsToConfirm,
    WaitingKeyNotices,
)
from pacha.synchronisation.witnesses import Witnessing

_KEY_PREFIX = 16
_LOG: Final = logging.getLogger(__name__)


@dataclass
class _Tally:  # pylint: disable=too-many-instance-attributes  # One field per count of the exchange.
    """What an exchange did so far, which a failure halfway leaves as it stood.

    ``held_back`` names the records that the last send left in the outbox (``AnswerMover``), and
    ``blanked`` counts the records that lost their body before the modules ran (``Blankings``).
    ``removals`` counts the removal records that the repair signed and that the exchange still has
    to send (``StoreRepair``). ``silent`` tells whether the store stopped answering
    (``StoreSilence``). ``knows_every_contact`` is what the reading of the person files found, and
    ``keys`` what the check of the new computer keys gave, which the notices of the new keys and the
    access check read (``KeyCheck``).
    """

    sent_files: int = 0
    sent_records: int = 0
    received: Received = field(default_factory=Received)
    held_back: frozenset[RecordId] = frozenset()
    blanked: int = 0
    removals: int = 0
    silent: bool = False
    knows_every_contact: bool = False
    keys: CheckedKeys = field(default_factory=CheckedKeys)

    def add(self, sent: Sent) -> None:
        """Count the record files that reached the store, with their records."""
        self.sent_files += sent.files
        self.sent_records += sent.records


class Exchange:  # pylint: disable=too-many-instance-attributes  # The exchange shares each service with its two halves.
    """Runs one exchange for this computer: send what waits, receive and apply what arrived."""

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # The exchange runs each of these services, none twice.
        self,
        *,
        computer: ThisComputer,
        store: ExchangeStore,
        outgoing: Outgoing,
        incoming: Incoming,
        outbox: RecordOutbox,
        cloud: CloudStore,
        folders: FolderPlan,
        signers: SignerSource,
        readers: FormatReaders,
        bus: RecordBus,
        work: BackgroundWork,
        clock: TrustedClock,
        silence: StoreSilence,
        shared: SharedFolderWatch,
        policy: ExchangePolicy | None = None,
        room: RoomWatch | None = None,
        findings: FileFindings | None = None,
        new_keys: WaitingKeyNotices | None = None,
        copies: CopyRemoval | None = None,
        bundles: Bundling | None = None,
        access: AccessCheck | None = None,
        witnessing: Witnessing | None = None,
        third: ThirdFolderMaker | None = None,
        listing: RecordListing | None = None,
        mover: AnswerMover | None = None,
        blankings: Blankings | None = None,
        reminder: ClockReminder | None = None,
        days: CoordinatorDays | None = None,
        erased: ErasedPersonFiles | None = None,
        people: PersonFileReading | None = None,
        sign_ups: SignUpsToConfirm | None = None,
        keys: KeyCheck | None = None,
        refusals: RefusedKeyNotices | None = None,
    ) -> None:
        """Set the exchange over its two halves and the services it shares with them.

        Args:
            computer: Who this computer is.
            store: The exchange's rows.
            outgoing: The sending half.
            incoming: The receiving half.
            outbox: The records that wait to be sent.
            cloud: The cloud store's files.
            folders: The folders this computer writes.
            signers: The secure store that gives this computer's signer, whose public key tells
                the files that this computer signed (UC-10 E12).
            readers: The readers of the record file, one for each format that this version of
                PACHA reads, the same that the receiving half judges with (D-1093).
            bus: The event bus, which hands the arrived records to the modules (D-1056).
            work: The list of background work, kept by the Desktop shell (D-1059).
            clock: The trusted clock (D-371).
            silence: Where the exchange keeps whether the store answered it (CE-4).
            shared: The storage's answer about the shared folder, which decides whether the steps
                run (D-769, UC-10 E1).
            policy: The intervals of the exchange; the intervals of D-583 when None.
            room: The watch over the store's room; None sends every record and keeps no state.
            findings: The notices of the files that failed the arrival check; None tells no one.
            new_keys: The notices of the new computer keys that wait for a countersignature; None
                tells no one (UC-10 E12.3).
            copies: The removal of the misplaced copies; None removes none.
            bundles: The weekly bundles of a coordinator's computer; None packs none.
            access: The access check of the organisation's folders; None checks none.
            witnessing: The witness of the files that wait for their stamps; None witnesses
                none (D-908).
            third: The making of the third folder; None makes none.
            listing: The listing of the record files, which the receiving half shares, so both
                ask only for the changes since the last listing (UC-10 main.2); None lists each
                folder whole.
            mover: The copies of a field's earlier answers, which follow a change of its
                readers; None copies none (UC-43 V7.4).
            blankings: The acts that take a record's body, which the receiving half shares; None
                blanks nothing (UC-10 V7, V8, D-953).
            reminder: The check of the time before the exchange and the reminder of a clock that
                is off after it (UC-10 E19.2); None checks no time here and reminds nobody.
            days: The daily sign of life of the coordinators' computers; None signs no day and
                tells of no silence (UC-10 E28).
            erased: The removal of erased person files; None removes none (UC-36 E7).
            people: The reading of the person files, which gives each member's full name and
                contact; None reads none (D-770).
            sign_ups: The sign-ups that a coordinator confirms on a network drive; None lets no
                module drop one (D-1114).
            keys: The check of the new computer keys; None answers none (UC-10 V6).
            refusals: The notices of the refused computer keys; None tells no one (UC-10 E15).
        """
        self._computer = computer
        self._store = store
        self._outgoing = outgoing
        self._incoming = incoming
        self._outbox = outbox
        self._cloud = cloud
        self._folders = folders
        self._signers = signers
        self._readers = readers
        self._bus = bus
        self._work = work
        self._clock = clock
        self._silence = silence
        self._policy = ExchangePolicy() if policy is None else policy
        self._room = room
        self._findings = findings
        self._new_keys = new_keys
        self._blankings = blankings
        self._repair = StoreRepair(
            store=store,
            cloud=cloud,
            folders=folders,
            clock=clock,
            blankings=blankings,
            copies=copies,
        )
        self._unsent = UnsentActs(outbox=outbox, outgoing=outgoing, bus=bus)
        self._copies = copies
        self._bundles = bundles
        self._access = access
        self._witnessing = witnessing
        self._third = third
        self._listing = WholeListings(cloud) if listing is None else listing
        self._mover = mover
        self._reminder = reminder
        self._shared = shared
        self._days = days
        self._erased = erased
        self._people = people
        self._sign_ups = sign_ups
        self._keys = keys
        self._refusals = refusals

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Run one exchange.

        Media travel apart from the records, so the scope changes nothing in the six steps; the
        log keeps it for the task that uploads media (UC-10 V3).

        Args:
            member: The person whose act started the exchange, who sees it in her list of work.
            trigger: What started the exchange.
            scope: Whether the exchange carries media too, or the records only.

        Raises:
            KeyFilesNotRemembered: When the cloud store holds a record file of this computer's key
                that this computer does not remember sending. Nothing is sent, received or
                logged (UC-10 E12).
        """
        if self._reminder is not None:
            # The check comes first, so the exchange logs its start by the checked time (D-371).
            self._reminder.check()
        begun = ExchangeEntry.begun(self._computer.key, self._clock.now(), trigger, scope)
        # A kept refusal carries its time, so the answer is read after the check of the time.
        match self._shared.read_answer():
            case FolderRefused(reason):
                self._end_refused(member, begun, reason)
            case NoAnswer(reason):
                self._end_unreachable(member, begun, reason)
            case FolderListed() | NoWordOnAccess():
                self._run_steps(member, begun)

    def _run_steps(self, member: PersonId, begun: ExchangeEntry) -> None:
        """Run the steps of an exchange whose storage answered and refused no shared folder."""
        started = begun.started_at
        tally = _Tally()
        progress: TaskProgress | None = None
        outcome = ExchangeOutcome.COMPLETED
        reason: str | None = None
        before = self._store.last_outcome(self._computer.key)
        try:
            self._outgoing.remembers()
            self._refuse_unremembered_files()
            progress = self._work.start(TaskKind.SYNCHRONISATION, member, None)
            # The row reads as stopped until the exchange logs its end. A power cut during a
            # download can leave an answer here without the restriction that it was given under,
            # and PACHA's next start judges that answer. The next exchange must then know that this
            # one did not complete, or it would copy the answer into a folder that more people read
            # (``_holds_every_file``, QA-0). The row therefore comes before the first download.
            self._store.log(begun)
            self._drop_stored_records(member, tally)
            # The store answers now, so a file that lost its confirmation is looked for before this
            # send, which would otherwise carry its acts (UC-01 E9).
            tally.add(self._unsent.resolve_uploads())
            if self._room is not None:
                self._room.measure()
                if self._room.only_reserve_left():
                    # The reserve is for the security and privacy acts, so any other act goes back
                    # whole before a file could carry it (UC-10 E3, D-891).
                    self._unsent.turn_away(StoreWrites.RESERVE_ONLY)
            # The third folder comes before the sending, so no answer reaches the store before
            # the folder that holds it (UC-43 V5.2, D-955).
            if self._third is not None:
                _make_third_folder(self._third)
            if self._days is not None:
                self._days.sign(member)
            # What the drop received reaches the modules only after this send, so no act may trust
            # yet that this computer knows every restriction (QA-0).
            self._send(begun.trigger, started, tally, None if tally.received.files else before)
            # An act waits only for its own confirmation, so the local API answers here, before
            # the files of the others arrive (UC-10).
            self._unsent.decide()
            received = self._incoming.receive()
            tally.received = _sum(tally.received, received)
            self._outgoing.carry_stamps(member)
            # The witness follows the receiving, so a file marked stamp pending is witnessed in
            # the exchange that received it. It follows the send and the stamps too, whose
            # requests tell whether a notary answers (D-908, D-371).
            if self._witnessing is not None:
                self._witnessing.witness(member)
            still_altered = self._mend(member, received, tally)
            # A changed path stays marked until the repair finds its copy whole or a judgement
            # takes it. A repair that the store cut short, or an upload that waits for room,
            # leaves it marked for the next exchange (D-590, D-891, UC-10 E13).
            self._listing.settle(received.changed - still_altered)
        except CloudStoreError as error:
            outcome, reason = self._stopped(member, error, tally)
        # A file judged here may change the arrival order without a new record: a copy that
        # reuses an identifier joins it, and an earlier copy vacates the place of a later one.
        # Every subscriber must hear of both (UC-10 E17.2, C52 of D-1079).
        # A blanked record leaves the history, so the modules replay without it too.
        arrived = tally.received.files or tally.received.records or tally.blanked
        # An exchange that did not complete may have left records that no module applied. The next
        # one that completes hands them on even when it receives nothing, since a completed
        # exchange has applied all that arrived. One that fails leaves them to the exchange after
        # it: a computer without a connection would otherwise hand every waiting record to each
        # module again at each attempt, and work would wait meanwhile (D-379).
        if arrived or (
            outcome is ExchangeOutcome.COMPLETED and before is not ExchangeOutcome.COMPLETED
        ):
            outcome, reason = self._apply(outcome, reason)
        outcome, reason = self._send_freed(started, tally, (outcome, reason))
        outcome, reason = self._blank(member, started, tally, (outcome, reason))
        # The removal follows the records of this exchange, since a role granted or removed in
        # them decides whether this computer's person may remove a copy (D-190). It runs even
        # after the store refused a write, because the copy must leave at once (D-970).
        outcome, reason = self._remove_copies(member, started, tally, (outcome, reason))
        outcome, reason = self._answer_new_keys(member, started, tally, (outcome, reason))
        if self._room is not None:
            self._room.settle(outcome, member)
            outcome, reason = self._room.ended(outcome, reason)
        self._tell_what_it_found(member, outcome, tally)
        # The check follows the records too, for the same reason, and it runs after a failed
        # exchange as well, since an extra access must leave at once (D-877). It follows the check
        # of the new keys, which names the contact of a member who just signed up (UC-44 E2.4).
        self._check_access(member, tally)
        outcome, reason = self._watch_bundles(member, tally, (outcome, reason))
        self._tell(member, progress, begun, tally, (outcome, reason))

    def _stopped(
        self, member: PersonId, error: CloudStoreError, tally: _Tally
    ) -> tuple[ExchangeOutcome, str]:
        """Close the steps that the store broke off, and give the exchange's outcome and reason."""
        # The store may fail after this exchange accepted files and before ``_mend`` blanked them.
        # The modules hear those files now or at PACHA's next start, so a text that an act took
        # leaves first. A download that the store cut short gives ``tally`` no count of the files
        # that it accepted, so the step runs after every stop.
        self._blank_before_modules(member, tally)
        # A later step may send again, so the acts that never left go before it (UC-01 E6). They go
        # after the blanking, because a module that drops the rows of such an act catches up with
        # the files of this exchange at once.
        tally.add(self._unsent.decide(error))
        return _ended_by(error, tally)

    def _blank_before_modules(self, member: PersonId, tally: _Tally) -> None:
        """Take out what the counted acts name, before a module hears the files that arrived."""
        if self._blankings is not None:
            tally.blanked += self._blankings.apply(member)

    def _check_access(self, member: PersonId, tally: _Tally) -> None:
        """Check on a coordinator's computer who can open each folder."""
        if self._access is not None:
            self._access.run(
                member,
                knows_every_contact=tally.knows_every_contact and tally.keys.knows_every_newcomer,
                newcomers=tally.keys.newcomers,
            )

    def _answer_new_keys(
        self,
        member: PersonId,
        started: dt.datetime,
        tally: _Tally,
        ended: tuple[ExchangeOutcome, str | None],
    ) -> tuple[ExchangeOutcome, str | None]:
        """Read the changed person files, then answer the new computer keys and send the answers.

        The files come first, since they name the member behind each storage account (D-933). The
        check runs after an exchange that stopped too, when it answers no key. The notices then
        still need the answers that this computer gave before (UC-44 E2.4, E15).
        """
        # An exchange without this reading never learns a contact beyond its rows, so it lacks none.
        tally.knows_every_contact = self._people is None or self._people.read()
        if self._keys is None:
            return ended
        tally.keys = self._keys.run(member, ended[0], silent=tally.silent)
        return self._send_again(started, tally, ended) if tally.keys.answered else ended

    def _tell_what_it_found(
        self, member: PersonId, outcome: ExchangeOutcome, tally: _Tally
    ) -> None:
        # The findings follow the records of this exchange, since a role granted or removed in
        # them decides who is a coordinator in force and hears of the files (D-591). The reminder
        # of the clock goes to every person, whatever her role (UC-10 E19.2). It follows the
        # records too, since a late one makes the shell clear its notices (C52 of D-1079).
        if self._findings is not None:
            self._findings.tell(member)
        # A key that this exchange's records countersigned waits no more, and the shell's reaction
        # has listed its notice (UC-10 V6.1). A computer's first exchange is the exception. Its
        # rows name the coordinators only once the records apply, which follows the check of the
        # countersignature, so the key waits until the next exchange and its notice comes from here.
        if self._new_keys is not None:
            self._new_keys.tell(member, tally.keys.refused)
        # The notice asks the storage which account wrote a refused file. rclone may try a store
        # that stopped answering for minutes while the window waits (UC-10 V1.2, D-379).
        if self._refusals is not None and not (tally.silent or tally.keys.silent):
            self._refusals.tell(member, tally.keys.refused)
        if self._witnessing is not None:
            self._witnessing.tell(member)
        if self._reminder is not None:
            self._reminder.tell(member)
        # Only a completed exchange tells of three silent days (UC-10 E28). A computer that was
        # offline itself cannot tell whether a coordinator's was. Nor can a computer whose store
        # counts as full: the daily record of a coordinator's computer waits until the store has
        # room again, since the reserve takes security and privacy acts alone (E3.1).
        if self._days is not None and outcome is ExchangeOutcome.COMPLETED:
            self._days.tell(member)

    def remove_misplaced_copy(
        self, coordinator: PersonId, misplaced_copy: RecordFileRef, found_in: FolderKind
    ) -> None:
        """Remove a misplaced copy from the folder where it lies, and record the removal.

        Args:
            coordinator: The coordinator whose computer removes the copy.
            misplaced_copy: The file that the copy's first line names.
            found_in: The folder that holds the copy.

        Raises:
            CloudStoreError: When the cloud store did not remove the copy, or when this exchange
                removes no copies.
        """
        if self._copies is None:
            message = "this exchange knows no folders of the organisation, so it removes no copy"
            raise CloudStoreError(message)
        self._copies.remove(coordinator, misplaced_copy, found_in)

    def pack_bundles(self, coordinator: PersonId) -> None:
        """Pack each folder's record files of every past week not yet bundled (UC-10 V4).

        Args:
            coordinator: The coordinator in whose name the Bundle records go.

        Raises:
            CloudStoreError: When the cloud store did not answer or refused a write, or when
                this exchange packs no bundles.
        """
        if self._bundles is None:
            message = "this exchange knows no folders of the organisation, so it packs no bundle"
            raise CloudStoreError(message)
        self._bundles.pack(coordinator)

    def packs_for(self, member: PersonId) -> bool:
        """Tell whether this computer packs the past weeks after the exchange that just ran.

        The rule lives in ``Bundling.packs_now``, which the running core's exchange asks too.

        Args:
            member: The person of this computer.

        Returns:
            True when this exchange packs bundles and ``Bundling.packs_now`` allows it.
        """
        return self._bundles is not None and self._bundles.packs_now(member)

    def minutes_since_last_send(self) -> int | None:
        """Count the whole minutes since the start of this computer's last exchange that sent.

        Returns:
            The minutes, or None before this computer's first send.
        """
        last = self._store.last_send(self._computer.key)
        if last is None:
            return None
        return int((self._clock.now() - last) / dt.timedelta(minutes=1))

    def _end_refused(self, member: PersonId, begun: ExchangeEntry, reason: str) -> None:
        """End an exchange whose shared folder the storage refuses, before it sends or removes.

        rclone lists a denied folder as an empty one, so the repair would name every held record
        file missing, although the store still holds it (UC-10 E14.1). In a web storage, a send
        would also make a new folder of the same name in her own storage, because rclone makes the
        folders above a file that it writes. The outbox would then drop her answers as sent, and
        the next exchange would take her access as given back (D-769, D-929).
        """
        # The listing would also show a file of hers as missing that the store holds, so PACHA takes
        # back only the acts that no upload carried (UC-10 E3).
        self._unsent.turn_away(StoreWrites.REFUSED)
        self._unsent.decide()
        if self._room is not None:
            self._room.settle(ExchangeOutcome.REFUSED, member)
        self._tell(member, None, begun, _Tally(), (ExchangeOutcome.REFUSED, reason))

    def _end_unreachable(self, member: PersonId, begun: ExchangeEntry, reason: str) -> None:
        """End an exchange whose storage does not answer, with the steps that need no storage.

        PACHA makes no other attempt until the next exchange (UC-10 V1, E1). A listing, the removal
        of a copy and the access check would each ask the silent storage again, and every such
        question holds the window for as long as rclone tries.
        """
        # A silent store never received an act whose upload had not begun, so the act goes back and
        # the person hears it now (UC-01 E6).
        self._unsent.decide(CloudStoreUnreachableError(reason))
        if self._room is not None:
            self._room.settle(ExchangeOutcome.UNREACHABLE, member)
        tally = _Tally(silent=True)
        if self._keys is not None:
            # The check asks a silent storage nothing and gives the earlier answers of this
            # computer. Without them, a key that it refused would read as a new computer (UC-44
            # E15).
            tally.keys = self._keys.run(member, ExchangeOutcome.UNREACHABLE, silent=True)
        self._tell_what_it_found(member, ExchangeOutcome.UNREACHABLE, tally)
        self._tell(member, None, begun, tally, (ExchangeOutcome.UNREACHABLE, reason))

    def _send(
        self,
        trigger: SynchronisationTrigger,
        now: dt.datetime,
        tally: _Tally,
        last_ended: ExchangeOutcome | None,
    ) -> None:
        """Pack what waits and send it, after the answer copies that it needs.

        Args:
            trigger: What started the send.
            now: The time of the exchange.
            tally: What the exchange did so far.
            last_ended: The outcome of the last exchange that received, which is this one once it
                has received. None before the first exchange of this computer's key, and while
                received records wait for the modules.
        """
        # The copies join the outbox before anything is packed, so they go up before an act that
        # takes readers away (UC-10 V7). Every send looks for them, since the removal of a
        # misplaced copy sends the outbox even after the exchange itself failed (UC-10 E22.1).
        held_back = tally.held_back = _write_copies(
            self._mover, holds_every_file=self._holds_every_file(last_ended)
        )
        last = self._store.last_send(self._computer.key)
        # An act may wait for its own exchange behind this one, since both share a question to the
        # store. It goes up here, whatever the trigger, so its answer never comes before its send
        # (UC-01 E6).
        if self._unsent.owe_a_send() or self._policy.sends(
            trigger, None if last is None else now - last
        ):
            packs = _every if self._room is None else self._room.packs
            self._outgoing.pack(lambda record: record.identifier not in held_back and packs(record))
        # A file that an earlier exchange left half sent goes first, whatever the trigger, since
        # nothing incomplete counts until the file is whole in the store (D-590). While only the
        # reserve is left, a file without an act of the reserve stays local, a half-sent one too,
        # since a full store refuses its completion as well (D-891).
        for path in self._outgoing.files_to_send():
            if self._room is not None and not self._room.sends(self._outgoing.records_in(path)):
                continue
            tally.add(self._outgoing.send(path))

    def _holds_every_file(self, last_ended: ExchangeOutcome | None) -> bool:
        """Tell whether this computer applied every file that its last exchange found in the store.

        Only a completed exchange is sure to have received them all. It still leaves unread a file
        of a newer format, which may hold another coordinator's restriction of a field, so such a
        file counts as missing until the update reads it (UC-10 E6, QA-0). A file that waits for
        the act that took a record's body may hold such a restriction too.
        """
        unapplied = (FileState.LEFT_UNREAD, FileState.WAITING_FOR_ACT)
        return last_ended is ExchangeOutcome.COMPLETED and not any(
            self._store.files_in(state) for state in unapplied
        )

    def _send_freed(
        self, started: dt.datetime, tally: _Tally, ended: tuple[ExchangeOutcome, str | None]
    ) -> tuple[ExchangeOutcome, str | None]:
        """Send the records that waited for an act of hers which this exchange brought back.

        Her answers after a restriction wait until it arrived (``AnswerMover.held_back``). The next
        exchange that the clock lets send may come 15 minutes later, while QA-2 gives her answers
        10 minutes after the connection returns. An exchange that stopped sends nothing more, since
        the store has just failed or a module has still to apply the act (D-590).
        """
        if self._mover is None or ended[0] is not ExchangeOutcome.COMPLETED:
            return ended
        if tally.held_back <= self._mover.held_back():
            return ended
        return self._send_again(started, tally, ended)

    def _send_again(
        self, started: dt.datetime, tally: _Tally, ended: tuple[ExchangeOutcome, str | None]
    ) -> tuple[ExchangeOutcome, str | None]:
        """Send what waits as an urgent act, after the exchange has received."""
        try:
            self._send(SynchronisationTrigger.URGENT_ACT, started, tally, ended[0])
        except CloudStoreError as error:
            return _ended_by(error, tally)
        return ended

    def _mend(self, member: PersonId, received: Received, tally: _Tally) -> frozenset[str]:
        """Blank what the counted acts name, then repair the store's record files.

        Returns:
            The changed paths that the next repair reads again.
        """
        # This computer blanks its own copies before the repair compares them with the store's,
        # so a coordinator's computer writes the blanked copies in the exchange that received
        # its act back, and never before the act (UC-10 V8.1, D-987).
        self._blank_before_modules(member, tally)
        # The repair comes last, so a store that fails it still lets the exchange apply what
        # arrived and queue the stamps; the file stays named missing for the next exchange,
        # as a file left half sent goes up at the next one (D-590). The room's test holds a
        # held file back as it holds a waiting file, so a repair never spends the reserve
        # that D-891 keeps for the security and privacy acts.
        repaired = self._repair.repair(
            received.listed,
            _every_file if self._room is None else self._room.sends,
            received.changed,
            coordinator=(
                member
                if self._blankings is not None and self._blankings.is_coordinator(member)
                else None
            ),
        )
        tally.removals = repaired.removals
        judged = self._incoming.judge_again(repaired.altered)
        tally.received = _sum(tally.received, judged)
        # Someone may have written another file over an accepted one. That file arrives only here,
        # so a text that it brings back leaves before the modules hear the file (UC-10 E17.3).
        if judged.files:
            self._blank_before_modules(member, tally)
        return repaired.still_altered

    def _blank(
        self,
        member: PersonId,
        started: dt.datetime,
        tally: _Tally,
        ended: tuple[ExchangeOutcome, str | None],
    ) -> tuple[ExchangeOutcome, str | None]:
        """Blank what the acts of this exchange name, then sign and send this computer's own act.

        The step follows the modules, because Annotation says who reads a field now and the Field
        register says which stations are protected. The act is urgent, so it leaves in the
        exchange that finds the protected station (UC-10 V8.1, D-891).
        """
        if self._blankings is None or ended[0] is not ExchangeOutcome.COMPLETED:
            return ended
        if self._blankings.apply(member):
            ended = self._apply(*ended)
        if not self._blankings.write_act(member):
            return ended
        return self._send_again(started, tally, ended)

    def _remove_copies(
        self,
        member: PersonId,
        started: dt.datetime,
        tally: _Tally,
        ended: tuple[ExchangeOutcome, str | None],
    ) -> tuple[ExchangeOutcome, str | None]:
        """Remove the erased person files and the misplaced copies found, then send the records.

        The records of the repair go in the same send. Each one tells of a file that brought a text
        back after an act and that this computer wrote again without it (UC-10 E17.3).

        The removal is an urgent act, so its record leaves at once, whatever started the
        exchange. While only the reserve is left, the record still goes up into it (UC-10 E3.1,
        D-891). When the store refuses every write, the copy still leaves, and its record waits
        in the outbox for the next exchange. A deletion that fails leaves the outcome as the
        exchange's writes left it, since the outcome sets the store's state of writes, which
        the enforcement point reads (UC-10 E3.1, D-594).

        A person file leaves in the same step, once the note of its erasure counts. The note
        already travelled, so the removal sends no record (UC-36 E7, D-884).
        """
        if self._erased is not None:
            self._erased.remove(member)
        removed = self._copies is not None and self._copies.remove_found(member)
        if not removed and not tally.removals:
            return ended
        return self._send_again(started, tally, ended)

    def _watch_bundles(
        self, member: PersonId, tally: _Tally, ended: tuple[ExchangeOutcome, str | None]
    ) -> tuple[ExchangeOutcome, str | None]:
        """Tell a coordinator of each bundle that no longer matches, once the exchange completed.

        The watch follows the records of this exchange, which may bring a newer Bundle record.
        """
        if self._bundles is None or ended[0] is not ExchangeOutcome.COMPLETED:
            return ended
        try:
            self._bundles.watch(member)
        except CloudStoreError as error:
            return _ended_by(error, tally)
        return ended

    def _drop_stored_records(self, member: PersonId, tally: _Tally) -> None:
        """Receive first, then drop each waiting record of another key that already arrived.

        After ``make_computer_key``, a computer restored or copied before its last send still
        holds records of its old key, and the store may hold them already in a file of that key.
        Receiving before sending finds them, so the new key sends only the rest (UC-10 E12.3). A
        record of another key that has not arrived stays and goes up, and a copy that still goes
        up twice keeps the earliest stamp (D-601).
        """
        earlier = [
            record
            for folder in self._folders.written()
            for record in self._outbox.records_for(folder)
            if record.key != self._computer.key
        ]
        if not earlier:
            return
        tally.received = _sum(tally.received, self._incoming.receive())
        # The exchange may next take back an act that never left, and each module that drops its
        # rows then catches up with these files (UC-01 E9).
        self._blank_before_modules(member, tally)
        stored = self._store.arrived_among([record.identifier for record in earlier])
        self._outbox.remove([record for record in earlier if record.identifier in stored])

    def _refuse_unremembered_files(self) -> None:
        """Raise when the store holds a file of this computer's key that it did not send."""
        found = self._files_of_key()
        if not self._outbox.remembers_sending(found):
            # The store has just listed its files. Without this line, a silence that an earlier
            # exchange kept would also refuse the new key that this computer must now ask for,
            # and no exchange could end the silence before that (UC-10 E12, CE-4).
            self._silence.keep(silent=False)
            message = (
                "the cloud store holds a record file of this computer's key that this computer "
                "does not remember sending"
            )
            raise KeyFilesNotRemembered(message)

    def _files_of_key(self) -> list[SentFile]:
        """List the files of this computer's key in the store, by their first lines (D-581).

        The name of a file carries the first 16 characters of its key (D-582), so only such
        names are read. A file's key comes from its signed first line and never from its name
        (UC-10 E21). A file that this computer already judged needs no second download. One that
        failed its check, or that this version still leaves unread, counts as no file of this key.

        A file that this computer neither judged nor left unread counts by its first line alone.
        Anyone who can edit the folder can write such a file, but a file that a restored computer
        forgot may fail its check too, once someone edited it. A new key that was not needed costs
        less than a number sent twice, after which other computers reject genuine files (E12).
        """
        prefix = self._computer.key[:_KEY_PREFIX]
        readable_now = self._store.left_unread_in(self._readers.by_format)
        found: list[SentFile] = []
        for folder in self._folders.written():
            for _, stored in sorted(self._listing.look([folder]).files.items()):
                if prefix not in stored.path.rsplit("/", 1)[-1]:
                    continue
                row = self._store.file_at(stored.path)
                if row is not None and row.state is FileState.REJECTED and row.fingerprint is None:
                    # A copy that failed its check was never sent as it lies, such as this
                    # computer's own file with its number or folder edited in place. The use case
                    # rejects it and uploads the original (UC-10 E13, E21.1), so it never makes
                    # this computer stop sending and ask for a new key (E12).
                    continue
                if row is not None and row.state is FileState.LEFT_UNREAD:
                    # Two kinds of file lie here, and only a reader of the format tells them apart:
                    # this computer's own file with its number raised in place, which must not stop
                    # it from sending (UC-10 E13), and a file that it forgot when a restore brought
                    # back an older version of PACHA. The update brings the reader, whose check
                    # only the forgotten file passes, so this computer asks for a new key before it
                    # sends (E12). Until then, this look downloads none of these files.
                    if stored.path in readable_now:
                        self._add_if_ours(found, stored.path, must_pass_check=True)
                    continue
                if row is not None and row.fingerprint is not None and row.number is not None:
                    if row.key == self._computer.key and row.folder is not None:
                        found.append(
                            SentFile(
                                key=self._computer.key,
                                folder=row.folder,
                                number=row.number,
                                fingerprint=row.fingerprint,
                            )
                        )
                    continue
                self._add_if_ours(found, stored.path, must_pass_check=False)
        return found

    def _add_if_ours(self, found: list[SentFile], path: str, *, must_pass_check: bool) -> None:
        content = self._cloud.read_file(path)
        try:
            sent = sent_file_of(content)
        except HalfSentFileError:
            # This computer's own upload stopped halfway, so its local copy goes up again (D-590).
            return
        except ValueError:
            # The first line names no key here. A later format may give it other fields, so a
            # restored computer recognises its own file of that format only after the update.
            return
        if sent.key == self._computer.key and (not must_pass_check or self._passes_check(content)):
            found.append(sent)

    def _passes_check(self, content: bytes) -> bool:
        """Tell whether a file passes the check of its format as one that this computer signed.

        The check gets no previous file. A restored computer may have sent another file under the
        number before, and a file that it forgot would then fail its place in the series, although
        this key signed it (UC-10 E12).
        """
        public_key = self._signers.signer_of(self._computer.key).public_key()
        return self._readers.check(content, public_key, None).accepted

    def _apply(
        self, outcome: ExchangeOutcome, reason: str | None
    ) -> tuple[ExchangeOutcome, str | None]:
        """Hand the arrived records to the modules, in arrival order (D-694)."""
        try:
            self._bus.catch_up()
            # The modules apply a sign-up while its file still waits, and its record may never
            # arrive. They drop one that stands no more, so the list keeps nobody whom a replay
            # would leave out (D-694). The step follows the catch-up, whose records decide who
            # coordinates and whom a coordinator removed.
            lapsed = () if self._sign_ups is None else self._sign_ups.lapsed()
            if lapsed:
                self._bus.take_back(lapsed)
        # The records stay stored and the next catch-up goes on from each checkpoint, so a
        # module that failed delays only itself (D-1056, C52 of D-1079).
        except ExceptionGroup as failures:
            if outcome is ExchangeOutcome.COMPLETED:
                return ExchangeOutcome.STOPPED, f"a module could not apply its records: {failures}"
        return outcome, reason

    def _tell(
        self,
        member: PersonId,
        progress: TaskProgress | None,
        begun: ExchangeEntry,
        tally: _Tally,
        ended: tuple[ExchangeOutcome, str | None],
    ) -> None:
        outcome, reason = ended
        self._silence.keep(silent=tally.silent)
        self._store.log(
            replace(
                begun,
                finished_at=self._clock.now(),
                sent_files=tally.sent_files,
                sent_records=tally.sent_records,
                received_files=tally.received.files,
                received_records=tally.received.records,
                outcome=outcome,
                reason=reason,
            )
        )
        if progress is None:
            progress = self._work.start(TaskKind.SYNCHRONISATION, member, None)
        if outcome is ExchangeOutcome.COMPLETED:
            progress.finish()
        else:
            progress.fail(reason or outcome.value)


def _write_copies(mover: AnswerMover | None, *, holds_every_file: bool) -> frozenset[RecordId]:
    """Write the answer copies that a change of a field's readers asks for (UC-43 V7.4).

    Args:
        mover: The writer of the copies, or None on a computer that copies none.
        holds_every_file: Whether this computer applied every file that its last exchange found in
            the store.

    Returns:
        The records that this send leaves in the outbox, none without a mover.
    """
    if mover is None:
        return frozenset()
    return mover.write(holds_every_file=holds_every_file)


def _make_third_folder(maker: ThirdFolderMaker) -> None:
    """Make the third folder, and let the exchange go on when the store refuses it.

    Only the answers of the third folder need the folder, so after a refusal the exchange still
    sends the records of the other folders, and the next exchange tries the folder again (D-955).
    An act that admits experts and specialists waits in the outbox (``AnswerMover.write``).
    """
    try:
        maker.make()
    except CloudStoreError as error:
        _LOG.warning("the exchange could not make the third folder: %s", error)


def _sum(first: Received, second: Received) -> Received:
    return Received(files=first.files + second.files, records=first.records + second.records)


def _every(record: Record) -> bool:
    # Without a watch over the room, the exchange sends every record that waits.
    del record
    return True


def _every_file(records: Sequence[Record]) -> bool:
    # Without a watch over the room, the repair uploads every held file that the store lost.
    del records
    return True


def _ended_by(error: CloudStoreError, tally: _Tally) -> tuple[ExchangeOutcome, str]:
    """Give the outcome and reason of an exchange that the store ended, and tally a silence.

    A failed exchange may still remove a misplaced copy and send again, so it may fail twice. The
    last failure then says whether the store is silent, because it is the newer finding.
    """
    tally.silent = is_silence(error)
    return _outcome_of(error), str(error)


def _outcome_of(error: CloudStoreError) -> ExchangeOutcome:
    # The storage answered before the steps began, so a connection lost in them stops the exchange
    # halfway and never leaves the store unreached (UC-10 E2.1).
    if isinstance(error, CloudStoreFullError):
        return ExchangeOutcome.FULL
    if isinstance(error, CloudStoreRefusedError):
        return ExchangeOutcome.REFUSED
    return ExchangeOutcome.STOPPED
