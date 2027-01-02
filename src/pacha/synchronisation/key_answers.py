"""A coordinator's answer to the registration of a new computer key, signed with her own key.

``countersign_key_registration`` and ``reject_key_registration`` answer a registration for a
coordinator who asks, and the check of each exchange answers it by itself (``key_check``). Both
write their record here, so each answer has one form (D-954).
"""

import uuid

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.exchange_parts import SignerSource
from pacha.synchronisation.key_trust import waiting_registrations
from pacha.synchronisation.ports import SigningKeyMissingError
from pacha.synchronisation.records import RecordMaker


class KeyAnswers:
    """Writes the countersignature or the refusal of a new key that waits on this computer."""

    def __init__(
        self,
        own: OwnFile,
        *,
        signers: SignerSource,
        outbox: RecordOutbox,
        bus: RecordBus,
        clock: TrustedClock,
    ) -> None:
        """Say where the registrations wait and where the answers go.

        Args:
            own: The module's own file, which holds the waiting files and the keys.
            signers: The operating system's secure store, which holds this computer's keys.
            outbox: The outbox, which keeps each answer until an exchange sends it.
            bus: The event bus, which hands the answer to the modules at once (D-1056).
            clock: The trusted clock, which dates the answer (D-371).
        """
        self._own = own
        self._signers = signers
        self._outbox = outbox
        self._bus = bus
        self._clock = clock

    def countersign(self, coordinator_computer: ComputerKeyId, computer_key: ComputerKeyId) -> None:
        """Vouch for a new key, so that every computer trusts it from this record (D-954).

        Args:
            coordinator_computer: The key of a coordinator that this computer holds.
            computer_key: The new key, whose registration waits here.

        Raises:
            UnknownIdentifierError: When no registration of the new key waits here, or this
                computer holds no key of a person under the coordinator's fingerprint.
        """
        registered = self.waiting_key(computer_key)
        countersignature = registered.countersign(coordinator_computer)
        # The coordinator's own key signs the act, so her record file proves it (D-954).
        maker = RecordMaker(self._clock, coordinator_computer)
        author = self._holder_of(coordinator_computer)
        self._send(countersignature.record_of(maker, registered, author))

    def reject(
        self, coordinator_computer: ComputerKeyId, computer_key: ComputerKeyId, reason: str
    ) -> None:
        """Refuse a new key, so that no computer ever trusts it (UC-10 E15).

        Args:
            coordinator_computer: The key of a coordinator that this computer holds.
            computer_key: The new key, whose registration waits here.
            reason: The check that failed. The record reaches every member, so the reason names
                no storage account (D-770).

        Raises:
            UnknownIdentifierError: As ``countersign`` raises it.
        """
        registered = self.waiting_key(computer_key)
        rejection = registered.reject(coordinator_computer, reason)
        maker = RecordMaker(self._clock, coordinator_computer)
        author = self._holder_of(coordinator_computer)
        self._send(rejection.record_of(maker, registered, author))

    def waiting_key(self, computer_key: ComputerKeyId) -> ComputerKey:
        """Give a new key from the registration that waits on this computer.

        Args:
            computer_key: The key, by its full fingerprint.

        Returns:
            The key, without its private part.

        Raises:
            UnknownIdentifierError: When no registration of the key waits here (UC-10 V6.1).
        """
        waiting = waiting_registrations(self._own).get(computer_key)
        if waiting is None:
            message = f"no registration of key {computer_key} waits on this computer"
            raise UnknownIdentifierError(message)
        return waiting.key()

    def _holder_of(self, key: ComputerKeyId) -> PersonId:
        """Give the person whose key this computer holds, who is the author of the answer."""
        row = self._own.connection.execute(
            'SELECT "person" FROM "computer_key" WHERE "computer_key" = ? AND "revoked" = 0',
            (key,),
        ).fetchone()
        try:
            self._signers.signer_of(key)
        except SigningKeyMissingError:
            row = None
        if row is None:
            # P1 of both contracts makes the caller name a coordinator's key that this computer
            # holds (UC-10 V6.1, D-885).
            message = f"this computer holds no registered key {key}"
            raise UnknownIdentifierError(message)
        return PersonId(uuid.UUID(str(row[0])))

    def _send(self, answer: Record) -> None:
        self._outbox.append(answer)
        self._bus.hand_on_waiting([answer])
