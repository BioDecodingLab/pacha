"""The scene that the contract bindings of the restore screens' queries share (UC-14, UC-15, UC-36).

A coordinator imports one invented card of three photos, the last with GPS, and backs it up onto
«Disco A». Each query then reads this one state, with the few changes that its preconditions ask
for, so every result has a figure to check: the restore queries see one photo in «Papelera», one
erased and one damaged that a restore brings back, the lost-medium query sees a photo with no
copy left, and the two person queries see the coordinator who keeps the disk and imported the card.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.tables import BackupPasswordRow, BackupPlaceRow
from pacha.shared_kernel.dtos import (
    BackupHeld,
    BackupPlaceStatus,
    DeploymentCopyPlan,
    FileTotals,
    LostMediumView,
    RestoredFile,
    RestorePasswordCheck,
    RestorePlan,
    RestoreResult,
    SkippedFile,
    UnsentMedia,
    VerifiedCopyStatus,
)
from pacha.shared_kernel.enumerations import (
    ErasedMark,
    FileState,
    FolderKind,
    LostMediumSequenceDecision,
    Role,
    SequenceMark,
)
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId
from tests.contract_bindings.media.backups import NAME, PASSWORD
from tests.contracts.operations.contract import Call, Clause
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_scene_in
from tests.support.store_check import record_card_uploads

BIN_PHOTO: Final = "IMG_0001.JPG"
"""The photo that waits in «Papelera», which a restore returns there."""

ERASED_PHOTO: Final = "IMG_0002.JPG"
"""The photo erased with the bin's days, which a restore skips."""

LOST_PHOTO: Final = "IMG_0001.JPG"
"""The photo that no copy holds, which shares its sequence with another photo."""

LOST_REASON: Final = "tarjeta formateada"
"""The reason that the coordinator gives when she marks the photo lost (UC-14 E13.2)."""


