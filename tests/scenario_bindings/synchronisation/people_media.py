"""The steps of UC-36 V9 and V10, which read what a person keeps and what her computer has not sent.

Both flows cross two modules. Synchronisation and membership holds the people and their roles,
and Media holds the backup places and the media, on a second world of its own that stands for
the laptop of the person whom the flow names. V9 reads the backups that a person keeps. V10 runs
whole: Media lists the unsent media, Synchronisation sets the person inactive through
``update_person``, her laptop erases its copy through ``LocalCopy.erase_if_access_lost`` once the
status reaches it, and the coordinator's own computer, a third world, imports the card again through
``import_card``.
"""

import dataclasses
import datetime as dt
import re
import uuid
from collections.abc import Callable
from contextlib import ExitStack
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Final

from pacha.media.local_copy import LocalCopy
from pacha.media.tables import BackupPlaceRow, CardMediumRow, CardRow, CoveredMediumRow
from pacha.shared_kernel.dtos import BackupHeld, NewBackupPlace, PersonChanges, PersonData
from pacha.shared_kernel.enumerations import BackupPlaceKind, PersonStatus, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId, PersonId
from tests.acceptance.steps.scenario import Step
from tests.contract_bindings.media.backups import BackupScene
from tests.support.backup_queries import arrange_season
from tests.support.founding import FoundingWorld
from tests.support.media import FakeComputers
from tests.support.media_world import KEY, MediaWorld, burst, deployment_view, local
from tests.support.people import add_person, no_changes
from tests.support.store_check import record_card_uploads

FLOWS: Final = frozenset({"V9", "V10"})
"""The flows of UC-36 that this module's steps run."""

_ROCIO: Final = PersonData(
    full_name="Rocío Marín",
    contact="rocio.marin@example.org",
    roles=frozenset({Role.COORDINATOR}),
    specialty=frozenset(),
)
_CELIA: Final = PersonData(
    full_name="Celia Ortiz",
    contact="celia.ortiz@example.org",
    roles=frozenset({Role.COORDINATOR}),
    specialty=frozenset(),
)
_BACKED_UP: Final = dt.datetime(2025, 11, 12, 10, 0, tzinfo=dt.UTC)
_PHOTO_BYTES: Final = 2_900_317
_DISK: Final = "COPIA-B7"
_UNSENT: Final = 2_400
_SENT_FIRST: Final = "LOM03_R2"
_SENT_LATER: Final = "LOM03_R3"
_CARDS: Final = (_SENT_FIRST, _SENT_LATER)
_A_MONTH: Final = 30 * 24 * 60
"""The minutes of the month that passes between the two cards of V10."""
_ORIGINAL_CARD: Final = f"/cards/{_SENT_LATER}"
# A real import of 2,400 invented photos took 45 s on the node on 4 December 2026, so the card that
# the field technician kept holds 12. Each claim of the last step holds for any number of photos.
_ORIGINAL_PHOTOS: Final = 12


