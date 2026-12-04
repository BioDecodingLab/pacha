"""The check of the media in the cloud store against the fingerprints of their import.

A coordinator's computer lists the media files of the cloud store after an exchange, compares
them with the fingerprints that each import recorded, and keeps what it finds in its own file
(UC-10 E20, E24; D-584). An altered or missing medium is marked unverified, so that it enters no
batch until a coordinator restores the original from the verified backup (UC-14 V5). A medium
whose file matches again is verified again by itself, and no record changes. A file of a medium
marked «borrado» that came back is deleted at once, and a file that no import names stays where
it is (D-956, D-267).

No operation of the catalog runs the check, so it stays off MediaService, whose public methods are
the local API's addresses (S1 of D-1061). Nothing in ``src/`` calls ``StoreCheck.run`` yet: task
M10-RUN will run it after each exchange, and until then only the tests run it.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace

import peewee

from pacha.media import restore_rows, store_marks
from pacha.media.assignment_media import access_lost_here
from pacha.media.ports import MediaPorts
from pacha.media.store_ports import CardsInStore, StoredFile, StoreListing
from pacha.media.store_rules import (
    MARKING,
    Checked,
    Finding,
    Judgement,
    StoreMedium,
    StoreProblem,
    judge,
)
from pacha.media.tables import CardMediumRow, MediaRow, StoreFindingRow
from pacha.shared_kernel.enumerations import FileState, FolderKind, Role
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.identifiers import CardId, MediaId
from pacha.shared_kernel.values import Fingerprint

_FOLDERS = (FolderKind.SHARED_FOLDER, FolderKind.COORDINATORS_FOLDER)
_MARKS = sorted(problem.value for problem in MARKING)


@dataclass(frozen=True, slots=True)
class StoreReport:
    """What one run of the check did.

    Attributes:
        judgement: What the check decided from the listing of the store.
        removed: The files that the check deleted from the store.
    """

    judgement: Judgement
    removed: tuple[Finding, ...]


class StoreCheck:
    """Checks the media files of the cloud store on a coordinator's computer.

    A run reads the whole store, so a second run with nothing new changes nothing, and a run that
    a silent store stopped leaves every mark as it was: an outage is no missing file (QA-9).
    """

    def __init__(
        self, own: OwnRows, ports: MediaPorts, listing: StoreListing, in_store: CardsInStore
    ) -> None:
        """Keep the module's file and the ports that reach the store.

        Args:
            own: The module's own file.
            ports: Media's ports; the check reads the clock and the people of the computers.
            listing: The cloud store's media files, which the adapter of ``ports.cloud`` serves.
            in_store: The cards that the importing computer recorded as whole in the store.
        """
        self._own = own
        self._ports = ports
        self._listing = listing
        self._in_store = in_store

    def run(self) -> StoreReport | None:
        """Compare the store with the imports, mark and clear media, and delete the files erased.

        Only a coordinator's computer runs the check, since only a coordinator restores a file
        or reads the report (UC-10 E20.1).

        Returns:
            What the run did, or None when this computer is no coordinator's or the store does
            not answer.
        """
        if not self._is_coordinator():
            return None
        with self._own.bound():
            checked = _checked()
        whole = self._in_store.recorded({item.card for item in checked if item.card is not None})
        try:
            listed = self._listed()
        except ConnectionError:
            return None
        judgement = judge(checked, listed, whole)
        removed = self._remove_erased(judgement)
        self._keep(judgement, removed)
        return StoreReport(judgement, removed)

    def _is_coordinator(self) -> bool:
        """Tell whether this computer's person is a coordinator who keeps her access."""
        computers = self._ports.computers
        person = computers.person_of(self._ports.key)
        if person is None or access_lost_here(computers, self._ports.key):
            return False
        return Role.COORDINATOR in self._ports.people.get_person(person).roles_in_force

    def _listed(self) -> dict[FolderKind, list[StoredFile]]:
        """List each folder of the store that this computer reaches, the shared one first."""
        listed: dict[FolderKind, list[StoredFile]] = {}
        for folder in _FOLDERS:
            try:
                listed[folder] = self._listing.listing(folder)
            except PermissionError:
                continue
        return listed

    def _remove_erased(self, judgement: Judgement) -> tuple[Finding, ...]:
        """Delete each file of a medium marked «borrado» that came back, until the store fails."""
        removed: list[Finding] = []
        for finding in judgement.findings:
            if finding.problem is not StoreProblem.ERASED_AGAIN:
                continue
            try:
                self._listing.delete_file(finding.folder, finding.name)
            except ConnectionError:
                break
            removed.append(finding)
        return tuple(removed)

    def _keep(self, judgement: Judgement, removed: Sequence[Finding]) -> None:
        """Write the findings and the marks of one run in one transaction."""
        found_at = str(to_column(self._ports.clock.now()))
        with self._own.transaction():
            old = {row.id: row for row in StoreFindingRow.select()}
            current = {_key_of(finding): finding for finding in judgement.findings}
            for key, finding in current.items():
                store_marks.write_finding(
                    key, finding, found_at, removed=finding in removed, by_download=False
                )
            for key, row in old.items():
                if key not in current and row.problem == StoreProblem.PLANTED:
                    peewee.ModelDelete(StoreFindingRow).where(StoreFindingRow.id == key).execute()
            for medium in sorted(judgement.cleared, key=str):
                store_marks.lift(str(medium))


