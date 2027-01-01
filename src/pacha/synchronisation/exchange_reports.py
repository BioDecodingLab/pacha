"""What the window reads of this computer's exchanges: the last one, its success and its refusals.

The exchange log, the received files, the refused acts and the uploaded media sit in the module's
own file, so the queries of UC-10 read them there and change nothing (D-1057). The following
rules shape their results:

- Only an exchange that completed sent what waited and received everyone's records. The report
  therefore describes the last exchange that completed, and its end gives the time of the last
  synchronisation (UC-10 E1 to E3, UC-51 E1.1).
- An exchange that stops halfway may leave the records that it received to the next one that
  completes (UC-10 E2). The changed fields of the report therefore cover every exchange since the
  one that completed before, while its counts are those of the completed exchange alone.
- Every outcome but «unreachable» reached the store, so the time offline counts from the end of
  the last exchange with another outcome (UC-02 E3).
- An exchange refuses an act once it has seen the act's file, so the refused acts of an exchange
  are those whose file this computer first saw between the exchange's start and end.
- The media go up right after the exchange's own row is written, so the media of an exchange are
  those whose upload check matched from its start until the next exchange started.
"""

import datetime as dt
import sqlite3
import uuid
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.dtos import RecordFileRef, RefusedAct
from pacha.shared_kernel.enumerations import ExchangeOutcome as ShownOutcome
from pacha.shared_kernel.enumerations import RefusedActReason
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.views import ExchangeLog
from pacha.synchronisation.exchange_store import ExchangeOutcome, FileState

# The time offline after which PACHA reminds a person, once, that her answers count only when
# they arrive (UC-02 E3.1).
REMINDER_AFTER: Final = dt.timedelta(hours=1)

# The outcome that the window shows for each outcome that the exchange logs (UC-10 E1 to E3).
# The log keeps its own words, so this table is the one place that joins the two lists. An
# exchange that meets UC-10 E12 logs nothing, so the service gives NewKeyNeeded on its own.
_SHOWN: Final = MappingProxyType(
    {
        ExchangeOutcome.COMPLETED: ShownOutcome.SUCCEEDED,
        ExchangeOutcome.UNREACHABLE: ShownOutcome.NOT_CONNECTED,
        ExchangeOutcome.STOPPED: ShownOutcome.STOPPED_HALFWAY,
        ExchangeOutcome.REFUSED: ShownOutcome.STORE_REFUSED,
        ExchangeOutcome.FULL: ShownOutcome.STORE_FULL,
    }
)

# The statements are whole literals, so no outside value reaches them; values travel as
# parameters. A copy of a file at another path keeps the fingerprint of the accepted row, so
# each record joins the one accepted row of its file.
_LAST: Final = (
    "SELECT id, started_at, finished_at, sent_records, received_records, outcome FROM exchange_log"
    " ORDER BY started_at DESC, finished_at DESC LIMIT 1"
)
_LAST_COMPLETED: Final = (
    "SELECT id, started_at, finished_at, sent_records, received_records, outcome FROM exchange_log"
    " WHERE outcome = ? ORDER BY started_at DESC, finished_at DESC LIMIT 1"
)
# The exchange ?1 and those since the one that completed before it, the oldest first. Each outcome
# counts, since a connection may also drop after the first files came down.
_SINCE_THE_ONE_BEFORE: Final = (
    "SELECT id, started_at FROM exchange_log WHERE started_at <= ?1 AND started_at > COALESCE("
    "(SELECT MAX(started_at) FROM exchange_log WHERE outcome = ?2 AND started_at < ?1), '')"
    " ORDER BY started_at"
)
_NEXT_START: Final = "SELECT MIN(started_at) FROM exchange_log WHERE started_at > ?"
_LAST_SUCCESS: Final = "SELECT MAX(finished_at) FROM exchange_log WHERE outcome = ?"
_LAST_REACHED: Final = "SELECT MAX(finished_at) FROM exchange_log WHERE outcome <> ?"
_LAST_SUCCESS_OF_KEY: Final = (
    "SELECT MAX(finished_at) FROM exchange_log WHERE outcome = ? AND computer_key = ?"
)
_REFUSED_SEEN_BETWEEN: Final = (
    "SELECT COUNT(*) FROM refused_act JOIN record ON record.id = refused_act.id"
    " WHERE (SELECT MIN(seen_at) FROM received_file WHERE fingerprint = record.file)"
    " BETWEEN ? AND ?"
)
_MEDIA_CHECKED_SINCE: Final = "SELECT COUNT(*) FROM uploaded_medium WHERE checked_at >= ?"
_MEDIA_CHECKED_BETWEEN: Final = (
    "SELECT COUNT(*) FROM uploaded_medium WHERE checked_at >= ? AND checked_at < ?"
)
_REFUSED_ACTS: Final = (
    "SELECT record.id, record.author, record.arrived_at, received_file.file_key,"
    " received_file.folder, received_file.number, refused_act.reason FROM refused_act"
    " JOIN record ON record.id = refused_act.id"
    " JOIN received_file ON received_file.fingerprint = record.file AND received_file.state = ?"
    " WHERE refused_act.coordinator_may_count = 0 ORDER BY record.arrived_at, record.id"
)


