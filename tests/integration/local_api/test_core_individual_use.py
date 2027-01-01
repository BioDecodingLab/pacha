"""Service test of get_individual_use through the composed core, while an undoing waits (UC-49).

The core's subscriber and its service both judge the waiver of an absent expert, so the core must
hand both the same experts (D-273, D-947). The scene comes from the unit scene of UC-48
(tests/support/identification_queries.py), written into the data folder before the core opens it,
and the expert's role comes from Synchronisation's file, as in a running PACHA. Every person and
code here is invented (D-1082, C32 of D-1070).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from fastapi.testclient import TestClient

from pacha.annotation.adapters import ExpertsInForceView
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.bus import ArrivedRecords
from pacha.shared_kernel.dtos import IndividualMerge
from pacha.shared_kernel.enumerations import Flank, PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import OneFolder
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.bus import History
from tests.support.clock import FakeClock
from tests.support.identification_queries import IdentifyingScene
from tests.support.media_world import jpeg, local
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

LAUNCH_KEY: Final = "a-launch-key-for-the-sightings-test-0123456789"


@contextmanager
def _local_api(folder: Path, arrived: ArrivedRecords) -> Iterator[TestClient]:
    # The core keeps the rows that the scene's arrived records gave, since it reads the same
    # history of arrivals.
    changes = ChangeFeed()
    ports = KernelPorts(arrived, NoRecordFileRead(), OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    with CoreThread(lambda: Core.open(folder, ports, changes)) as core:
        app = create_app(LaunchKey(LAUNCH_KEY), core, changes)
        with TestClient(app) as api:
            yield api


def test_the_core_keeps_a_sighting_that_is_final_under_the_waiver_while_an_undoing_waits(
    module_files: ModuleFiles,
) -> None:
    module_files.create(Module.SYNCHRONISATION)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    # Synchronisation's file holds the record of no grant, so no expert was on hand when any
    # answer arrived, and the flag of the last answer waits for nobody (D-273).
    with PartitionWorld.open(module_files.folder, experts=ExpertsInForceView(people)) as world:
        scene = IdentifyingScene.take(world)
        kept, absorbed = scene.scene.individual("Oso 1"), scene.scene.individual("Oso 2")
        for number in range(5):
            voter = scene.person(f"Persona {number}", Role.ANNOTATOR)
            scene.vote(voter, absorbed, role=Role.ANNOTATOR, flagged=number == 4)
        expert = scene.person("Carla", Role.EXPERT)
        merge = IndividualMerge(
            kept=kept, absorbed=absorbed, characteristics=frozenset(), description=""
        )
        world.service.merge_individuals(expert, merge)
        scene.land()
        (entry,) = world.service.list_merges(expert, kept)
        world.service.undo_merge(expert, entry.merge)
        history = world.history
    module_files.arrange(
        Module.SYNCHRONISATION, "person", {"id": expert, "status": PersonStatus.ACTIVE}
    )
    module_files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(expert, Role.EXPERT))

    with _local_api(module_files.folder, history) as api:
        answer = api.post(
            "/annotation/get_individual_use",
            json={"expert": str(expert), "individual": str(absorbed)},
            headers={"Authorization": f"Bearer {LAUNCH_KEY}"},
        )

    assert (answer.status_code, answer.json()) == (200, {"sightings": 1, "answers_that_count": 5})


def test_the_core_refuses_a_photo_that_does_not_open_and_names_its_file(
    module_files: ModuleFiles, tmp_path: Path
) -> None:
    # Only the composed core plugs in the decoder that opens the photos.
    module_files.create(Module.SYNCHRONISATION)
    expert = PersonId(uuid.UUID(int=0xE))
    module_files.arrange(
        Module.SYNCHRONISATION, "person", {"id": expert, "status": PersonStatus.ACTIVE}
    )
    module_files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(expert, Role.EXPERT))
    whole = jpeg(local(2025, 5, 16, 14, 11))
    photo = tmp_path / "bear-left.jpg"
    photo.write_bytes(whole[: len(whole) // 2])
    draft = {
        "species": str(uuid.UUID(int=0x5)),
        "code": "Oso 1",
        "characteristics": [],
        "description": "",
        "photos": [{"file": str(photo), "flank": Flank.LEFT.value}],
    }

    with _local_api(module_files.folder, History()) as api:
        answer = api.post(
            "/annotation/create_individual",
            json={"expert": str(expert), "draft": draft},
            headers={"Authorization": f"Bearer {LAUNCH_KEY}"},
        )

    assert (answer.status_code, answer.json()) == (
        409,
        {"exception": "PhotoUnreadable", "file": str(photo)},
    )
