"""The steps of UC-15 V5 and E6, in which a coordinator restores everything from «DISK-A».

V5 restores 40,295 photos of about 117 GB from three deployments, after an erased photo and a
folder of the cloud store that a member deleted. The scale needs the rows of a whole season, so
V5 clones them as UC-15 V2 does (``arrange_season``). E6 needs the coordinators' part of a real
backup, so its disk holds the small invented card of three healthy photos, the last with GPS.
Both flows stop at the record files, which wait for RecordView (MB7 in docs/design/media.md).
"""

import dataclasses
import datetime as dt
import re
from collections.abc import Callable
from typing import Final

import pytest

from pacha.media.tables import BackupPasswordRow, CardMediumRow, MediaRow
from pacha.shared_kernel.dtos import RestorePlan, RestoreRequest
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BackupPlaceId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.contract_bindings.media.backups import PASSWORD, BackupScene
from tests.support.backup_queries import arrange_season
from tests.support.media_world import deployment_view

FLOWS: Final = frozenset({"V5", "E6"})
"""The flows of UC-15 that this module's steps run."""

_GB: Final = 10**9
_TB: Final = 10**12
_PHOTO_BYTES: Final = 2_903_000
_PASSWORD_DAY: Final = dt.datetime(2025, 11, 12, 9, 0, tzinfo=dt.UTC)
_WRONG: Final = "an invented wrong phrase"
_SEASONS: Final = (
    ("ST03", "ST03_R1", 16_412),
    ("ST07", "ST07_R4", 19_001),
    ("ST03", "ST03_R5", 4_883),
)
"""The code, card and photos of each deployment on the disk; one photo of the second is erased."""
_RECORD_FILES: Final = (
    "the restore of 40,295 photos reads each file from the disk, and the record files that it "
    "takes from the members' computers wait for RecordView to have a method (MB7 in "
    "docs/design/media.md)"
)


def _pending(work: str) -> None:
    """Report the scenario pending, naming the work that no merged task does yet.

    Raises:
        pytest.skip.Exception: Always.
    """
    pytest.skip(f"{PENDING} {work}")


