"""The subscriber of the Desktop shell, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``REACTIONS`` or ``RUN_REACTIONS`` to its handlers,
first when the record joins the outbox and again when it arrives. It hands every other record
that arrives and does not count to ``RefusalNotices``, whatever its type, so the shell needs no
list of the types that the other modules write (pacha.shared_kernel.bus).
"""

import json
import uuid
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final

from pacha.desktop_shell.audience import NobodyKnown, NoticeAudience
from pacha.desktop_shell.domain import TaskSource
from pacha.desktop_shell.kept_acts import KeptActsNotice, KeptActsReading, NoActsKept
from pacha.desktop_shell.notice_board import NoticeBoard
from pacha.desktop_shell.reactions import REACTIONS
from pacha.desktop_shell.runs import RUN_REACTIONS, RunParts
from pacha.shared_kernel.bus import (
    EVERY_ROW,
    Arrival,
    DerivedRows,
    RecordHandler,
    Subscriber,
    reaction_name,
)
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.files import Module, OwnFile, to_column
from pacha.shared_kernel.identifiers import NoticeId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

# Every computer names the notice of a refused record alike, from the record and its author, so
# a second handing of the record finds the notice already there (C52 of D-1079).
_REFUSAL_NOTICES: Final = uuid.UUID("5d0c1f3e-7a42-4b8e-9c61-2e8f4a7b3d10")


def refusal_notice(record: Record) -> NoticeId:
    """Name the notice that tells a record's author her act was not counted.

    Args:
        record: The refused record.

    Returns:
        The same identifier for the same record on every computer.
    """
    return NoticeId(uuid.uuid5(_REFUSAL_NOTICES, f"{record.identifier}|{record.author}"))


class RefusedActNotice:
    """Lists a notice for the author of each record that arrived and does not count (D-370).

    Every computer judges an arriving record alike and keeps a refused record, marked not counted
    with its reason. The author learns of it through this notice on any computer where she opens
    PACHA, whatever the record's type (UC-10 E18, E23). A waiting record has no verdict yet, so
    it adds nothing.
    """

    def __init__(self, own: OwnFile) -> None:
        """Write the notices into the shell's own file.

        Args:
            own: The shell's own file, open for writing.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the notice of a refused record, once.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is None or record.verdict is not Verdict.NOT_COUNTED:
            return
        notice = refusal_notice(record)
        self._own.connection.execute(
            "INSERT OR IGNORE INTO notice (id, notice, person, read, kind, text, raised_at, record)"
            " VALUES (?, ?, ?, 0, ?, ?, ?, ?)",
            (
                str(notice),
                str(notice),
                str(record.author),
                NoticeKind.RECORD_NOT_COUNTED.value,
                record.reason,
                to_column(arrival.stamp),
                str(record.identifier),
            ),
        )


class RefusalNotices:
    """Hears each refused record that no reaction of its type takes (pacha.shared_kernel.bus).

    A refused record tells its author, as ``RefusedActNotice`` does, so a record of any type
    reaches her, even one of a type that no version writes (UC-10 E23). A copy that reused the
    identifier of a record that counts, with other content, tells the coordinators in force at
    its arrival instead (UC-10 E17, D-583). Its notice names the identifier and both files. An act
    that a coordinator may still count tells its author and the coordinators (UC-10 E9.1).
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience, kept: KeptActsReading) -> None:
        """Write the notices into the shell's own file, and ask the audience for the coordinators.

        Args:
            own: The shell's own file, open for writing.
            audience: Who the coordinators are.
            kept: Which refused acts a coordinator may count.
        """
        self._author = RefusedActNotice(own)
        self._kept = KeptActsNotice(own, audience, kept)
        self._board = NoticeBoard(own)
        self._audience = audience

    def refused(self, arrival: Arrival) -> None:
        """List the notices of one refused record, once.

        Args:
            arrival: The refused record, with the two files when it reused an identifier.
        """
        record = arrival.record
        files = arrival.reused
        if files is None:
            self._author.handle(record, arrival.key)
            self._kept.handle(record, arrival.key)
            return
        # list_notices returns the text and not the notice's record, so the text names the
        # identifier beside both paths, and the window reads them by these names (UC-51).
        named = {
            "identifier": str(record.identifier),
            "counted_in": files.counted_in,
            "kept_in": files.kept_in,
        }
        text = json.dumps(named)
        # Three copies of one identifier make two reused copies, so each copy's line names its
        # own notice, and a second handing of the same copy adds nothing (C52 of D-1079).
        copy = f"{record.identifier}|{arrival.fingerprint}"
        for coordinator in sorted(self._audience.coordinators(arrival.key)):
            self._board.tell(
                record,
                arrival.key,
                coordinator,
                NoticeKind.REUSED_IDENTIFIER,
                text=text,
                subject=copy,
            )


