"""The arrival rule of a coordinator's act on batches, and the mark that joins its records.

A coordinator cancels, deletes, frees or changes batches from a screen that may lag behind the
cloud store. The act counts only when its records are the earliest act on each batch it names,
and otherwise its records stay in the history, marked not counted (UC-06 V2, V6, V8, V9; CE-7,
D-370). The earliest act is the earliest one that the coordinator's screen had not shown. The
mark of the act lists what the coordinator's file held at the time of writing:

- the acts that had counted on the batches;
- the assignments that hold the batches, which a cancellation closes;
- the answers given in the batches, for a discard only.

The coordinator's own second take-out, made after the first arrived, therefore counts. One act
writes several records into one file, and the records of a file sort at random (D-1091), so each
record of the act carries the same mark, and the first record handled judges the whole act once
(``pacha.annotation.batch_records``).
"""

import enum
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import NewType

from pydantic import JsonValue

from pacha.shared_kernel.identifiers import AssignmentId, BatchId, ObservationId, SequenceId

ActId = NewType("ActId", uuid.UUID)
"""The identifier of one act of a coordinator on batches, which every record of the act names."""


class BatchAct(enum.StrEnum):
    """The kinds of act whose arrival the module judges.

    Cancelling a batch ends it while people hold it, so the cancellation loses to a holder that the
    coordinator's screen had not shown (UC-06 V6). A cancellation that discards also loses to an
    answer that the coordinator's screen had not shown, since the discard could not name it
    (UC-06 V6.2, UC-02 E9). A freeing that leaves the batch no sequence cancels it as a
    cancellation does (UC-06 V8.2). Deleting and changing need a batch that nobody holds and that
    has no answers (D-518). Every act loses to an earlier act that the coordinator's screen had
    not shown (UC-06 V2.2, V6.2, V8.2, V9.4).
    """

    CANCEL = "cancel"
    CANCEL_AND_DISCARD = "cancel and discard"
    DELETE = "delete"
    FREE = "free"
    FREE_AND_CANCEL = "free and cancel"
    CHANGE = "change"


@dataclass(frozen=True, slots=True)
class BatchSight:
    """What the module's file shows of one batch at the arrival of an act that names it.

    Attributes:
        open: The batch exists and is Open, so no earlier act ended it.
        held: An assignment that arrived earlier holds the batch, Issued, Being worked or
            Complete (D-518).
        answered: An answer given in the batch reached the cloud store earlier.
        freed_answered: An answer given in the batch to one of the sequences that the act frees
            reached the cloud store earlier.
        unseen_act: An act that left the batch open, such as a freeing, a take-out or a move,
            reached the cloud store earlier, and the coordinator's screen had not shown it.
        unseen_holder: An assignment that holds the batch, Issued or Being worked, reached the
            cloud store earlier, and the coordinator's screen had not shown it, so the act names
            no closing for it.
        unseen_answer: An answer given in the batch reached the cloud store earlier, and the
            coordinator's screen had not shown it, so the discard does not name it.
    """

    open: bool
    held: bool = False
    answered: bool = False
    freed_answered: bool = False
    unseen_act: bool = False
    unseen_holder: bool = False
    unseen_answer: bool = False


def act_counts(kind: BatchAct, sights: Iterable[BatchSight]) -> bool:
    """Tell whether an act counts, from what the file shows of each batch it names.

    The rule reads only the arrivals before the act, so every computer that replays the records
    in arrival order reaches the same verdict (D-370, D-694). An act that names no batch counts
    for nothing, since a record with no batch has no act to judge.

    Args:
        kind: What the coordinator did.
        sights: What the file shows of each batch the act names.

    Returns:
        True when the act is the earliest on every batch it names.
    """
    named = list(sights)
    # An earlier act that the coordinator's screen had not shown leaves the batch open but unlike
    # what the coordinator read, so the act could free a sequence again or hold one twice (I-27,
    # D-493).
    if not named or not all(sight.open and not sight.unseen_act for sight in named):
        return False
    match kind:
        case BatchAct.CANCEL:
            return not any(sight.unseen_holder for sight in named)
        case BatchAct.CANCEL_AND_DISCARD:
            return not any(sight.unseen_holder or sight.unseen_answer for sight in named)
        case BatchAct.FREE:
            return not any(sight.freed_answered for sight in named)
        case BatchAct.FREE_AND_CANCEL:
            return not any(sight.freed_answered or sight.unseen_holder for sight in named)
        case BatchAct.DELETE | BatchAct.CHANGE:
            return not any(sight.held or sight.answered for sight in named)


@dataclass(frozen=True, slots=True)
class ActMark:
    """The mark that every record of one act carries, so each handler judges the act alike.

    Attributes:
        act: The identifier of the act.
        kind: What the coordinator did.
        batches: The batches the act names, which the arrival rule reads.
        sequences: The sequences that a freeing ends, which only a freeing reads.
        assignments: The assignments that a cancellation closes, which the coordinator's screen
            showed.
        answers: The answers given in the batch that the coordinator's file held at the time of
            writing, counted or not, which only a cancellation that discards reads.
        seen: The acts on the named batches that counted in the coordinator's file at the time of
            writing, which the screen showed as done.
    """

    act: ActId
    kind: BatchAct
    batches: tuple[BatchId, ...]
    sequences: tuple[SequenceId, ...] = ()
    assignments: tuple[AssignmentId, ...] = ()
    answers: tuple[ObservationId, ...] = ()
    seen: tuple[ActId, ...] = ()

    def body(self) -> dict[str, JsonValue]:
        """Write the mark as the key ``act`` of a record's body.

        Returns:
            The mark as JSON values.
        """
        return {
            "id": str(self.act),
            "kind": self.kind.value,
            "batches": [str(batch) for batch in self.batches],
            "sequences": [str(sequence) for sequence in self.sequences],
            "assignments": [str(assignment) for assignment in self.assignments],
            "answers": [str(answer) for answer in self.answers],
            "seen": [str(act) for act in self.seen],
        }
