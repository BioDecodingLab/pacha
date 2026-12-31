"""The shared scene of the seven exchange queries of UC-10, over one founder's computer.

The founder's computer logs four exchanges under its registered key: one that completed from
8:10 to 8:12, one that completed from 9:00 to 9:01 with 2 records sent and 5 received, one from
9:10 to 9:11 that found the store full, and one from 9:20 to 9:21 that could not reach it. The
arrival check refused two answers of Iker's, from files 1 and 2 of his key in the shared folder:

- One from file 2, stamped at 8:40, which this computer first saw at 9:00:30.
- One from file 1, first seen at 8:11, whose repeated copy this computer saw at 9:00:40.

One photo went up at 9:01:30, after the second exchange, and another at 9:25, after the last
one began. A binding reads each result against these rows, which the test writes as the exchange
writes them, never through the query under test (D-1047).
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import (
    RefusedActReason,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record
from pacha.synchronisation.exchange_store import (
    ExchangeEntry,
    ExchangeOutcome,
    ExchangeStore,
    FileState,
)
from tests.contracts.operations.contract import ContractWorld
from tests.support.clock import START
from tests.support.founding import SHARED, FoundingWorld, founder_id, founding_world
from tests.support.key_registrations import keep_arrived_in_file
from tests.support.people import record_by
from tests.support.query_world import Precondition, QueryWorld, Result

# The key that signed Iker's file, which no person of the scene holds.
IKER_KEY: Final = ComputerKeyId("1c" * 32)
IKER: Final = PersonId(uuid.UUID("018f0000-0000-7000-8000-00000000001c"))
# The folder of every file of the scene, as keep_arrived_in_file writes it.
FOLDER: Final = "shared-folder"
# When the computer first saw the file of the answer that the 9:01 report counts.
FIRST_SEEN: Final = START.replace(hour=9, minute=0, second=30)
# When the arrival check refused that answer: the later stamp of its file, before 9:00.
STAMPED: Final = START.replace(hour=8, minute=40)


def at(hour: int, minute: int, second: int = 0) -> dt.datetime:
    """Give a time of the scene's day; the hour 9 and the minute 1 give 9:01.

    Returns:
        The instant, in UTC.
    """
    return START.replace(hour=hour, minute=minute, second=second)


def key_of(world: FoundingWorld) -> ComputerKeyId:
    """Give the key that the computer registered at its founding, under which it logs.

    Args:
        world: The founded computer.

    Returns:
        The key of the one row of ``computer_key`` that the founding wrote.
    """
    row = world.own.connection.execute("SELECT computer_key FROM computer_key").fetchone()
    return ComputerKeyId(str(row[0]))


def log(
    world: FoundingWorld,
    window: tuple[dt.datetime, dt.datetime],
    outcome: ExchangeOutcome,
    counts: tuple[int, int] = (0, 0),
) -> None:
    """Write one row of the exchange log, as an exchange that ended writes it.

    Args:
        world: The computer.
        window: When the exchange started and ended.
        outcome: How it ended.
        counts: The records it sent and received.
    """
    started, finished = window
    sent, received = counts
    ExchangeStore(world.own).log(
        ExchangeEntry(
            key=key_of(world),
            started_at=started,
            finished_at=finished,
            trigger=SynchronisationTrigger.REQUEST,
            scope=SynchronisationScope.RECORDS_AND_MEDIA,
            sent_files=min(sent, 1),
            sent_records=sent,
            received_files=min(received, 1),
            received_records=received,
            outcome=outcome,
            reason=None if outcome is ExchangeOutcome.COMPLETED else "the store did not answer",
        )
    )


def refuse(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One argument for each fact of the refused act.
    world: FoundingWorld,
    record: Record,
    times: tuple[dt.datetime, dt.datetime],
    reason: RefusedActReason = RefusedActReason.ACT_NOT_ALLOWED,
    *,
    number: int = 1,
    may_count: bool = False,
    folder: str = FOLDER,
) -> None:
    """Keep a record that a file of Iker's key carried, refused by the arrival check.

    Args:
        world: The computer.
        record: The record.
        times: The file's later stamp, then the time this computer first saw the file. A file
            sent while this computer was offline arrives well before this computer sees it.
        reason: Why the check refused it.
        number: The file's number in the series of Iker's key in the shared folder.
        may_count: Whether a coordinator may count the act, since it only arrived too late.
        folder: The folder that the first line of its file names.
    """
    stamped, seen = times
    keep_arrived_in_file(
        world.own, record, IKER_KEY, arrived_at=stamped, counts=False, folder=folder
    )
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE received_file SET seen_at = ?, number = ?"
            " WHERE fingerprint = (SELECT file FROM record WHERE id = ?)",
            (to_column(seen), number, str(record.identifier)),
        )
        connection.execute(
            "INSERT INTO refused_act (id, record, reason, coordinator_may_count)"
            " VALUES (?, ?, ?, ?)",
            (str(record.identifier), str(record.identifier), reason.value, int(may_count)),
        )


def copy_back(world: FoundingWorld, record: Record, seen_at: dt.datetime) -> None:
    """Keep a repeated copy of a record's file at another path, as the exchange keeps one.

    Args:
        world: The computer.
        record: A record of the file that someone copied back into the store (UC-10 E17).
        seen_at: When this computer saw the copy.
    """
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO received_file (path, file_key, folder, number, fingerprint, state,"
            " reason, arrived_at, seen_at, content) SELECT path || '.copy', file_key, folder,"
            " number, fingerprint, ?, reason, arrived_at, ?, NULL FROM received_file"
            " WHERE fingerprint = (SELECT file FROM record WHERE id = ?)",
            (to_column(FileState.REPEATED), to_column(seen_at), str(record.identifier)),
        )


def upload(world: FoundingWorld, checked_at: dt.datetime) -> None:
    """Keep one photo whose upload check matched at a time.

    Args:
        world: The computer.
        checked_at: When the check of the upload matched.
    """
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO uploaded_medium (medium, checked_at) VALUES (?, ?)",
            (str(uuid.uuid4()), to_column(checked_at)),
        )


def arrange(world: FoundingWorld) -> None:
    """Write the scene's four exchanges, its two refused answers and its two uploaded photos.

    Args:
        world: The founded computer.
    """
    log(world, (at(8, 10), at(8, 12)), ExchangeOutcome.COMPLETED)
    earlier = record_by(world, IKER, "Answer", {"value": "Venado"})
    refuse(world, earlier, (at(8, 11), at(8, 11)))
    log(world, (at(9, 0), at(9, 1)), ExchangeOutcome.COMPLETED, (2, 5))
    answer = record_by(world, IKER, "Answer", {"value": "Cervicabra"})
    refuse(world, answer, (STAMPED, FIRST_SEEN), number=2)
    copy_back(world, earlier, at(9, 0, 40))
    upload(world, at(9, 1, 30))
    log(world, (at(9, 10), at(9, 11)), ExchangeOutcome.FULL)
    log(world, (at(9, 20), at(9, 21)), ExchangeOutcome.UNREACHABLE)
    upload(world, at(9, 25))
    world.clock.advance(at(10, 30) - world.clock.now())


def waiting(world: FoundingWorld) -> int:
    """Count the records in the outbox through its own listing.

    Args:
        world: The computer, whose outbox writes every record to the shared folder.

    Returns:
        The number of waiting records.
    """
    return len(world.outbox.records_for(SHARED))


def member_exists(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P1 of a query whose only argument names a person.

    Args:
        world: The computer.
        arguments: The call's arguments.

    Returns:
        True when the person's row exists.
    """
    (person,) = arguments.values()
    row = world.own.connection.execute(
        'SELECT COUNT(*) FROM "person" WHERE "id" = ?', (str(person),)
    ).fetchone()
    return bool(row[0])


def a_log_row_exists(world: FoundingWorld, _arguments: Mapping[str, object]) -> bool:
    """Read the precondition that an exchange has ended on this computer.

    Args:
        world: The computer.

    Returns:
        True when the exchange log holds a row.
    """
    return world.own.connection.execute("SELECT 1 FROM exchange_log").fetchone() is not None


@contextmanager
def open_exchange_world(
    folder: Path,
    parameter: str,
    preconditions: Mapping[str, Precondition],
    result: Result,
    *,
    argument: Callable[[FoundingWorld], object] = founder_id,
) -> Iterator[ContractWorld]:
    """Open the founder's computer with the scene, for one query's contract tests.

    Args:
        folder: The folder of the state.
        parameter: The name of the query's one parameter.
        preconditions: The reading of each precondition, by its code.
        result: The reading of the result.
        argument: Gives the value of that parameter; the founder by default.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        yield QueryWorld(
            world,
            arguments=lambda founded: {parameter: argument(founded)},
            preconditions=preconditions,
            result=result,
            founded=True,
            preparations=dict.fromkeys((*preconditions, "R", "S"), arrange),
        )
