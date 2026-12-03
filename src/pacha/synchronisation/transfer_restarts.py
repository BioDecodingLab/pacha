"""The restart of a cancelled upload, as Media's record of the restart gives it (UC-50 V5).

A person who cancels a card's upload, or dismisses it after a failure or an interruption, keeps
its task listed, cancelled and with a daily reminder, until its photos are in the cloud store
(UC-50 V4.2; D-575, D-936). She starts it again through Media's act restart_photo_transfer,
whose record «PhotoTransfer» names the task. Once that record arrives and counts,
Synchronisation and membership marks the card's upload restarted and notes the card, so the
next exchange goes on with the same task, skips the files already up, and finishes the task
once every file is up (pacha.synchronisation.media_upload). Until then the card stays held
(CE-2 of the use cases).
"""

import uuid
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import AnyHandlerFactory
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import TaskId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.card_changes import ChangedCards
from pacha.synchronisation.media_upload import UploadTasks

# Synchronisation may not import Media (C14 of D-1066), so it names Media's record type and the
# field of the task by the text that the record carries.
PHOTO_TRANSFER: Final = "PhotoTransfer"
"""The type of Media's record of a restarted photo transfer, which names its task in «task»."""


class TransferRestartHandler:
    """Starts a cancelled upload again when the record of its restart arrives (D-1056)."""

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Restart the upload of the card whose task the record names, once it arrived.

        The restart counts once its record arrives (D-370), so a record that waits or failed
        its check restarts nothing. Only restart_photo_transfer writes the type, always with
        the status Running, so the handler reads the task alone. A task lives in one computer's
        list, so only that computer finds a card for it; every other computer changes nothing.
        A body without a readable task restarts nothing, since a handler that raised would hold
        every later record back for good.

        Args:
            record: The record.
            arrival: The record's arrival key, or None while it waits.
        """
        if arrival is None or record.verdict is not Verdict.COUNTS:
            return
        named = record.body.get("task")
        if not isinstance(named, str):
            return
        try:
            task = TaskId(uuid.UUID(named))
        except ValueError:
            return
        card = UploadTasks(self._own).restart(task, arrival)
        if card is not None:
            # The upload reads only the noted cards, so the restart notes its card (D-379).
            ChangedCards(self._own).note(card, record.identifier)


HANDLERS: Final[Mapping[str, AnyHandlerFactory[OwnFile]]] = MappingProxyType(
    {PHOTO_TRANSFER: TransferRestartHandler}
)
"""The handler of Media's record of a restarted photo transfer."""
