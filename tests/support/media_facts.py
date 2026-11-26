"""Media's records of a medium's file and of a sequence, as Annotation's reactions read them.

Media writes a CardMedium body with every column of its tables «media» and «card_medium», and a
Sequence body with every column of «sequence», flags as 0 or 1 (pacha.media.records). Annotation
reads a few keys of each, so these records carry those keys and one key that it ignores. Each
record takes the scene clock's time and then moves the clock one minute on, so the records of a
test keep the order in which it makes them (D-371).
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from typing import Final

from pydantic import JsonValue

from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import MediaId, PersonId, SequenceId
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.services import TrustedClock
from tests.support.annotation import KEY, PartitionWorld

_COORDINATOR: Final = PersonId(uuid.UUID(int=41))
_MINUTE: Final = dt.timedelta(minutes=1)


def medium_record(
    clock: TrustedClock, medium: MediaId, sequence: SequenceId, state: FileState
) -> Record:
    """Make the CardMedium record of a medium's sequence and file state, at the clock's time.

    Args:
        clock: The trusted clock that gives the record its time.
        medium: The medium.
        sequence: Its sequence.
        state: The state of its file.

    Returns:
        The record, without a verdict.
    """
    body: dict[str, JsonValue] = {
        "id": str(medium),
        "sequence": str(sequence),
        "file_state": state.value,
        "file_name": "IMG_0001.JPG",
    }
    return _made(clock, "CardMedium", body)


def _made(clock: TrustedClock, record_type: str, body: dict[str, JsonValue]) -> Record:
    return make_record(
        clock, record_type=record_type, version=1, author=_COORDINATOR, key=KEY, body=body
    )


@dataclass
class MediaFacts:
    """Makes Media's records for the sequences of one world, and lands them.

    Attributes:
        world: The wired module.
        media: The media of each sequence, made on first use.
    """

    world: PartitionWorld
    media: dict[SequenceId, list[MediaId]] = field(default_factory=dict)

    def medium_of(self, sequence: SequenceId, number: int = 0) -> MediaId:
        """Give the medium at a place of a sequence, made the first time it is asked.

        Args:
            sequence: The sequence.
            number: The medium's place in the sequence, from 0.

        Returns:
            The medium.
        """
        held = self.media.setdefault(sequence, [])
        while len(held) <= number:
            held.append(MediaId(uuid.uuid4()))
        return held[number]

    def medium(self, medium: MediaId, sequence: SequenceId, state: FileState) -> Record:
        """Make the CardMedium record that gives a medium's sequence and file state.

        Args:
            medium: The medium.
            sequence: Its sequence.
            state: The state of its file.

        Returns:
            The record, without a verdict.
        """
        made = medium_record(self.world.clock, medium, sequence, state)
        self.world.clock.advance(_MINUTE)
        return made

    def sequence(self, sequence: SequenceId, *, withdrawn: bool) -> Record:
        """Make the Sequence record that gives whether a sequence is withdrawn.

        Args:
            sequence: The sequence.
            withdrawn: Whether it leaves annotation.

        Returns:
            The record, without a verdict.
        """
        body: dict[str, JsonValue] = {
            "id": str(sequence),
            "withdrawn": int(withdrawn),
            "in_repair": 0,
        }
        made = _made(self.world.clock, "Sequence", body)
        self.world.clock.advance(_MINUTE)
        return made
