"""The new computer keys that wait for a countersignature, which every coordinator hears of.

A person who adds a computer, or restores one from a backup, registers its new key, and PACHA
tells the coordinators (UC-44 V4.1, UC-10 E12.3, D-361). Every computer keeps the new key's files
unapplied until a coordinator's computer countersigns the registration (D-954), so the shell's
reactions, which hear only of applied records, cannot tell the coordinators yet. Each
coordinator's computer therefore finds the registration among its own waiting files and tells its
own person. The notice travels through the port ``StoreNotices`` to the Desktop shell, whose code
alone writes the shell's file (D-1057, D-1059). The notice trusts no key, since the countersigning
check alone decides whose key it is (UC-10 E15).
"""

import json

from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.key_trust import WaitingRegistration, refused, waiting_registrations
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


def _adds_a_computer(waiting: WaitingRegistration) -> bool:
    # A sign-up registers a person's first key and names no command. Its own notice says that a
    # member awaits a role, so this one would tell the coordinators twice of one sign-up.
    return waiting.body.act is not None


def _text(waiting: WaitingRegistration) -> str:
    # The window draws a new key after a restore apart from a second computer, so the text names
    # the command beside the person (UC-10 E12.3, V6.1).
    named = waiting.body.model_dump(mode="json", include={"person", "act"})
    return json.dumps(named, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
