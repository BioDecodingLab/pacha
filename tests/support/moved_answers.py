"""The parts that let a computer of the exchange world move a restricted field's answers.

``FieldRows`` stands in for Annotation's ``FieldView``, so a test says who may read a field and
which version of it Annotation refused. ``FieldMoves`` wires the folder rule, the third folder and
the answer copies over it, as the running core does over the real view (UC-43 V7.4, D-955).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import ArrivedRecords
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, ObservationFieldId, RecordId
from pacha.shared_kernel.services import FolderRule, RecordOutbox
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import FieldView
from pacha.synchronisation.answer_moves import AnswerMover
from pacha.synchronisation.exchange_sources import folders_held, folders_in
from pacha.synchronisation.ports import CloudStore
from pacha.synchronisation.records import RecordMaker
from pacha.synchronisation.restricted_fields import AnswerFolderRule, ThirdFolderMaker

ROOT: Final = "Shared drive/PACHA · Invented Ridge Group"
"""The organisation's folder in the fake store."""

FOLDERS: Final[Mapping[FolderKind, SharedFolder]] = MappingProxyType(folders_in(ROOT))
"""The organisation's three folders by kind."""


@dataclass
class FieldRows:
    """A fake of Annotation's ``FieldView``: the readers of each field and the refused versions.

    Attributes:
        readers: The readers of each field that this computer holds; any other field is unknown.
        refused: The versions that Annotation does not count.
        behind: Whether Annotation has still to judge the last versions that arrived.
    """

    readers: dict[ObservationFieldId, FieldReaders] = field(default_factory=dict)
    refused: set[RecordId] = field(default_factory=set)
    behind: bool = False

    def readers_of(self, field: ObservationFieldId) -> FieldReaders | None:
        """Give a field's readers, or None for a field that this computer does not hold."""
        return self.readers.get(field)

    def version_counts(self, version: RecordId) -> bool:
        """Tell whether a version counts, that is, whether the test did not refuse it."""
        return version not in self.refused

    def has_reached(self, arrival: ArrivalKey, history: ArrivedRecords) -> bool:
        """Tell whether Annotation judged every version, which the test decides for all."""
        del arrival, history  # The test names no place in the history.
        return not self.behind


@dataclass(frozen=True)
class OneKey:
    """A computer that held one key only, for a test of the third folder's maker.

    Attributes:
        key: The key.
    """

    key: ComputerKeyId

    def remembers_key(self, key: ComputerKeyId) -> bool:
        """Tell whether a key is the computer's one key."""
        return key == self.key


@dataclass(frozen=True)
class KindPlan:
    """The folders that a person's roles open, by kind; her computer reads and writes them.

    Attributes:
        kinds: The kinds, the folder of every other record first.
    """

    kinds: tuple[FolderKind, ...]

    def written(self) -> Sequence[SharedFolder]:
        """List the folders that the computer writes."""
        return self.readable()

    def readable(self) -> Sequence[SharedFolder]:
        """List the folders that the computer reads."""
        return [FOLDERS[kind] for kind in self.kinds]


@dataclass(frozen=True)
class FieldMoves:
    """Wires the answer copies of one computer over its view of the fields.

    Attributes:
        fields: The computer's view of the fields, a fake or Annotation's own.
    """

    fields: FieldRows | FieldView

    def rule(self, others: FolderRule) -> FolderRule:
        """Give the rule that files the answers by their field's readers."""
        return AnswerFolderRule(FOLDERS, self.fields, others)

    def third(self, own: OwnFile, cloud: CloudStore, outbox: RecordOutbox) -> ThirdFolderMaker:
        """Give the maker of the third folder for the computer of an outbox."""
        return ThirdFolderMaker(own, self.fields, cloud, ROOT, outbox)

    def mover(self, own: OwnFile, outbox: RecordOutbox, maker: RecordMaker) -> AnswerMover:
        """Give the writer of the answer copies, over the folders that the store holds."""
        return AnswerMover(
            own=own,
            fields=self.fields,
            folders=FOLDERS,
            held=lambda: folders_held(own, ROOT, self.fields),
            outbox=outbox,
            maker=maker,
        )