@dataclass(frozen=True, slots=True)
class LoggedExchange:
    """One exchange of this computer, as its row in the exchange log keeps it.

    Attributes:
        identifier: The row's identifier.
        started_at: When the exchange began, by the trusted clock.
        finished_at: When it ended.
        sent_records: The records of the files it sent.
        received_records: The records of the files it received.
        outcome: How it ended.
    """

    identifier: uuid.UUID
    started_at: dt.datetime
    finished_at: dt.datetime
    sent_records: int
    received_records: int
    outcome: ExchangeOutcome


def shown_outcome(outcome: ExchangeOutcome) -> ShownOutcome:
    """Give the outcome that the window shows for a logged outcome.

    Args:
        outcome: How an exchange ended, in the log's words.

    Returns:
        The same outcome in the words of the window's status, such as NotConnected for an
        exchange that could not reach the store.
    """
    return _SHOWN[outcome]


def offline_for(now: dt.datetime, last_reached: dt.datetime | None) -> dt.timedelta:
    """Give how long this computer has gone without an exchange that reached the store.

    A computer that has never reached the store has no time to count from, so it reads as offline
    for no time and gets no reminder.

    Args:
        now: The trusted time of the reading.
        last_reached: The end of the last exchange that reached the store, or None.

    Returns:
        The time since that end; for example, 70 minutes when it ended at 10:00 and now is 11:10.
    """
    return dt.timedelta(0) if last_reached is None else now - last_reached


def reminder_due(offline: dt.timedelta) -> bool:
    """Tell whether a person offline for this long sees the reminder of UC-02 E3.1.

    Args:
        offline: The time since the last exchange that reached the store.

    Returns:
        True from one hour offline onward.
    """
    return offline >= REMINDER_AFTER


