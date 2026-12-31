"""The removal of an erased person file from the cloud store.

Anonymising or deleting a person signs one note of erasure for each of her files: the file with
her names in the shared folder, and the file with her contact in the coordinators' folder
(D-770). Once the note passes the arrival check, a coordinator's computer removes the file from
the store, so neither her name nor her contact stays there (UC-36 E7, D-884, D-370). The note
itself stays, and names her by her identifier alone.

Every exchange that reaches the store carries out every note again, because someone may put an
old copy of the file back. A later file of an erased person is always such a copy, since a person
who returns signs up as a new person with an identifier of her own (UC-10 E26, UC-36 E13).
"""

import logging
import sqlite3
from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.enumerations import FolderKind, Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.domain import PEOPLE_FOLDER
from pacha.synchronisation.ports import CloudStore, CloudStoreError
from pacha.synchronisation.records import PERSON_FILE_ERASURE, PersonFileErasureBody
from pacha.synchronisation.store import MembershipRows

_LOG: Final = logging.getLogger(__name__)

_COUNTED_NOTES: Final = "SELECT id, body FROM record WHERE type = ? AND verdict = ?"


def erased_people(connection: sqlite3.Connection) -> Mapping[FolderKind, Collection[PersonId]]:
    """Give the people whose person file in each folder a counted note erased.

    Args:
        connection: The connection to the module's own file, which holds the notes.

    Returns:
        The people by the folder that their note names; a folder that no note names is missing.
    """
    rows = connection.execute(
        _COUNTED_NOTES, (PERSON_FILE_ERASURE, Verdict.COUNTS.value)
    ).fetchall()
    erased: defaultdict[FolderKind, set[PersonId]] = defaultdict(set)
    for identifier, text in rows:
        try:
            body = PersonFileErasureBody.model_validate_json(str(text))
        except ValueError:
            # The arrival check reads no body of this type. A note that names no person and
            # folder erases nothing, since an error here would stop every later exchange. The
            # warning names the record, so whoever looks for a file that stayed finds why.
            _LOG.warning("the note %s of an erasure does not read", identifier)
            continue
        erased[body.folder].add(body.person)
    return erased


@dataclass(frozen=True, slots=True)
class ErasedPersonFiles:
    """Removes from the store each person file whose note of erasure arrived and counts.

    Attributes:
        own: The module's own file, which holds the notes.
        cloud: The cloud store's files.
        folders: The name of each folder of the organisation, by kind; none on a computer that
            keeps no folder.
        clock: The trusted clock, which dates the roles in force (D-371).
    """

    own: OwnFile
    cloud: CloudStore
    folders: Mapping[FolderKind, str]
    clock: TrustedClock

    def remove(self, member: PersonId) -> None:
        """Remove every person file that the store holds although a note erased it.

        Only a coordinator's computer removes a file, since only she writes in both folders. A
        file that the store refuses to delete stays, and the removal goes on with the others.
        The next exchange tries that file again.

        Args:
            member: The person of this computer.
        """
        roles = MembershipRows(self.own.connection).roles_in_force(member, self.clock.now())
        if Role.COORDINATOR not in roles:
            return
        for kind, erased in erased_people(self.own.connection).items():
            folder = self.folders.get(kind)
            if folder is not None:
                self._remove_files(f"{folder}/{PEOPLE_FOLDER}", erased)

    def _remove_files(self, folder: str, erased: Collection[PersonId]) -> None:
        # One listing serves every note of the folder, so an organisation that erased many people
        # costs each exchange no more calls to the store.
        paths = {f"{folder}/{person}.json" for person in erased}
        try:
            left = [stored.path for stored in self.cloud.list_files(folder) if stored.path in paths]
        except CloudStoreError as error:
            _LOG.warning("the erased person files stay unlisted: %s", type(error).__name__)
            return
        for path in left:
            try:
                self.cloud.remove_file(path)
            except CloudStoreError as error:
                _LOG.warning("a person file waits for its erasure: %s", type(error).__name__)
