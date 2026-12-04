"""The scenario binding of UC-15, Back up media: the steps of the backup screens' flows.

The world is Media in a folder of its own, with fakes for the backup places and the cloud store
(C12 of D-1066). Disks and accounts have invented names and locations, and every count is the
use case's own. The flows V2, V8, E4 and E5 run here, and V5 and E6 in restore_everything.py.
Every other flow reports pending at its first step, since each reads the deployment's state
through get_deployment, or the move of media, which no merged task builds yet. The record files
of the three folders wait for RecordView, which no task has given a method (MB7 in
docs/design/media.md), so the steps that show or lock them report pending.
"""

import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.media.tables import BackupPlaceRow
from pacha.shared_kernel.dtos import BackupPlan, BackupRequest, NewBackupPlace
from pacha.shared_kernel.enumerations import (
    BackupPlaceKind,
    BackupPlaceProblemReason,
    DeploymentState,
    PasswordReason,
)
from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.contract_bindings.media.backups import BackupScene, scene_in
from tests.scenario_bindings.media.restore_everything import FLOWS as RESTORE_FLOWS
from tests.scenario_bindings.media.restore_everything import RestoreEverything
from tests.support.backup_queries import arrange_season
from tests.support.media_world import deployment_view

_MINE: Final = frozenset({"V2", "V8", "E4", "E5"})
"""The flows that this binding runs; the others wait for the operations that the doc names."""

_GB: Final = 10**9
_DISK_C: Final = "C:\\Respaldos PACHA"
_CLOUD_STORE_FOLDER: Final = "cloud-store:Respaldos"
_OWN_ACCOUNT: Final = "own-onedrive:pacha"
_ONEDRIVE: Final = "OneDrive de la coordinación"
_PASSWORD: Final = "an invented backup phrase"  # noqa: S105  # An invented password, no secret.
_RECORD_FILES: Final = (
    "the record files of the three folders, which wait for RecordView to have a method (MB7)"
)


def _pending(work: str) -> None:
    """Report the scenario pending, naming the work that no merged task does yet.

    Raises:
        pytest.skip.Exception: Always.
    """
    pytest.skip(f"{PENDING} {work}")