# The rows that the handlers derive from records, by table. A table that only the handlers write
# maps to EVERY_ROW; a table that also holds rows that no record gives maps to DerivedRows.where,
# with the column and the values that mark the derived rows. When a record lands before the
# checkpoint, or arrives not counted after this computer applied it while it waited, the
# subscriber clears these rows and replays every arrived record, and every other row stays
# (pacha.shared_kernel.bus). The shell's own operations set a task's state and a notice's read
# mark without a record, so those changes live in task_change and notice_read, which this map
# never names (D-1059). The tasks that modules start here, and the training pack's download that
# the shell starts itself, are no record's, so only the runs that records list leave
# background_task; their progress rows stay, so a replay keeps the epochs that Models and datasets
# reported. The replay asks the audience again with each record's own arrival key, and the
# audience answers as of that key, so the replay lists the same notices as the first handling (C52
# of D-1079).
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    {
        "notice": EVERY_ROW,
        "run_record": EVERY_ROW,
        "role_start": EVERY_ROW,
        "background_task": DerivedRows.where("listed_by", TaskSource.RECORD.value),
        "measurement_event": DerivedRows.where("kind", "ModelTiming"),
    }
)


class InOrder:
    """Hands one record to several handlers, one after the other, inside one transaction.

    A record type may need two reactions, such as the notice of a refused give-back for its author
    and the notice of an accepted give-back for the expert who escalated the field. Composition
    keeps each reaction a class of its own (C11 of D-1066).
    """

    def __init__(self, handlers: Sequence[RecordHandler], asking: str = "") -> None:
        """Keep the handlers in the order they run.

        Args:
            handlers: The handlers, which each leave the same rows after a repeated handing.
            asking: The name of the audience that the handlers ask; empty while none is wired.
        """
        self._handlers = tuple(handlers)
        self._asking = f" asking {asking}" if asking else ""

    @property
    def reaction(self) -> str:
        """The name of each composed handler, in order, as the shell's file keeps them.

        A version that adds a reaction to a type thereby changes the declaration of the
        subscriber's reactions, and the shell replays every record (pacha.shared_kernel.bus). A
        version that answers the reactions from another audience changes the declaration too, so
        a file that an earlier version wrote while nobody was known lists its notices.
        """
        parts = ", ".join(reaction_name(handler) for handler in self._handlers)
        return f"{type(self).__module__}.{type(self).__qualname__}({parts}){self._asking}"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Hand the record to each handler in turn.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """
        for handler in self._handlers:
            handler.handle(record, arrival)


class DesktopShellSubscriber:
    """Reacts to the records that the Desktop shell subscribes to (D-1056).

    The subscriber keeps its checkpoint, the arrival position of the last record it handled, in
    the module's own file. It catches up from the record files at every start and handles a
    record twice without effect (C52 of D-1079, D-1091). It keeps one adapter per old version of
    each record type that the module owns (D-1093).

    Attributes:
        subscriber: The shared kernel's subscriber, which the bus calls.
    """

    def __init__(
        self,
        own: OwnFile,
        audience: NoticeAudience | None = None,
        runs: RunParts | None = None,
        kept: KeptActsReading | None = None,
    ) -> None:
        """Read the checkpoint and make the handlers of the maps of reactions.

        Every type of ``REACTIONS`` and ``RUN_REACTIONS`` also gets two notices, before its
        reactions: the one that tells an author her act was refused, and the one that tells the
        coordinators of an act they may count. The bus hands a refused record of any other type
        to ``RefusalNotices``, which lists the same notices (C13 of D-1066).

        Args:
            own: The module's own file, open for writing.
            audience: Who the other modules say a notice goes to. PACHA's start hands over the
                audience that reads their views (pacha.local_api.notice_audience). The default
                names no one, so the reactions that need an audience list nothing
                (pacha.desktop_shell.audience).
            runs: The keys of this computer and the source of the training pack. PACHA's start
                hands over the outbox, which remembers the keys, and task REL-PACK the source.
                The default knows neither, so it lists no run and no download
                (pacha.desktop_shell.runs).
            kept: Which refused acts a coordinator may count, from the view of Synchronisation
                and membership. The default knows none (pacha.desktop_shell.kept_acts).
        """
        heard = NobodyKnown() if audience is None else audience
        # A shell without an audience keeps the plain names of its reactions.
        kind = type(heard)
        asking = "" if audience is None else f"{kind.__module__}.{kind.__qualname__}"
        parts = RunParts() if runs is None else runs
        late = NoActsKept() if kept is None else kept
        handlers: dict[str, RecordHandler] = {}
        for record_type in sorted(REACTIONS.keys() | RUN_REACTIONS.keys()):
            reactions = [make(own, heard) for make in REACTIONS.get(record_type, ())]
            runs_made = [make(own, parts) for make in RUN_REACTIONS.get(record_type, ())]
            refusals: list[RecordHandler] = [
                RefusedActNotice(own),
                KeptActsNotice(own, heard, late),
            ]
            handlers[record_type] = InOrder([*refusals, *reactions, *runs_made], asking)
        self.subscriber: Final = Subscriber(
            Module.DESKTOP_SHELL,
            own,
            handlers,
            rebuilt=REBUILT,
            refusals=RefusalNotices(own, heard, late),
        )

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return self.subscriber.checkpoint
