"""The folders that a computer reads and writes, by its person's roles in force (D-354, D-955).

Every member reads the shared folder. A coordinator also reads the coordinators' folder, and a
coordinator, an expert or a specialist reads the third folder once the store holds it
(``domain.folders_of``). The computer always reads the shared folder, since its person's own
records, her roles included, reach it there first. For example, Olga, an expert, reads the shared
folder and, once a field admits experts and specialists, the third folder; the coordinators'
folder stays closed to her. A computer sends its record files to the same folders, so a copy of a
restricted answer reaches the folder of the field's readers (UC-43 V7.4).

A storage may share «shared» alone with a person, and then this computer knows no path of the
other two folders, whatever her roles open (``folder_paths``). It reads and writes the folders whose
paths it knows.
"""

from collections.abc import Sequence
from typing import Protocol

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FolderKind, Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.synchronisation.domain import folders_of
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.exchange_sources import folders_held
from pacha.synchronisation.ports import OrganisationFolderStore, TimeSourceError
from pacha.synchronisation.restricted_fields import FieldVersionsSource


class PersonRoles(Protocol):
    """Gives the person behind a computer's key and her roles in force, as the people view does."""

    def person_of(self, key: ComputerKeyId) -> PersonId | None:
        """Give the person whose computer a key signs for; None while no registration counts."""

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Give the roles of her grants in force at the trusted time.

        Raises:
            TimeSourceError: When a grant has an end date and the clock states no time.
        """


class ComputersKey(Protocol):
    """Gives this computer's key, read anew at each call."""

    def key(self) -> ComputerKeyId | None:
        """Give the key by its full fingerprint; None before this computer founded or joined."""


class RoleFolders(FolderPlan):
    """The folders of the kept organisation, by the roles in force at each call."""

    def __init__(
        self,
        kept: OrganisationFolderStore,
        own: OwnFile,
        fields: FieldVersionsSource,
        people: PersonRoles,
        computer: ComputersKey,
    ) -> None:
        """Read the folders from the person's roles, once this computer founded or joined.

        Args:
            kept: The kept paths of the organisation's folders, which tell whether it did.
            own: The module's own file, which keeps the act that makes the third folder.
            fields: Which versions of a field Annotation counts.
            people: Synchronisation's people view, which gives the roles in force (D-1057).
            computer: This computer's key, which names its person.
        """
        self._kept = kept
        self._own = own
        self._fields = fields
        self._people = people
        self._computer = computer

    def written(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer sends.

        A record filed in a folder that her roles do not open, that the store does not hold yet
        or whose path this computer does not know waits in the outbox (D-354).

        Returns:
            The folders that ``readable`` gives.
        """
        return self.readable()

    def readable(self) -> Sequence[SharedFolder]:
        """List the folders whose record files this computer receives.

        Returns:
            The shared folder, then each other folder that the person's roles in force open, that
            the store holds and that this computer reaches; none before this computer founded or
            joined.
        """
        paths = self._kept.last()
        if paths is None:
            return ()
        held = folders_held(self._own, self._fields)
        kinds = folders_of(self._roles()) | {FolderKind.SHARED_FOLDER}
        return tuple(
            held[kind]
            for kind in FolderKind
            if kind in kinds and kind in held and paths.path_of(held[kind].folder) is not None
        )

    def _roles(self) -> set[Role]:
        key = self._computer.key()
        person = None if key is None else self._people.person_of(key)
        if person is None:
            return set()
        try:
            return self._people.roles_in_force(person)
        except TimeSourceError:
            # Without a time, no grant with an end date can be judged, so the exchange reads the
            # shared folder alone and the next exchange reads the others again (D-371).
            return set()