class BackupScenarioWorld:
    """Media with its backup places, and what the last step of the screens showed."""

    def __init__(self, scene: BackupScene) -> None:
        """Keep the scene, whose world holds Media and its fakes."""
        self.scene = scene
        self.world = scene.world
        self.restores = RestoreEverything(scene)
        self.places: dict[str, BackupPlaceId] = {}
        self.deployment = DeploymentId(uuid.UUID(int=0))
        self.location = ""
        # The cloud store keeps the organisation's PACHA folder in its own account, so closing
        # that account would take both the files and a backup folder beside them (UC-15 E4.1).
        self.world.destination.problems[_CLOUD_STORE_FOLDER] = (
            BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT
        )

    def _record_place(self, name: str, kind: BackupPlaceKind, location: str) -> BackupPlaceId:
        new_place = NewBackupPlace(
            name=name, kind=kind, location=location, keeper=self.world.coordinator
        )
        self.world.service.create_backup_place(self.world.coordinator, new_place)
        with self.world.own.bound():
            row = BackupPlaceRow.get(BackupPlaceRow.name == name)
        self.places[name] = BackupPlaceId(uuid.UUID(row.id))
        return self.places[name]

    def _request(self, place: str, **changes: object) -> BackupRequest:
        fields: dict[str, object] = {
            "deployments": frozenset({self.deployment}),
            "cards": frozenset(),
            "every_card_not_backed_up": False,
            "backup_place": self.places[place],
            "verify_again": False,
            "only_what_the_place_lacks": False,
        }
        fields.update(changes)
        return BackupRequest.model_validate(fields)

    def _plan(self, place: str) -> BackupPlan:
        return self.world.service.get_backup_plan(self.world.coordinator, self._request(place))

    def _any_plan(self, place: str) -> BackupPlan:
        """Read the plan of every card not backed up, the screen's first choice (UC-15 main.1)."""
        request = self._request(place, deployments=frozenset(), every_card_not_backed_up=True)
        return self.world.service.get_backup_plan(self.world.coordinator, request)

    def _problem(self) -> BackupPlaceProblemReason | None:
        return self.world.service.get_backup_place_problem(self.world.coordinator, self.location)

    def given(self, step: Step) -> None:
        """Arrange the places and the media that the step describes."""
        if step.flow in RESTORE_FLOWS:
            self.restores.given(step)
            return
        if step.flow not in _MINE:
            _pending(f"UC-15 {step.flow} waits for get_deployment, the restore or move_media")
        text = step.text
        for pattern, arrange in self._givens():
            if re.search(pattern, text) is not None:
                arrange()
                return
        message = f"the binding of UC-15 has no Given for «{text}»"
        raise AssertionError(message)

    def _givens(self) -> list[tuple[str, Callable[[], object]]]:
        """Give each pattern of a Given step with what it arranges."""
        return [
            (r"^the coordinator is identified$", lambda: None),
            (
                r'^the disk "DISK-A" is recorded as a backup place',
                lambda: self._record_place("DISK-A", BackupPlaceKind.DISK, "/backups/disk-a"),
            ),
            (r'has 16,412 photos, 47\.6 GB, verified on "DISK-A"$', self._season),
            (r"^the organisation has made no backup$", lambda: None),
            (r'^the 2025 deployment at the station "ST03" is Ingested$', self._ingested),
            (r"^PACHA keeps its media on disk C:$", self._disk_c),
            (
                r"^the coordination's OneDrive is recorded as a backup place$",
                lambda: self._record_place(
                    _ONEDRIVE, BackupPlaceKind.CLOUD_ACCOUNT, "coordination-onedrive:pacha"
                ),
            ),
        ]

    def _season(self) -> None:
        """Arrange 16,412 photos of 47.6 GB, each verified on DISK-A (UC-15 V2)."""
        self.scene.import_card()
        self.deployment = arrange_season(
            self.world, self.places["DISK-A"], photos=16_412, size=2_900_317, label="ST03_R1"
        )

    def _ingested(self) -> None:
        """Import a card of three photos, the last with GPS, under an Ingested deployment."""
        self.scene.import_card()
        self.deployment = DeploymentId(uuid.UUID(self.world.card_media()[0].deployment))
        view = deployment_view().model_copy(
            update={"code": "ST03", "state": DeploymentState.INGESTED}
        )
        self.world.reads.deployments[self.deployment] = view

    def _disk_c(self) -> None:
        self.world.destination.problems[_DISK_C] = BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE

    def when(self, step: Step) -> None:
        """Act as the step says, through the service."""
        if step.flow in RESTORE_FLOWS:
            self.restores.when(step)
            return
        text = step.text
        for pattern, act in self._whens():
            if re.search(pattern, text) is not None:
                act()
                return
        message = f"the binding of UC-15 has no When for «{text}»"
        raise AssertionError(message)

    def _whens(self) -> list[tuple[str, Callable[[], object]]]:
        """Give each pattern of a When step with what it does."""
        service, me = self.world.service, self.world.coordinator
        return [
            (r"^the coordinator asks for a second copy", lambda: self._plan("DISK-A")),
            (r"^the coordinator names the coordination's OneDrive, with 716 GB free", self._cloud),
            (
                r'^the coordinator backs up that deployment onto "DISK-A" on 12 November 2025$',
                lambda: service.get_backup_password_reason(me),
            ),
            (
                r"^the coordinator types the password twice, the second entry differing",
                lambda: service.set_backup_password(me, _PASSWORD, _PASSWORD[:-1] + "X"),
            ),
            (r"^the coordinator types both entries again, and they match$", self._back_up),
            (r'^the coordinator chooses the folder "C:', lambda: self._choose(_DISK_C)),
            (
                r'^the coordinator chooses a folder "Respaldos" in the cloud store',
                lambda: self._choose(_CLOUD_STORE_FOLDER),
            ),
            (
                r"^the coordinator chooses the OneDrive of the coordinator's own account",
                lambda: self._choose(_OWN_ACCOUNT),
            ),
            (r'^the coordinator chooses "DISK-A" instead$', lambda: self._any_plan("DISK-A")),
            (
                r"^the coordinator chooses the coordination's OneDrive instead$",
                lambda: self._any_plan(_ONEDRIVE),
            ),
        ]

    def _cloud(self) -> None:
        place = self._record_place(
            _ONEDRIVE, BackupPlaceKind.CLOUD_ACCOUNT, "coordination-onedrive:pacha"
        )
        self.world.destination.free[place] = 716 * _GB

    def _back_up(self) -> None:
        service, me = self.world.service, self.world.coordinator
        service.set_backup_password(me, _PASSWORD, _PASSWORD)
        service.back_up_media(me, self._request("DISK-A"))

    def _choose(self, location: str) -> None:
        self.location = location
        self._problem()

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through the queries."""
        if step.flow in RESTORE_FLOWS:
            return self.restores.then(step)
        text = step.text
        for pattern, claim in self._thens():
            if re.search(pattern, text) is not None:
                return claim()
        message = f"the binding of UC-15 has no Then for «{text}»"
        raise AssertionError(message)

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        """Give each pattern of a Then step with the claim it reads."""
        service, me = self.world.service, self.world.coordinator
        not_recorded = BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE
        return [
            # A place that already holds every file has nothing to copy, so it is no second copy.
            (
                r'^PACHA does not offer "DISK-A"$',
                lambda: self._plan("DISK-A").deployments[0].file_count == 0,
            ),
            (r"^PACHA shows the 16,412 photos, 47\.6 GB, and the record files", self._season_plan),
            (
                r"^PACHA says that the coordinators' part needs a new coordinators' backup",
                lambda: (
                    service.get_backup_password_reason(me)
                    is PasswordReason.FIRST_BACKUP_OF_ORGANISATION
                ),
            ),
            (
                r"^PACHA says that the two entries differ$",
                lambda: not service.get_backup_password_status(me).accepted,
            ),
            (r"^PACHA locks the record files of the coordinators' folder", self._locked),
            (
                r"^PACHA says that the folder is on disk C:",
                lambda: self._problem() is BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE,
            ),
            (
                r"^PACHA says that the folder is in the cloud store's account",
                lambda: self._problem() is BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT,
            ),
            (r"^PACHA says that it accepts only a place", lambda: self._problem() is not_recorded),
            (
                r"^PACHA says that the coordinator's own account is not recorded",
                lambda: self._problem() is not_recorded,
            ),
            (
                r'^PACHA shows what it will copy onto "DISK-A"$',
                lambda: self._shows_place("DISK-A"),
            ),
            (
                r"^PACHA shows what it will copy onto the coordination's OneDrive$",
                lambda: self._shows_place(_ONEDRIVE),
            ),
        ]

    def _season_plan(self) -> bool:
        plan = self._plan(_ONEDRIVE)
        row = plan.deployments[0]
        held = row.file_count == 16_412 and round(row.total_size / _GB, 1) == 47.6
        assert held, f"the plan shows {row.file_count} files of {row.total_size} bytes"
        _pending(_RECORD_FILES)
        return held

    def _locked(self) -> bool:
        result = self.world.service.get_backup_result(
            self.world.coordinator, self._request("DISK-A")
        )
        place = self.places["DISK-A"]
        with_gps = self.world.destination.locked_copies.get(place, {})
        held = [row.files_verified for row in result.deployments] == [3] and len(with_gps) == 1
        assert held, "the run did not verify the three photos and lock the one with GPS"
        _pending(_RECORD_FILES)
        return held

    def _shows_place(self, name: str) -> bool:
        plan = self._any_plan(name)
        return plan.place.name == name and plan.place.connected and not plan.place.lost

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[BackupScenarioWorld]:
    """Open a world in the folder."""
    with scene_in(folder) as scene:
        yield BackupScenarioWorld(scene)