@dataclasses.dataclass
class RestoreEverything:
    """The disk and the request of one scenario of V5 or E6.

    Attributes:
        scene: The backup scene of the scenario's world.
        disk: The disk «DISK-A», once recorded.
        plan: The plan that the last When read, which the Then steps check.
        asked: The number of times that the coordinator gave a password to the check.
    """

    scene: BackupScene
    disk: BackupPlaceId | None = None
    plan: RestorePlan | None = None
    asked: int = 0

    def _request(self) -> RestoreRequest:
        """Ask to restore everything from the disk into a new, empty folder (UC-15 V5.1)."""
        assert self.disk is not None, "a Given records the disk first"
        return RestoreRequest(backup=self.disk, deployment=None)

    def given(self, step: Step) -> None:
        """Arrange the disk and what it holds."""
        for pattern, arrange in self._givens():
            if re.search(pattern, step.text) is not None:
                arrange()
                return
        message = f"the binding of UC-15 {step.flow} has no Given for «{step.text}»"
        raise AssertionError(message)

    def _givens(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (r"^the coordinator is identified$", lambda: None),
            (
                r'^the disk "DISK-A" is recorded as a backup place',
                self._record_disk,
            ),
            (r"^on 26 October 2026 a member with edit rights deleted", self._empty_cloud),
            (r'^"DISK-A" holds the 2025 deployments at the stations', self._seasons),
            (r"^on 24 October 2026 the coordinator emptied the bin", self._erase_one),
            (r"^the members' computers hold every record file", lambda: None),
            (r"^\"DISK-A\" was locked with the coordinators' backup password of", self._locked),
            (r'^"DISK-A" holds 40,295 photos and the record files, locked with', self._small_card),
        ]

    def _empty_cloud(self) -> None:
        """Give the new, empty folder of the cloud store 1.9 TB of room."""
        self.scene.world.cloud.free = round(1.9 * _TB)

    def _record_disk(self) -> None:
        """Record «DISK-A» as the Background does, once."""
        if self.disk is None:
            self.disk = self.scene.place("DISK-A")

    def _the_disk(self) -> BackupPlaceId:
        self._record_disk()
        assert self.disk is not None, "the disk was just recorded"
        return self.disk

    def _seasons(self) -> None:
        """Arrange the three deployments that the disk holds, each photo verified on it."""
        scene = self.scene
        scene.import_card()
        disk = self._the_disk()
        for code, card, photos in _SEASONS:
            deployment = arrange_season(
                scene.world, disk, photos=photos, size=_PHOTO_BYTES, label=card
            )
            view = deployment_view().model_copy(update={"code": code})
            scene.world.reads.deployments[deployment] = view

    def _erase_one(self) -> None:
        """Erase one photo of the second deployment, which the disk still holds."""
        world = self.scene.world
        with world.own.bound():
            row = (
                CardMediumRow.select(CardMediumRow.id)
                .where(CardMediumRow.file_name == "ST07_R4_00233.JPG")
                .get()
            )
        with world.own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
            MediaRow.update(file_state=FileState.ERASED.value).where(
                MediaRow.id == row.id
            ).execute()

    def _locked(self) -> None:
        """Give the coordinators' password, dated 12 November 2025."""
        world = self.scene.world
        self.scene.password()
        with world.own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
            BackupPasswordRow.update(given_on=to_column(_PASSWORD_DAY)).execute()

    def _small_card(self) -> None:
        """Back the small card up on the disk, every photo healthy as the scenario gives it."""
        scene = self.scene
        scene.import_card()
        disk = self._the_disk()
        scene.password()
        scene.world.service.back_up_media(scene.world.coordinator, scene.request(disk))

    def when(self, step: Step) -> None:
        """Act as the step says: ask for the plan, give a password, or say that it is lost."""
        world = self.scene.world
        me = world.coordinator
        service = world.service
        text = step.text
        if re.search(r'^the coordinator asks to restore everything from "DISK-A".*folder$', text):
            self.plan = service.get_restore_plan(me, self._request())
        elif re.search(r"into a new empty folder with a wrong password$", text):
            service.get_restore_password_check(me, self._request(), _WRONG)
        elif re.search(r"^the coordinator types a wrong password again$", text):
            self.asked += 1
            service.get_restore_password_check(me, self._request(), _WRONG + " again")
        elif re.search(r"^the coordinator says that the password is lost$", text):
            service.restore_from_backup(me, self._request(), None)
        elif re.search(r"^the coordinator gives the password and confirms$", text):
            _pending(_RECORD_FILES)
        else:
            message = f"the binding of UC-15 {step.flow} has no When for «{text}»"
            raise AssertionError(message)

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through the queries."""
        text = step.text
        for pattern, claim in self._thens():
            if re.search(pattern, text) is not None:
                return claim()
        # Every other Then of V5 and E6 shows the restored files or the record files, which the
        # restore reaches only after the pending When above or for want of RecordView (MB7).
        _pending(_RECORD_FILES)
        return False

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        return [
            (r"^PACHA shows that it will restore 40,295 photos, about 117 GB", self._photos),
            (r"^PACHA says that the coordinators' part needs the coordinators' backup", self._day),
            (r"^PACHA states no time yet$", self._no_time),
            (r"^PACHA says that the password does not open the coordinators' part", self._shut),
        ]

    def _read_plan(self) -> RestorePlan:
        world = self.scene.world
        return world.service.get_restore_plan(world.coordinator, self._request())

    def _photos(self) -> bool:
        """The plan shows 40,295 photos of about 117 GB against 1.9 TB; the record files wait."""
        plan = self._read_plan()
        files = sum(row.file_count for row in plan.deployments)
        size = sum(row.total_size for row in plan.deployments)
        held = files == 40_295 and round(size / _GB) == 117 and plan.free_space == round(1.9 * _TB)
        assert held, f"the plan shows {files} photos of {size} bytes against {plan.free_space}"
        _pending(_RECORD_FILES)
        return held

    def _day(self) -> bool:
        return self._read_plan().password_given_on == _PASSWORD_DAY.date()

    def _no_time(self) -> bool:
        """The plan has no field for a time, since no run has measured its first minute yet."""
        return not hasattr(self._read_plan(), "estimated_time")

    def _shut(self) -> bool:
        """A wrong password opens no part of the backup, and the coordinator asks again."""
        world = self.scene.world
        check = world.service.get_restore_password_check(world.coordinator, self._request(), _WRONG)
        right = world.service.get_restore_password_check(
            world.coordinator, self._request(), PASSWORD
        )
        return not check.opens_coordinators_part and right.opens_coordinators_part
