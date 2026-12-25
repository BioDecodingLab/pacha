"""Service tests of the warnings of UC-43 through the composed core and the local API.

The warning before a restriction reads the files of Models and datasets and of Publication and
analysis, and the list of backups reads Synchronisation's file and its outbox, so these tests show
that the core wires each query to the right files (D-1057). The one enforcement point of the role
matrix admits coordinators alone to both (D-190).
"""

# pylint: disable=duplicate-code  # Every test of the running core opens it in the same few lines.

import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Final

import pytest
from fastapi.testclient import TestClient

from pacha.annotation.adapters import ExpertsInForceView
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.enumerations import BackupPlaceKind, PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId
from pacha.shared_kernel.own_lock import attach_file, open_file
from pacha.shared_kernel.services import OneFolder
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.annotation_founding import ORGANISATION, founding_record
from tests.support.clock import FakeClock
from tests.support.field_restriction_contract import answer_the_field, create_burrow, restrict
from tests.support.fields import COORDINATOR, VOLUNTEER, FieldScene
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

LAUNCH_KEY: Final = "a-launch-key-for-the-field-queries-tests-012345"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}


@contextmanager
def _local_api(folder: Path) -> Iterator[TestClient]:
    changes = ChangeFeed()
    nothing_to_read = NoRecordFileRead()
    shared = OneFolder(SHARED_FOLDER)
    ports = KernelPorts(nothing_to_read, nothing_to_read, shared, FakeClock(), KEY)
    with CoreThread(lambda: Core.open(folder, ports, changes)) as core:
        app = create_app(LaunchKey(LAUNCH_KEY), core, changes)
        with TestClient(app) as api:
            yield api


def _person(files: ModuleFiles, person: PersonId, role: Role) -> None:
    files.arrange(Module.SYNCHRONISATION, "person", {"id": person, "status": PersonStatus.ACTIVE})
    files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(person, role))


@pytest.fixture(name="burrow")
def _burrow(module_files: ModuleFiles) -> ObservationFieldId:
    # A field with one answer, which the coordinator restricted and blanked; the blanking still
    # waits in the outbox. A version and a package carry the field, and one disk never ran. The
    # world reads the experts and coordinators through the views that the core uses, so the
    # core's start keeps the rows that the scene wrote (C13 of D-1066).
    module_files.create(Module.SYNCHRONISATION)
    _person(module_files, COORDINATOR, Role.COORDINATOR)
    _person(module_files, VOLUNTEER, Role.ANNOTATOR)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    with PartitionWorld.open(module_files.folder, experts=ExpertsInForceView(people)) as world:
        world.people.organisation = ORGANISATION
        world.people.give(COORDINATOR, Role.COORDINATOR, Role.EXPERT)
        world.arrive(founding_record(world.clock))
        scene = FieldScene(world)
        field = create_burrow(scene)
        answer_the_field(scene, field)
        restrict(world.service, field, blank=True)
    (version,) = module_files.arrange(
        Module.MODELS, "dataset_version", {"name": "sierra-2026-v1", "number": 1}
    )
    module_files.arrange(
        Module.MODELS, "carried_field", {"dataset_version": version, "field": str(field)}
    )
    module_files.arrange(
        Module.PUBLICATION,
        "published_package",
        {"title": "Monitoreo", "version_number": "1.0", "observation_tags": [str(field)]},
    )
    module_files.arrange(
        Module.MEDIA,
        "backup_place",
        {
            "name": "Disco A",
            "kind": BackupPlaceKind.DISK,
            "keeper": str(COORDINATOR),
            "organisation": str(uuid.uuid4()),
        },
    )
    return field


def _restore_field(files: ModuleFiles, kept: Path, field: ObservationFieldId) -> None:
    # The core's start replays the records that arrived, and the scene's founding never reached
    # Synchronisation's file, so the test puts the field's row back once the core has started.
    with closing(open_file(files.path(Module.ANNOTATION))) as connection:
        attach_file(connection, kept, "kept")
        connection.execute(
            "INSERT INTO observation_field SELECT * FROM kept.observation_field WHERE id = ?",
            (str(field),),
        )
        connection.commit()


def test_the_warning_names_what_the_other_modules_hold_of_the_field(
    module_files: ModuleFiles, burrow: ObservationFieldId, tmp_path: Path
) -> None:
    body = {"coordinator": str(COORDINATOR), "field": str(burrow)}
    kept = tmp_path / "kept.sqlite3"
    with (
        closing(open_file(module_files.path(Module.ANNOTATION))) as before,
        closing(open_file(kept)) as copy,
    ):
        before.backup(copy)

    with _local_api(module_files.folder) as api:
        _restore_field(module_files, kept, burrow)
        answer = api.post("/annotation/get_restriction_impact", json=body, headers=AUTHORIZED)

    assert answer.json() == {
        "answers": 0,
        "dataset_versions": ["sierra-2026-v1"],
        "packages": ["Monitoreo 1.0"],
    }


def test_the_list_of_backups_reads_the_blanking_that_still_waits_to_be_sent(
    module_files: ModuleFiles, burrow: ObservationFieldId
) -> None:
    body = {"coordinator": str(COORDINATOR), "field": str(burrow)}

    with _local_api(module_files.folder) as api:
        answer = api.post(
            "/media/list_backups_holding_field_answers", json=body, headers=AUTHORIZED
        )

    assert answer.json() == ["Disco A"]


@pytest.mark.parametrize(
    "address",
    ["/annotation/get_restriction_impact", "/media/list_backups_holding_field_answers"],
)
def test_the_local_api_refuses_an_annotator(
    module_files: ModuleFiles, burrow: ObservationFieldId, address: str
) -> None:
    body = {"coordinator": str(VOLUNTEER), "field": str(burrow)}

    with _local_api(module_files.folder) as api:
        answer = api.post(address, json=body, headers=AUTHORIZED)

    assert answer.status_code == 403
