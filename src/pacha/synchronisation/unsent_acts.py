"""The acts that need the cloud store and never reached it, which PACHA takes back.

PACHA works online: while the cloud store does not answer, only answers, flags and messages wait,
and every other act saves nothing (CE-4, D-370). The same holds while the store refuses this
computer's writes or is full, except for the security and privacy acts, which use the reserve of
its room (UC-10 E3, D-891). The enforcement point refuses the other acts once an exchange has met
such a store. The store can also fail between an act and its send. This module covers that case
with two classes:

- ``ActSends`` serves the local API. It marks the records of an act that needs the store and holds
  the act's answer until an exchange knows what became of them, so an act waits only for its own
  confirmation (UC-10, D-583).
- ``UnsentActs`` serves the exchange, which alone knows how far a send went. It takes an act back
  in three cases: the store fell silent before an upload of the act's files began (UC-01 E6), an
  upload began and the store, once it answers again, does not hold the whole file (UC-01 E9), or
  the store answered and took no write of the act (UC-10 E3). The second case spares an act of
  ``change_file_state``, whose file goes up again, whole (UC-10 E2).

A record taken back is no refused act: no other computer receives it, no history keeps it and no
notice names it (D-370, CE-7).
"""

import logging
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import NeverReached, RecordBus, SendListener, WaitingRecord
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import StoreWrites
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.services import RecordOutbox, StoreActId, UndecidedAct
from pacha.synchronisation.card_changes import changes_file_state
from pacha.synchronisation.exchange_store import ReadRecord
from pacha.synchronisation.outgoing import Outgoing, Sent
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
)
from pacha.synchronisation.store_room import (
    ActWhileStoreRefuses,
    act_while_store_refuses,
    refuses_while_silent,
)
from pacha.synchronisation.store_silence import is_silence
from pacha.synchronisation.undecided import builds_on_undecided, may_save

_LOG: Final = logging.getLogger(__name__)

STANDS_ONCE_DONE: Final[Mapping[str, str]] = MappingProxyType(
    {
        "create_person": "the store holds her person files, which only these records name",
        "sign_up": "the store holds her person file, and the secure store holds her key",
        "anonymise_person": "her full name and contact left her row, and no record gives them",
        "delete_person": "her full name and contact left with her row, and no record gives them",
        "make_computer_key": "the secure store holds the new key and forgot the old one",
        "register_computer_key": "the secure store holds the new key",
        "pack_bundles": "the store holds the bundle, which counts only with its record",
        "remove_misplaced_copy": "the copy left the store, and its record says so",
        "delete_retired_weight_files": "the file left the store, and its record says so",
        "delete_model": "a retired weights file left the store, and its record says so",
        "connect_epicollect_project": "the secure store and the store hold the new client app",
        "replace_epicollect_client_app": "the new client app took the old one's place in both",
        "disconnect_epicollect_project": "the client app left the secure store and the store",
        "cancel_inference_run": "the models worker stopped the run, and its journal is gone",
        "retry_inference_run": "the models worker goes on with the run",
        "remove_sequence_from_batch": "her unsaved answers on the sequence are gone",
    }
)
"""The operations that change more than their records within the call, each with that effect.

Taking their records back would leave the effect behind. For example, a computer whose new key has
no registration could exchange nothing any more. These records therefore wait for the next
exchange, as they did before this rule. An effect that no later act meets needs no row here, such
as the folder that ``create_backup_place`` made. ``update_person`` has no row, since only a change
that joins a sign-up to an entry has such an effect (``_stands_once_done``)."""

_STORE_SILENT: Final = NeverReached(writes=None)


def needs_its_send(operation: str, arguments: Mapping[str, object]) -> bool:
    """Tell whether PACHA takes an act back when it cannot reach the cloud store.

    Args:
        operation: The catalog's name of the operation.
        arguments: The call's arguments by parameter name, which tell whether a change of a person
            removes the entry that a coordinator had recorded for her.

    Returns:
        True for each operation that a silent store refuses, unless the act stands once done;
        False for an answer, a flag or a message, which wait (CE-4).
    """
    return refuses_while_silent(operation) and not _stands_once_done(operation, arguments)


