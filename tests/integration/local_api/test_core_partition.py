"""The composed core locks, accepts and abandons partitions, and keeps the last accepted size.

The cloud store is a folder of the test's own, which rclone serves as a local remote (D-263), as in
the exchange's tests of the composed core. The level's sequences come from the Field register and
Media through their views (D-1038, D-1057), and the lock's mark lands in the coordinators' folder,
beside the shared folder that the exchange reaches (D-904, D-354). The size of an accepted request
stays in Annotation's own file, where a restart of the core finds it (D-498, D-1050).
"""

import shutil
import uuid
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Final, cast

import pytest
from fastapi.testclient import TestClient

from pacha.annotation.domain import PartitionLock
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import NO_STORE_SIGNED_IN, Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    FieldKind,
    FieldReaders,
    LevelOfMeasurement,
    Role,
    ScopeLevel,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, SequenceId, SurveyId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OneFolder
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.exchange_sources import FolderList
from tests.support.annotation import KEY
from tests.support.clock import START, FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.partition_data import request_of
from tests.support.partition_views import PartitionFiles, level_scope
from tests.support.role_grants import grant_row

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-a-partition"
_ORGANISATION: Final = "Shared drive/PACHA · Invented Camera Group"
_SHARED: Final = SharedFolder(folder=f"{_ORGANISATION}/shared", shared_by="the founder")
_COORDINATOR: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607190"))
_LOCK: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b1"
_ABANDONED: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b2"
_SPECIES: Final = ObservationFieldId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071c1"))
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}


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


def _survey_of(files: ModuleFiles, code: str, count: int) -> SurveyId:
    arrange = PartitionFiles(files)
    survey = arrange.survey(code)
    arrange.sequences_at(arrange.deployment(arrange.station(f"{code}-1"), survey).deployment, count)
    return survey


def _give_species(files: ModuleFiles) -> None:
    # The founding record gives an organisation its fields; this test asks one field of its own.
    files.arrange(
        Module.ANNOTATION,
        "observation_field",
        {
            "id": _SPECIES,
            "name": "Especie",
            "kind": FieldKind.LIST_OF_VALUES,
            "answer_granularity": AnswerGranularity.ONE_ANSWER_PER_ANIMAL,
            "level_of_measurement": LevelOfMeasurement.NOMINAL,
            "readers": FieldReaders.EVERY_MEMBER,
            "models": "[]",
            "organisation": uuid.UUID(int=3),
        },
    )


def _request(survey: SurveyId, size: int) -> dict[str, object]:
    scope = level_scope(ScopeLevel.SURVEY, survey=survey)
    return request_of(scope, frozenset({_SPECIES}), size=size).model_dump(mode="json")


def _post(client: TestClient, operation: str, body: Mapping[str, object]) -> object:
    response = client.post(f"/annotation/{operation}", json=body, headers=_HEADERS)
    assert response.is_success, f"{operation}: {response.status_code} {response.text}"
    return None if response.status_code == 204 else response.json()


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
    with closing(open_file(files.path(Module.ANNOTATION))) as annotation:
        rows = annotation.execute("SELECT id, holder, scope FROM partition_lock").fetchall()
    return [PartitionLock.from_row(*row) for row in rows]


def test_a_coordinator_locks_a_survey_and_the_mark_lands_in_the_coordinators_folder(
    daemon: RcloneControl, module_files: ModuleFiles, tmp_path: Path
) -> None:
    module_files.arrange(
        Module.SYNCHRONISATION, "role_grant", grant_row(_COORDINATOR, Role.COORDINATOR)
    )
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


def _lock_and_propose(client: TestClient, lock: str, survey: SurveyId, size: int) -> object:
    # The window asks for a proposal over the survey it locked, as UC-06 main.1 and main.2 do.
    act = {"coordinator": str(_COORDINATOR), "lock": lock}
    scope = level_scope(ScopeLevel.SURVEY, survey=survey).model_dump(mode="json")
    _post(client, "lock_partition", {**act, "scope": scope})
    proposal = _post(client, "get_partition_proposal", {**act, "request": _request(survey, size)})
    return cast("dict[str, object]", proposal)["batches"]


def _batches_and_ended_locks(files: ModuleFiles) -> tuple[list[object], list[object]]:
    with closing(open_file(files.path(Module.ANNOTATION))) as annotation:
        made_by = annotation.execute("SELECT partition_lock, COUNT(*) FROM batch GROUP BY 1")
        batches = made_by.fetchall()
        ended = annotation.execute("SELECT removed FROM removal_record ORDER BY 1").fetchall()
    return batches, ended


def test_an_accepted_size_comes_back_after_a_restart_and_an_abandoned_partition_leaves_nothing(
    daemon: RcloneControl, module_files: ModuleFiles, tmp_path: Path
) -> None:
    module_files.arrange(
        Module.SYNCHRONISATION, "role_grant", grant_row(_COORDINATOR, Role.COORDINATOR)
    )
    _give_species(module_files)
    accepted, abandoned = _survey_of(module_files, "S26", 3), _survey_of(module_files, "S27", 2)
    remote = tmp_path / "store"
    remote.mkdir()
    store = RcloneStore(daemon, str(remote))
    coordinator = str(_COORDINATOR)

    with _client(module_files, store) as client:
        batches = _lock_and_propose(client, _LOCK, accepted, 2)
        accept = {"coordinator": coordinator, "lock": _LOCK, "batches": batches, "batch_size": 2}
        _post(client, "accept_partition", accept)
        _lock_and_propose(client, _ABANDONED, abandoned, 1)
        _post(client, "abandon_partition", {"coordinator": coordinator, "lock": _ABANDONED})
    # A new core opens the same data folder, as PACHA does at its next start.
    with _client(module_files, store) as client:
        asked = {"coordinator": coordinator, "kind": "Annotation"}
        size = _post(client, "get_last_batch_size", asked)

    # The accepted request of 2 over 3 sequences made two batches. The abandoned one made none
    # and kept no size, and both locks end (UC-06 V4.2): a removal waiting to be sent ends its
    # lock for every read of the module.
    assert size == 2
    assert _batches_and_ended_locks(module_files) == ([(_LOCK, 2)], [(_LOCK,), (_ABANDONED,)])
