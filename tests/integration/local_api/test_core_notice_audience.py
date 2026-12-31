"""The composed core tells each person whom the owners' files name, and lists this computer's runs.

The core gives the Desktop shell the audience over the views and the outbox's memory of this
computer's keys. The shell therefore lists a notice for each coordinator and the run that this
computer made, also in a start whose secure store is silent. The core hands each record to
Annotation and Media before the shell, so the notes of both answer whom to tell. A shell that lost
its checkpoint handles the same records again and lists nothing more (C52 of D-1079, D-1091).
"""

from contextlib import closing
from pathlib import Path
from typing import Final

from pacha.desktop_shell.runs import task_of_run
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread
from pacha.local_api.key_in_force import FixedKey, KeyInForce
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.arrived_roles import arrange_role_on_arrival
from tests.support.batch_places import coordinator
from tests.support.bus import History, arrival
from tests.support.consensus import FoundedBatch
from tests.support.heavy_runs import RUN, RUN_TWO, run_record
from tests.support.module_files import ModuleFiles
from tests.support.notice_audience import (
    ANNOTATOR,
    COORDINATOR_ONE,
    COORDINATOR_TWO,
    registration,
)
from tests.support.restores import restore_scene_in
from tests.support.signed_in_core import SilentKeys, parts_over_a_drive

_ELSEWHERE: Final = ComputerKeyId("e" * 64)
_NOTICES: Final = "SELECT person, kind FROM notice ORDER BY person"
_TEXTS: Final = "SELECT person, kind, text FROM notice ORDER BY person"
_RUNS: Final = "SELECT id FROM background_task"
_PROGRESS: Final = (
    "SELECT t.id, p.units_done FROM background_task t JOIN progress_record p ON p.id = t.id"
)


def _catch_up(folder: Path, history: History, keys: KeyInForce | None = None) -> None:
    # The core hands every arrived record to its modules when it starts.
    parts = parts_over_a_drive(None, "", keys, history)
    with CoreThread(lambda: Core.compose(folder, ChangeFeed(), parts)):
        pass


def _made_here(folder: Path, record: Record) -> Record:
    # The outbox remembers the key of each record that this computer made, also once it was sent.
    with RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
        outbox.append(record)
    return record


def _coordinators(files: ModuleFiles) -> None:
    # Two coordinators hold their role in Synchronisation's file from minute 2.
    (organisation,) = files.arrange(Module.SYNCHRONISATION, "organisation", {})
    for person in (COORDINATOR_ONE, COORDINATOR_TWO):
        arrange_role_on_arrival(files, organisation, person, Role.COORDINATOR)


def _shell_rows(folder: Path, statement: str) -> list[tuple[object, ...]]:
    with closing(open_file(own_file_path(folder, Module.DESKTOP_SHELL))) as connection:
        return connection.execute(statement).fetchall()


def _change_shell(folder: Path, statement: str) -> None:
    with closing(open_file(own_file_path(folder, Module.DESKTOP_SHELL))) as connection:
        connection.execute(statement)
        connection.commit()


def test_the_core_lists_one_notice_for_each_coordinator_and_the_run_made_here(
    module_files: ModuleFiles,
) -> None:
    folder = module_files.folder
    _coordinators(module_files)
    history = History()
    here = _made_here(folder, run_record("TrainingRun", "Running", 1, run=RUN, key=KEY))
    history.land(
        arrival(registration("register_computer_key", ANNOTATOR, 1), 30),
        arrival(here, 31),
        arrival(run_record("TrainingRun", "Running", 2, run=RUN_TWO, key=_ELSEWHERE), 32),
    )

    _catch_up(folder, history)
    notices, runs = _shell_rows(folder, _NOTICES), _shell_rows(folder, _RUNS)
    _change_shell(folder, "DELETE FROM subscriber_checkpoint")
    _catch_up(folder, history)

    assert notices == [
        (str(person), NoticeKind.COMPUTER_ADDED.value)
        for person in (COORDINATOR_ONE, COORDINATOR_TWO)
    ]
    assert runs == [(str(task_of_run(RUN)),)]
    assert _shell_rows(folder, _NOTICES) == notices
    assert _shell_rows(folder, _RUNS) == runs


def test_a_replay_while_the_secure_store_is_silent_keeps_the_run_and_its_progress(
    module_files: ModuleFiles,
) -> None:
    folder = module_files.folder
    history = History()
    here = _made_here(folder, run_record("TrainingRun", "Running", 1, key=KEY, units_total=40))
    history.land(arrival(here, 30))
    _catch_up(folder, history)
    _change_shell(folder, "UPDATE progress_record SET units_done = 7")

    # A version that changes a reaction finds another declaration in the file and replays every
    # record (C13 of D-1066).
    _change_shell(
        folder,
        "UPDATE subscriber_reactions"
        " SET declaration = json_set(declaration, '$.refusals', 'the handler of a past version')",
    )
    _catch_up(folder, history, SilentKeys())
    while_silent = _shell_rows(folder, _PROGRESS)
    _catch_up(folder, history, FixedKey(KEY))

    assert while_silent == [(str(task_of_run(RUN)), 7)]
    assert _shell_rows(folder, _PROGRESS) == while_silent


def test_a_cancellation_tells_the_holder_that_annotation_noted_for_the_record(
    tmp_path: Path, module_files: ModuleFiles
) -> None:
    # The core reads these records alone, so they give the rule and the batch by which it counts the
    # take of the assignment that the coordinator cancels (UC-07 E7). The take needs its holder's
    # grant too, which arrived before it (UC-10 E9).
    with PartitionWorld.open(tmp_path / "annotation") as world:
        batch = FoundedBatch.found(world)
        voter = batch.take()
        world.service.cancel_assignment(
            coordinator(world), voter.assignment, "the season changed", set()
        )
        batch.arrive_waiting()
    (organisation,) = module_files.arrange(Module.SYNCHRONISATION, "organisation", {})
    arrange_role_on_arrival(module_files, organisation, voter.person, Role.ANNOTATOR)

    _catch_up(module_files.folder, world.history)

    # The record names the assignment alone, and Annotation's note names its holder. A shell that
    # handled the record before Annotation would find no note and tell nobody.
    assert _shell_rows(module_files.folder, _TEXTS) == [
        (str(voter.person), NoticeKind.ASSIGNMENT_CANCELLED.value, "the season changed")
    ]


def test_a_lost_backup_place_tells_the_deployments_that_media_noted_for_the_record(
    tmp_path: Path, module_files: ModuleFiles
) -> None:
    _coordinators(module_files)
    history = History()
    with restore_scene_in(tmp_path / "media") as scene:
        place = scene.back_up()
        scene.world.service.record_backup_place_lost(scene.world.coordinator, place)
        # The records arrive after the grants, so both coordinators hold their role by then.
        history.land(*(arrival(made, 10 + n) for n, made in enumerate(scene.world.outbox.appended)))

    _catch_up(module_files.folder, history)

    # A shell that handled the record before Media would find no note and tell 0.
    assert _shell_rows(module_files.folder, _TEXTS) == [
        (str(person), NoticeKind.ITEMS_REMAINING.value, '{"deployments":1}')
        for person in (COORDINATOR_ONE, COORDINATOR_TWO)
    ]
