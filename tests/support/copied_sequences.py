"""A file that holds many answered sequences, for the tests that measure a read beside them."""

import uuid
from typing import Final

from pacha.shared_kernel.identifiers import SequenceId
from tests.support.annotation import PartitionWorld

_ANSWERS: Final = (
    "SELECT o.id FROM observation o JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " WHERE f.sequence = ?"
)
# The condition that finds the rows of one sequence in each table, in the order that lets each row
# name the rows before it.
_OF_SEQUENCE: Final = {
    "track": "sequence = ?",
    "field_of_a_sequence": "sequence = ?",
    "observation": f"id IN ({_ANSWERS})",
    "answer": f"id IN ({_ANSWERS})",
    "observation_values": f"observation IN ({_ANSWERS})",
    "bounding_box": "track IN (SELECT id FROM track WHERE sequence = ?)",
}
# The tables whose rows have an identifier of their own, which each copy renames.
_IDENTIFIED: Final = ("track", "field_of_a_sequence", "observation", "bounding_box")


def copy_sequence(world: PartitionWorld, sequence: SequenceId, copies: int) -> None:
    """Copy an answered sequence's rows, each copy under identifiers of its own.

    Args:
        world: The world whose file holds the sequence.
        sequence: The sequence, whose answers arrived.
        copies: How many further sequences the file will hold.
    """
    connection = world.own.connection
    rows = {
        table: world.rows(
            f'SELECT * FROM "{table}" WHERE {condition}',  # noqa: S608  # Names fixed above.
            str(sequence),
        )
        for table, condition in _OF_SEQUENCE.items()
    }
    own = {str(sequence)}
    own |= {str(row[0]) for table in _IDENTIFIED for row in rows[table]}
    with world.own.transaction():
        for _ in range(copies):
            renamed = {old: str(uuid.uuid4()) for old in own}
            for table, copied in rows.items():
                for row in copied:
                    marks = ", ".join("?" for _ in row)
                    connection.execute(
                        f'INSERT INTO "{table}" VALUES ({marks})',  # noqa: S608  # Names fixed above.
                        tuple(renamed.get(str(value), value) for value in row),
                    )
