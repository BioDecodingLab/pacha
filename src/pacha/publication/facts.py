"""What the retry of a stopped export compares before it reads a file (UC-11 E6.2).

A retry goes on with the files that the first attempt finished, so those files must still be
right. UC-11 E6.2 names six things whose change makes them wrong: an anonymisation, an access, a
station's protection, a medium's mark not public, a field's restriction and the organisation's
choice on media showing people. PACHA also compares the choice on clips' sound, since a finished
clip may carry voices (D-1006). It keeps each with the files and compares them when the retry
starts. A digest covers the whole organisation, so a change outside the export's
scope also starts it again: a needless new start costs time, and a stale file leaks.
"""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

from pacha.shared_kernel.enumerations import FieldReaders, RestartReason, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import OwnerFile, PeopleView

_ANONYMISED: Final = 'SELECT "id" FROM "person" WHERE "anonymised" = 1 ORDER BY "id"'
# The grants, the computer keys and each person's standing together decide who may do what.
_GRANTS: Final = (
    'SELECT "id", "role", "person", "state", "validity", "removed_at" FROM "role_grant"'
    ' ORDER BY "id"'
)
_KEYS: Final = 'SELECT "computer_key", "revoked" FROM "computer_key" ORDER BY "computer_key"'
_STANDINGS: Final = 'SELECT "id", "status" FROM "person" ORDER BY "id"'
_PROTECTED: Final = (
    'SELECT "id", "random_code" FROM "station" WHERE "protected_since" IS NOT NULL ORDER BY "id"'
)
_NOT_PUBLIC: Final = 'SELECT "medium" FROM "not_public_mark" WHERE "lifted" = 0 ORDER BY "medium"'
_RESTRICTED: Final = 'SELECT "id" FROM "observation_field" WHERE "readers" <> ? ORDER BY "id"'


@dataclass(frozen=True, slots=True)
class RestartFacts:
    """The six things of UC-11 E6.2 and the choice on clips' sound, as they stood at one moment.

    Attributes:
        anonymised: The people who were anonymised.
        access: The role grants, the computer keys, each person's standing and who holds a role in
            force, so a grant that runs out counts as a change.
        protected: The protected stations, each with its random code.
        not_public: The media that carry the mark not public.
        restricted: The fields whose values not every member reads.
        people_media: The organisation's signed choice on the files of media showing people.
        clip_sound: Its signed choice on the sound of clips. UC-11 E6.2 does not list it, but a
            finished clip may carry voices that a later choice keeps back, so it counts too.
    """

    anonymised: str
    access: str
    protected: str
    not_public: str
    restricted: str
    people_media: bool
    clip_sound: bool

    def reason_since(self, earlier: "RestartFacts") -> RestartReason | None:
        """Name the change since ``earlier`` for which the list of background work has a word.

        A protected station, a restricted field and the choice on clips' sound start the export
        again too, but the list has no reason for them (``RestartReason``), so it says none
        (UC-50 V2.2).

        Args:
            earlier: What stood when the export started.

        Returns:
            The first change in the order of UC-11 E6.2, or None when the list has no word for it.
        """
        changes = (
            (self.anonymised != earlier.anonymised, RestartReason.ANONYMISATION),
            (self.access != earlier.access, RestartReason.ACCESS_CHANGED),
            (self.not_public != earlier.not_public, RestartReason.NOT_PUBLIC_MARK_CHANGED),
            (self.people_media != earlier.people_media, RestartReason.PEOPLE_MEDIA_CHOICE_CHANGED),
        )
        return next((reason for changed, reason in changes if changed), None)


class FactsReading(Protocol):
    """Reads what a retry compares, as it stands now."""

    def read(self) -> RestartFacts:
        """Give the facts.

        Returns:
            The digests of this moment.
        """


class PeopleMediaChoice(Protocol):
    """Tells the organisation's signed choices on what may leave with media (D-961)."""

    def includes_people_media(self) -> bool:
        """Tell whether a coordinator's signed choice allows the files.

        Returns:
            True while one does.
        """

    def allows_clip_sound(self) -> bool:
        """Tell whether a coordinator's signed choice lets a clip leave with its sound.

        Returns:
            True while one does.
        """


class DataFolderFacts:
    """Reads the facts from the modules' files of a data folder, each opened read-only (D-1057)."""

    def __init__(self, folder: Path, people: PeopleView, choice: PeopleMediaChoice) -> None:
        """Keep the data folder and the views that answer two of the facts.

        Args:
            folder: PACHA's data folder, which holds one file per module.
            people: Synchronisation and membership's view of who holds which role in force.
            choice: Its view of the organisation's choice on media showing people.
        """
        self._membership = OwnerFile.of(folder, Module.SYNCHRONISATION)
        self._register = OwnerFile.of(folder, Module.FIELD_REGISTER)
        self._annotation = OwnerFile.of(folder, Module.ANNOTATION)
        self._people = people
        self._choice = choice

    def read(self) -> RestartFacts:
        """Give the facts as they stand now.

        Returns:
            The digests of this moment.
        """
        holders = sorted(
            (str(holder.person), str(holder.role))
            for holder in self._people.active_holders(frozenset(Role))
        )
        return RestartFacts(
            anonymised=_digest(self._membership.rows(_ANONYMISED)),
            access=_digest(
                [
                    *self._membership.rows(_GRANTS),
                    *self._membership.rows(_KEYS),
                    *self._membership.rows(_STANDINGS),
                    *holders,
                ]
            ),
            protected=_digest(self._register.rows(_PROTECTED)),
            not_public=_digest(self._annotation.rows(_NOT_PUBLIC)),
            restricted=_digest(
                self._annotation.rows(_RESTRICTED, (FieldReaders.EVERY_MEMBER.value,))
            ),
            people_media=self._choice.includes_people_media(),
            clip_sound=self._choice.allows_clip_sound(),
        )


def _digest(rows: Iterable[tuple[object, ...]]) -> str:
    # JSON keeps each value apart from the next, so two different lists of rows never read alike.
    text = json.dumps([list(row) for row in rows], default=str)
    return hashlib.sha256(text.encode()).hexdigest()
