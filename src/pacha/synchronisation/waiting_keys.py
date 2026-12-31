"""The new computer keys that wait for a coordinator, and what she sees of them meanwhile.

A person who adds a computer, or restores one from a backup, registers its new key, and PACHA
tells the coordinators (UC-44 V4.1, UC-10 E12.3, D-361). Every computer keeps the new key's files
unapplied until a coordinator's computer countersigns the registration (D-954), so the shell's
reactions, which hear only of applied records, cannot tell the coordinators yet. Each
coordinator's computer therefore finds the registration among its own waiting files and tells its
own person. The notice travels through the port ``StoreNotices`` to the Desktop shell, whose code
alone writes the shell's file (D-1057, D-1059). The notice trusts no key, since the countersigning
check alone decides whose key it is (UC-10 E15).

A person's first key on a network drive waits longer. The drive names nobody who writes to it, so
a coordinator confirms the sign-up in «Personas» before her computer countersigns the key (UC-44
E2.4, D-1003). The ``Person`` record of the sign-up lies in the file that waits, so
``SignUpsToConfirm`` gives it to the event bus ahead of the countersignature (D-1114).
"""

import json
from collections.abc import Sequence

from pacha.shared_kernel.bus import WaitingRecord
from pacha.shared_kernel.enumerations import NoticeKind, Role, StorageKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.key_trust import (
    WaitingRegistration,
    refused,
    waiting_person_records,
    waiting_registrations,
    waiting_sign_ups,
)
from pacha.synchronisation.ports import StampChecker
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.store import MembershipRows


class WaitingKeyNotices:
    """Hands the shell a notice of each new key that waits, if this computer's person coordinates.

    Once the registration counts, the shell's own reaction lists the same notice for the
    coordinators whose computers never saw it wait. The new key's fingerprint names the notice on
    both paths, and both write the same text, so each coordinator has one notice for each key.
    """

    def __init__(self, own: OwnFile, *, clock: TrustedClock, notices: StoreNotices) -> None:
        """Set the notices over the module's file and the shell's list.

        Args:
            own: The module's own file, which holds the waiting files and the roles.
            clock: The trusted clock, which dates the roles in force (D-371).
            notices: The Desktop shell's notices.
        """
        self._own = own
        self._clock = clock
        self._notices = notices

    def tell(self, member: PersonId) -> None:
        """Hand the shell every new key that waits, at the end of each exchange.

        Each exchange hands the notice again while the key waits, and the shell lists nothing new
        (C52 of D-1079).

        Args:
            member: The person of this computer. Only a coordinator in force hears, and never of
                a computer that she added herself.
        """
        roles = MembershipRows(self._own.connection).roles_in_force(member, self._clock.now())
        # The Rust check runs over every file that waits with a registration of its key, so an
        # annotator's computer, which tells nobody, never starts it (D-1046).
        if Role.COORDINATOR not in roles:
            return
        for key, waiting in waiting_registrations(self._own).items():
            if waiting.record.author == member or not _adds_a_computer(waiting):
                continue
            # A coordinator's computer already answered a refused key, whose files keep waiting
            # here for good (UC-10 E15).
            if not refused(self._own, key):
                self._notices.tell(member, NoticeKind.COMPUTER_ADDED, _text(waiting), key)


class SignUpsToConfirm:
    """The sign-ups that this computer's person confirms or removes, if she is a coordinator.

    They stand on the network drive of her organisation alone. A web storage names the account
    that wrote a file, so there the countersigning check needs no word from her (UC-10 E15).
    """

    def __init__(
        self, own: OwnFile, outbox: RecordOutbox, clock: TrustedClock, stamps: StampChecker
    ) -> None:
        """Say where the sign-ups wait, and what tells who this computer's person is.

        Args:
            own: The module's own file, which holds the waiting files, the people and the roles.
            outbox: The outbox, which remembers every key of this computer.
            clock: The trusted clock, which dates the roles in force (D-371).
            stamps: The check of a notary's stamp, which orders two files that claim one person.
        """
        self._own = own
        self._outbox = outbox
        self._clock = clock
        self._stamps = stamps

    def records(self) -> Sequence[WaitingRecord]:
        """List the ``Person`` record of each sign-up that she can confirm now.

        Returns:
            The records; none on a web storage or on the computer of anyone but a coordinator.
        """
        storage = ClientRows(self._own.connection).folder_storage()
        if storage is not StorageKind.NETWORK_DRIVE or not self._serves_a_coordinator():
            return ()
        return [sign_up.record for sign_up in waiting_sign_ups(self._own, self._stamps)]

    def lapsed(self) -> Sequence[WaitingRecord]:
        """List the ``Person`` records that wait here and that she cannot confirm, or not any more.

        A sign-up stops standing when a coordinator refuses its key, or when a second file claims
        its person. The modules may have applied its record before, so the exchange lets them drop
        the rows that it gave. The list leaves out a person whom a coordinator removed: her
        removal already took her row, and dropping the record again would make each module that
        applied it replay all its records.

        Returns:
            The records, which a module that never applied them ignores.
        """
        standing = {item.fingerprint for item in self.records()}
        rows = MembershipRows(self._own.connection)
        return [
            item
            for item in waiting_person_records(self._own)
            if item.fingerprint not in standing and not rows.is_removed(item.record.author)
        ]

    def _serves_a_coordinator(self) -> bool:
        rows = MembershipRows(self._own.connection)
        now = self._clock.now()
        return any(
            Role.COORDINATOR in rows.roles_in_force(person, now) and self._outbox.remembers_key(key)
            for person, key in rows.people_with_keys()
        )


def _adds_a_computer(waiting: WaitingRegistration) -> bool:
    # A sign-up registers a person's first key and names no command. Its own notice says that a
    # member awaits a role, so this one would tell the coordinators twice of one sign-up.
    return waiting.body.act is not None


def _text(waiting: WaitingRegistration) -> str:
    # The window draws a new key after a restore apart from a second computer, so the text names
    # the command beside the person (UC-10 E12.3, V6.1).
    named = waiting.body.model_dump(mode="json", include={"person", "act"})
    return json.dumps(named, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
