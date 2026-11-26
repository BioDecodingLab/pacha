"""The composed core locks a survey's level and marks the lock alive in the coordinators' folder.

The cloud store is a folder of the test's own, which rclone serves as a local remote (D-263), as in
the exchange's tests of the composed core. The level's sequences come from the Field register and
Media through their views (D-1038, D-1057), and the lock's mark lands in the coordinators' folder,
beside the shared folder that the exchange reaches (D-904, D-354).
"""

import shutil
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest
from fastapi.testclient import TestClient

from pacha.annotation.domain import PartitionLock
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import NO_STORE_SIGNED_IN, Core, CoreThread, KernelPorts, NoRecordFileRead
from pacha.local_api.launch_key import LaunchKey
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import Role, RoleGrantState, ScopeLevel
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, SequenceId
from pacha.shared_kernel.services import OneFolder
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.exchange_sources import FolderList
from tests.support.annotation import KEY
from tests.support.clock import START, FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.partition_views import PartitionFiles, level_scope

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-a-partition"
_ORGANISATION: Final = "Shared drive/PACHA · Invented Camera Group"
_SHARED: Final = SharedFolder(folder=f"{_ORGANISATION}/shared", shared_by="the founder")
_COORDINATOR: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607190"))
_LOCK: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b1"


@pytest.fixture(scope="module")
def daemon(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    program = shutil.which("rclone")
    assert program is not None, "the lock's mark needs rclone on the PATH (D-263)"
    with RcloneDaemon(Path(program), tmp_path_factory.mktemp("rclone") / "rclone.conf") as rc:
        yield rc


def _survey_of_three_sequences(files: ModuleFiles) -> tuple[dict[str, object], set[SequenceId]]:
    arrange = PartitionFiles(files)
    survey = arrange.survey()
    station = arrange.station()
    sequences = {
        sequence
        for count in (2, 1)
        for sequence in arrange.sequences_at(arrange.deployment(station, survey).deployment, count)
    }
    return level_scope(ScopeLevel.SURVEY, survey=survey).model_dump(mode="json"), sequences


@contextmanager
def _client(files: ModuleFiles, store: RcloneStore) -> Iterator[TestClient]:
    # The exchange reaches the store of the test's own folder, and the shared folder places the
    # coordinators' folder beside it (D-779).
    services = replace(NO_STORE_SIGNED_IN, cloud=store, folders=FolderList((_SHARED,)))
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(_SHARED), FakeClock(), KEY)
    feed = ChangeFeed()
    with (
        CoreThread(lambda: Core.open(files.folder, ports, feed, services)) as core,
        TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
    ):
        yield client


def _locks(files: ModuleFiles) -> list[PartitionLock]:
    with closing(sqlite3.connect(files.path(Module.ANNOTATION))) as annotation:
        rows = annotation.execute("SELECT id, holder, scope FROM partition_lock").fetchall()
    return [PartitionLock.from_row(*row) for row in rows]


def test_a_coordinator_locks_a_survey_and_the_mark_lands_in_the_coordinators_folder(
    daemon: RcloneControl, module_files: ModuleFiles, tmp_path: Path
) -> None:
    grant = {"person": _COORDINATOR, "role": Role.COORDINATOR, "state": RoleGrantState.GRANTED}
    module_files.arrange(Module.SYNCHRONISATION, "role_grant", grant)
    scope, sequences = _survey_of_three_sequences(module_files)
    remote = tmp_path / "store"
    remote.mkdir()
    body = {"coordinator": str(_COORDINATOR), "lock": _LOCK, "scope": scope}

    with _client(module_files, RcloneStore(daemon, str(remote))) as client:
        response = client.post(
            "/annotation/lock_partition",
            json=body,
            headers={"Authorization": f"Bearer {_LAUNCH}"},
        )

    mark = remote / _ORGANISATION / "coordinators" / "partition-locks" / _LOCK
    assert response.status_code == 204, response.text
    assert mark.read_text(encoding="utf-8") == START.isoformat(timespec="microseconds")
    # The lock keeps the three sequences that Media gave for the survey's two deployments.
    [lock] = _locks(module_files)
    assert lock.sequences == sequences
