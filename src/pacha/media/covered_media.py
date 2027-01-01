"""The media that a CardUpload record covers, and the adapter that serves ``MediaInStore``.

The computer that imported a card writes a ``CardUpload`` record once every medium it imported
of that card lies in the cloud store (UC-10 V3.2). A coordinator's computer looks for a missing
or altered medium only after such a record covers it (UC-10 E20.1), because a file that is still
on its way is no missing file. The list of a person's unsent media counts the media that no record
covers, and the covered ones that are unverified or unreadable (UC-36 V10.1). The planner fixed
the reaction on 3 December 2026 under D-1114, and rows SC8 and SC14 of docs/design/media.md state
it.
"""

import uuid
from collections.abc import Collection
from typing import Final

import peewee

from pacha.media.tables import CardMediumRow, CoveredMediumRow, RowRecordRow
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

CARD_UPLOAD: Final = "CardUpload"
"""Synchronisation's record that the media a computer imported of a card lie in the store."""

_CHUNK: Final = 500
"""How many identifiers one query names, below SQLite's limit of variables for a statement."""


def _canonical(value: object) -> str | None:
    """Read an identifier of a body in its canonical form, or None when it holds none."""
    try:
        return str(uuid.UUID(str(value))) if isinstance(value, str) else None
    except ValueError:
        return None


class CardUploadHandler:
    """Marks the media of a card that its CardUpload covers, once the record arrives.

    A medium is covered when the computer that signed the CardUpload also signed the medium's
    recording, and when that recording was made before the CardUpload. A medium that the same
    computer imports later waits for the CardUpload that follows its own upload (UC-10 V3.2), and
    a medium that another computer imported waits for that computer's record. The record
    identifier is a UUID version 7 that starts with its time, so the order of two records that one
    computer made is the order of their identifiers, and the order in which they arrive agrees
    with it while the files of one series are stamped in order (new_record_id; D-1091). A file
    sent with its stamps pending gets them later (D-597), so one stamped after the file that
    carries the CardUpload could arrive after it; the planner confirms that case.

    The handler acts only when the record counts. A record that waits has no verdict, and the
    arrival check may refuse it (D-370), which would leave a cover that no record gives. The
    identifier, not the moment of handling, decides which media come before the record, so the
    importing computer, which holds its own later media before the record arrives, covers the
    same media as every other computer. A second handing writes nothing, since a medium keeps the
    first CardUpload that covered it (C52 of D-1079).
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Cover the card's media that this record's computer imported before the record.

        Args:
            record: Synchronisation's CardUpload record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits; the handler ignores it.
        """
        del arrival  # The record's identifier, not its place in the arrival order, ranks the media.
        if record.verdict is not Verdict.COUNTS:
            return
        card = _canonical(record.body.get("card"))
        if card is None:
            # The arrival check judges a malformed body; a handler that raised on it would hold
            # back every later record of the subscriber.
            return
        # Only a recording of a file keeps a row, so a move or a regrouping that this computer made
        # of another computer's medium never makes the medium its own (UC-10 V3.2; MC9). The
        # outer query reads card media alone, so a brought photo's row never reaches it.
        recorded_before = RowRecordRow.select(RowRecordRow.row).where(
            RowRecordRow.keeps_row
            & ~RowRecordRow.discarded
            & (RowRecordRow.computer == str(record.key))
            & (RowRecordRow.record < str(record.identifier))
        )
        covered = CardMediumRow.select(
            CardMediumRow.id, CardMediumRow.card, peewee.Value(str(record.identifier))
        ).where((CardMediumRow.card == card) & CardMediumRow.id.in_(recorded_before))
        CoveredMediumRow.insert_from(
            covered, [CoveredMediumRow.id, CoveredMediumRow.card, CoveredMediumRow.upload]
        ).on_conflict_ignore().execute()


class CoveredMedia:
    """Serves ``MediaInStore`` from the rows that the handler of CardUpload records keeps."""

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, which this adapter only reads.

        Args:
            own: The module's own file.
        """
        self._own = own

    def recorded(self, media: Collection[MediaId]) -> frozenset[MediaId]:
        """Name the given media that a CardUpload record covers.

        Args:
            media: The media to look up among those that a CardUpload covers.

        Returns:
            The media with that record.
        """
        wanted = sorted(str(medium) for medium in media)
        found: set[MediaId] = set()
        with self._own.bound():
            for start in range(0, len(wanted), _CHUNK):
                rows = CoveredMediumRow.select(CoveredMediumRow.id).where(
                    CoveredMediumRow.id.in_(wanted[start : start + _CHUNK])
                )
                # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
                found.update(MediaId(uuid.UUID(row.id)) for row in rows)
        return frozenset(found)