class ExchangeReads:
    """The reads of the exchange log and of the refused acts, over the module's own file."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Read through one connection to the module's own file.

        Args:
            connection: The connection, inside a transaction that the caller holds.
        """
        self._connection = connection

    def last(self) -> LoggedExchange | None:
        """Give the exchange that started last, or None before the first one ended."""
        return _logged(self._connection.execute(_LAST).fetchone())

    def last_completed(self) -> LoggedExchange | None:
        """Give the exchange that completed last, or None while none has completed."""
        completed = (to_column(ExchangeOutcome.COMPLETED),)
        return _logged(self._connection.execute(_LAST_COMPLETED, completed).fetchone())

    def reported_with(self, completed: LoggedExchange) -> list[ExchangeLog]:
        """Give the exchanges whose changed fields the report of a completed exchange lists.

        Args:
            completed: The exchange that completed.

        Returns:
            Every exchange since the one that completed before it, and the exchange itself last.
        """
        bounds = (to_column(completed.started_at), to_column(ExchangeOutcome.COMPLETED))
        return [
            ExchangeLog(
                identifier=uuid.UUID(str(identifier)),
                started_at=dt.datetime.fromisoformat(str(started)),
            )
            for identifier, started in self._connection.execute(_SINCE_THE_ONE_BEFORE, bounds)
        ]

    def last_reached(self) -> dt.datetime | None:
        """Give the end of the last exchange that reached the store, or None before the first."""
        unreachable = (to_column(ExchangeOutcome.UNREACHABLE),)
        row = self._connection.execute(_LAST_REACHED, unreachable).fetchone()
        return None if row is None or row[0] is None else dt.datetime.fromisoformat(str(row[0]))

    def last_success(self, key: ComputerKeyId | None = None) -> dt.datetime | None:
        """Give the end of the last exchange that completed.

        Args:
            key: The computer key whose exchanges count, or None for every key of this computer.
                A computer restored from a backup logs under its old key and then its new one
                (UC-10 E12).

        Returns:
            That end, or None while no exchange has completed.
        """
        completed = to_column(ExchangeOutcome.COMPLETED)
        row = (
            self._connection.execute(_LAST_SUCCESS, (completed,))
            if key is None
            else self._connection.execute(_LAST_SUCCESS_OF_KEY, (completed, key))
        ).fetchone()
        return None if row is None or row[0] is None else dt.datetime.fromisoformat(str(row[0]))

    def refused_in(self, exchange: LoggedExchange) -> int:
        """Count the refused acts whose file this computer first saw during an exchange.

        Args:
            exchange: The exchange whose window of time bounds the first sight of each file.

        Returns:
            The number of acts that the arrival check refused from those files (UC-10 E8.1).
        """
        bounds = (to_column(exchange.started_at), to_column(exchange.finished_at))
        return int(self._connection.execute(_REFUSED_SEEN_BETWEEN, bounds).fetchone()[0])

    def media_sent_in(self, exchange: LoggedExchange) -> int:
        """Count the media whose upload check matched from an exchange's start to the next start.

        Args:
            exchange: The exchange whose media go up right after its own row.

        Returns:
            The number of media files sent.
        """
        start = to_column(exchange.started_at)
        row = self._connection.execute(_NEXT_START, (start,)).fetchone()
        if row is None or row[0] is None:
            return int(self._connection.execute(_MEDIA_CHECKED_SINCE, (start,)).fetchone()[0])
        bounds = (start, str(row[0]))
        return int(self._connection.execute(_MEDIA_CHECKED_BETWEEN, bounds).fetchone()[0])

    def refused_acts(self) -> list[RefusedAct]:
        """List the refused acts that no coordinator can count, in arrival order.

        An act that arrived after its author's access or role ended stays out, since the
        coordinators hear of it in a notice and may count it (UC-10 E9.1, CE-7).

        Returns:
            One item for each such act, with the file that carried it and the key that signed
            that file (UC-10 E18.1, E23.1).
        """
        rows = self._connection.execute(_REFUSED_ACTS, (to_column(FileState.ACCEPTED),))
        return [_refused_act(row) for row in rows.fetchall()]


def _logged(row: tuple[object, ...] | None) -> LoggedExchange | None:
    if row is None:
        return None
    identifier, started, finished, sent, received, outcome = row
    return LoggedExchange(
        identifier=uuid.UUID(str(identifier)),
        started_at=dt.datetime.fromisoformat(str(started)),
        finished_at=dt.datetime.fromisoformat(str(finished)),
        sent_records=int(str(sent)),
        received_records=int(str(received)),
        outcome=ExchangeOutcome(str(outcome)),
    )


def _refused_act(row: tuple[object, ...]) -> RefusedAct:
    identifier, author, arrived, key, folder, number, reason = row
    cause = RefusedActReason(str(reason))
    signer = ComputerKeyId(str(key))
    return RefusedAct(
        record_file=RecordFileRef(computer_key=signer, folder=str(folder), number=int(str(number))),
        # PACHA keeps the identifier of a record it cannot read, but the record itself names
        # nothing that the window could show, so the act shows without it (UC-10 E23.1).
        record=None
        if cause is RefusedActReason.UNREADABLE
        else RecordId(uuid.UUID(str(identifier))),
        author=PersonId(uuid.UUID(str(author))),
        computer_key=signer,
        reason=cause,
        arrived_at=dt.datetime.fromisoformat(str(arrived)),
    )
