"""How much is left of an assignment for the person who holds it.

The following reads ask here which sequences of an annotation batch wait for her, by the rules of
the screens where she does the work:

- her home, which shows the sequences left of each batch (UC-51 main.2);
- the summary of her assignment, which shows the sequences left of it (UC-02 main.1);
- her record, which a coordinator opens to see how far each assignment went (UC-36
  main-retrieve.2).

Her home may show more sequences left than the other two. The home counts every sequence that the
batch holds now. The summary and the record leave out one that joined the batch after her
assignment was issued, since they show the count beside the number of sequences that the assignment
covers. The home also counts a sequence that she left open after saving an answer on it. Her
unsaved work stays on the computer where she left it (UC-02 E2), so a summary or a record opened on
another one, such as a coordinator's, counts that sequence as answered.

Every read runs over one connection to Annotation's own file, which a read-only one serves too
(D-1057).
"""

import sqlite3
from collections import defaultdict
from collections.abc import Mapping

from pacha.annotation.batch_reads import BatchActReads
from pacha.annotation.distribution_reads import AssignmentReading, DistributionReads
from pacha.annotation.local_work import read_open_work
from pacha.annotation.review_reads import ReviewReads
from pacha.annotation.reviewing import left_for_her
from pacha.annotation.standing_reads import StandingReads
from pacha.shared_kernel.enumerations import AssignmentKind
from pacha.shared_kernel.identifiers import AssignmentId, PersonId, SequenceId


def sequences_to_annotate(
    connection: sqlite3.Connection, held: AssignmentReading
) -> frozenset[SequenceId]:
    """Give the sequences of an annotation batch that still wait for an answer of its holder.

    Args:
        connection: A connection to Annotation's own file.
        held: Her assignment of the batch.

    Returns:
        The sequences that the batch holds now and that she has yet to answer (UC-02 main.1);
        none for a review batch, which holds doubtful fields and no sequence of its own.
    """
    batches = BatchActReads(connection)
    standings = StandingReads(connection, held.holder, batches.asked_fields(held.batch))
    left_open = read_open_work(connection, held.assignment).left_open
    return frozenset(
        each
        for each in batches.held_sequences(held.batch)
        if standings.of(each).is_left(left_open=each in left_open)
    )


def sequences_left_of(
    connection: sqlite3.Connection, holder: PersonId, *, is_only_expert: bool
) -> Mapping[AssignmentId, int]:
    """Count, for each batch that a person works, the sequences of it still left for her.

    A review batch counts the sequences whose doubtful fields wait for her answer. Only what the
    assignment covers counts, so the number never passes the count of its sequences.

    Args:
        connection: A connection to Annotation's own file.
        holder: The person.
        is_only_expert: Whether she is the only active expert, who also answers the fields whose
            answers she showed as a coordinator (UC-16 E9, D-782).

    Returns:
        The count of each assignment that is Issued or Being worked and whose record arrived. An
        assignment that ended has no work left to count, a take counts for nothing until it
        arrives (UC-01 main.4), and an escalation covers fields and no batch, so none has a count.
    """
    in_doubt: defaultdict[AssignmentId, set[SequenceId]] = defaultdict(set)
    # Where the media lie does not matter: a field waits for her although its photos are still on
    # their way to this computer.
    held_rows = ReviewReads(connection).held_rows(holder)
    for row in left_for_her(held_rows, holds_here=None, is_only_expert=is_only_expert):
        in_doubt[row.assignment].add(row.sequence)
    return {
        held.assignment: len(
            held.covered
            & (
                in_doubt[held.assignment]
                if held.kind is AssignmentKind.REVIEW
                else sequences_to_annotate(connection, held)
            )
        )
        for held in DistributionReads(connection).unfinished(holder=holder)
    }
