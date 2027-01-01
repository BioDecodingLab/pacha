"""Whether the cloud store answered this computer's last exchange (CE-4, D-583).

A silent store is a cloud store that does not answer. Answers, flags and messages then wait in the
outbox, and every other act that needs the store says so and saves nothing (D-370). Each exchange
begins with the store's answer about the shared folder, which a thread apart waited for, so its end
tells whether the store answers. ``StoreSilence`` keeps that finding in the module's own file, and
``StoreRoomView.answers`` gives it to the local API's enforcement point (D-1057). No act asks the
store itself, because rclone may try a silent web storage for minutes while the person waits.

A finding lasts until the next exchange, which the clock, an urgent act or the person's own
request starts. PACHA does not retry before that (CE-4). No exchange runs on a computer without its
signing key, so a finding belongs to the key whose exchange met the silence and counts only while
the computer holds that key. A copy of a data folder therefore still makes its new key (UC-10 E12).
"""

from enum import StrEnum
from typing import Final

from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreTokenRefusedError,
    StorageTellsNothingError,
    StoredFileMissingError,
)

_KEEP: Final = "INSERT OR REPLACE INTO store_silence (id, computer_key) VALUES (1, ?)"
_CLEAR: Final = "DELETE FROM store_silence"

# A store that refuses a write or the sign-in, has no room, finds no such file or tells nothing of
# it did answer.
_ANSWERS: Final = (
    CloudStoreRefusedError,
    CloudStoreTokenRefusedError,
    StorageTellsNothingError,
    StoredFileMissingError,
)


class ActWhileStoreSilent(StrEnum):
    """What an operation does while the cloud store does not answer, as its contract says."""

    REFUSES = "Refuses"
    """The act cannot be recorded, shared or written, so it says so and saves nothing."""
    WAITS = "Waits"
    """The act saves, and its records wait in the outbox until the store answers."""
    ANSWERS = "Answers"
    """The query answers with what this computer holds."""


def is_silence(error: CloudStoreError) -> bool:
    """Tell whether a failure of the store means that the store did not answer.

    rclone answers in the place of a web storage or a network drive that it cannot reach, so a
    failure without a known reply counts as a silence, as ``CloudStoreUnreachableError`` does.

    Args:
        error: The failure that ended an exchange.

    Returns:
        False for a refusal, a refused sign-in, a full store, a missing file and an answer that
        tells nothing, which are answers; True otherwise.
    """
    return not isinstance(error, _ANSWERS)


class StoreSilence:
    """Keeps whether the store was silent, in Synchronisation and membership's own file.

    No record gives the row, so the subscriber's replay never clears it. An update that rebuilds
    the file does, and the next exchange keeps the finding again (S2 of D-1061).
    """

    def __init__(self, own: OwnFile, key: ComputerKeyId) -> None:
        """Keep the finding in the module's own file.

        Args:
            own: The module's own file, open for writing.
            key: The key of the computer that exchanges, to which each silence belongs.
        """
        self._own = own
        self._key = key

    def keep(self, *, silent: bool) -> None:
        """Keep what an exchange found, in the place of what the exchange before it found.

        Args:
            silent: Whether the store did not answer the exchange.
        """
        with self._own.transaction() as connection:
            if silent:
                connection.execute(_KEEP, (to_column(self._key),))
            else:
                connection.execute(_CLEAR)
