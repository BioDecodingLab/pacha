"""The notices that tell people that the species stopped their answers on an individual (UC-48).

They have a module of their own, because ``reactions.py``, which maps each record type to its
notices, nears Pylint's limit of 1,000 lines.
"""

from typing import Final

from pacha.desktop_shell.audience import NoticeAudience
from pacha.desktop_shell.notice_board import NoticeBoard
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey

ONLY_STOPPING: Final = ("FieldConsensusSetting", "Individual", "ObservationField")
"""The record types whose only notice tells of a stopped answer on an individual.

The record of an individual gives its species, which may be another one than the animal's. A field's
new readers, and the agreeing answers that they need, change the vote of the species field too, so
that field may leave Final (UC-18 V5, D-955).
"""


class IndividualStoppedNotice:
    """Tells the authors whose answers on an animal's individual a record stopped.

    The species field of the animal decides whether those answers count (D-286). While the field
    is Open they wait, and they count again once it is Final on the same species (UC-48 E9). When
    it becomes Final on another species, they stay in the history without effect (UC-48 E2).
    """

    def __init__(self, own: OwnFile, audience: NoticeAudience) -> None:
        """Write the notices into the shell's file.

        Args:
            own: The shell's own file.
            audience: Tells whose answers each record stopped.
        """
        self._board = NoticeBoard(own)
        self._audience = audience

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """List one notice for each author on each individual field that the record changed.

        Args:
            record: A record that may change the state of a species field.
            arrival: The record's arrival key, or None while the record waits.
        """
        # A take that does not count may still move a species field, so the verdict is not asked.
        if arrival is None:
            return
        for stopped in self._audience.stopped_individual_answers(arrival):
            kind = (
                NoticeKind.SPECIES_FIELD_OPEN
                if stopped.species_open
                else NoticeKind.INDIVIDUAL_OF_ANOTHER_SPECIES
            )
            for author in sorted(stopped.authors):
                self._board.tell(record, arrival, author, kind, field=stopped.field)
