"""The subscriber of the Desktop shell, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``HANDLERS`` to its handler, first when the record
joins the outbox and again when it arrives (pacha.shared_kernel.bus).
"""

import uuid
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final

from pacha.desktop_shell.audience import NobodyKnown, NoticeAudience
from pacha.desktop_shell.domain import TaskSource
from pacha.desktop_shell.reactions import REACTIONS
from pacha.desktop_shell.runs import RUN_REACTIONS, RunParts
from pacha.shared_kernel.bus import (
    EVERY_ROW,
    DerivedRows,
    HandlerFactory,
    RecordHandler,
    Subscriber,
    reaction_name,
)
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.files import Module, OwnFile, to_column
from pacha.shared_kernel.identifiers import NoticeId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

# The record types that the commands of the main journey write: the import of media, the
# batches and their answers, the consensus rule, the review, the export and the synchronisation
# (D-1071). A later task of the shell adds the types of the other use cases.
MAIN_JOURNEY_TYPES: Final = (
    "Answer",
    "Assignment",
    "BatchAssignment",
    "BoundingBox",
    "Bundle",
    "Camera",
    "CameraEvent",
    "Card",
    "CardMedium",
    "ComputerKeyRegistration",
    "ConsensusRule",
    "Countersignature",
    "Deployment",
    "EpicollectEntry",
    "Escalation",
    "FolderMapping",
    "FolderNamePattern",
    "HeldField",
    "Message",
    "NotPublicMark",
    "Organisation",
    "PeriodWithoutWork",
    "PublishedPackage",
    "RegistrationRejection",
    "ReleaseRecord",
    "Sequence",
    "ThreatCategoryProposal",
    "Visit",
)

# The record types of Models and datasets that the shell lists nothing for but the refusal of a
# record. A review, decision or choice notice shows to the other expert who opens the evaluation,
# the model or the job, through the queries of Models and datasets that read it (D-488, D-832,
# D-841). A retraining request waits in the pending work that Models and datasets reports through
# its view for the coordinators and the ML practitioners (UC-51; D-845).
MODELS_TYPES_SHOWN_ELSEWHERE: Final = (
    "ChoiceNotice",
    "DecisionNotice",
    "RequestWithdrawal",
    "RetrainingRequest",
    "RetrainingScope",
    "ReviewNotice",
)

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
    PACHA. A waiting record has no verdict yet, so it adds nothing.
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


# The map from record type to the maker of its handler, for the types whose only reaction is the
# notice that tells an author her act was refused. A new reaction of another kind is one class
# and one line in REACTIONS of pacha.desktop_shell.reactions (C13 of D-1066). A version that
# changes what a reaction derives writes a new class and names it here, in REACTIONS or in
# RUN_REACTIONS, because the module's file keeps the class of every reaction that InOrder
# composes, and an edit inside the earlier class would go unseen. At the next start, the
# subscriber finds the changed declaration, clears the rows of REBUILT and replays every record
# (pacha.shared_kernel.bus).
HANDLERS: Final[Mapping[str, HandlerFactory[OwnFile]]] = MappingProxyType(
    dict.fromkeys((*MAIN_JOURNEY_TYPES, *MODELS_TYPES_SHOWN_ELSEWHERE), RefusedActNotice)
)

# The rows that the handlers derive from records, by table. A table that only the handlers
# write maps to EVERY_ROW; a table that also holds rows that no record gives maps to
# DerivedRows.where, with the column and the values that mark the derived rows. When a record
# lands before the checkpoint, the subscriber clears these rows and replays every arrived
# record, and every other row stays (pacha.shared_kernel.bus). The shell's own operations set a
# task's state and a notice's read mark without a record, so those changes live in task_change
# and notice_read, which this map never names (D-1059). The tasks that modules start here, and
# the training pack's download that the shell starts itself, are no record's, so only the runs
# that records list leave background_task; their progress rows stay, so a replay keeps the epochs
# that Models and datasets reported. The replay asks the audience again with each record's own
# arrival key, and the audience answers as of that key, so the replay lists the same notices as
# the first handling (C52 of D-1079).
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    {
        "notice": EVERY_ROW,
        "run_record": EVERY_ROW,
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

    def __init__(self, handlers: Sequence[RecordHandler]) -> None:
        """Keep the handlers in the order they run.

        Args:
            handlers: The handlers, which each leave the same rows after a repeated handing.
        """
        self._handlers = tuple(handlers)

    @property
    def reaction(self) -> str:
        """The name of each composed handler, in order, as the shell's file keeps them.

        A version that adds a reaction to a type thereby changes the declaration of the
        subscriber's reactions, and the shell replays every record (pacha.shared_kernel.bus).
        """
        parts = ", ".join(reaction_name(handler) for handler in self._handlers)
        return f"{type(self).__module__}.{type(self).__qualname__}({parts})"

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
        self, own: OwnFile, audience: NoticeAudience | None = None, runs: RunParts | None = None
    ) -> None:
        """Read the checkpoint and make the handlers of the maps of reactions.

        Every type of ``REACTIONS`` and ``RUN_REACTIONS`` also gets the notice that tells an
        author her act was refused, which ``HANDLERS`` gives the types of the main journey.

        Args:
            own: The module's own file, open for writing.
            audience: Who the other modules say a notice goes to. The wiring of the local API
                builds each subscriber from its file alone, so the default names no one and the
                reactions that need an audience list nothing until PACHA's start hands one over
                (pacha.desktop_shell.audience).
            runs: This computer's key and the source of the training pack. The default knows
                neither, so no run is listed and no pack downloaded until PACHA's start hands
                them over (pacha.desktop_shell.runs).
        """
        heard = NobodyKnown() if audience is None else audience
        parts = RunParts() if runs is None else runs
        handlers: dict[str, RecordHandler] = {}
        for kind in sorted(HANDLERS.keys() | REACTIONS.keys() | RUN_REACTIONS.keys()):
            refusal = HANDLERS.get(kind, RefusedActNotice)(own)
            reactions = [make(own, heard) for make in REACTIONS.get(kind, ())]
            runs_made = [make(own, parts) for make in RUN_REACTIONS.get(kind, ())]
            handlers[kind] = InOrder([refusal, *reactions, *runs_made])
        self.subscriber: Final = Subscriber(Module.DESKTOP_SHELL, own, handlers, rebuilt=REBUILT)

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return self.subscriber.checkpoint