@dataclasses.dataclass
class RestoreQueryWorld:
    """The shared state of the restore screens' queries, read by one operation's binding.

    Attributes:
        scene: The imported card on its disk.
        operation: The operation whose binding opened the world.
    """

    scene: RestoreScene
    operation: str

    def arrange(self, clause: Clause) -> Call:
        """Arrange the shared state, with the changes that the operation's reading needs.

        Args:
            clause: The clause under test; every clause of a query reads the same state.

        Returns:
            The call of the operation.
        """
        del clause
        scene = self.scene
        world = scene.world
        arrange = self._arrangements().get(self.operation, self._back_up)
        arrange()
        arguments: dict[str, object] = {"coordinator": world.coordinator}
        match self.operation:
            case "get_restore_plan" | "get_restore_result":
                arguments["request"] = scene.request()
            case "get_restore_password_check":
                arguments["request"] = scene.request()
                arguments["backup_password"] = PASSWORD
            case "get_verified_copy_status":
                arguments["medium"] = scene.medium(GPS_PHOTO)
            case "get_lost_medium":
                arguments["medium"] = scene.medium(LOST_PHOTO)
            case "get_backup_place_status":
                arguments["deployment"] = scene.deployment()
            case "list_backups_kept" | "list_unsent_media":
                arguments["person"] = world.coordinator
        return Call(world.service, arguments)

    def _arrangements(self) -> dict[str, Callable[[], None]]:
        """Give, for each operation, how it changes the backed-up card before its call."""
        return {
            "get_restore_plan": self._damage_and_erase,
            "get_restore_result": self._restore,
            "get_lost_medium": self._lose,
            "list_backups_kept": self._person_exists,
            "list_unsent_media": self._some_sent,
        }

    def _back_up(self) -> None:
        """Back the card up onto «Disco A» under the coordinators' password."""
        self.scene.back_up()

    def _damage_and_erase(self) -> None:
        """Damage the photo with GPS and erase another, so the plan counts the other two."""
        self._back_up()
        self.scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")
        self.scene.set_state(ERASED_PHOTO, FileState.ERASED)

    def _restore(self) -> None:
        """Send a photo to «Papelera», erase another, damage the third, and restore them."""
        scene = self.scene
        self._back_up()
        scene.set_state(BIN_PHOTO, FileState.IN_THE_RECYCLE_BIN, "importada por error")
        scene.set_state(ERASED_PHOTO, FileState.ERASED)
        scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")
        scene.world.service.restore_from_backup(scene.world.coordinator, scene.request(), PASSWORD)

    def _lose(self) -> None:
        """Leave a photo with no copy anywhere and mark it lost, keeping its sequence (E13)."""
        scene = self.scene
        scene.set_state(LOST_PHOTO, FileState.UNREADABLE, "no se abre")
        scene.world.service.mark_medium_lost(
            scene.world.coordinator,
            scene.medium(LOST_PHOTO),
            LOST_REASON,
            LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA,
        )

    def _person_exists(self) -> None:
        """Back the card up and make the coordinator a person whom the organisation holds."""
        self._back_up()
        self.scene.world.people.give(self.scene.world.coordinator, Role.COORDINATOR)

    def _some_sent(self) -> None:
        """Record the upload of the first card, then import a second card that none records."""
        record_card_uploads(self.scene.world)
        self.scene.import_second_card()

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 and P2 in the arranged state.

        Args:
            precondition: The precondition.
            call: The arranged call.

        Returns:
            Whether the precondition holds.
        """
        scene = self.scene
        world = scene.world
        arguments = call.arguments
        if precondition.identifier == "P1":
            return arguments["coordinator"] == world.coordinator
        known: dict[str, Callable[[], bool]] = {
            "get_verified_copy_status": lambda: arguments["medium"] in self._media(),
            "get_lost_medium": lambda: arguments["medium"] in self._media(),
            "get_backup_place_status": lambda: arguments["deployment"] == scene.deployment(),
            "list_backups_kept": lambda: arguments["person"] in world.people.readings,
            "list_unsent_media": lambda: arguments["person"] == world.coordinator,
        }
        reading = known.get(self.operation)
        if reading is not None:
            return reading()
        # The three queries that take a restore request: its place and deployment exist.
        with world.own.bound():
            place = BackupPlaceRow.get_or_none(BackupPlaceRow.id == str(scene.place))
        return place is not None and scene.deployment() == scene.request().deployment

    def _media(self) -> set[MediaId]:
        """Give the identifiers of the card's media."""
        return {MediaId(uuid.UUID(row.id)) for row in self.scene.world.card_media()}

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result against the figures of the arranged state.

        Args:
            clause: The result clause.
            call: The arranged call.
            result: The query's result.

        Returns:
            Whether the result follows the contract's definition in this state.
        """
        del clause, call
        expected: dict[str, Callable[[], object]] = {
            "get_restore_plan": self._plan,
            "get_restore_password_check": lambda: RestorePasswordCheck(
                opens_coordinators_part=True, password_given_on=self._password_day()
            ),
            "get_restore_result": self._result,
            "get_verified_copy_status": lambda: VerifiedCopyStatus(
                medium=self.scene.medium(GPS_PHOTO), available=True
            ),
            "get_lost_medium": lambda: LostMediumView(
                medium=self.scene.medium(LOST_PHOTO),
                lost=True,
                lost_reason=LOST_REASON,
                record_kept=True,
                sequence_mark=SequenceMark.INCOMPLETE,
            ),
            "get_backup_place_status": lambda: BackupPlaceStatus(place=NAME, reachable=True),
            "list_backups_kept": lambda: [
                BackupHeld(
                    backup=self._place(),
                    place=NAME,
                    holds="CAM03",
                    backed_up_on=self._last_run_day(),
                )
            ],
            "list_unsent_media": lambda: [UnsentMedia(card="CAM04_R1", media_count=2)],
        }
        return result == expected[self.operation]()

    def _place(self) -> BackupPlaceId:
        assert self.scene.place is not None, "the card was backed up"
        return self.scene.place

    def _password_day(self) -> dt.date:
        with self.scene.world.own.bound():
            return dt.datetime.fromisoformat(BackupPasswordRow.get().given_on).date()

    def _last_run_day(self) -> dt.date:
        with self.scene.world.own.bound():
            row = BackupPlaceRow.get()
        assert row.last_run_at is not None, "the backup ran, so the place keeps its time"
        return dt.datetime.fromisoformat(row.last_run_at).date()

    def _size(self, name: str) -> int:
        return int(self.scene.world.media_by_name()[name].size_bytes)

    def _plan(self) -> RestorePlan:
        """Give the plan: the two photos that return, since the third was erased."""
        scene = self.scene
        return RestorePlan(
            deployments=(
                DeploymentCopyPlan(
                    deployment=scene.deployment(),
                    code="CAM03",
                    file_count=2,
                    total_size=self._size(BIN_PHOTO) + self._size(GPS_PHOTO),
                ),
            ),
            record_files=FileTotals(file_count=0, total_size=0),
            free_space=scene.world.cloud.free,
            password_given_on=self._password_day(),
        )

    def _result(self) -> RestoreResult:
        """Give the result: the photo in «Papelera» and the repaired original returned."""
        return RestoreResult(
            restored=(
                RestoredFile(
                    file_name=BIN_PHOTO,
                    folder=FolderKind.SHARED_FOLDER.value,
                    in_recycle_bin=True,
                ),
                RestoredFile(
                    file_name=GPS_PHOTO,
                    folder=FolderKind.COORDINATORS_FOLDER.value,
                    in_recycle_bin=False,
                ),
            ),
            skipped_erased=(
                SkippedFile(file_name=ERASED_PHOTO, erased_mark=ErasedMark.RECYCLE_BIN_EMPTIED),
            ),
            failed=(),
            coordinators_part_restored=True,
            estimated_time=None,
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list, the places and the cloud."""
        return self.scene.snapshot()


@contextmanager
def restore_query_world(folder: Path, operation: str) -> Iterator[RestoreQueryWorld]:
    """Open the shared world of the restore screens' queries for one operation.

    Args:
        folder: A folder of the test's own.
        operation: The operation whose binding opens it.

    Yields:
        The world.
    """
    with restore_scene_in(folder) as scene:
        yield RestoreQueryWorld(scene, operation)
