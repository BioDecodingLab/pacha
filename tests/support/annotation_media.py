"""The fake media view of the Annotation tests: sizes, order, kind and status of each medium.

The fake serves the reads of the partition, the offer and the review screen from what a test
gives it, as Media's view does from its own file (C12 of D-1066).
"""

import datetime as dt
from dataclasses import dataclass, field
from typing import Final

from pacha.shared_kernel.dtos import (
    AnimalView,
    ExclusionCount,
    ExportScope,
    MediaSummary,
    MediaView,
)
from pacha.shared_kernel.enumerations import (
    FileState,
    Flank,
    MediaFileStatus,
    MediaKind,
    RankingExclusionReason,
)
from pacha.shared_kernel.identifiers import BatchId, MediaId, SequenceId, TrackId

MEDIA_TIME: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
"""The invented time of every medium that the fake media view gives."""


@dataclass
class FakeMedia:  # pylint: disable=too-many-instance-attributes  # One fake serves each read.
    """Fakes the media view: the total size of each batch's media.

    Attributes:
        sizes: The size in bytes of each batch; a batch the test did not give has none.
        orders: The media of each sequence in the camera's order.
        local: The bytes of each batch's media that this computer holds.
        kinds: The kind of each medium that is no still; every other medium is a still.
        statuses: Why each medium that the test marked cannot be shown; the others show.
        states: The state of the file of each medium that the test marked; the others have none,
            as a medium whose file never changed.
        here: The sequences whose media this computer holds.
        unrankable: The sequences whose media leave them out of a ranking.
        left_out: The sequences that the media view leaves out of a ranking, for each reason.
        scope_sequences: The sequences that every export scope reaches, whatever its surveys.
        scope_media: The media that every export scope reaches, whatever its surveys.
        views: The media that show each animal, each with the flank it shows; an animal that the
            test did not give has no view.
        reasons: The coordinator's reason for each medium that the test erased.
    """

    sizes: dict[BatchId, int] = field(default_factory=dict)
    orders: dict[SequenceId, tuple[MediaId, ...]] = field(default_factory=dict)
    local: dict[BatchId, int] = field(default_factory=dict)
    kinds: dict[MediaId, MediaKind] = field(default_factory=dict)
    statuses: dict[MediaId, MediaFileStatus] = field(default_factory=dict)
    states: dict[MediaId, FileState] = field(default_factory=dict)
    here: set[SequenceId] = field(default_factory=set)
    unrankable: set[SequenceId] = field(default_factory=set)
    left_out: dict[RankingExclusionReason, set[SequenceId]] = field(default_factory=dict)
    scope_sequences: set[SequenceId] = field(default_factory=set)
    scope_media: set[MediaId] = field(default_factory=set)
    views: dict[TrackId, tuple[tuple[MediaId, Flank], ...]] = field(default_factory=dict)
    reasons: dict[MediaId, str] = field(default_factory=dict)

    def rankable(self, sequences: list[SequenceId]) -> set[SequenceId]:
        """Keep the sequences that the test did not mark as left out of a ranking."""
        return {each for each in sequences if each not in self.unrankable}

    def excluded_sequences(self, sequences: list[SequenceId]) -> list[ExclusionCount]:
        """Count, for each reason that the test arranged, the asked sequences that it left out."""
        return [
            ExclusionCount(reason=reason, count=len(held.intersection(sequences)))
            for reason, held in self.left_out.items()
        ]

    def file_state(self, medium: MediaId) -> FileState:
        """Give the state of the medium's file, available unless the test marked it."""
        return self.states.get(medium, FileState.AVAILABLE)

    def erase_reason(self, medium: MediaId) -> str | None:
        """Give the reason for erasing the file, or None for a file the test did not erase."""
        erased = self.states.get(medium) is FileState.ERASED
        return self.reasons.get(medium) if erased else None

    def media_order(self, sequence: SequenceId) -> tuple[MediaId, ...]:
        """Give the media of a sequence in the camera's order.

        Args:
            sequence: The sequence.

        Returns:
            The media that the test gave, or none.
        """
        return self.orders.get(sequence, ())

    def sequence_of(self, medium: MediaId) -> SequenceId:
        """Give the sequence whose media the test gave this medium.

        Args:
            medium: The medium.

        Returns:
            The sequence that lists it.

        Raises:
            LookupError: When no sequence of the test lists the medium.
        """
        for sequence, media in self.orders.items():
            if medium in media:
                return sequence
        message = f"the test gave no sequence to medium {medium}"
        raise LookupError(message)

    def get_media(self, a_sequence: SequenceId) -> list[MediaView]:
        """Give the media that the test gave the sequence, taken at one moment."""
        return [
            MediaView(
                medium=medium,
                kind=self.kinds.get(medium, MediaKind.STILL),
                taken_at=MEDIA_TIME,
                state=self.states.get(medium),
            )
            for medium in self.orders.get(a_sequence, ())
        ]

    def views_of(self, track: TrackId) -> list[AnimalView]:
        """Give the views that the test gave the animal, with the file state the test set."""
        return [
            AnimalView(
                medium=medium, flank=flank, file_state=self.states.get(medium, FileState.AVAILABLE)
            )
            for medium, flank in self.views.get(track, ())
        ]

    def local_size(self, batch: BatchId) -> int:
        """Give the bytes of the batch that the test says this computer holds."""
        return self.local.get(batch, 0)

    def summaries(self, sequence: SequenceId) -> list[MediaSummary]:
        """Give the media that the test gave the sequence, each with the status the test set."""
        return [
            MediaSummary(
                medium=medium,
                kind=self.kinds.get(medium, MediaKind.STILL),
                taken_at=MEDIA_TIME,
                status=self.statuses.get(medium),
                duration=None,
            )
            for medium in self.orders.get(sequence, ())
        ]

    def sequences_in_scope(self, scope: ExportScope) -> set[SequenceId]:
        """Give the sequences that the test put in every scope."""
        del scope  # The fake reaches the same sequences for every scope.
        return set(self.scope_sequences)

    def count_in_scope(self, media: frozenset[MediaId], scope: ExportScope) -> int:
        """Count the media that the test put in every scope."""
        del scope  # The fake reaches the same media for every scope.
        return len(media & self.scope_media)

    def holds_here(self, sequence: SequenceId) -> bool:
        """Tell whether the test put this sequence's media on this computer."""
        return sequence in self.here

    def total_size(self, batch: BatchId) -> int:
        """Give the size of a batch's media.

        Args:
            batch: The batch.

        Returns:
            The size in bytes.
        """
        return self.sizes.get(batch, 0)
