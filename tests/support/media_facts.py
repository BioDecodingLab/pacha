"""Media's records of a medium's file and of a sequence, as Annotation's reactions read them.

Media writes a CardMedium body with every column of its tables «media» and «card_medium», and a
Sequence body with every column of «sequence», flags as 0 or 1 (pacha.media.records). Annotation
reads a few keys of each, so these records carry those keys and one key that it ignores. Each
record takes the scene clock's time and then moves the clock one minute on, so the records of a
test keep the order in which it makes them (D-371).
"""

import datetime as dt
import hashlib
import uuid
from dataclasses import dataclass, field
from typing import Final

from pydantic import JsonValue

from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.file_standing import NamedAct
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import CardId, MediaId, PersonId, SequenceId
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.services import TrustedClock
from tests.support.annotation import KEY, PartitionWorld

_COORDINATOR: Final = PersonId(uuid.UUID(int=41))
_CARD: Final = CardId(uuid.UUID(int=42))
_MINUTE: Final = dt.timedelta(minutes=1)


def medium_record(
    clock: TrustedClock,
    medium: MediaId,
    sequence: SequenceId,
    state: FileState,
    act: NamedAct | None = None,
) -> Record:
    """Make the CardMedium record of an act that gives a medium's file a state, now.

    Args:
        clock: The trusted clock that gives the record and the state their time.
        medium: The medium.
        sequence: Its sequence.
        state: The state of its file.
        act: The act that names itself in the record, such as a repair, if any.

    Returns:
        The record, without a verdict.
    """
    now = str(to_column(clock.now()))
    body = _medium_body(medium, sequence, state, since=now)
    if act is not None:
        body |= {"act": act.value, "media": str(medium), "since": now}
    return _made(clock, "CardMedium", body)


def _medium_body(
    medium: MediaId, sequence: SequenceId, state: FileState, *, since: str | None
) -> dict[str, JsonValue]:
    return {
        "id": str(medium),
        "sequence": str(sequence),
        "card": str(_CARD),
        "fingerprint": hashlib.sha256(medium.bytes).hexdigest(),
        "file_state": state.value,
        "file_state_since": since,
        "file_name": "IMG_0001.JPG",
    }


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

    def named(
        self, medium: MediaId, sequence: SequenceId, state: FileState, act: NamedAct
    ) -> Record:
        """Make the CardMedium record of an act that names itself, such as a repair.

        Args:
            medium: The medium.
            sequence: Its sequence.
            state: The state that the record gives its file.
            act: The act.

        Returns:
            The record, without a verdict.
        """
        made = medium_record(self.world.clock, medium, sequence, state, act)
        self.world.clock.advance(_MINUTE)
        return made

    def copy_of(self, record: Record) -> Record:
        """Make a later record that repeats what another gave its medium, as a move writes it.

        Args:
            record: The CardMedium record whose state the writer last saw.

        Returns:
            The record, without a verdict.
        """
        body = {key: value for key, value in record.body.items() if key != "act"}
        made = _made(self.world.clock, "CardMedium", body)
        self.world.clock.advance(_MINUTE)
        return made

    def whole(self, medium: MediaId, sequence: SequenceId) -> Record:
        """Make the record by which the grouping places a medium whose file is whole.

        Args:
            medium: The medium.
            sequence: The sequence that it joins.

        Returns:
            The record, which gives no time of a change, without a verdict.
        """
        body = _medium_body(medium, sequence, FileState.AVAILABLE, since=None)
        made = _made(self.world.clock, "CardMedium", body)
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
