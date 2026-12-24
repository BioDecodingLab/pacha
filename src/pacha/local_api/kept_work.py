"""Media's way to keep or drop a person's unsaved work, over Annotation's tables of that work.

Annotation owns the unsaved work of a computer: it never leaves the computer, and no replay of
the records clears it (D-1050). Media's acts that send a sequence to repair or take it from a
batch keep or drop that work, so the core's composition joins the two modules here, as it joins
their other readings (D-1056, D-1057; docs/design/media.md, RP4 to RP6).
"""

import datetime as dt
from typing import Protocol

from pacha.annotation.local_work import LocalWorkTables
from pacha.shared_kernel.dtos import IndividualAnswer, SequenceAnswer, UnsavedWork
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId, SequenceId, TrackId


class ReviewedFields(Protocol):
    """Tells which fields a member reviews, as Annotation's view of its assignments does."""

    def review_fields_of(self, member: PersonId) -> dict[FieldOfASequenceId, SequenceId]:
        """Give each field that a member's open review assignments hold, with its sequence.

        Args:
            member: The member.

        Returns:
            The fields and their sequences.
        """


class AnnotationKeptWork:
    """Serves Media's ``LocalWorkStore`` over the tables that Annotation keeps the work in."""

    def __init__(self, tables: LocalWorkTables, assignments: ReviewedFields) -> None:
        """Keep Annotation's tables of unsaved work and its view of the assignments.

        Args:
            tables: Annotation's tables, over its own file.
            assignments: Annotation's view of the assignments, which tells whether a member
                reviews fields of the sequence.
        """
        self._tables = tables
        self._assignments = assignments

    def keep_unsaved_work(
        self, member: PersonId, sequence: SequenceId, unsaved_work: UnsavedWork
    ) -> None:
        """Keep a member's work on a sequence that goes to repair, where Annotation reads it.

        An expert or a specialist who reviews fields of the sequence keeps her work with each of
        those fields (UC-16 E1.2). Any other member keeps the answers on its tracks, as an annotator
        who sets a sequence aside does (UC-02 E1.2, V11.2). That answer holds no box edit and no
        chosen value, since the annotator's kept answer has no place for either, and it replaces
        an earlier kept answer with its blank and comment (RP5 in docs/design/media.md).

        Args:
            member: The member.
            sequence: The sequence.
            unsaved_work: Her tracks, answers and chosen value so far.
        """
        fields = [
            field
            for field, held in self._assignments.review_fields_of(member).items()
            if held == sequence
        ]
        if fields:
            # The view gives the fields in no fixed order, and the order of keeping is the order in
            # which she set them aside, so the identifiers fix it (UC-16 V5.2).
            for field in sorted(fields, key=str):
                self._tables.keep_work(member, field, unsaved_work)
            return
        answer = SequenceAnswer(
            sequence=sequence,
            track_answers=unsaved_work.track_answers,
            blank=False,
            marked_camera_setup=False,
            raised_counts=(),
            comment=None,
            time_on_screen=dt.timedelta(0),
            second_look_confirmed=False,
        )
        self._tables.keep_answers(member, sequence, answer)

    def keep_unsaved_choice(
        self, member: PersonId, track: TrackId, unsaved_choice: IndividualAnswer
    ) -> None:
        """Keep nothing: the window keeps the animal's choice until the coordinator decides.

        Annotation has no table for the choice that a member made for an animal, so the choice
        stays on her screen, where she made it (UC-48 V5; docs/design/annotation.md, RP6).

        Args:
            member: The member.
            track: The animal's track.
            unsaved_choice: Her choice so far.
        """
        del member, track, unsaved_choice  # No table of Annotation holds an unsaved choice.

    def drop_unsaved_work(self, person: PersonId, sequence: SequenceId) -> None:
        """Drop the answers that an annotator kept on a sequence that leaves her batch.

        Args:
            person: The annotator.
            sequence: The sequence.
        """
        self._tables.drop_answers(person, sequence)
