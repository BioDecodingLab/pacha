"""The steps of UC-14 V5, E13 and E15, in which a coordinator restores media or loses one.

Card CAM04_R5 of V5 holds 17 photos: 3 originals with GPS and 10 photos without it that the
cloud store lacks, one photo in «Papelera», one photo erased, and 2 photos that never left, which
the cloud store still holds. The backup on BACKUP-01 holds all 17. E15 uses the same disk with
14 missing photos, and E13 a card whose photo has no copy anywhere. Each Given arranges a state,
each When calls an operation, and each Then reads a query without changing anything (D-1047).
"""

import dataclasses
import datetime as dt
import re
from collections.abc import Callable
from typing import Final

from pacha.media.tables import MediaRow
from pacha.shared_kernel.dtos import RestoreRequest
from pacha.shared_kernel.enumerations import (
    ErasedMark,
    FileState,
    FolderKind,
    LostMediumSequenceDecision,
    SequenceMark,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BackupPlaceId
from tests.acceptance.steps.scenario import Step
from tests.contract_bindings.media.backups import PASSWORD, BackupScene
from tests.support.media_world import MediaWorld, jpeg, local
from tests.support.restores import RestoreScene

FLOWS: Final = frozenset({"V5", "E13", "E15"})
"""The flows of UC-14 that this module's steps run."""

_DRIVE: Final = "BACKUP-01"
_BIN_PHOTO: Final = "10140230.JPG"
_ERASED_PHOTO: Final = "10140207.JPG"
_SENT_TO_BIN: Final = dt.datetime(2026, 10, 17, 9, 0, tzinfo=dt.UTC)
_BIN_DAYS: Final = 30
_GPS_PHOTOS: Final = ("10140201.JPG", "10140202.JPG", "10140203.JPG")
_PLAIN_MISSING: Final = tuple(f"101402{n:02d}.JPG" for n in (4, 5, 6, 8, 9, 10, 11, 12, 13, 14))
_NEVER_LEFT: Final = ("10140231.JPG", "10140232.JPG")
_E13_PHOTOS: Final = ("10140221.JPG", "10140222.JPG", "10140223.JPG")
_REASON: Final = "tarjeta formateada"


def _card_of(names: tuple[str, ...], gps: frozenset[str]) -> dict[str, bytes]:
    """Make a card of photos taken ten seconds apart, one sequence, each with its own bytes."""
    first = local(2025, 10, 5, 8, 0)
    return {
        f"DCIM/100MEDIA/{name}": jpeg(first + dt.timedelta(seconds=10 * number), gps=name in gps)
        for number, name in enumerate(names)
    }


@dataclasses.dataclass
class RestoreFlows:
    """The state that the steps of V5, E13 and E15 keep between them.

    Attributes:
        world: The office computer's world.
        scene: The card, its disk and the request that the screen sends.
        before: The states of the photos that a restore must not touch, from before it ran.
        place: The disk that holds the verified copies, once recorded.
    """

    world: MediaWorld
    scene: RestoreScene | None = None
    before: dict[str, str] = dataclasses.field(default_factory=dict)
    place: BackupPlaceId | None = None

    def _scene(self) -> RestoreScene:
        assert self.scene is not None, "a Given arranges the card first"
        return self.scene

    def _request(self) -> RestoreRequest:
        """Ask to restore the card's deployment, naming no place, as UC-14 V5.1 does."""
        return self._scene().request(named=False)

    def given(self, step: Step) -> None:
        """Arrange the card, its backup and what became of its photos."""
        for pattern, arrange in self._givens():
            if re.search(pattern, step.text) is not None:
                arrange(step)
                return
        message = f"the binding of UC-14 {step.flow} has no Given for «{step.text}»"
        raise AssertionError(message)

    def _givens(self) -> list[tuple[str, Callable[[Step], None]]]:
        return [
            (r"does not find 14 files of card CAM04_R5", lambda _: self._missing_card(V5=True)),
            (r"^3 of the 14 files are originals that carry GPS", lambda _: self._three_originals()),
            (r"photo 10140230\.JPG, one of the 14, waits in «Papelera»", lambda _: self._bin()),
            (r"sent a 15th photo of that card, 10140207\.JPG", lambda _: self._erase()),
            (r"BACKUP-01 has not run since", lambda _: self._backup_has_not_run()),
            (r"^14 files of card CAM04_R5 are missing", lambda _: self._missing_card(V5=False)),
            (r"their verified copy lives on the external drive", lambda _: self._unplug()),
            (r"photo 10140221\.JPG of card CAM20_R5 is missing", lambda _: self._lonely_photo()),
            (r"^the backup holds no verified copy of it", lambda _: self._no_copy()),
            (r"^the SD card was already formatted", lambda _: None),
        ]

    def _import(self, folder: str, files: dict[str, bytes]) -> RestoreScene:
        """Import a card into the world and open the scene over it."""
        self.world.source.add_card(folder, files)
        self.world.import_card(folder)
        self.world.shell.later()
        self.scene = RestoreScene(BackupScene(self.world))
        return self.scene

    def _missing_card(self, *, V5: bool) -> None:  # noqa: N803  # The flow's own name.
        """Import card CAM04_R5, back it up on BACKUP-01 and let the cloud store lose 14 files."""
        gps = frozenset(_GPS_PHOTOS)
        if V5:
            names = (*_GPS_PHOTOS, *_PLAIN_MISSING, _ERASED_PHOTO, _BIN_PHOTO, *_NEVER_LEFT)
            missing = (*_GPS_PHOTOS, *_PLAIN_MISSING)
        else:
            names = (*_GPS_PHOTOS[:2], *_PLAIN_MISSING, *_NEVER_LEFT)
            missing = names
            gps = frozenset(_GPS_PHOTOS[:2])
        scene = self._import("/cards/CAM04_R5", _card_of(names, gps))
        self.place = scene.backups.place(_DRIVE)
        scene.place = self.place
        scene.backups.password()
        scene.back_up_onto(self.place)
        for name in missing:
            scene.set_state(name, FileState.UNVERIFIED, "no está en la nube")
        if V5:
            self._cloud_holds(_NEVER_LEFT)

    def _cloud_holds(self, names: tuple[str, ...]) -> None:
        """Let the cloud store hold the photos that never left it, intact, in the shared folder."""
        scene = self._scene()
        for name in names:
            medium = scene.medium(name)
            self.world.cloud.restored[medium, FolderKind.SHARED_FOLDER] = self.world.store.read(
                medium
            )

    def _three_originals(self) -> None:
        """Check that 3 of the card's photos carry GPS and are among the missing ones."""
        scene = self._scene()
        rows = {row.file_name: row for row in scene.world.card_media()}
        assert [name for name in _GPS_PHOTOS if rows[name].carries_gps] == list(_GPS_PHOTOS)

    def _bin(self) -> None:
        """Send photo 10140230.JPG to «Papelera» on 17 October."""
        scene = self._scene()
        scene.set_state(_BIN_PHOTO, FileState.IN_THE_RECYCLE_BIN, "importada por error")
        with scene.world.own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
            MediaRow.update(file_state_since=to_column(_SENT_TO_BIN)).where(
                MediaRow.id == str(scene.medium(_BIN_PHOTO))
            ).execute()

    def _erase(self) -> None:
        """Erase photo 10140207.JPG after its bin, while the backup still holds it."""
        self._scene().set_state(_ERASED_PHOTO, FileState.ERASED)

    def _backup_has_not_run(self) -> None:
        """Check that the drive's copy of the erased photo still counts, since no run dropped it."""
        scene = self._scene()
        medium = scene.medium(_ERASED_PHOTO)
        assert scene.world.destination.copies[self._place()][medium]

    def _unplug(self) -> None:
        """Leave the drive in the office safe, so this computer does not reach it."""
        self.world.destination.unplugged.add(self._place())

    def _place(self) -> BackupPlaceId:
        assert self.place is not None, "a Given records the drive first"
        return self.place

    def _lonely_photo(self) -> None:
        """Import card CAM20_R5, whose photo has no copy anywhere, and let the cloud lose it."""
        scene = self._import("/cards/CAM20_R5", _card_of(_E13_PHOTOS, frozenset()))
        scene.set_state(_E13_PHOTOS[0], FileState.UNVERIFIED, "no está en la nube")

    def _no_copy(self) -> None:
        """Check that no place holds the photo: nothing was backed up."""
        scene = self._scene()
        assert not scene.world.destination.copies

    def when(self, step: Step) -> None:
        """Act as the step says: type the password, restore the photo or mark it lost."""
        for pattern, act in self._whens():
            if re.search(pattern, step.text) is not None:
                act()
                return
        message = f"the binding of UC-14 {step.flow} has no When for «{step.text}»"
        raise AssertionError(message)

    def _whens(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (r"selects CAM04's deployment$", self._remember_states),
            (r"types the backup password$", self._restore),
            (r"asks to restore the 14 files$", lambda: None),
            (r"connects BACKUP-01 and asks again", self._connect_and_restore),
            (r"Greta, a coordinator, restores the photo$", self._try_restore),
            (r"marks the medium lost with the reason", self._mark_lost),
            (r"has its sequence annotated from the other two photos", self._other_two),
        ]

    def _remember_states(self) -> None:
        """Keep the states of the photos that the restore must leave as they are."""
        scene = self._scene()
        self.before = {name: scene.row(name).file_state for name in (_BIN_PHOTO, _ERASED_PHOTO)}

    def _restore(self) -> None:
        """Restore the deployment from the first place that holds each file, with the password."""
        world = self.world
        world.service.restore_from_backup(world.coordinator, self._request(), PASSWORD)

    def _connect_and_restore(self) -> None:
        """Plug the drive in the next morning and ask again (UC-14 E15)."""
        self.world.destination.unplugged.discard(self._place())
        self.world.shell.later(minutes=12 * 60)
        self._restore()

    def _try_restore(self) -> None:
        """Ask to restore the photo, which no place holds: the restore names it as failed."""
        world = self.world
        scene = self._scene()
        request = RestoreRequest(backup=None, deployment=scene.deployment())
        world.service.restore_from_backup(world.coordinator, request, None)

    def _mark_lost(self) -> None:
        """Mark the photo lost with her reason; its sequence keeps the other two photos."""
        scene = self._scene()
        scene.world.service.mark_medium_lost(
            scene.world.coordinator,
            scene.medium(_E13_PHOTOS[0]),
            _REASON,
            LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA,
        )

    def _other_two(self) -> None:
        """Check that the sequence of the lost photo still holds the other two photos."""
        scene = self._scene()
        lost = scene.medium(_E13_PHOTOS[0])
        rows = scene.world.card_media()
        sequence = next(row.sequence for row in rows if row.id == str(lost))
        assert sum(1 for row in rows if row.sequence == sequence) == len(_E13_PHOTOS)

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through the queries."""
        for pattern, claim in self._thens():
            if re.search(pattern, step.text) is not None:
                return claim()
        message = f"the binding of UC-14 {step.flow} has no Then for «{step.text}»"
        raise AssertionError(message)

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        return [
            (r"^PACHA asks for the coordinators' backup password$", self._asks_for_password),
            (r"shows the 14 files restored from the verified backup", self._fourteen_restored),
            (r"^the 3 originals return to the coordinators' folder", self._three_to_coordinators),
            (r"returns to «Papelera» until 16 November", self._bin_until_november),
            (r"^the other 10 files return to the shared folder", self._ten_to_shared),
            (r"^PACHA skips photo 10140207\.JPG", self._erased_skipped),
            (r"^no record changes$", self._no_record_changes),
            (r"^PACHA says that the verified copy lives on BACKUP-01", self._drive_not_connected),
            (r"^PACHA restores nothing$", self._nothing_restored),
            (r"^PACHA restores the 14 files$", self._fourteen_restored),
            (r"^PACHA says that no verified copy is available", self._no_verified_copy),
            (r"^PACHA shows the medium lost, with its record", self._shows_lost),
            (r"trap-nights do not change", self._same_deployment),
        ]

    def _result(self) -> tuple[tuple[str, str, bool], ...]:
        world = self.world
        result = world.service.get_restore_result(world.coordinator, self._request())
        return tuple((r.file_name, r.folder, r.in_recycle_bin) for r in result.restored)

    def _asks_for_password(self) -> bool:
        """The deployment holds originals with GPS, which only the password opens (D-861)."""
        scene = self._scene()
        return any(row.carries_gps for row in scene.world.card_media())

    def _fourteen_restored(self) -> bool:
        """The result lists the 14 photos, and the drive that holds their copies is BACKUP-01."""
        world = self.world
        scene = self._scene()
        place = world.service.get_backup_place_status(world.coordinator, scene.deployment())
        return len(self._result()) == 14 and place.place == _DRIVE

    def _three_to_coordinators(self) -> bool:
        folders = [folder for name, folder, _ in self._result() if name in _GPS_PHOTOS]
        return folders == [FolderKind.COORDINATORS_FOLDER.value] * 3

    def _bin_until_november(self) -> bool:
        """The photo returns to «Papelera», sent on 17 October, so its days end on 16 November."""
        entry = next(item for item in self._result() if item[0] == _BIN_PHOTO)
        since = self._scene().row(_BIN_PHOTO).file_state_since
        assert since is not None
        ends = dt.datetime.fromisoformat(since) + dt.timedelta(days=_BIN_DAYS)
        return entry[2] and ends.date() == dt.date(2026, 11, 16)

    def _ten_to_shared(self) -> bool:
        folders = [folder for name, folder, _ in self._result() if name in _PLAIN_MISSING]
        return folders == [FolderKind.SHARED_FOLDER.value] * 10

    def _erased_skipped(self) -> bool:
        """The result skips the erased photo, whose file the cloud store never received."""
        world = self.world
        scene = self._scene()
        result = world.service.get_restore_result(world.coordinator, self._request())
        medium = scene.medium(_ERASED_PHOTO)
        written = {written_medium for written_medium, _ in world.cloud.restored}
        return (
            [(s.file_name, s.erased_mark) for s in result.skipped_erased]
            == [(_ERASED_PHOTO, ErasedMark.RECYCLE_BIN_EMPTIED)]
            and medium not in written
            and scene.row(_ERASED_PHOTO).file_state == FileState.ERASED.value
        )

    def _no_record_changes(self) -> bool:
        """The restore left the photo in «Papelera» and the erased photo as they were."""
        scene = self._scene()
        now = {name: scene.row(name).file_state for name in self.before}
        return bool(self.before) and now == self.before

    def _drive_not_connected(self) -> bool:
        world = self.world
        status = world.service.get_backup_place_status(
            world.coordinator, self._scene().deployment()
        )
        return (status.place, status.reachable) == (_DRIVE, False)

    def _nothing_restored(self) -> bool:
        scene = self._scene()
        damaged = [
            row for row in scene.world.media() if row.file_state != FileState.AVAILABLE.value
        ]
        return not self.world.cloud.restored and len(damaged) == 14

    def _no_verified_copy(self) -> bool:
        scene = self._scene()
        status = self.world.service.get_verified_copy_status(
            self.world.coordinator, scene.medium(_E13_PHOTOS[0])
        )
        return not status.available

    def _shows_lost(self) -> bool:
        scene = self._scene()
        view = self.world.service.get_lost_medium(
            self.world.coordinator, scene.medium(_E13_PHOTOS[0])
        )
        return (
            view.lost
            and view.lost_reason == _REASON
            and view.record_kept
            and view.sequence_mark is SequenceMark.INCOMPLETE
        )

    def _same_deployment(self) -> bool:
        """Marking a medium lost writes no deployment record: each medium keeps its deployment."""
        scene = self._scene()
        deployments = {row.deployment for row in scene.world.card_media()}
        return len(deployments) == 1 and len(scene.world.card_media()) == len(_E13_PHOTOS)

    def snapshot(self) -> bytes:
        """Digest the cloud store's restored files, which a Then step must leave as it found."""
        restored = sorted(
            (str(medium), folder.value) for medium, folder in self.world.cloud.restored
        )
        return repr(restored).encode()
