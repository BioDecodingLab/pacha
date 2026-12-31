"""The records of one invented photo, as the acts on its file and the imports write them.

Media and Annotation both read these records, so the tests of the rule that they share make them
here (GF9 in docs/design/media.md). Each record takes the clock's present time, and a test moves
the clock between two acts, or leaves it for two acts of one instant.
"""

import uuid
from dataclasses import dataclass, field

from pydantic import JsonValue

from pacha.media import records as media_records
from pacha.media.tables import CardMediumRow, MediaRow
from pacha.shared_kernel.enumerations import FileState, UnreadableReason
from pacha.shared_kernel.file_standing import NamedAct
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import CardId, SequenceId
from pacha.shared_kernel.records import Record, make_record, sequence_opened_by
from pacha.shared_kernel.values import Fingerprint
from tests.support.acts import COLLEAGUE, photo_rows
from tests.support.annotation import KEY
from tests.support.clock import FakeClock


def _recorded_rows() -> tuple[CardMediumRow, MediaRow]:
    medium, row = photo_rows()
    # A recording names the sequence that its photo opens; any other sequence is a placement.
    card = CardId(uuid.UUID(medium.card))
    medium.sequence = str(sequence_opened_by(card, Fingerprint(row.fingerprint)))
    return medium, row


@dataclass
class PhotoRecords:
    """Makes the records of one photo, whose file its first import kept whole.

    Attributes:
        clock: The clock that dates each record.
        rows: The photo's rows, as every computer that received its import holds them.
        recording: The record of the import that brought the photo.
    """

    clock: FakeClock = field(default_factory=FakeClock)
    rows: tuple[CardMediumRow, MediaRow] = field(default_factory=_recorded_rows)
    recording: Record = field(init=False)

    def __post_init__(self) -> None:
        """Record the import that brought the photo."""
        self.recording = self.imported()

    def imported(self, state: FileState = FileState.AVAILABLE) -> Record:
        """Make the record of an import of a file that the card gives whole.

        Args:
            state: «available», or «unverified» for a file whose copy failed its check (UC-14
                E3.1). Neither gives the state a time.
        """
        changes: dict[str, JsonValue] = {
            "file_state": state.value,
            "imported_at": str(to_column(self.clock.now())),
        }
        return self._made(media_records.medium_body(*self.rows, changes))

    def imported_damaged(self) -> Record:
        """Make the record of an import that read the file damaged, which gives why and when."""
        now = str(to_column(self.clock.now()))
        changes: dict[str, JsonValue] = {
            "file_state": FileState.UNREADABLE.value,
            "file_state_reason": UnreadableReason.FORMAT_NOT_READ.value,
            "file_state_since": now,
            "imported_at": now,
        }
        return self._made(media_records.medium_body(*self.rows, changes))

    def grouped(self, recording: Record) -> Record:
        """Make the record by which an import places the photo behind another of its sequence.

        It repeats what the recording says of the file, the time of the import included (MI19).

        Args:
            recording: The record by which the same import recorded the file.
        """
        return self._made({**recording.body, "sequence": str(SequenceId(uuid.UUID(int=43)))})

    def moved(self, seen: FileState = FileState.AVAILABLE) -> Record:
        """Make the record of a move on a computer that knows of no act on the file.

        Args:
            seen: The state of the last import that the computer received.
        """
        body = media_records.medium_body(*self.rows, {"file_state": seen.value})
        return self._made(body, superseded=self.recording)

    def put(self, state: FileState) -> Record:
        """Make the record of an act that gives the file a state now.

        Such an act names no other record, and the photo opens its sequence, so only the time of
        the state tells the record from that of an import.

        Args:
            state: The state, such as «available» for a restore from the backup.
        """
        changes: dict[str, JsonValue] = {
            "file_state": state.value,
            "file_state_since": str(to_column(self.clock.now())),
        }
        return self._made(media_records.medium_body(*self.rows, changes))

    def repaired(self) -> Record:
        """Make the record of an annotator who sends the photo's sequence to repair."""
        now = self.clock.now()
        body = media_records.repair_body(*self.rows, NamedAct.SEQUENCE_TO_REPAIR, now)
        return self._made(body)

    def repaired_while_gone(self) -> Record:
        """Make the record of a repair of a photo in «Papelera», whose file keeps its state."""
        now = self.clock.now()
        body = media_records.gone_body(*self.rows, NamedAct.SEQUENCE_TO_REPAIR, now)
        return self._made(body)

    def discarded(self, recording: Record) -> Record:
        """Make the discarded card of a cancelled import whose record a file already carried.

        Args:
            recording: The record of the cancelled import.
        """
        return make_record(
            self.clock,
            record_type="DiscardedCard",
            version=media_records.RECORD_VERSION,
            author=COLLEAGUE,
            key=KEY,
            body={"card": self.rows[0].card, "records": [str(recording.identifier)]},
        )

    def _made(self, body: dict[str, JsonValue], superseded: Record | None = None) -> Record:
        return make_record(
            self.clock,
            record_type="CardMedium",
            version=media_records.RECORD_VERSION,
            author=COLLEAGUE,
            key=KEY,
            body=body,
            superseded_record=None if superseded is None else superseded.identifier,
        )
