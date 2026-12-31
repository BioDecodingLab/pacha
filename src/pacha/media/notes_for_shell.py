"""Notes what the Desktop shell tells of a medium in repair and of a lost backup place.

The shell tells the coordinators which sequence waits in repair, and how many deployments a lost
place left without a verified copy (UC-02 E1.2, UC-15 V6.2). The shell asks when it handles the
record, and on a computer that catches up Media has by then handled every later record too: a
medium that arrived later may have changed the sequence's code, and a later backup may cover the
deployments again. Each handler here therefore writes the answer when Media handles the record,
beside the rows that ``RowHandler`` writes, and the note never changes (C52 of D-1079, D-1091).
"""

import uuid
from typing import TYPE_CHECKING, Final, cast

from pacha.media.backup_queries import left_without_copy
from pacha.media.backup_rows import find_placed_media
from pacha.media.records import RowHandler
from pacha.media.tables import CardMediumRow, LostBackupPlaceRow, MediumInRepairRow
from pacha.shared_kernel.file_standing import REPAIRS
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import BackupPlaceId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import CARD_SEQUENCES, identifier_list, sequence_codes

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from pacha.shared_kernel.files import ColumnValue

CARD_MEDIUM: Final = "CardMedium"
BACKUP_PLACE: Final = "BackupPlace"

_LOSS: Final = "record_backup_place_lost"
"""The act of the BackupPlace record that marks a place lost, which its body names under «act»."""

_REPAIR_ACTS: Final = frozenset(act.value for act in REPAIRS)
"""The acts of the CardMedium records that send a medium to repair, as their bodies name them."""


class CardMediumHandler:
    """Writes a medium's rows, then notes the code of its sequence when it goes to repair."""

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own
        self._rows = RowHandler(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the medium's rows, then the note of a repair that arrived and counts.

        Args:
            record: A CardMedium record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.

        Raises:
            ValueError: When the record's version or body does not fit its type.
        """
        self._rows.handle(record, arrival)
        # The shell tells of the two repairs alone. A restore names itself too, and the code of a
        # sequence takes a read of the whole card, so 3,000 restored photos must not ask for it.
        if record.verdict is not Verdict.COUNTS or record.body.get("act") not in _REPAIR_ACTS:
            return
        medium = str(record.body["media"])
        code = self._sequence_code(medium)
        # A cancelled import may have withdrawn the medium, and nobody restores it then (D-597).
        if code is not None:
            MediumInRepairRow.insert(
                record=str(record.identifier), medium=medium, sequence_code=code
            ).on_conflict_ignore().execute()

    def _sequence_code(self, medium: str) -> str | None:
        row = CardMediumRow.get_or_none(CardMediumRow.id == medium)
        if row is None:
            return None
        # Peewee's stubs leave execute_sql untyped, so the cast names what it returns.
        run = cast(
            "Callable[[str, tuple[ColumnValue, ...]], Iterable[tuple[ColumnValue, ...]]]",
            self._own.database.execute_sql,
        )
        sequences = run(CARD_SEQUENCES, (identifier_list([row.sequence]),))
        return sequence_codes(sequences).get(str(row.sequence))


class BackupPlaceHandler:
    """Writes a backup place's row, then notes what its loss left without a verified copy."""

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._rows = RowHandler(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Write the place's row, then the note of a loss that arrived and counts.

        Args:
            record: A BackupPlace record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.

        Raises:
            ValueError: When the record's version or body does not fit its type.
        """
        self._rows.handle(record, arrival)
        if record.verdict is not Verdict.COUNTS or record.body.get("act") != _LOSS:
            return
        place = str(record.body["backup_place"])
        _, deployments = left_without_copy(find_placed_media(BackupPlaceId(uuid.UUID(place))))
        LostBackupPlaceRow.insert(
            record=str(record.identifier), backup_place=place, deployments_left=len(deployments)
        ).on_conflict_ignore().execute()