def _key_of(finding: Finding) -> str:
    """Name a finding's row: the medium for a mark, else the folder and the file's name."""
    if finding.problem in MARKING and finding.medium is not None:
        return str(finding.medium)
    return f"{finding.folder.value}|{finding.name}"


def _checked() -> list[Checked]:
    """Read every medium with the state that the records gave it; call it inside ``bound()``.

    The media are the card's media and the reference photos that experts brought, so no file of
    a brought photo counts as planted (UC-10 E24, E20.1).
    """
    marks = {
        row.id: row
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in StoreFindingRow.select().where(StoreFindingRow.problem.in_(_MARKS))
    }
    cards = {
        row.id: CardId(uuid.UUID(row.card))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in CardMediumRow.select(CardMediumRow.id, CardMediumRow.card)
    }
    checked: list[Checked] = []
    for medium in [*_card_media(), *_brought_media()]:
        mark = marks.get(str(medium.id))
        # A marked medium shows the check's own state, so the rules read the one that the records
        # gave before it (UC-10 E20.2).
        read = (
            medium if mark is None else replace(medium, file_state=FileState(str(mark.kept_state)))
        )
        checked.append(Checked(read, cards.get(str(medium.id)), marked=mark is not None))
    return checked


def _card_media() -> list[StoreMedium]:
    """Read the media that cards brought, with the columns that the rules need."""
    return [
        StoreMedium(
            id=medium.id,
            fingerprint=medium.fingerprint,
            file_state=medium.file_state,
            carries_gps=medium.carries_gps,
            shared_copy_fingerprint=medium.shared_copy_fingerprint,
        )
        for medium in restore_rows.find_restore_media(None)
    ]


def _brought_media() -> list[StoreMedium]:
    """Read the reference photos that experts brought: the media that no card holds.

    A brought photo has a row in the table «media» and none in «card_medium». It carries no GPS,
    so its one file lies in the shared folder, where MA15 writes it before its record goes out.
    The check reads each as a medium without a members' copy and without a backup place.
    """
    rows = (
        MediaRow.select(MediaRow.id, MediaRow.fingerprint, MediaRow.file_state)
        .where(MediaRow.id.not_in(CardMediumRow.select(CardMediumRow.id)))
        .order_by(MediaRow.id)
    )
    return [
        StoreMedium(
            id=MediaId(uuid.UUID(row.id)),
            fingerprint=Fingerprint(row.fingerprint),
            file_state=FileState(row.file_state),
            carries_gps=False,
            shared_copy_fingerprint=None,
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in rows
    ]
