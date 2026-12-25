"""Service tests of an expert's unsaved work and her next animal through the composed core.

The expert's batch comes from the unit scenes of UC-16 and UC-48 (tests/support), written into the
data folder before the core opens it. Her role comes from Synchronisation's file, the photos from
Media's file and the station from the Field register's file, as in a running PACHA (UC-16 E3,
UC-48 main.2).
"""

import datetime as dt
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import pytest
from fastapi.testclient import TestClient

from pacha.annotation.adapters import ExpertsInForceView
from pacha.shared_kernel.bus import ArrivedRecords
from pacha.shared_kernel.dtos import UnsavedWork
from pacha.shared_kernel.enumerations import FileState, MediaKind, PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import MediaId, PersonId, SequenceId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import PartitionWorld
from tests.support.clock import START, FakeClock
from tests.support.identification import marked_in_turn
from tests.support.identification_queries import IdentifyingScene
from tests.support.models_api import local_api
from tests.support.module_files import ModuleFiles
from tests.support.review_queries import ReviewQueue
from tests.support.role_grants import grant_row

LAUNCH_KEY: Final = "a-launch-key-for-the-unsaved-work-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}


@pytest.fixture(name="experts")
def _experts(module_files: ModuleFiles) -> ExpertsInForceView:
    # The scene's rule reads the experts through the people view, as the core's does. With another
    # reader the core would declare another reaction and replay the folder's record files, which
    # hold none (C13 of D-1066).
    module_files.create(Module.SYNCHRONISATION)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    return ExpertsInForceView(people)


def _grant(files: ModuleFiles, expert: PersonId) -> None:
    files.arrange(Module.SYNCHRONISATION, "person", {"id": expert, "status": PersonStatus.ACTIVE})
    files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(expert, Role.EXPERT))


def _call(api: TestClient, operation: str, **body: object) -> object:
    answer = api.post(f"/annotation/{operation}", json=body, headers=AUTHORIZED)
    assert answer.status_code in {200, 204}, answer.text
    return answer.json() if answer.content else None


def test_the_next_launch_gives_the_field_first_with_the_work_that_the_last_one_kept(
    module_files: ModuleFiles, experts: ExpertsInForceView
) -> None:
    with PartitionWorld.open(module_files.folder, experts=experts) as world:
        queue = ReviewQueue.take(world, doubts=2)
        scene, history = queue.scene, world.history
    _grant(module_files, scene.expert)
    for sequence in scene.offer.sequences:
        _file_photos(module_files, sequence, {MediaId(uuid.uuid4()): FileState.AVAILABLE})
    second = str(scene.fields[1])
    work = UnsavedWork(tracks=(), track_answers=(), chosen_value=str(scene.values[0])).model_dump(
        mode="json"
    )

    with local_api(module_files.folder, LAUNCH_KEY, history) as api:
        _call(
            api,
            "keep_partial_work",
            member=str(scene.expert),
            field_of_a_sequence=second,
            work=work,
        )
    with local_api(module_files.folder, LAUNCH_KEY, history) as api:
        shown = _call(
            api,
            "get_next_doubtful_field",
            member=str(scene.expert),
            assignment=None,
            local_media_only=False,
        )

    assert isinstance(shown, dict)
    assert shown["fields"][0]["field"] == second
    assert (shown["kept_work"], shown["recovered"]) == (work, True)


def _file_photos(
    files: ModuleFiles, sequence: SequenceId, photos: Mapping[MediaId, FileState]
) -> None:
    """Write a sequence's photos into Media's file and its station into the Field register's."""
    (station,) = files.arrange(Module.FIELD_REGISTER, "station", {"code": "CAM03"})
    (survey,) = files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {"code": "S1", "period": Interval(START.date() - dt.timedelta(days=365), None)},
    )
    (deployment,) = files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        {"station": station, "camera": uuid.uuid4(), "code": "CAM03-A"},
    )
    files.arrange(
        Module.FIELD_REGISTER, "survey_deployments", {"survey": survey, "deployment": deployment}
    )
    (card,) = files.arrange(Module.MEDIA, "card", {"label": "CAM03_R1"})
    files.arrange(Module.MEDIA, "sequence", {"id": sequence, "captured_at": START})
    for number, (medium, state) in enumerate(photos.items(), start=1):
        files.arrange(
            Module.MEDIA, "media", {"id": medium, "kind": MediaKind.STILL, "file_state": state}
        )
        row = {
            "id": medium,
            "sequence": sequence,
            "card": card,
            "deployment": deployment,
            "timestamp": START,
            "file_name": f"IMG_{number:04}.JPG",
        }
        files.arrange(Module.MEDIA, "card_medium", row)


def _arranged_animal(
    folder: Path, experts: ExpertsInForceView
) -> tuple[IdentifyingScene, ArrivedRecords]:
    with PartitionWorld.open(folder, experts=experts) as world:
        scene = IdentifyingScene.take(world)
        scene.vote(
            scene.person("Ana", Role.ANNOTATOR),
            None,
            role=Role.ANNOTATOR,
            flanks=marked_in_turn(scene.scene.views[:1]),
        )
        return scene, world.history


def test_the_core_gives_the_next_animal_with_its_views_from_the_files_of_two_modules(
    module_files: ModuleFiles, experts: ExpertsInForceView
) -> None:
    scene, history = _arranged_animal(module_files.folder, experts)
    _grant(module_files, scene.scene.expert)
    first, second = scene.scene.views
    _file_photos(
        module_files,
        scene.scene.sequence,
        {first: FileState.AVAILABLE, second: FileState.UNREADABLE},
    )

    with local_api(module_files.folder, LAUNCH_KEY, history) as api:
        animal = _call(api, "get_next_animal_to_identify", member=str(scene.scene.expert))

    # Annotation's file holds the boxes and the marks, and Media's file the order and the states.
    assert isinstance(animal, dict)
    assert animal["animal"] == str(scene.scene.track)
    assert animal["views"] == [
        {"medium": str(first), "flank": "left", "file_state": "available"},
        {"medium": str(second), "flank": None, "file_state": "unreadable"},
    ]
