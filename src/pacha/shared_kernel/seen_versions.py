"""The version of each object that each person last saw, so that PACHA refuses a stale change.

A change of a person, a field, a camera or a model setting fails when someone else changed the
object after the version that she saw (CE-5). No operation receives that version, so the core keeps
in memory the version of each object that each person last read or wrote.

PACHA may take her own change back, because the change never reached the cloud store (CE-4, UC-01
E6, E9). The object then stands as it stood before, and nobody else changed it. Her note therefore
returns to the version that she saw before that change, so the same change goes through when she
makes it again. A change of someone else that arrived meanwhile is another version, and PACHA still
refuses hers. An empty note could not tell the two cases apart.
"""

from collections.abc import Hashable, Mapping
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.bus import NeverReached, RecordBus, SendListener
from pacha.shared_kernel.identifiers import PersonId, RecordId


@dataclass(frozen=True, slots=True)
class _Seen[Version]:
    """A version that a person saw.

    Attributes:
        version: The version.
        written_by: A record of her own act that wrote the version; None for one that she read.
    """

    version: Version
    written_by: RecordId | None = None


class SeenVersions[Item: Hashable, Version](SendListener):
    """The version that each person last saw of each object of one kind.

    A service notes each version that it shows with ``note_read`` and each one that a command
    writes with ``note_change``. A command that refuses a stale change first asks
    ``changed_since``, or compares ``last_seen`` itself. A module chooses what a version is: the
    record that last wrote a camera, the digest of a person's grants or the value of a setting.

    The notes live in memory alone, so a change made after the core restarts, before she reads the
    object again, meets no refusal.
    """

    def __init__(self) -> None:
        """Start with nothing seen; ``following`` makes the notes that a service takes."""
        # The last version stands at the end. The versions before it stay, because PACHA may take
        # back the act that wrote the last one, or several of her acts one after the other.
        self._seen: dict[tuple[PersonId, Item], tuple[_Seen[Version], ...]] = {}

    @classmethod
    def following(cls, bus: RecordBus) -> Self:
        """Start with nothing seen, and hear of each act that PACHA takes back.

        Args:
            bus: The bus that tells what became of each act that needs the cloud store.

        Returns:
            The notes.
        """
        notes = cls()
        bus.listen_to_sends(notes)
        return notes

    def note_read(self, person: PersonId, item: Item, version: Version) -> None:
        """Note the version that PACHA shows a person.

        Args:
            person: Whoever reads; only her own next change compares with the note.
            item: The object that she reads.
            version: The version that she sees.
        """
        seen = self._seen.get((person, item), ())
        # She may read her own change before its send is confirmed. The note then keeps the version
        # before the change, which she needs if PACHA takes the change back (UC-01 E9).
        if not seen or seen[-1].version != version:
            self._seen[person, item] = (_Seen(version),)

    def note_change(
        self, person: PersonId, item: Item, *, over: Version, version: Version, by: RecordId
    ) -> None:
        """Note the version that a person's own act wrote, since she knows what she wrote.

        Args:
            person: Whoever made the act.
            item: The object that the act changed.
            over: The version that the act replaced, which counts as seen when she had read none.
            version: The version that the act wrote.
            by: A record of the act. PACHA takes an act back whole, so any of its records tells.
        """
        seen = self._seen.get((person, item), (_Seen(over),))
        self._seen[person, item] = (*seen, _Seen(version, by))

    def last_seen(self, person: PersonId, item: Item) -> Version | None:
        """Give the version that a person last saw.

        Args:
            person: The person whose change waits to be saved.
            item: The object that her change names.

        Returns:
            The version, or None when she saw none since the core started.
        """
        seen = self._seen.get((person, item))
        return None if seen is None else seen[-1].version

    def changed_since(self, person: PersonId, item: Item, current: Version) -> bool:
        """Tell whether an object stands at another version than the one that a person last saw.

        Args:
            person: The person whose change waits to be saved.
            item: The object that her change names.
            current: The version of the object on this computer now.

        Returns:
            True when she last saw another version; False when she saw this one or none.
        """
        seen = self._seen.get((person, item))
        return seen is not None and seen[-1].version != current

    def acts_taken_back(self, records: Mapping[RecordId, NeverReached]) -> None:
        """Forget the versions that acts wrote which never reached the cloud store.

        Args:
            records: Each record of those acts, with why it never reached the store.
        """
        for seen_by, seen in self._seen.items():
            # A version that she read has no record, so at least the first of the versions stays.
            self._seen[seen_by] = tuple(each for each in seen if each.written_by not in records)

    def send_ended(self) -> None:
        """Do nothing: PACHA may still take back an act whose upload broke off (UC-01 E9)."""
