"""The cards whose media changed since the upload last read them (D-1056, D-574).

Media writes a record of type «CardMedium» each time its import keeps a file and each time a
file changes, such as a damaged file that a restore makes available again. Synchronisation and
membership notes the card that such a record names, and the upload reads the media of the noted
cards only. The clock exchange therefore costs nothing for a season whose files are all up, and
a second computer of the person reads each card once (D-379, QA-6).
"""

import uuid
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import AnyHandlerFactory
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.file_standing import GONE, NamedAct
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, RecordId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey

# Synchronisation may not import Media (C14 of D-1066), so it names Media's record type and
# the field of the card by the text that the record carries.
CARD_MEDIUM: Final = "CardMedium"
"""The type of Media's record of one card file, which names its card in the field «card»."""

_GIVEN_BY_THE_ACT_ON_FILES: Final = frozenset({*GONE, FileState.RETAINED})
"""The states that only ``change_file_state`` gives a file: in «Papelera», erased or retained."""


def erases_medium(record: Record) -> bool:
    """Tell whether a record erases the file of a medium, which is a privacy act (D-891, D-956).

    A «CardMedium» also moves a medium, corrects its time or sends it to «Papelera». The record of
    a repair names its act and only copies the state of a file that was erased before.

    Args:
        record: A record of the type «CardMedium».

    Returns:
        True when the record gives the file the state «borrado» itself.
    """
    return record.body.get("file_state") == FileState.ERASED.value and "act" not in record.body


def changes_file_state(record: Record) -> bool:
    """Tell whether a record comes from ``change_file_state``, a coordinator's act on files.

    A restore names its act, since it may give a file any earlier state back. The other changes
    name none, so their state tells them (GF9 in docs/design/media.md). A move, a regrouping or a
    clock correction of a photo in «Papelera» copies that state, and its record names the one that
    it supersedes (MC9).

    Args:
        record: A record of any type, which an act that needs the store wrote.

    Returns:
        True for a «CardMedium» that names the act, or that names none and gives the file a state
        that no other act gives.
    """
    if record.type != CARD_MEDIUM or record.superseded_record is not None:
        return False
    act = record.body.get("act")
    if act is not None:
        return act == NamedAct.RESTORED_FROM_BIN.value
    return record.body.get("file_state") in _GIVEN_BY_THE_ACT_ON_FILES


class ChangedCards:
    """The noted cards, each with the latest record that named it, in the module's own file.

    The table ``changed_card`` keeps them. The upload clears a card only while the card still
    holds the record that the upload read with it, so a record that arrives during an upload
    keeps its card for the next one.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def note(self, card: CardId, record: RecordId) -> None:
        """Note a card that a record named; the same record noted again changes nothing.

        The caller commits, as the bus does around a handler.

        Args:
            card: The card.
            record: The record that named it.
        """
        self._own.connection.execute(
            "INSERT INTO changed_card (card, record) VALUES (?, ?)"
            " ON CONFLICT (card) DO UPDATE SET record = excluded.record",
            (str(card), str(record)),
        )

    def noted(self) -> dict[CardId, RecordId]:
        """Give every noted card with the latest record that named it.

        Returns:
            The cards.
        """
        rows = self._own.connection.execute("SELECT card, record FROM changed_card").fetchall()
        return {
            CardId(uuid.UUID(str(card))): RecordId(uuid.UUID(str(record))) for card, record in rows
        }

    def clear(self, card: CardId, read_with: RecordId) -> None:
        """Forget a card that the upload finished with, unless a later record named it since.

        Args:
            card: The card.
            read_with: The record that the card held when the upload read it.
        """
        with self._own.connection:
            self._own.connection.execute(
                "DELETE FROM changed_card WHERE card = ? AND record = ?",
                (str(card), str(read_with)),
            )


class CardChangeHandler:
    """Notes the card of each record of one card file, as the bus hands it on (D-1056)."""

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._cards = ChangedCards(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Note the record's card, whether the record waits, arrived or failed its check.

        A note only asks the upload to read the card again, and the upload sends what Media's
        rows hold, so an extra note costs one read and sends nothing twice. The waiting record
        counts too, so the importing computer sends a card without waiting for its stamps. A
        body without a readable card notes nothing, since a handler that raised would hold
        every later record back for good.

        Args:
            record: The record.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The note is the same before and after the record arrives.
        named = record.body.get("card")
        if not isinstance(named, str):
            return
        try:
            card = CardId(uuid.UUID(named))
        except ValueError:
            return
        self._cards.note(card, record.identifier)


HANDLERS: Final[Mapping[str, AnyHandlerFactory[OwnFile]]] = MappingProxyType(
    {CARD_MEDIUM: CardChangeHandler}
)
"""The handler of Media's record of one card file."""