@dataclasses.dataclass
class PeopleMedia:  # pylint: disable=too-many-instance-attributes  # Each world and fact of a flow.
    """The worlds of one scenario of V9 or V10, and what its steps keep.

    Attributes:
        sync: The computer of Synchronisation and membership, whose founder is Beatriz.
        media: Media on a second world, the laptop whose coordinator imported the cards of V10.
        beatriz: The coordinator who removes the role, collects the disk and sets Celia inactive.
        folder: The scenario's folder, which holds the worlds beside each other.
        stack: Closes the worlds that a step opens, at the scenario's end.
        rocio: The coordinator who leaves, once recorded.
        disk: The disk COPIA-B7, once recorded.
        celia: The coordinator whose laptop holds the unsent media, once recorded.
        computers: What Celia's laptop knows of the people, as the exchanges brought it.
        office: Media on Beatriz's own computer, once a step opened it.
        waited: The digest of both worlds when Beatriz waited, once she did.
        held_before: The files that Celia's laptop held before it started again.
        erased: The files that Celia's laptop erased at that start.
    """

    sync: FoundingWorld
    media: MediaWorld
    beatriz: PersonId
    folder: Path
    stack: ExitStack
    rocio: PersonId | None = None
    disk: BackupPlaceId | None = None
    celia: PersonId | None = None
    computers: FakeComputers = dataclasses.field(default_factory=FakeComputers)
    office: MediaWorld | None = None
    waited: bytes | None = None
    held_before: int = 0
    erased: int = 0

    @classmethod
    def open(
        cls, sync: FoundingWorld, beatriz: PersonId, folder: Path, stack: ExitStack
    ) -> "PeopleMedia":
        """Open Media's world in a folder of its own, which the stack closes.

        Args:
            sync: The founded computer of the scenario.
            beatriz: Its founder.
            folder: The scenario's folder, which holds the second world beside the first.
            stack: Closes the second world at the scenario's end.

        Returns:
            The two worlds, joined.
        """
        media = stack.enter_context(MediaWorld.open(folder / "media-computer"))
        return cls(sync, media, beatriz, folder, stack)

    def given(self, step: Step) -> None:
        """Arrange the person, her disk and her photos."""
        handler_of(self._givens(), step, "Given")()

    def when(self, step: Step) -> None:
        """Act as the step says: change the person, collect the disk, send, start or import."""
        handler_of(self._whens(), step, "When")()

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through Media's queries."""
        return handler_of(self._thens(), step, "Then")()

    def snapshot(self) -> bytes:
        """Digest every world, which a Then step must leave as it found it."""
        worlds = [self.sync.snapshot(), self.media.snapshot()]
        if self.office is not None:
            worlds.append(self.office.snapshot())
        return b"|".join(worlds)

    def _givens(self) -> list[tuple[str, Callable[[], None]]]:
        entries: list[tuple[str, Callable[[], None]]] = [
            (r"is an identified coordinator of the organisation$", do_nothing),
            (r"^the coordinators opened the restricted field", do_nothing),
            (r"^Rocío Marín, a coordinator, keeps the disk COPIA-B7", self._rocio_keeps_a_disk),
            (r"^COPIA-B7 holds the 16,412 photos", self._disk_holds_a_season),
            (r"^Celia, a coordinator, imported card LOM03_R2", self._celia_imported_a_card),
            (r"^a month later Celia imports card LOM03_R3 ", self._a_month_passes),
        ]
        for card in _CARDS:
            pattern = rf"^about 2,400 photos of card {card} are on Celia's laptop"
            entries.append((pattern, partial(self._photos_on_the_laptop, card)))
        return entries

    def _whens(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (r"^Beatriz removes the coordinator role of Rocío Marín", self._remove_rocios_role),
            (r"^Beatriz collects the disk from Rocío$", self._collect_the_disk),
            # The warning comes first, and nothing changes until she goes on (UC-36 V10.2).
            (r"^Beatriz sets Celia inactive( while Celia is on leave)?$", do_nothing),
            (r"^Beatriz waits$", self._wait),
            (r"^Celia's laptop sends the photos that evening$", self._send_the_first_card),
            (r"^Beatriz goes on knowingly$", self._go_on),
            (r"^Celia's laptop next starts with a connection$", self._start_the_laptop),
            (r"^Beatriz imports card LOM03_R3 again from the original card", self._import_again),
        ]

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        entries: list[tuple[str, Callable[[], bool]]] = [
            (r"^PACHA lists the backup that Rocío keeps", self._rocios_backups_are_listed),
            (r"^PACHA records Beatriz as the keeper of COPIA-B7$", self._beatriz_keeps_the_disk),
            (
                r"^PACHA says that setting Celia inactive would delete them",
                self._deletion_is_warned,
            ),
            (r"^nothing changes$", self._nothing_changed),
            (r"^Celia stays active, and the photos of card LOM03_R2 stay", self._celia_keeps_all),
            (r"^the cloud store holds the photos of card LOM03_R2$", self._cloud_holds_the_first),
            (r"^PACHA sets Celia inactive$", self._celia_is_inactive),
            (r"^Celia's PACHA deletes the 2,400 photos with the rest", self._laptop_is_erased),
            (r"^the import adds the photos of card LOM03_R3 that the cloud", self._import_added),
        ]
        for card in _CARDS:
            pattern = rf"^PACHA lists about 2,400 photos of card {card} that the cloud store does"
            entries.append((pattern, partial(self._unsent_media_are_listed, card)))
        return entries

    def _rocio_keeps_a_disk(self) -> None:
        """Record Rocío among the people and COPIA-B7 as a disk that she keeps, backed up once."""
        self.rocio = add_person(self.sync, self.beatriz, _ROCIO)
        people = self.media.people
        people.give(self.rocio, Role.COORDINATOR)
        people.give(self.beatriz, Role.COORDINATOR)
        BackupScene(self.media).import_card()
        new_place = NewBackupPlace(
            name=_DISK, kind=BackupPlaceKind.DISK, location="/backups/copia-b7", keeper=self.rocio
        )
        self.media.service.create_backup_place(self.media.coordinator, new_place)
        with self.media.own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
            BackupPlaceRow.update(last_run_at=to_column(_BACKED_UP)).execute()
        with self.media.own.bound():
            self.disk = BackupPlaceId(uuid.UUID(BackupPlaceRow.get().id))

    def _disk_holds_a_season(self) -> None:
        """Let COPIA-B7 hold 16,412 photos of the 2025 deployment of LOM03, each verified."""
        assert self.disk is not None, "a Given records the disk first"
        deployment = arrange_season(
            self.media, self.disk, photos=16_412, size=_PHOTO_BYTES, label="LOM03_R1"
        )
        view = deployment_view().model_copy(update={"code": "LOM03"})
        self.media.reads.deployments[deployment] = view

    def _celia_imported_a_card(self) -> None:
        """Record Celia, and import a card on her laptop whose three photos the cloud store holds.

        Media's world is her laptop, and its coordinator stands for her there. The registration
        of her laptop's key has reached it, and she is active (C52 of D-1079).
        """
        self.celia = add_person(self.sync, self.beatriz, _CELIA)
        BackupScene(self.media).import_card()
        record_card_uploads(self.media)
        self.computers.people[KEY] = self.media.coordinator
        self.computers.statuses[self.media.coordinator] = PersonStatus.ACTIVE

    def _a_month_passes(self) -> None:
        """Move the laptop's clock forward by the month between the two cards."""
        self.media.shell.later(minutes=_A_MONTH)

    def _photos_on_the_laptop(self, card: str) -> None:
        """Give Celia's laptop 2,400 photos of a card, each with its file and none in the cloud."""
        place = BackupScene(self.media).place(f"Disco de la tarjeta {card}")
        arrange_season(self.media, place, photos=_UNSENT, size=_PHOTO_BYTES, label=card)
        # The rows that arrange_season clones share one path, so each photo takes a path of its own
        # for its file to be there to erase (D-769).
        paths = {medium: PurePosixPath(card) / name for medium, name in self._names_of(card)}
        with self.media.own.transaction():
            for medium, path in paths.items():
                # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
                CardMediumRow.update(store_path=str(path)).where(
                    CardMediumRow.id == medium
                ).execute()
        for path in paths.values():
            self.media.store.copies[path] = b"an invented photo"

    def _remove_rocios_role(self) -> None:
        assert self.rocio is not None, "a Given records Rocío first"
        removal = PersonChanges.model_validate(
            {**no_changes(), "roles_to_remove": frozenset({Role.COORDINATOR})}
        )
        self.sync.service.update_person(self.beatriz, self.rocio, removal)

    def _collect_the_disk(self) -> None:
        assert self.disk is not None, "a Given records the disk first"
        self.media.service.record_backup_keeper(self.media.coordinator, self.disk, self.beatriz)

    def _wait(self) -> None:
        """Do nothing but keep the state, which the next step must find again."""
        self.waited = self.snapshot()

    def _send_the_first_card(self) -> None:
        """Cover the first card's photos, as the arrival of the CardUpload of her laptop does.

        Her laptop sends the photos in the exchange of Synchronisation and then writes the record
        (UC-10 V3.2). The season is cloned by hand and holds no recording that a CardUpload could
        cover, so the step writes the rows that Media's handler keeps (SC14 in
        docs/design/media.md).
        """
        photos = self._photos_of(_SENT_FIRST)
        upload = str(uuid.uuid4())
        with self.media.own.transaction():
            card = CardRow.get(CardRow.label == _SENT_FIRST).id
            rows = [{"id": str(photo), "card": card, "upload": upload} for photo in photos]
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            CoveredMediumRow.insert_many(rows).execute()

    def _go_on(self) -> None:
        """Set Celia inactive through update_person, as Beatriz does once she goes on (V10.2)."""
        assert self.celia is not None, "a Given records Celia first"
        changes = PersonChanges.model_validate({**no_changes(), "status": PersonStatus.INACTIVE})
        self.sync.service.update_person(self.beatriz, self.celia, changes)

    def _start_the_laptop(self) -> None:
        """Bring Celia's status to her laptop, as an exchange does, and start it again (D-769)."""
        self.computers.statuses[self.media.coordinator] = self._celias_status()
        ports = dataclasses.replace(self.media.ports, computers=self.computers)
        self.held_before = len(self.media.store.copies)
        self.erased = LocalCopy(self.media.own, ports).erase_if_access_lost()

    def _import_again(self) -> None:
        """Import the original card on Beatriz's own computer, which holds none of its photos.

        The field technician still has the card, so the import copies what the cloud store lacks
        (UC-36 V10.3; D-302).
        """
        if self.office is None:
            self.office = self.stack.enter_context(MediaWorld.open(self.folder / "office-media"))
        files = burst(local(2025, 10, 5, 9, 0), [4] * (_ORIGINAL_PHOTOS - 1))
        self.office.source.add_card(_ORIGINAL_CARD, files)
        self.office.import_card(_ORIGINAL_CARD)

    def _rocios_backups_are_listed(self) -> bool:
        assert self.rocio is not None, "a Given records Rocío first"
        listed = self.media.service.list_backups_kept(self.media.coordinator, self.rocio)
        return listed == [self._held()]

    def _beatriz_keeps_the_disk(self) -> bool:
        listed = self.media.service.list_backups_kept(self.media.coordinator, self.beatriz)
        return listed == [self._held()]

    def _unsent_media_are_listed(self, card: str) -> bool:
        """The list holds this card with its 2,400 photos, and no other card."""
        return self._unsent() == [(card, _UNSENT)]

    def _deletion_is_warned(self) -> bool:
        """The list holds a card, and Celia is active, so setting her inactive would delete them.

        The warning is the window's text over a list that is not empty (UC-36 V10.1). Only the
        card keeps these photos, since the cloud store holds none of them, and her laptop erases
        them once she is inactive (D-769).
        """
        listed = self._unsent()
        unsent = {medium for card, _ in listed for medium in self._photos_of(card)}
        return (
            bool(listed)
            and not self.media.ports.in_store.recorded(unsent)
            and self._celias_status() is PersonStatus.ACTIVE
        )

    def _nothing_changed(self) -> bool:
        return self.waited is not None and self.snapshot() == self.waited

    def _celia_keeps_all(self) -> bool:
        kept = self._files_held(_SENT_FIRST) == len(self._photos_of(_SENT_FIRST)) == _UNSENT
        return kept and self._celias_status() is PersonStatus.ACTIVE

    def _cloud_holds_the_first(self) -> bool:
        photos = set(self._photos_of(_SENT_FIRST))
        held = len(photos) == _UNSENT and self.media.ports.in_store.recorded(photos) == photos
        return held and self._unsent() == []

    def _celia_is_inactive(self) -> bool:
        return self._celias_status() is PersonStatus.INACTIVE

    def _laptop_is_erased(self) -> bool:
        """The laptop erased every file it held, the 2,400 photos of the second card among them."""
        store = self.media.store
        gone = len(self._photos_of(_SENT_LATER)) == _UNSENT and self._files_held(_SENT_LATER) == 0
        return gone and self.erased == self.held_before > _UNSENT and not store.copies

    def _import_added(self) -> bool:
        """The import made a medium and a file for each photo of the card, which the cloud lacks."""
        assert self.office is not None, "a When imports the card first"
        rows = self.office.card_media()
        media = [MediaId(uuid.UUID(row.id)) for row in rows]
        store = self.office.store
        return (
            [card.label for card in self.office.cards()] == [_SENT_LATER]
            and len(media) == _ORIGINAL_PHOTOS
            and all(store.holds(medium) for medium in media)
            and not self.office.ports.in_store.recorded(set(media))
        )

    def _unsent(self) -> list[tuple[str, int]]:
        """Read the media that Celia's laptop has not sent, by card (UC-36 V10.1)."""
        me = self.media.coordinator
        return [(u.card, u.media_count) for u in self.media.service.list_unsent_media(me, me)]

    def _celias_status(self) -> PersonStatus:
        """Read Celia's status in Synchronisation's file, where update_person recorded it."""
        assert self.celia is not None, "a Given records Celia first"
        row = self.sync.own.connection.execute(
            'SELECT "status" FROM "person" WHERE "id" = ?', (str(self.celia),)
        ).fetchone()
        return PersonStatus(row[0])

    def _names_of(self, card: str) -> list[tuple[str, str]]:
        """Read each medium of a card with the name of its file, in the order of the names."""
        with self.media.own.bound():
            found = CardRow.get(CardRow.label == card)
            rows = CardMediumRow.select(CardMediumRow.id, CardMediumRow.file_name).where(
                CardMediumRow.card == found.id
            )
            return [
                (str(row.id), str(row.file_name)) for row in rows.order_by(CardMediumRow.file_name)
            ]

    def _files_held(self, card: str) -> int:
        """Count the photos of a card whose file the laptop's store holds.

        One read of the recorded paths stands in for a call of ``store.holds`` per photo, which
        looks each path up again.
        """
        with self.media.own.bound():
            found = CardRow.get(CardRow.label == card)
            rows = CardMediumRow.select(CardMediumRow.store_path).where(
                CardMediumRow.card == found.id
            )
            # pylint: disable-next=not-an-iterable  # Pylint does not see that a Peewee query iterates.
            paths = [PurePosixPath(str(row.store_path)) for row in rows]
        return sum(path in self.media.store.copies for path in paths)

    def _photos_of(self, card: str) -> list[MediaId]:
        """Name the media of a card of Celia's laptop."""
        return [MediaId(uuid.UUID(medium)) for medium, _ in self._names_of(card)]

    def _held(self) -> BackupHeld:
        """Give what the list shows for COPIA-B7, whoever keeps it."""
        assert self.disk is not None, "a Given records the disk first"
        return BackupHeld(
            backup=self.disk, place=_DISK, holds="LOM03", backed_up_on=_BACKED_UP.date()
        )


def do_nothing() -> None:
    """Arrange nothing, for a step whose words the earlier steps already made true."""


def handler_of[Result](
    table: list[tuple[str, Callable[[], Result]]], step: Step, keyword: str
) -> Callable[[], Result]:
    """Find the first handler whose pattern matches the step's text.

    Args:
        table: The patterns of one kind of step, each with the method that performs it.
        step: The step.
        keyword: Given, When or Then, which the error names.

    Returns:
        The handler.

    Raises:
        AssertionError: No pattern matches, so the binding lacks the step.
    """
    for pattern, handler in table:
        if re.search(pattern, step.text) is not None:
            return handler
    message = f"the binding of UC-36 {step.flow} has no {keyword} for «{step.text}»"
    raise AssertionError(message)
