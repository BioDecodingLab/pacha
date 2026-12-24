"""Service tests of keep_partial_answer through the composed core and the local API.

The annotator's batch comes from the unit scene of UC-02 (tests/support/answers.py), written into
the data folder before the core opens it, and her role comes from Synchronisation's file, as in a
running PACHA.
"""

from typing import Final

import pytest

from pacha.annotation.adapters import ExpertsInForceView
from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.dtos import SequenceAnswer
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import SequenceId
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.clock import FakeClock
from tests.support.models_api import local_api
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

LAUNCH_KEY: Final = "a-launch-key-for-the-unsaved-answer-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}
ADDRESS: Final = "/annotation/keep_partial_answer"


@pytest.fixture(name="scene")
def _scene(module_files: ModuleFiles) -> AnswerScene:
    # The world closes its files before the core opens them. Its rule reads the experts through
    # the people view, as the core's does. With another reader the core would declare another
    # reaction, clear the batch's rows and replay the folder's record files, which hold none
    # (C13 of D-1066).
    module_files.create(Module.SYNCHRONISATION)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    with PartitionWorld.open(module_files.folder, experts=ExpertsInForceView(people)) as world:
        scene = AnswerScene.take(world)
    annotator = {"id": scene.holder, "status": PersonStatus.ACTIVE}
    module_files.arrange(Module.SYNCHRONISATION, "person", annotator)
    module_files.arrange(
        Module.SYNCHRONISATION, "role_grant", grant_row(scene.holder, Role.ANNOTATOR)
    )
    return scene


def _partial(scene: AnswerScene) -> SequenceAnswer:
    return scene.answer(number=None)


def _body(scene: AnswerScene) -> dict[str, object]:
    return {
        "annotator": str(scene.holder),
        "assignment": str(scene.assignment),
        "sequence": str(scene.sequence),
        "partial_answer": _partial(scene).model_dump(mode="json"),
    }


def _kept_on_the_disk(files: ModuleFiles, scene: AnswerScene) -> dict[SequenceId, SequenceAnswer]:
    with open_own_file(files.folder) as own:
        return dict(LocalWorkTables(own).open_work(scene.assignment).answers)


def test_an_answer_sent_with_the_launch_key_stays_in_annotation_s_file(
    module_files: ModuleFiles, scene: AnswerScene
) -> None:
    with local_api(module_files.folder, LAUNCH_KEY) as api:
        kept = api.post(ADDRESS, json=_body(scene), headers=AUTHORIZED)

    assert (kept.status_code, kept.content) == (204, b"")
    assert _kept_on_the_disk(module_files, scene) == {scene.sequence: _partial(scene)}


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Bearer another-key"}], ids=["no key", "another key"]
)
def test_a_request_without_the_key_of_the_launch_keeps_nothing(
    module_files: ModuleFiles, scene: AnswerScene, headers: dict[str, str]
) -> None:
    with local_api(module_files.folder, LAUNCH_KEY) as api:
        refused = api.post(ADDRESS, json=_body(scene), headers=headers)

    # The key of each launch is the window's own (S9 of D-1061).
    assert refused.status_code == 401
    assert not _kept_on_the_disk(module_files, scene)
