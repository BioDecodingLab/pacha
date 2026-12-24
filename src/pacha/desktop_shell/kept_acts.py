"""The notice of the acts that arrived too late to count, which a coordinator may still count.

An act arrives too late when its author's access, or a role of hers that allowed it, ended before
it arrived (UC-10 E9.1, CE-7). The arrival check of Synchronisation and membership keeps such an
act with that mark, and the shell reads the mark through a port, as ``NoticeAudience`` reads the
coordinators (D-1057, C12 of D-1066). For example, an expert reviews three sequences offline while
a coordinator removes her role. Her reviews arrive in one file, and each coordinator gets one
notice of three acts.
"""

import json
from typing import Protocol

from pacha.desktop_shell.audience import NoticeAudience
from pacha.desktop_shell.notice_board import NoticeBoard
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, KeptActs


class KeptActsReading(Protocol):
    """What Synchronisation and membership tells the shell about the acts it kept uncounted.

    The kernel's ``RefusedActView`` serves the port over that module's file, opened read-only.
    """

    def kept_beside(self, act: RecordId) -> KeptActs | None:
        """Give the acts kept with one refused act: the same author and the same arrival stamp.

        Args:
            act: The refused act's record.

        Returns:
            The acts, itself among them; None when no coordinator can count this one.
        """


class NoActsKept:
    """Stands in for a shell that is made without the view, as ``NobodyKnown`` does."""

    # pylint: disable-next=useless-return  # The protocol answers None, and mypy wants the return.
    def kept_beside(self, act: RecordId) -> KeptActs | None:
        """Know no kept act."""
        del act  # No view answers.
        return None


class KeptActsNotice:
    """Tells each coordinator in force of the acts of one author and one arrival stamp.

    Every computer handles the acts of a group in the same order, and each one gives the group the
    same notice, so a second handing and a replay list nothing new (C52 of D-1079).
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience, kept: KeptActsReading) -> None:
        """Write the notices into the shell's file, and ask the ports for the acts and the people.

        Args:
            own: The shell's own file, open for writing.
            audience: Who the coordinators are.
            kept: Which refused acts a coordinator may count.
        """
        self._board = NoticeBoard(own)
        self._audience = audience
        self._kept = kept

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List the coordinators' notice of a refused act that they may count.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """
        # Each question opens the other module's file, and nearly every record counts, so only a
        # refused one asks (QA-4).
        if arrival is None or record.verdict is not Verdict.NOT_COUNTED:
            return
        kept = self._kept.kept_beside(record.identifier)
        if kept is None:
            return
        text = json.dumps({"author": str(record.author), "acts": kept.acts, "cause": kept.cause})
        for coordinator in sorted(self._audience.coordinators(arrival)):
            self._board.tell(
                record,
                arrival,
                coordinator,
                NoticeKind.RECORDS_KEPT_NOT_COUNTED,
                text=text,
                # Two files of one author may share a stamp and come in two exchanges, so an act
                # of the second file gives the listed notice the new number of acts.
                subject=f"{record.author}|{arrival.stamp.isoformat()}",
            )
