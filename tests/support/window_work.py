"""A work store that knows what the window shows, which only the window can tell (UC-05 main.1)."""

import datetime as dt

from pacha.annotation.domain import LocalWork
from pacha.shared_kernel.dtos import SequenceAnswer
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    PersonId,
    SequenceId,
)
from tests.support.annotation import FakeWork


class WindowWork(FakeWork):
    """The unsaved work of one holder: the sequence and field open, and what she set aside.

    Attributes:
        open_sequence: The sequence open in her window, or None.
        open_field: The field open in her window, or None.
    """

    def __init__(
        self, open_sequence: SequenceId | None = None, open_field: FieldOfASequenceId | None = None
    ) -> None:
        """Keep what the window shows; the sequences set aside come through ``set_aside``.

        Args:
            open_sequence: The sequence open in her window, or None.
            open_field: The field open in her window, or None.
        """
        super().__init__()
        self.open_sequence = open_sequence
        self.open_field = open_field

    def set_aside(self, holder: PersonId, *sequences: SequenceId) -> None:
        """Keep a blank partial answer on each sequence, as a person who set it aside leaves it.

        Args:
            holder: The person who set the sequences aside.
            *sequences: The sequences, in the order she set them aside.
        """
        for sequence in sequences:
            self.keep_answers(
                holder,
                sequence,
                SequenceAnswer(
                    sequence=sequence,
                    track_answers=(),
                    blank=True,
                    marked_camera_setup=False,
                    raised_counts=(),
                    comment=None,
                    time_on_screen=dt.timedelta(0),
                    second_look_confirmed=False,
                ),
            )

    def open_work(self, assignment: AssignmentId) -> LocalWork:
        """Give the work kept so far with the sequence and field that the window shows.

        Args:
            assignment: The assignment, which the fake does not read.

        Returns:
            The work.
        """
        kept = super().open_work(assignment)
        return LocalWork(
            answers=kept.answers,
            fields=kept.fields,
            open_sequence=self.open_sequence,
            open_field=self.open_field,
        )
