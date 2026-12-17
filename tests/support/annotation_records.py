"""Two checks that Annotation's integration tests share: a replay and a signed record file.

A replay lands the arrived records in a fresh file and returns its digest. That digest must equal
the live file's, because the record files rebuild the module's file whole (QA-4, C52 of D-1079,
D-694). The second check writes the records that wait in the outbox into one signed record file
and reads that file back through the Rust check of arriving files (D-581, D-1046).
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.bus import RecordBus, Subscriber
from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.record_files import Ed25519Signer
from pacha.shared_kernel.records import Record, Verdict, decode_record
from tests.support.annotation import SHARED_FOLDER, PartitionWorld
from tests.support.bus import History, Waiting, arrival
from tests.support.record_check import FileVerdict, check_file

# The tables that a world seeds with rows that no record gives (``give_field`` and
# ``give_field_of_a_sequence``), since the operations that write them belong to other tasks. A
# replay copies their rows into the fresh file, so that its digest compares with the live one.
# The rows that no record gives yet: the fields, the fields of a sequence, the tracks, their boxes
# and the values that answers name, which later tasks derive from records.
SEEDED_TABLES: Final = (
    "observation_field",
    "field_of_a_sequence",
    "track",
    "bounding_box",
    "field_value",
)
_ORGANISATION: Final = OrganisationId(uuid.UUID(int=3))


def replayed_digest(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A replay takes the records and each way they may arrive.
    folder: Path,
    records: Sequence[Record],
    *,
    refused: Collection[Record] = (),
    live: PartitionWorld | None = None,
    landing: Sequence[int] | None = None,
    one_file: Collection[Record] = (),
) -> str:
    """Land the records in a fresh file and return that file's digest.

    Args:
        folder: A folder that does not exist yet, for the fresh file.
        records: The records, in arrival order; each arrives one minute after the one before.
        refused: The records whose arrival check does not count them.
        live: The world whose seeded rows, batch limits and readers of the experts and the
            coordinators on hand the fresh file takes; None starts from an empty file that knows
            no limit, no expert and no coordinator.
        landing: The positions of the records in the order this computer receives them, with
            a catch-up after each, as files that come late give it; None lands every record
            at once. A record that lands before the checkpoint replays the records after it.
        one_file: The records of one act, which share a file and so one stamp; the bus then
            orders them by identifier, whatever order the list gives (D-1091).

    Returns:
        The digest of the fresh file.
    """
    history = History()
    folder.mkdir()
    refused_ids = {record.identifier for record in refused}
    with open_own_file(folder) as rebuilt:
        if live is not None:
            copy_seeded_rows(live.own, rebuilt)
            _copy_proposals(live.own, rebuilt)
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(_subscriber(rebuilt, live))
        minutes = _minutes(records, {record.identifier for record in one_file})
        arrivals = [
            arrival(
                record,
                minute,
                Verdict.NOT_COUNTED if record.identifier in refused_ids else Verdict.COUNTS,
            )
            for minute, record in zip(minutes, records, strict=True)
        ]
        if landing is None:
            history.land(*arrivals)
        for position in landing or ():
            history.land(arrivals[position])
            bus.catch_up()
        bus.catch_up()
        return database_digest(rebuilt.connection)


def _subscriber(rebuilt: OwnFile, live: PartitionWorld | None) -> Subscriber:
    # The fresh file reads the limits, the experts and the coordinators of the live world, since
    # they belong to the world's readers and no record gives them.
    if live is None:
        return AnnotationSubscriber(rebuilt).subscriber
    return AnnotationSubscriber(
        rebuilt,
        limits=live.limits,
        experts=live.experts,
        people=live.people,
        coordinators=live.coordinators,
    ).subscriber


def _minutes(records: Sequence[Record], together: Collection[object]) -> list[int]:
    # Each record arrives one minute after the one before, and the records of one file share the
    # minute of the first of them.
    minutes: list[int] = []
    file_minute = 0
    for record in records:
        if record.identifier in together and file_minute:
            minutes.append(file_minute)
            continue
        minutes.append(minutes[-1] + 1 if minutes else 1)
        if record.identifier in together:
            file_minute = minutes[-1]
    return minutes


def copy_seeded_rows(source: OwnFile, target: OwnFile) -> None:
    """Copy the rows that no record gives from one Annotation file into another.

    Args:
        source: The file of a world that seeded the rows.
        target: A fresh file, which a replay or another computer then fills from records.
    """
    for table in SEEDED_TABLES:
        select = f"SELECT * FROM {table}"  # noqa: S608  # SEEDED_TABLES names the table.
        rows = source.connection.execute(select).fetchall()
        if rows:
            marks = ", ".join("?" * len(rows[0]))
            insert = f"INSERT INTO {table} VALUES ({marks})"  # noqa: S608  # Fixed table name.
            with target.transaction() as connection:
                connection.executemany(insert, rows)


def _copy_proposals(source: OwnFile, target: OwnFile) -> None:
    # Models and datasets writes the proposals' records in a later task, so a world seeds each
    # proposal as three rows that a replay of Annotation's records cannot rebuild.
    selects = {
        "observation": "SELECT * FROM observation WHERE id IN (SELECT id FROM proposal)",
        "proposal": "SELECT * FROM proposal",
        "observation_values": (
            "SELECT * FROM observation_values WHERE observation IN (SELECT id FROM proposal)"
        ),
    }
    for table, select in selects.items():
        rows = source.connection.execute(select).fetchall()
        if rows:
            marks = ", ".join("?" * len(rows[0]))
            insert = f"INSERT INTO {table} VALUES ({marks})"  # noqa: S608  # Fixed table name.
            with target.transaction() as connection:
                connection.executemany(insert, rows)


@dataclass(frozen=True)
class CheckedWaiting:
    """What the Rust check read in the record file of the records that waited in the outbox.

    Attributes:
        verdict: The check's verdict on the whole file.
        lines: The records of the file's record lines, decoded in their order.
        waiting: The records that waited for the shared folder, in the outbox's order.
    """

    verdict: FileVerdict
    lines: list[Record]
    waiting: list[Record]


def write_and_check(world: PartitionWorld, signer: Ed25519Signer, path: Path) -> CheckedWaiting:
    """Write the records that wait for the shared folder into one signed file, then check it.

    Args:
        world: The world whose outbox holds the records.
        signer: The computer's key, which signs the file and must be the world's key.
        path: Where the file goes; its folder must exist.

    Returns:
        The verdict of the Rust check and the records on both sides of the file.
    """
    waiting = world.outbox.real.records_for(SHARED_FOLDER)
    world.outbox.real.write_file(SHARED_FOLDER, waiting, _ORGANISATION, signer, path)
    content = path.read_bytes()
    checked = check_file(content, signer.public_key())
    # The file's first line and its last line carry no record, and the file ends with a line
    # end, so a split leaves an empty last item (D-581).
    lines = content.split(b"\n")[1:-2]
    return CheckedWaiting(checked.verdict, [decode_record(line) for line in lines], waiting)


def check_every_landing(
    folder: Path,
    records: Sequence[Record],
    live: PartitionWorld,
    *,
    refused: Collection[Record] = (),
) -> None:
    """Land the records in fresh files, in orders that Hypothesis draws, and compare each file.

    Each fresh file must equal the live world's, whatever order the records reach it in, since
    late records make the subscriber replay in arrival order (D-694, C52 of D-1079).

    Args:
        folder: A folder of the test's own, which holds one fresh file per drawn order.
        records: The records, in arrival order.
        live: The world where the records were made, whose file the fresh ones must equal.
        refused: The records whose arrival check does not count them, as in the live world.
    """
    digest = database_digest(live.own.connection)

    @settings(max_examples=10, deadline=None)
    @given(landing=st.permutations(range(len(records))))
    def check(landing: list[int]) -> None:
        fresh = folder / str(uuid.uuid4())

        assert (
            replayed_digest(fresh, records, refused=refused, live=live, landing=landing) == digest
        )

    check()  # pylint: disable=no-value-for-parameter  # Hypothesis supplies the cases.
