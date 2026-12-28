"""A copy of a world, in which a Then step sees what later answers would do.

A Then step leaves the state of its scenario as it found it (tests/acceptance/steps/scenario.py).
Some outcomes show only once other people answer, such as an answer that counts at the genus. Those
answers arrive in a copy of Annotation's file, in a world of its own.
"""

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.identifiers import FieldOfASequenceId
from tests.support.annotation import PartitionWorld


@contextmanager
def copied_world(live: PartitionWorld) -> Iterator[PartitionWorld]:
    """Open a copy of a world, and delete the copy's files at the end of the with block.

    Args:
        live: The scenario's world, which keeps its file as it is.

    Yields:
        A world with a copy of the file. It shares the people and the experts of the live one, and
        its next record arrives after every record that the live world received.
    """
    with (
        tempfile.TemporaryDirectory() as folder,
        PartitionWorld.open(Path(folder), experts=live.experts) as later,
    ):
        live.own.connection.backup(later.own.connection)
        # The subscriber keeps the people that the copy opened with, so they take the same roles.
        later.people.readings = live.people.readings
        later.people.organisation = live.people.organisation
        later.people, later.minutes = live.people, live.minutes
        later.media.sizes.update(live.media.sizes)
        later.service = later.wired(later.media)
        yield later


def final_ranks_of(world: PartitionWorld, row: FieldOfASequenceId) -> set[str]:
    """Read the ranks at which one species field is Final.

    Args:
        world: The world.
        row: The row of the field.

    Returns:
        The name of each rank.
    """
    rows = world.rows(
        "SELECT rank FROM field_of_a_sequence_final_ranks WHERE field_of_a_sequence = ?", str(row)
    )
    return {str(rank) for (rank,) in rows}
