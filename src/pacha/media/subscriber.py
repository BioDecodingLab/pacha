"""The subscriber of Media, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``HANDLERS`` to its handler, first when the record
joins the outbox and again when it arrives (pacha.shared_kernel.bus).
"""

import itertools
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final, Self

import peewee

from pacha.media.covered_media import CARD_UPLOAD, CardUploadHandler
from pacha.media.download_tasks import PHOTO_TRANSFER, PhotoTransferHandler
from pacha.media.notes_for_shell import (
    BACKUP_PLACE,
    CARD_MEDIUM,
    BackupPlaceHandler,
    CardMediumHandler,
)
from pacha.media.reactions import (
    CHANGES_OF_ANSWERS,
    HOLDS,
    REFERENCE_DISTANCE,
    REFERENCE_PHOTO,
    TAKE,
    BroughtPhotoHandler,
    CameraSetupHandler,
    CameraSetupReads,
    ReferenceDistanceHandler,
    SequenceHoldHandler,
    TakeHandler,
)
from pacha.media.records import (
    DISCARDED_CARD,
    REMOVED_FROM,
    TABLES_OF,
    CardDiscarded,
    RemovalHandler,
    RowHandler,
)
from pacha.media.shortfall import SHORTFALL, ShortfallHandler
from pacha.media.tables import (
    BroughtPhotoRow,
    CoveredMediumRow,
    FileStateChangeRow,
    GoneMediumRow,
    HeldSequenceRow,
    LostBackupPlaceRow,
    MediaShortfallRow,
    MediumInRepairRow,
    RowRecordRow,
    SetupSequenceRow,
    TakenBatchRow,
)
from pacha.shared_kernel.bus import EVERY_ROW, DerivedRows, HandlerFactory, Subscriber
from pacha.shared_kernel.files import Module, OwnRows
from pacha.shared_kernel.values import ArrivalKey

# The map from record type to the maker of its handler. A new reaction is one handler class,
# one line here and its rows in REBUILT (C13 of D-1066). A version that changes what a handler
# derives writes a new handler class and names it on its line here, because the module's file
# keeps the class of each type's handler and an edit inside the earlier class would go unseen.
# At the next start, the subscriber finds the changed declaration, clears the rows of REBUILT and
# replays every record (pacha.shared_kernel.bus). Each record type that the module writes itself
# has the one handler that applies it to its rows, a record of removal the one that deletes its
# row (pacha.media.records). A discarded card withdraws the records of a cancelled import that
# had already left (UC-14 E16.1), so its handler drops the rows that only those records kept.
# Annotation's answers and batches note which sequences no move, regrouping or clock correction
# may split, and their takes name the computer that prepares an assignment's media. The Field
# register's reference distance sets a medium's distance, and Annotation's reference photo names
# a brought photo (pacha.media.reactions). Synchronisation's CardUpload covers the media that its
# computer imported of a card, so the check of the cloud store looks for them (SC14). Media's own
# record of a restarted transfer also lets the next run go on with a cancelled download (MA17),
# so its handler stands after the general one of the module's own types. The handlers of a medium
# and of a backup place stand there too, since each also notes what the Desktop shell tells of the
# record (pacha.media.notes_for_shell). The report of media that do not fit on a holder's
# computer keeps the table of list_media_shortfalls (UC-07 E8.1).
HANDLERS: Final[Mapping[str, HandlerFactory[OwnRows]]] = MappingProxyType(
    {
        **dict.fromkeys(TABLES_OF, RowHandler),
        CARD_MEDIUM: CardMediumHandler,
        BACKUP_PLACE: BackupPlaceHandler,
        PHOTO_TRANSFER: PhotoTransferHandler,
        **dict.fromkeys(REMOVED_FROM, RemovalHandler),
        **dict.fromkeys(HOLDS, SequenceHoldHandler),
        DISCARDED_CARD: CardDiscarded,
        TAKE: TakeHandler,
        REFERENCE_DISTANCE: ReferenceDistanceHandler,
        REFERENCE_PHOTO: BroughtPhotoHandler,
        CARD_UPLOAD: CardUploadHandler,
        SHORTFALL: ShortfallHandler,
    }
)

# The rows that the handlers derive from records, by table. A table that only the handlers
# write maps to EVERY_ROW; a table that also holds rows that no record gives maps to
# DerivedRows.where, with the column and the values that mark the derived rows. When a record
# lands before the checkpoint, or arrives not counted after this computer applied it while it
# waited, the subscriber clears these rows and replays every arrived record, and every other row
# stays (pacha.shared_kernel.bus).
# Only the handlers write these tables, so every row of them is derived.
_DERIVED: Final[tuple[type[peewee.Model], ...]] = (
    *itertools.chain.from_iterable(TABLES_OF.values()),
    BroughtPhotoRow,
    SetupSequenceRow,
    CoveredMediumRow,
    FileStateChangeRow,
    GoneMediumRow,
    HeldSequenceRow,
    LostBackupPlaceRow,
    MediaShortfallRow,
    MediumInRepairRow,
    RowRecordRow,
    TakenBatchRow,
)
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    {
        # pylint: disable-next=protected-access  # Peewee keeps a model's table name in _meta.
        model._meta.table_name: EVERY_ROW  # noqa: SLF001  # Peewee keeps a model's table name in _meta.
        for model in _DERIVED
    }
)


def _reading(answers: CameraSetupReads) -> dict[str, HandlerFactory[OwnRows]]:
    # Each of these records may change which answers are in force. An answer also holds its
    # sequence, and a take is a row of Media's own, so the handler of each one runs first.
    def over(record_type: str) -> HandlerFactory[OwnRows]:
        first = HANDLERS.get(record_type)
        return lambda own: CameraSetupHandler(own, answers, None if first is None else first(own))

    return {record_type: over(record_type) for record_type in CHANGES_OF_ANSWERS}


class MediaSubscriber:
    """Reacts to the records that Media subscribes to (D-1056).

    The subscriber keeps its checkpoint, the arrival position of the last record it handled, in
    the module's own file. It catches up from the record files at every start and handles a
    record twice without effect (C52 of D-1079, D-1091). It keeps one adapter per old version of
    each record type that the module owns (D-1093).

    Attributes:
        subscriber: The shared kernel's subscriber, which the bus calls.
    """

    def __init__(self, own: OwnRows, answers: CameraSetupReads | None = None) -> None:
        """Read the checkpoint and make the handlers of ``HANDLERS`` over the module's file.

        Args:
            own: The module's own file, open for writing.
            answers: Annotation's view of the answers, which tells the sequences marked as a
                camera setup (UC-02 V8.2), or None where no view is wired and no mark is read.
        """
        handlers = HANDLERS if answers is None else {**HANDLERS, **_reading(answers)}
        self.subscriber: Final = Subscriber.over(Module.MEDIA, own, handlers, REBUILT)

    @classmethod
    def reading_answers(cls, answers: CameraSetupReads) -> Callable[[OwnRows], Self]:
        """Give the maker of the subscriber that reads Annotation's answers.

        Args:
            answers: Annotation's view of the answers.

        Returns:
            The maker of the subscriber over the module's own file.
        """
        return lambda own: cls(own, answers)

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return self.subscriber.checkpoint
