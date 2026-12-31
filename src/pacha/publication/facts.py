"""What the retry of a stopped export compares before it reads a file (UC-11 E6.2).

A retry goes on with the files that the first attempt finished, so those files must still be
right. UC-11 E6.2 names six things whose change makes them wrong: an anonymisation, an access, a
station's protection, a medium's mark not public, a field's restriction and the organisation's
choice on media showing people. UC-50 V2.2 adds a blanked answer and an erased file. A file in the
recycle bin or retained counts with the erased ones, since no package carries it either (D-956).
PACHA also compares the choice on clips' sound, since a finished clip may carry voices (D-1006).
An export carries no message, so an erased message changes nothing here. PACHA keeps each fact
with the files and compares them when the retry starts. A digest covers the whole organisation, so
a change outside the export's scope also starts it again: a needless new start costs time, and a
stale file leaks.
"""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pacha.shared_kernel.enumerations import RestartReason, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import (
    AnswerView,
    CardView,
    FieldView,
    ObservationView,
    OwnerFile,
    PeopleView,
    StationView,
)


@dataclass(frozen=True, slots=True)
class RestartFacts:  # pylint: disable=too-many-instance-attributes  # One per thing whose change starts an export again.
    """The things whose change starts a stopped export again, as they stood at one moment.

    Attributes:
        anonymised: The people who were anonymised.
        access: The role grants, the computer keys, each person's standing and who holds a role in
            force, so a grant that runs out counts as a change.
        protected: The protected stations, each with its random code.
        not_public: The media that carry the mark not public.
        restricted: The fields whose values not every member reads.
        blanked: The answers that an act blanked.
        withheld: The media in the recycle bin, erased or retained, whose files no package
            carries (D-956).
        people_media: The organisation's signed choice on the files of media showing people.
        clip_sound: Its signed choice on the sound of clips. UC-11 E6.2 does not list it, but a
            finished clip may carry voices that a later choice keeps back, so it counts too.
    """

    anonymised: str
    access: str
    protected: str
    not_public: str
    restricted: str
    blanked: str
    withheld: str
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
            The first change found, or None when the list has no word for any of them.
        """
        changes = (
            (self.anonymised != earlier.anonymised, RestartReason.ANONYMISATION),
            (self.access != earlier.access, RestartReason.ACCESS_CHANGED),
            (self.blanked != earlier.blanked, RestartReason.ANSWER_BLANKED),
            (self.withheld != earlier.withheld, RestartReason.FILE_ERASED),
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
    """Reads the facts through the views of the modules that own the data (D-1057)."""

    def __init__(self, folder: Path, people: PeopleView, choice: PeopleMediaChoice) -> None:
        """Make the views over the data folder and keep the two that the core already holds.

        Args:
            folder: PACHA's data folder, which holds one file per module.
            people: Synchronisation and membership's view of its people and their roles.
            choice: Its view of the organisation's choices on media.
        """
        annotation = OwnerFile.of(folder, Module.ANNOTATION)
        self._stations = StationView(OwnerFile.of(folder, Module.FIELD_REGISTER))
        self._observations = ObservationView(annotation)
        self._fields = FieldView(annotation)
        self._answers = AnswerView(annotation)
        self._cards = CardView(OwnerFile.of(folder, Module.MEDIA))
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
            anonymised=_digest(self._people.anonymised_people()),
            # The stored grants, keys and standings, and who holds a role at this moment, so a
            # grant that runs out counts as a change too.
            access=_digest((*self._people.stored_access(), *holders)),
            protected=_digest(self._stations.protected_codes()),
            not_public=_digest(self._observations.media_marked_not_public()),
            restricted=_digest(self._fields.restricted_fields()),
            blanked=_digest(self._answers.blanked_answers()),
            withheld=_digest(self._cards.binned_erased_or_retained()),
            people_media=self._choice.includes_people_media(),
            clip_sound=self._choice.allows_clip_sound(),
        )


def _digest(values: Iterable[object]) -> str:
    # JSON keeps each value apart from the next, so two different lists never read alike.
    text = json.dumps(list(values), default=str)
    return hashlib.sha256(text.encode()).hexdigest()
