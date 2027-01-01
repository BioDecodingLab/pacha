"""Where a standing merge sends an individual's code (UC-49 V1, V5).

A merge keeps one code and absorbs another. While the merge stands, every sighting and every
answer that names the absorbed code counts for the code kept, and an expert who undoes the merge
gives each its own code back (D-1015). The rows of the module hold the merge, so the reading of
where a code leads is one rule that the consensus rule and the commands share. The consensus
rule reads each merge version at its own arrival, as ``arrived_moves`` gives it (D-370).
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId, IndividualId, RecordId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey


def individual_kept(connection: sqlite3.Connection, individual: IndividualId) -> IndividualId:
    """Follow the standing merges from an individual to the one that keeps its code.

    A code can be absorbed into one that a later merge absorbs in turn, so the search goes on
    until it meets an individual that no standing merge absorbs. Merges form no cycle, since the
    individual kept stays outside the absorbed ones (UC-49 E3); the search stops at a repeat
    anyway, so that a damaged file cannot loop.

    Args:
        connection: The connection to Annotation's own file.
        individual: The individual that an answer or a sighting names.

    Returns:
        The individual whose code the answer counts for; the same individual when no standing
        merge absorbed it.
    """
    reached = {individual}
    current = individual
    while True:
        row = connection.execute(
            "SELECT kept FROM merge WHERE absorbed = ? AND undone_at IS NULL ORDER BY id LIMIT 1",
            (str(current),),
        ).fetchone()
        if row is None:
            return current
        following = IndividualId(uuid.UUID(str(row[0])))
        if following in reached:
            return current
        reached.add(following)
        current = following


def individuals_held(
    individual: IndividualId, absorbed_by: Callable[[IndividualId], Iterable[IndividualId]]
) -> list[IndividualId]:
    """List an individual and each one that a standing merge absorbed into it, deepest first.

    The photos of the individuals that a code holds show under that code, and each individual's
    own acts decide how its photos look, so the acts of the deepest merge apply first (UC-49 V1).

    Args:
        individual: The individual that keeps its code.
        absorbed_by: Gives the individuals that a standing merge absorbed into one individual.

    Returns:
        The individuals, the deepest level first and the individual itself last. An individual
        appears once, so a damaged file whose merges loop ends the search.
    """
    levels = [[individual]]
    met = {individual}
    while True:
        absorbed = [each for kept in levels[-1] for each in absorbed_by(kept)]
        fresh = [each for each in dict.fromkeys(absorbed) if each not in met]
        if not fresh:
            return [each for level in reversed(levels) for each in level]
        met.update(fresh)
        levels.append(fresh)


def follow_merges[T](sent: Mapping[T, T], start: T) -> T:
    """Follow merges that a judge holds as pairs, from an option to the one that keeps its code.

    The judge reads the merges that stood at each arrival as pairs of an absorbed option and the
    option kept, and a code that one merge sent on can be absorbed by a later merge in turn. The
    search stops at a repeat, as ``individual_kept`` does, so that a damaged file cannot loop.

    Args:
        sent: Each absorbed option, with the option that its merge kept.
        start: The option that an answer names.

    Returns:
        The option whose code the answer counts for; the same option when no merge absorbed it.
    """
    reached = {start}
    current = start
    while current in sent and sent[current] not in reached:
        current = sent[current]
        reached.add(current)
    return current


@dataclass(frozen=True)
class OptionMove:
    """A version of a merge, at its arrival: the votes for one option go to another, or go back.

    A merge keeps one individual's code and absorbs another's. From the arrival of its record,
    every answer that names the absorbed individual votes for the individual kept, and from the
    arrival of the version that undoes it, each answer votes for the individual it names again
    (UC-49 V1.1, V5.2, D-1015). An answer judged earlier keeps its earlier vote, so the arrival
    that makes a field Final is the merge's and no earlier one (D-370, D-1085).

    Attributes:
        arrival: The arrival key of the version's record.
        absorbed: The option whose votes move.
        kept: The option that they move to.
        standing: True for the merge's own record, False for the version that undoes it.
    """

    arrival: ArrivalKey
    absorbed: FieldValueId
    kept: FieldValueId
    standing: bool


type Sent = tuple[tuple[FieldValueId, FieldValueId], ...]
"""Each option that a standing merge absorbed, with the option that its merge kept."""


def sent_after(sent: Sent, move: OptionMove) -> Sent:
    """Give the pairs that stand once a merge's version has arrived.

    A merge stands from its own record to the version that undoes it. One absorbed option leads
    to one kept option at a time, since the arrival check refuses a second merge of a code that
    a standing merge absorbed (UC-49 E3), so an undoing takes back the one pair that its merge
    made.

    Args:
        sent: The pairs that stood before this version arrived.
        move: The version that arrives.

    Returns:
        The pairs after it.
    """
    others = tuple(pair for pair in sent if pair[0] != move.absorbed)
    return (*others, (move.absorbed, move.kept)) if move.standing else others


# The versions of the merges that arrived and count, each with the individuals it joins and
# whether it stands. A merge that the arrival check refused counts for nothing, and so does the
# undoing of such a merge (UC-49 E3, D-1091).
_MERGE_VERSIONS: Final = (
    "SELECT v.arrived_stamp, v.id, json_extract(v.body, '$.kept'),"
    " json_extract(v.body, '$.absorbed'), json_extract(v.body, '$.undone_at') IS NULL"
    " FROM catalogue_version v WHERE v.arrived_stamp IS NOT NULL"
    " AND json_extract(v.body, '$.absorbed') IS NOT NULL AND EXISTS (SELECT 1 FROM"
    " catalogue_version c WHERE c.entity = v.entity AND c.supersedes IS NULL AND c.counts = 1)"
)


def arrived_moves(connection: sqlite3.Connection) -> list[OptionMove]:
    """Read every version of a merge that arrived and counts, as a move of votes.

    A vote's option is the individual's identifier, as a value's identifier is the option of a
    list field. A merge that still waits in its author's outbox moves no vote, as no other
    waiting act does; D-577 asks only that the act reach the disk before it shows as saved.

    Args:
        connection: The connection to Annotation's own file.

    Returns:
        The merge's own version and the version that undoes it, each at its arrival.
    """
    rows = connection.execute(_MERGE_VERSIONS).fetchall()
    return [
        OptionMove(
            arrival=ArrivalKey(
                dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record)))
            ),
            absorbed=FieldValueId(uuid.UUID(str(absorbed))),
            kept=FieldValueId(uuid.UUID(str(kept))),
            standing=bool(standing),
        )
        for stamp, record, kept, absorbed, standing in rows
    ]


# A waiting undoing has no arrival key yet. It will arrive after every record that has arrived, so
# a key past every stamp gives it that place.
_AFTER_EVERY_ARRIVAL: Final = ArrivalKey(
    dt.datetime.max.replace(tzinfo=dt.UTC), RecordId(uuid.UUID(int=0))
)


def waiting_undoings(connection: sqlite3.Connection) -> tuple[OptionMove, ...]:
    """Give each merge that the rows show undone while the consensus rule still applies it.

    The undoing shows in the merge's row as soon as its author's computer writes it, and the rule
    reads a merge only once it arrives (D-370). A read that must show both individuals as they
    were before the merge takes these moves as if they had arrived, and writes nothing
    (UC-49 V5.2, D-1015).

    Args:
        connection: The connection to Annotation's own file.

    Returns:
        One undoing for each such pair, each placed after every record that arrived.
    """
    sent: Sent = ()
    for move in sorted(arrived_moves(connection), key=lambda each: each.arrival):
        sent = sent_after(sent, move)
    standing = {
        (FieldValueId(uuid.UUID(str(absorbed))), FieldValueId(uuid.UUID(str(kept))))
        for absorbed, kept in connection.execute(
            "SELECT absorbed, kept FROM merge WHERE undone_at IS NULL"
        )
    }
    return tuple(
        OptionMove(_AFTER_EVERY_ARRIVAL, absorbed, kept, standing=False)
        for absorbed, kept in sent
        if (absorbed, kept) not in standing
    )


def fields_naming(
    connection: sqlite3.Connection, individuals: Iterable[str]
) -> list[FieldOfASequenceId]:
    """Give the fields with an arrived answer that names one of the individuals.

    Args:
        connection: The connection to Annotation's own file.
        individuals: The identifiers of the individuals.

    Returns:
        The fields of a sequence, in the order of their identifiers.
    """
    # An individual that a merge sent to one of them moves with it, so the answers that name it
    # are judged again too.
    merges = connection.execute("SELECT kept, absorbed FROM merge").fetchall()
    named = set(individuals)
    grown = True
    while grown:
        before = len(named)
        named.update(str(absorbed) for kept, absorbed in merges if str(kept) in named)
        grown = len(named) > before
    rows = connection.execute(
        "SELECT DISTINCT field_of_a_sequence, named_individual FROM observation"
        " WHERE arrived_at IS NOT NULL AND named_individual IS NOT NULL"
        " ORDER BY field_of_a_sequence"
    ).fetchall()
    return [
        FieldOfASequenceId(uuid.UUID(str(field)))
        for field, individual in rows
        if str(individual) in named
    ]


def merged_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields whose answers name either individual of a merge, once the merge arrives.

    A merge sends every answer that names the absorbed code to the code kept from its arrival
    on, and its undoing sends them back from its own arrival on, so the fields that those answers
    vote on are judged again at that arrival (UC-49 V1.1, V5.2, D-1015). A merge that still
    waits in its author's outbox changes no vote, as no other waiting act does; the judge reads
    only the merges that arrived (D-370).

    Args:
        connection: The connection to Annotation's own file.
        record: The merge's record, whichever version.
        arrival: The record's arrival key, or None while it waits; it changes nothing here, since
            the judge decides from the merges that arrived.

    Returns:
        The fields of a sequence with an arrived answer that names the kept or the absorbed
        individual, in the order of their identifiers.
    """
    del arrival  # The judge reads only the merges that arrived, as the docstring says.
    return fields_naming(connection, (str(record.body["kept"]), str(record.body["absorbed"])))


def created_individual_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields whose answers name an individual, once the record that creates it arrives.

    The creation gives the individual's species, which decides whether an answer that names it
    counts (UC-48 E2). The creation and the answer of one act arrive in either order (D-1091). A
    later version of the individual changes no species, so it touches no field.

    Args:
        connection: The connection to Annotation's own file.
        record: The individual's record, whichever version.
        arrival: The record's arrival key, or None while it waits.

    Returns:
        The fields of a sequence with an arrived answer that names the individual, in the order of
        their identifiers.
    """
    if arrival is None or record.superseded_record is not None:
        return []
    return fields_naming(connection, (str(record.body["individual"]),))
