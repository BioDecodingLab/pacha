"""The rule for the parts of a split or a merge of batches (UC-06 V9.1).

A split cuts one batch into two parts or more, and a merge joins two batches or more into one
part. Either way, the new batches hold the sequences of the old ones exactly once, so that no
sequence is lost and none sits in two open batches (I-27, D-493). The rule is pure, so a test
states it for every combination of batches and parts.
"""

from collections.abc import Sequence
from typing import Final

from pacha.annotation.domain import Batch
from pacha.shared_kernel.dtos import BatchChange
from pacha.shared_kernel.enumerations import ChangeKind
from pacha.shared_kernel.identifiers import SequenceId

_AT_LEAST_TWO: Final = 2
"""A split makes two batches or more, and a merge joins two batches or more (UC-06 V9.1)."""


def parts_of(change: BatchChange, old: Sequence[Batch]) -> list[tuple[SequenceId, ...]]:
    """Give the sequences of each new batch of a split or a merge, once the parts fit the batches.

    A merge may name no part, which then holds every sequence of the batches that merge.

    Args:
        change: The split or the merge.
        old: The batches it ends, at least one.

    Returns:
        The sequences of each new batch.

    Raises:
        ValueError: When the batches are of two kinds, a split names fewer than two parts or a
            batch other than one, a merge fewer than two batches or more than one part, a part
            holds no sequence, or the parts do not hold the sequences of the batches exactly once.
    """
    union = [seq for a_batch in old for seq in sorted(a_batch.held_sequences, key=str)]
    merge = change.kind is ChangeKind.MERGE
    groups = [part.sequences for part in change.parts] or ([tuple(union)] if merge else [])
    named = [sequence for group in groups for sequence in group]
    batches_fit = len(old) >= _AT_LEAST_TWO if merge else len(old) == 1
    parts_fit = len(groups) == 1 if merge else len(groups) >= _AT_LEAST_TWO
    if (
        {a_batch.kind for a_batch in old} != {old[0].kind}
        or not (batches_fit and parts_fit)
        or not all(groups)
        or len(named) != len(set(named))
        or set(named) != set(union)
    ):
        message = "the parts of a split or a merge hold the sequences of the batches, each once"
        raise ValueError(message)
    return groups