def _stands_once_done(operation: str, arguments: Mapping[str, object]) -> bool:
    # A change that joins a sign-up to an entry removes the entry as delete_person does, so the
    # entry's full name and contact left with her row, and no record gives them (D-770).
    changes = arguments.get("changes")
    joins_an_entry = isinstance(changes, PersonChanges) and changes.recorded_as is not None
    return operation in STANDS_ONCE_DONE or joins_an_entry


def _changes_files(act: UndecidedAct) -> bool:
    return all(changes_file_state(record) for record in act.records)


def drop_lines_taken_back(outbox: RecordOutbox, bus: RecordBus) -> None:
    """Let every module drop the rows of the records that the outbox took back.

    The outbox keeps the lines until every module has dropped its rows, so PACHA's next start or
    the next exchange finishes what a power cut or a failing module left (D-577).

    Args:
        outbox: The outbox, which keeps the lines.
        bus: The bus that holds every module's subscriber.
    """
    try:
        with outbox.lines_taken_back() as lines:
            if lines:
                read = map(ReadRecord.read, lines)
                bus.take_back([WaitingRecord(each.record, each.fingerprint) for each in read])
    except ExceptionGroup as failures:
        _LOG.warning("a module could not drop the records taken back: %s", failures)


class UnsentActs:
    """Decides, during an exchange, what became of each act that needs the cloud store."""

    def __init__(self, *, outbox: RecordOutbox, outgoing: Outgoing, bus: RecordBus) -> None:
        """Join the exchange's own parts.

        Args:
            outbox: The outbox, which marks the acts and the uploads that no answer confirmed.
            outgoing: The sending half, which holds the local copy of each file.
            bus: The bus, which lets the modules drop their rows and tells who waits for a send.
        """
        self._outbox = outbox
        self._outgoing = outgoing
        self._bus = bus

    def resolve_uploads(self, why: NeverReached = _STORE_SILENT) -> Sent:
        """Read the store for the files whose upload no answer confirmed.

        A file that the store holds whole counts as sent and does not go up again. Otherwise PACHA
        takes back each act of the file and writes the file again without it, so its answers go up
        whole in this exchange (UC-01 E9, UC-10 E2, D-590). An act that changed the state of files
        stays in its file and goes up with the answers, unless the store refused the write.

        Args:
            why: What the store did at the upload; by default it stopped answering.

        Returns:
            The files that the store already held, with their records.

        Raises:
            CloudStoreError: When the store gave no file and no word of one. The acts stay
                undecided.
        """
        begun = self._outbox.unconfirmed_uploads()
        sent = Sent()
        lacking = set()
        for path, file in self._outgoing.local_files():
            if file not in begun:
                continue
            if self._outgoing.lies_whole_in_store(path):
                sent += self._outgoing.confirm(path)
            else:
                lacking.add(file)
        # Each confirmed file decided its acts, so the acts left are those of no confirmed file.
        lost = [act for act in self._outbox.undecided_acts() if not act.uploads.isdisjoint(lacking)]
        if why.writes is None:
            # PACHA showed the file in its new state. Once a restore went back, the emptying of
            # «Papelera» would erase the photo for good (UC-10 V7.1, D-968). A store that refused
            # the write took none of these acts, and the local API says so (UC-10 E3).
            self._outbox.let_wait([act.act for act in lost if _changes_files(act)])
            lost = [act for act in lost if not _changes_files(act)]
        self._take_back(lost, why)
        return sent

    def owe_a_send(self) -> bool:
        """Tell whether an act that needs the store still waits to reach it.

        Returns:
            True when the outbox holds an act that PACHA may still take back.
        """
        return bool(self._outbox.undecided_acts())

    def turn_away(self, writes: StoreWrites) -> None:
        """Take back each act that a store which takes no write for it can never have received.

        Such a store takes only the acts of the reserve, and every other act saves nothing (UC-10
        E3, D-594). An act whose upload began is left alone, since the store may hold its file.

        Args:
            writes: What the store does with this computer's writes.
        """
        self._take_back(
            (
                act
                for act in self._outbox.undecided_acts()
                if not act.uploads and not act.uses_reserve
            ),
            NeverReached(writes),
        )

    def decide(self, failure: CloudStoreError | None = None) -> Sent:
        """Decide every act that this exchange had to send, and tell whoever waits for its send.

        A store that fell silent never received an act whose upload had not begun. For any other
        act only the store can tell, so that act stays undecided until the next exchange that
        reaches the store. A store that refused a write answers, so PACHA asks it at once whether
        it holds the file, and takes back every act but those of the reserve. After any other end
        of the send, the acts left wait in the outbox like any record.

        Args:
            failure: What stopped the exchange before it had sent everything; None when nothing
                did.

        Returns:
            The refused files that the store holds all the same, with their records.
        """
        sent = Sent()
        if failure is not None and is_silence(failure):
            self._take_back(
                (act for act in self._outbox.undecided_acts() if not act.uploads), _STORE_SILENT
            )
        else:
            if isinstance(failure, CloudStoreRefusedError):
                full = isinstance(failure, CloudStoreFullError)
                writes = StoreWrites.FULL if full else StoreWrites.REFUSED
                sent = self._ask_about_refused_files(NeverReached(writes))
                self.turn_away(writes)
            waiting = [act.act for act in self._outbox.undecided_acts() if not act.uploads]
            self._outbox.let_wait(waiting)
        self._bus.end_send()
        return sent

    def _ask_about_refused_files(self, why: NeverReached) -> Sent:
        """Look in a store that refused a write for each file whose upload began.

        A storage may refuse the last step of a write, such as the setting of the file's time, and
        hold the file whole. Another file under the same number would then stop this computer's
        exchanges (UC-10 E12), so PACHA looks before it writes the file again.
        """
        undecided = self._outbox.undecided_acts()
        # An act of the reserve goes up once the store has room for it, so it only waits (D-891).
        self._outbox.let_wait([act.act for act in undecided if act.uses_reserve])
        if not any(act.uploads for act in undecided):
            return Sent()
        try:
            return self.resolve_uploads(why)
        except CloudStoreError as error:
            _LOG.warning("the store did not say whether it holds a file it refused: %s", error)
            return Sent()

    def _take_back(self, acts: Iterable[UndecidedAct], why: NeverReached) -> None:
        taken = self._outbox.take_back(list(acts))
        # The rows go even when no act went back now, so a line that an earlier exchange left goes
        # too.
        drop_lines_taken_back(self._outbox, self._bus)
        # Whoever waits for the send hears it before the files, whose writing may fail and stop the
        # exchange although the acts are gone. The next exchange then packs their other records.
        self._bus.tell_taken_back(
            {record.identifier: why for act in taken.acts for record in act.records}
        )
        self._outgoing.write_again(taken.files)


