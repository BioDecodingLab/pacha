"""This computer's records that have not arrived yet, for the event bus.

The bus applies what this computer made before the notaries stamp it, so that a person sees her
own answers at once. ``ThisComputersWaiting`` gives those records from the outbox and from this
computer's files that wait for a stamp, and a coordinator's sign-ups to confirm after them.
"""

from collections.abc import Iterator

from pacha.shared_kernel.bus import WaitingRecord, WaitingRecords
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.services import RecordOutbox
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_store import ExchangeStore, OwnWaitingRecords
from pacha.synchronisation.waiting_keys import SignUpsToConfirm


class ThisComputersWaiting(WaitingRecords):
    """This computer's records that have not arrived, with its folders read anew at every call.

    A founding or a role opens folders while the core runs, so the bus asks the plan each time.
    On a coordinator's computer, the sign-ups that she can confirm follow them (UC-44 E2.4).
    """

    def __init__(
        self,
        own: OwnFile,
        outbox: RecordOutbox,
        folders: FolderPlan,
        sign_ups: SignUpsToConfirm | None = None,
    ) -> None:
        """Keep where the waiting records lie.

        Args:
            own: The module's own file.
            outbox: The outbox, which holds the records not yet sent.
            folders: The folders that this computer writes.
            sign_ups: The sign-ups that a coordinator can confirm; None for a reader that asks
                only for what this computer made.
        """
        self._own = own
        self._outbox = outbox
        self._folders = folders
        self._sign_ups = sign_ups

    def waiting(self) -> Iterator[WaitingRecord]:
        """List the waiting records, in the order this computer made them, then the sign-ups.

        Yields:
            The records in the outbox and in this computer's files that wait for their stamps,
            each with the fingerprint of its stored line. The ``Person`` record of each sign-up
            that a coordinator can confirm follows.
        """
        yield from self._in_the_folders().waiting()
        # The bus applies each record before it asks for the next. After a replay has cleared the
        # rows, the sign-ups therefore read the roles and the removals that still wait above.
        if self._sign_ups is not None:
            yield from self._sign_ups.records()

    def completes_history(self) -> bool:
        """Tell whether the waiting list and the history together hold every record."""
        return self._in_the_folders().completes_history()

    def _in_the_folders(self) -> OwnWaitingRecords:
        store = ExchangeStore(self._own)
        return OwnWaitingRecords(store, self._outbox, self._folders.written())
