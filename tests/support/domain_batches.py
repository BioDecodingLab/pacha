"""Batches of the domain, built without a world, for the tests of a domain rule (UC-06).

A test of a pure rule needs a batch and nothing else, so these functions make one that holds the
sequences it is given and asks the fields that the constructor needs.
"""

import uuid
from collections.abc import Collection

from pacha.annotation.domain import AnnotationBatch, ReviewBatch
from pacha.shared_kernel.enumerations import BatchDifficulty
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    ObservationFieldId,
    PartitionLockId,
    SequenceId,
)

CODE = BatchCode("S26-0201-7f3a")
"""The readable code of every batch that these functions make."""


def annotation_batch(held: Collection[SequenceId] = ()) -> AnnotationBatch:
    """Make an annotation batch that asks one field and holds the given sequences.

    Args:
        held: The sequences the batch holds.

    Returns:
        The batch.
    """
    batch = AnnotationBatch(
        BatchId(uuid.uuid4()),
        CODE,
        None,
        BatchDifficulty.EASY,
        blind=False,
        asked_fields=frozenset({ObservationFieldId(uuid.uuid4())}),
        lock=PartitionLockId(uuid.uuid4()),
    )
    batch.held_sequences = frozenset(held)
    return batch


def review_batch(held: Collection[SequenceId] = ()) -> ReviewBatch:
    """Make a review batch that holds the sequences of the given doubtful fields.

    Args:
        held: The sequences whose doubtful fields the batch holds.

    Returns:
        The batch.
    """
    batch = ReviewBatch(
        BatchId(uuid.uuid4()),
        CODE,
        None,
        BatchDifficulty.EASY,
        species_group=None,
        lock=PartitionLockId(uuid.uuid4()),
    )
    batch.held_sequences = frozenset(held)
    return batch