class BuildsOnUndecidedActError(CloudStoreUnreachableError):
    """A call would save something that is lost if PACHA takes an earlier act back (UC-01 E9)."""


@dataclass(frozen=True, slots=True, eq=False)
class HeldAct:
    """An act whose answer waits until PACHA knows whether it reached the cloud store.

    Attributes:
        act: The act, as the outbox marks it.
        records: Its records, which an exchange takes back together.
        decided: Hears once why PACHA took the act back, or None when it kept the act.
    """

    act: StoreActId
    records: frozenset[RecordId]
    decided: Callable[[NeverReached | None], None]


class ActSends(SendListener):
    """Holds the answer of each act that needs the cloud store until its send ended (UC-01 E6).

    The core begins each call with ``forget_last_act``. It asks ``refuse_on_undecided`` before the
    operation runs, opens ``act_of`` around it and then asks ``owed``. It ``hold``s an act that is
    owed, starts its exchange and ``settle``s the act after it.

    PACHA rarely holds two acts. A held act is undecided as a rule, and ``refuse_on_undecided``
    then lets no other act run that needs its send (UC-01 E9). A second act joins the first only
    when an exchange sent the first one and then failed on this computer, before it told anyone.
    """

    def __init__(self, outbox: RecordOutbox) -> None:
        """Start with no act owed and none held.

        Args:
            outbox: The outbox, which marks the act's records.
        """
        self._outbox = outbox
        self._act: StoreActId | None = None
        self._held: list[HeldAct] = []

    def forget_last_act(self) -> None:
        """Forget the act of the call before, as the first step of each call.

        PACHA may refuse a call before its operation runs. ``owed`` would then still find the
        earlier act, and the refusal would wait for the cloud store with it.
        """
        self._act = None

    def refuse_on_undecided(self, operation: str, arguments: Mapping[str, object]) -> None:
        """Refuse a call that builds on an act which PACHA may still take back (UC-01 E9).

        Args:
            operation: The catalog's name of the operation.
            arguments: The call's arguments by parameter name.

        Raises:
            BuildsOnUndecidedActError: When the call would save something that is lost with the
                earlier act. The next exchange that reaches the store decides that act.
        """
        # A query never waits for the outbox's file, and an exchange goes on, since only an
        # exchange decides the act.
        if not may_save(operation, arguments):
            return
        if builds_on_undecided(operation, arguments, self._outbox.undecided_acts()):
            message = f"{operation} builds on an act that the cloud store has not confirmed yet"
            raise BuildsOnUndecidedActError(message)

    @contextmanager
    def act_of(self, operation: str, arguments: Mapping[str, object]) -> Iterator[None]:
        """Mark the records that a call saves when its act needs the cloud store.

        Args:
            operation: The catalog's name of the operation that the block calls.
            arguments: The call's arguments by parameter name. They tell whether a change of a
                person only removes roles or ends her access, an act of the reserve (D-891), and
                whether it joins her to an entry, which stands once done.
        """
        if not needs_its_send(operation, arguments):
            yield
            return
        behaviour = act_while_store_refuses(operation, arguments)
        uses_reserve = behaviour is ActWhileStoreRefuses.RESERVE
        with self._outbox.act_needing_store(uses_reserve=uses_reserve) as act:
            self._act = act
            yield

    @property
    def owed(self) -> bool:
        """Whether the call that ran last saved an act whose fate is still open."""
        return bool(self._saved())

    @property
    def holds(self) -> bool:
        """Whether the answer of some act still waits for an exchange."""
        return bool(self._held)

    def hold(self, decided: Callable[[NeverReached | None], None]) -> HeldAct | None:
        """Hold the last call's act until an exchange says what became of it.

        The receiving that follows the send may take long, so ``decided`` hears of the act in the
        middle of an exchange (UC-10).

        Args:
            decided: Hears once why PACHA took the act back, or None when it kept the act.

        Returns:
            The act, for ``settle``; None when the last call marked no act.
        """
        if self._act is None:
            return None
        held = HeldAct(self._act, self._saved(), decided)
        self._held.append(held)
        return held

    def settle(self, held: HeldAct) -> None:
        """Keep an act that its exchange ended without deciding, and say so.

        An exchange may end before it decided the act, such as one that must first ask for a new
        key (UC-10 E12). The act then waits in the outbox.

        Args:
            held: The act, as ``hold`` gave it.
        """
        if held not in self._held:
            return
        try:
            self._outbox.let_wait([held.act])
        finally:
            self._tell(held, None)

    def acts_taken_back(self, records: Mapping[RecordId, NeverReached]) -> None:
        """Pass on which held acts never reached the store.

        Args:
            records: The records that the exchange took back, each with why.
        """
        for held in tuple(self._held):
            # An act goes back whole, so any of its records tells why.
            why = next((records[each] for each in held.records if each in records), None)
            if why is not None:
                self._tell(held, why)

    def send_ended(self) -> None:
        """Pass on that PACHA keeps every held act that it did not take back before."""
        for held in tuple(self._held):
            self._tell(held, None)

    def _tell(self, held: HeldAct, why: NeverReached | None) -> None:
        # The act leaves the list first, so a second send of the same exchange says nothing more.
        self._held.remove(held)
        held.decided(why)

    def _saved(self) -> frozenset[RecordId]:
        if self._act is None:
            # A query or an answer marks no act, so it never waits for the outbox's file.
            return frozenset()
        return frozenset(
            record.identifier
            for act in self._outbox.undecided_acts()
            if act.act == self._act
            for record in act.records
        )
