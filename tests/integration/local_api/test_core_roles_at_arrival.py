"""The composed core reads the roles that a record's author held when the record arrived.

Annotation counts a take that its holder made herself, and the Field register a survey's record,
by a role that only Synchronisation's file tells (UC-10 E9, D-606, D-1114). A subscriber without a
reader of the roles lets every author pass, so this test shows that the start wires one to each.
"""

import uuid
from contextlib import closing
from pathlib import Path

from pacha.annotation.adapters import ExpertsInForceView
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, KernelPorts
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import OneFolder
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.bus import Waiting, arrival
from tests.support.clock import FakeClock
from tests.support.closings import ClosingScene
from tests.support.field_register import RegisterWorld
from tests.support.module_files import ModuleFiles


def test_a_person_without_the_role_takes_no_review_batch_and_makes_no_survey(
    module_files: ModuleFiles, tmp_path: Path
) -> None:
    stranger = PersonId(uuid.uuid4())
    for module in (Module.SYNCHRONISATION, Module.FIELD_REGISTER):
        module_files.create(module)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    with PartitionWorld.open(module_files.folder, experts=ExpertsInForceView(people)) as world:
        scene = ClosingScene.open(world)
        take = scene.scene.foreign_take(stranger, scene.offer)
        history, minute = world.history, world.minutes
    with RegisterWorld.open(tmp_path / "another computer") as register:
        register.survey()
        survey = register.outbox.waiting.made[0].model_copy(update={"author": stranger})
    history.land(arrival(take, minute + 1), arrival(survey, minute + 2))

    ports = KernelPorts(history, Waiting(history), OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    with closing(Core.open(module_files.folder, ports, ChangeFeed())):
        pass  # The start catches every subscriber up with the records that arrived.

    held = module_files.owner_file(Module.ANNOTATION).rows("SELECT id FROM assignment", ())
    surveys = module_files.owner_file(Module.FIELD_REGISTER).rows("SELECT id FROM survey", ())
    # The specialist whom the coordinator named keeps her assignment.
    assert held == [(str(scene.assignment),)]
    assert surveys == []
