"""This computer's key as the core reads it before each call, and the clock of a module without it.

A record names its computer's key (D-580), so every module but Synchronisation and membership
dates nothing until the core holds that key. The core reads the key before each call and gets
one of the following three answers:

- The key, once a founding or a sign-up made it and the secure store holds its private part.
- None on a computer of no organisation, whose other modules get ``BEFORE_A_KEY``.
- ``KeyUnread.SECURE_STORE_SILENT`` while the secure store has not answered since the start, whose
  other modules get ``WHILE_THE_KEY_IS_UNREAD`` (D-885).

These parts keep a file of their own, so that ``core.py`` stays under Pylint's limit of 1,000
lines without a silenced check.
"""

import datetime as dt
from dataclasses import dataclass
from enum import Enum
from typing import Final, Protocol

from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.services import MarkedTime, TrustedClock
from pacha.synchronisation.ports import SecretStoreError


class KeyInForce(Protocol):
    """Gives this computer's key at the moment of a call."""

    def key(self) -> ComputerKeyId | None:
        """Give the key, or None before this computer founded or joined an organisation."""


@dataclass(frozen=True, slots=True)
class FixedKey:
    """The key of a core whose key never changes, as a test composes it.

    Attributes:
        fixed: The key that every act names.
    """

    fixed: ComputerKeyId

    def key(self) -> ComputerKeyId:
        """Give the fixed key.

        Returns:
            The key.
        """
        return self.fixed


class KeyUnread(Enum):
    """Why the core holds no key on a computer that may hold one."""

    SECURE_STORE_SILENT = "the secure store has not answered since the start"


type KeyRead = ComputerKeyId | KeyUnread | None
"""What the core read of this computer's key: the key, None for a computer without one, or why
the key is unread."""


class SilentSecureStore:
    """The trusted clock of a module that may not date anything while the key is unread.

    A computer of an organisation whose secure store has not answered since the start holds a key
    that the core cannot read, and every record must name that key (D-580). This clock refuses
    with the secure store's own error, which the local API answers with 503
    ``SecureStoreUnavailable``, so the window names the secure store as the cause, never the time
    (D-885). The core reads the key again before the next call and composes the services with it
    once the store answers.
    """

    _REFUSAL: Final = "the secure store has not given this computer's key since the start"

    def now(self) -> dt.datetime:
        """Refuse to give a time, since a record would name no key.

        Raises:
            SecretStoreError: Always.
        """
        raise SecretStoreError(self._REFUSAL)

    def marked_now(self) -> MarkedTime:
        """Refuse to give a marked time, since a record would name no key.

        Raises:
            SecretStoreError: Always.
        """
        raise SecretStoreError(self._REFUSAL)


NO_COMPUTER_KEY: Final = ComputerKeyId("")
"""The key of a computer that has founded or joined no organisation, and so holds no key.

A record names its computer's key by the key's fingerprint of 64 hexadecimal digits (D-580), and
``Record`` refuses this empty text by that pattern. A module reads the trusted time before it
makes a record, and a module composed without a key gets a clock that refuses, so an act answers
503 before the key matters."""

BEFORE_A_KEY: Final = NoTrustedTime()
"""The clock of every module but Synchronisation and membership before this computer holds a key.

A record names its computer's key (D-580), so an act of another module answers 503 until a
founding or a sign-up makes the key, which ``this_computer`` then reads. Synchronisation and
membership reads the trusted time before then, since its founding and its sign-up date the
records that make the key."""

WHILE_THE_KEY_IS_UNREAD: Final = SilentSecureStore()
"""The clock of every module but Synchronisation and membership while the secure store is silent.

An act of another module answers 503 ``SecureStoreUnavailable`` until the store gives the key."""


def key_in_force(keys: KeyInForce, last: KeyRead) -> KeyRead:
    """Read this computer's key, or keep the last reading while the secure store is silent.

    Args:
        keys: Where the key is read.
        last: What the last reading gave, or None at the start.

    Returns:
        The key or None, as the secure store gives it now; while the store does not answer, the
        last key, or ``KeyUnread.SECURE_STORE_SILENT`` when no key was read before.
    """
    try:
        return keys.key()
    except SecretStoreError:
        # A query needs no key, so it keeps answering; an act that signs meets the secure
        # store's refusal itself and answers 503 (D-885). Without a key read before, the core
        # cannot name the key that a record needs, so the act must meet that refusal too.
        return KeyUnread.SECURE_STORE_SILENT if last is None else last


def clock_of_others(key: KeyRead, clock: TrustedClock) -> TrustedClock:
    """Give the clock of every module but Synchronisation and membership for the key read.

    Args:
        key: What the core read of this computer's key.
        clock: The running core's trusted clock.

    Returns:
        ``clock`` once the key is read, ``BEFORE_A_KEY`` without a key, and
        ``WHILE_THE_KEY_IS_UNREAD`` while the secure store has not answered since the start.
    """
    if key is None:
        return BEFORE_A_KEY
    if key is KeyUnread.SECURE_STORE_SILENT:
        return WHILE_THE_KEY_IS_UNREAD
    return clock
