"""The core's reading of this computer's key picks the clock of every module but one (D-580, D-885).

A key read gives the trusted clock, no key gives the clock that refuses for want of time, and a
secure store silent since the start gives the clock that refuses with the secure store's error.
"""

from collections.abc import Callable
from typing import Final

import pytest

from pacha.local_api.key_in_force import (
    BEFORE_A_KEY,
    WHILE_THE_KEY_IS_UNREAD,
    FixedKey,
    KeyRead,
    KeyUnread,
    SilentSecureStore,
    clock_of_others,
    key_in_force,
)
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.synchronisation.ports import SecretStoreError
from tests.support.annotation import KEY
from tests.support.clock import FakeClock

_OLDER_KEY: Final = ComputerKeyId("b" * 64)


class _SilentKeys:
    """A secure store that refuses every reading of the key."""

    def key(self) -> ComputerKeyId | None:
        """Refuse, as a locked keyring does.

        Raises:
            SecretStoreError: Always.
        """
        message = "the test's secure store does not answer"
        raise SecretStoreError(message)


@pytest.mark.parametrize(
    ("last", "expected"),
    [
        (None, KeyUnread.SECURE_STORE_SILENT),
        (KeyUnread.SECURE_STORE_SILENT, KeyUnread.SECURE_STORE_SILENT),
        (_OLDER_KEY, _OLDER_KEY),
    ],
)
def test_a_silent_secure_store_keeps_the_last_key_or_leaves_the_key_unread(
    last: KeyRead, expected: KeyRead
) -> None:
    assert key_in_force(_SilentKeys(), last) == expected


def test_a_secure_store_that_answers_gives_its_key_whatever_the_last_reading_gave() -> None:
    assert key_in_force(FixedKey(KEY), KeyUnread.SECURE_STORE_SILENT) == KEY


def test_each_reading_of_the_key_gives_other_modules_their_clock() -> None:
    clock = FakeClock()

    assert clock_of_others(KEY, clock) is clock
    assert clock_of_others(None, clock) is BEFORE_A_KEY
    assert clock_of_others(KeyUnread.SECURE_STORE_SILENT, clock) is WHILE_THE_KEY_IS_UNREAD


@pytest.mark.parametrize("read", [SilentSecureStore.now, SilentSecureStore.marked_now])
def test_now_and_marked_now_refuse_with_the_secure_store_error_while_the_key_is_unread(
    read: Callable[[SilentSecureStore], object],
) -> None:
    with pytest.raises(SecretStoreError, match="has not given this computer's key"):
        read(SilentSecureStore())
