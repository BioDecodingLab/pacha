"""Two checks that Annotation's integration tests share: a replay and a signed record file.

A replay lands the arrived records in a fresh file and returns its digest. That digest must equal
the live file's, because the record files rebuild the module's file whole (QA-4, C52 of D-1079,
D-694). The second check writes the records that wait in the outbox into one signed record file
and reads that file back through the Rust check of arriving files (D-581, D-1046).
"""

import uuid
from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.box_records import FIELD_OF_A_SEQUENCE
from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.sequence_fields import read_sequence_field
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.bus import ArrivedRecords, RecordBus, Subscriber
from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.record_files import Ed25519Signer
from pacha.shared_kernel.records import Record, Verdict, decode_record, make_record
from tests.support.annotation import SEEDED_ARRIVAL, SHARED_FOLDER, PartitionWorld
from tests.support.bus import History, Waiting, arrival
from tests.support.record_check import FileVerdict, check_file

# The tables that a world seeds with rows that no record of the scene gives (``give_field`` and
# ``give_field_of_a_sequence``): the fields, the fields of a sequence, the tracks, their boxes and
# the values that answers name. A seeded row spares a scene the act that writes its record, as her
# first answer to a field writes the record of that field of the sequence. A replay copies the
# seeded rows into the fresh file, so that its digest compares with the live one. A field of a
# sequence that a record created stays out of the copy, so the replay must create it from that
# record, or its digest differs (C52 of D-1079).
_SEEDED_ROWS: Final = {
    # A scene that gives no list of species by record seeds the species themselves.
    "species": "SELECT * FROM species WHERE id NOT IN (SELECT entity FROM field_version)",
    "observation_field": "SELECT * FROM observation_field",
    "field_of_a_sequence": "SELECT * FROM field_of_a_sequence WHERE arrived_at = :seeded",
    # A track or a box that a record brought keeps its arrival, and its record brings it again.
    "track": "SELECT * FROM track WHERE arrived_at IS NULL",
    "bounding_box": "SELECT * FROM bounding_box WHERE arrived_at IS NULL",
    "field_value": "SELECT * FROM field_value",
}
_ORGANISATION: Final = OrganisationId(uuid.UUID(int=3))


def created_field(record: Record) -> FieldOfASequenceId:
    """Give the field of a sequence that a FieldOfASequence record creates.

    Args:
        record: The field's record, whose body names the sequence, the field and the track.

    Returns:
        The identifier of the field's row, which is never the record's own (I-24, D-583).
    """
    body = read_sequence_field(record)
    assert body is not None, "the body names no field of a sequence"
    return body.identifier


def field_record(
    world: PartitionWorld,
    sequence: SequenceId,
    observation_field: ObservationFieldId,
    track: TrackId | None = None,
) -> Record:
    """Make the record that creates a field of a sequence, without landing it.

    Args:
        world: The world whose clock and key the record takes.
        sequence: The sequence.
        observation_field: The observation field.
        track: The track that the field covers, or None for a field of the whole sequence.

    Returns:
        The record, without a verdict, of an author whom no other record names.
    """
    return make_record(
        world.clock,
        record_type=FIELD_OF_A_SEQUENCE,
        version=1,
        author=PersonId(uuid.uuid4()),
        key=world.key,
        body={
            "sequence": str(sequence),
            "field": str(observation_field),
            "track": None if track is None else str(track),
        },
    )


def record_seeded_fields(world: PartitionWorld) -> None:
    """Land the record of each field of a sequence that a scene seeded by hand.

    A record that lands late makes the subscriber clear the fields and replay every record, so a
    field without a record would not come back (C52 of D-1079). The scene must seed each field
    under its derived identifier, as ``insert_row`` does.

    Args:
        world: The world, before any record lands late.
    """
    seeded = world.rows(
        "SELECT sequence, field, track FROM field_of_a_sequence WHERE arrived_at = ?",
        SEEDED_ARRIVAL,
    )
    with world.own.transaction() as connection:
        # Each field takes the arrival of its record, as a replay gives it.
        connection.execute(
            "UPDATE field_of_a_sequence SET arrived_at = NULL WHERE arrived_at = ?",
            (SEEDED_ARRIVAL,),
        )
    for sequence, observation_field, track in seeded:
        created = field_record(
            world,
            SequenceId(uuid.UUID(str(sequence))),
            ObservationFieldId(uuid.UUID(str(observation_field))),
            None if track is None else TrackId(uuid.UUID(str(track))),
        )
        world.arrive(created)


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


def digest_from_empty(folder: Path, arrived: ArrivedRecords, live: PartitionWorld) -> str:
    """Hear a whole history into a fresh file, as a new computer does, and digest that file.

    Args:
        folder: A folder that does not exist yet, for the fresh file.
        arrived: The history, which may join the acts of several stores.
        live: The world whose seeded rows and readers the fresh file takes.

    Returns:
        The digest of the fresh file, which equals the live file's when both hold one state.
    """
    folder.mkdir()
    with open_own_file(folder) as rebuilt:
        copy_seeded_rows(live.own, rebuilt)
        bus = RecordBus(arrived, Waiting(live.history))
        bus.subscribe(_subscriber(rebuilt, live))
        bus.catch_up()
        return database_digest(rebuilt.connection)


def _subscriber(rebuilt: OwnFile, live: PartitionWorld | None) -> Subscriber:
    # The fresh file reads the fake limits, the experts and the coordinators of the live world,
    # since they belong to the world's readers and no record gives them. The consensus rule's
    # limits come from the records instead, so the fresh file counts them from its own rows.
    if live is None:
        return AnnotationSubscriber(rebuilt).subscriber
    return AnnotationSubscriber(
        rebuilt,
        limits=(ConsensusLimits(rebuilt, live.experts) if live.counts_places else live.limits),
        experts=live.experts,
        people=live.people,
        coordinators=live.coordinators,
        models=live.models,
        exchanges=live.exchanges,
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
    for table, select in _SEEDED_ROWS.items():
        rows = source.connection.execute(select, {"seeded": SEEDED_ARRIVAL}).fetchall()
        if rows:
            marks = ", ".join("?" * len(rows[0]))
            insert = f"INSERT INTO {table} VALUES ({marks})"  # noqa: S608  # Fixed table name.
            with target.transaction() as connection:
                connection.executemany(insert, rows)


@contextmanager
def another_computer(folder: Path, first: PartitionWorld) -> Iterator[PartitionWorld]:
    """Open the file of a computer where every record that reached the first one arrived too.

    Args:
        folder: A folder of the test's own, for the new computer's files.
        first: The world of the first computer, whose seeded rows and people the new one takes.

    Yields:
        The world of the new computer.
    """
    with PartitionWorld.open(folder) as computer:
        copy_seeded_rows(first.own, computer.own)
        computer.people.readings = first.people.readings  # One organisation's people and roles.
        computer.history.land(*first.history.arrivals.values())
        computer.bus.catch_up()
        yield computer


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
    content = read_locked(path)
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
