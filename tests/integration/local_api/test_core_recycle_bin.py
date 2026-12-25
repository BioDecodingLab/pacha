"""Service tests of when the composed core erases the register's notes from «Papelera».

Time alone ends a kept answer's days in the bin, so the core erases the due answers at each start
and before each call (UC-51 V6, D-968). The tests arrange the module files as their owners would
write them and read the register's file back through SQLite.
"""

import datetime as dt
from contextlib import closing
from typing import Final

from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import BEFORE_SYNCHRONISATION, Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.enumerations import FileState, Role
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OneFolder
from tests.support.annotation import KEY, SHARED_FOLDER, fresh_id
from tests.support.clock import START, FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
COORDINATOR: Final = PersonId(fresh_id())
DAY: Final = dt.timedelta(days=1)
BINNED: Final = FileState.IN_THE_RECYCLE_BIN.value


def _arrange(module_files: ModuleFiles, *days_in_bin: int) -> list[str]:
    """Arrange a coordinator, the organisation and one binned note per number of days."""
    module_files.arrange(
        Module.SYNCHRONISATION, "role_grant", grant_row(COORDINATOR, Role.COORDINATOR)
    )
    organisation = {"id": str(OrganisationId(fresh_id())), "recycle_bin_days": 30}
    module_files.arrange(Module.SYNCHRONISATION, "organisation", organisation)
    notes = [
        {
            "question": "Observaciones",
            "text": f"Note binned {days} days ago",
            "file_state": BINNED,
            "file_state_since": START - days * DAY,
            "visit": str(fresh_id()),
        }
        for days in days_in_bin
    ]
    return module_files.arrange(Module.FIELD_REGISTER, "kept_answer", *notes)


def _notes(module_files: ModuleFiles) -> dict[str, tuple[str, str | None, str | None]]:
    with closing(open_file(module_files.path(Module.FIELD_REGISTER))) as register:
        rows = register.execute(
            "SELECT id, file_state, file_state_since, text FROM kept_answer"
        ).fetchall()
    return {str(note): (str(state), since, text) for note, state, since, text in rows}


def _ports(clock: FakeClock) -> KernelPorts:
    history = NoRecordFileRead()
    return KernelPorts(history, history, OneFolder(SHARED_FOLDER), clock, KEY)


def test_the_start_erases_a_note_past_its_days_and_a_call_erases_one_that_passes_them(
    module_files: ModuleFiles,
) -> None:
    old, recent = _arrange(module_files, 31, 29)
    clock = FakeClock(START)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, _ports(clock), feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        at_start = _notes(module_files)
        clock.advance(2 * DAY)
        response = test_client.post(
            "/field_register/get_register_erasure_preview",
            json={"coordinator": str(COORDINATOR)},
            headers=HEADERS,
        )
        after_call = _notes(module_files)

    erased = FileState.ERASED.value
    assert at_start == {
        old: (erased, to_column(START - DAY), None),
        recent: (BINNED, to_column(START - 29 * DAY), "Note binned 29 days ago"),
    }
    assert response.status_code == 200
    assert after_call == {
        old: (erased, to_column(START - DAY), None),
        recent: (erased, to_column(START + DAY), None),
    }


def test_a_core_without_the_trusted_time_starts_and_keeps_its_binned_notes(
    module_files: ModuleFiles,
) -> None:
    (old,) = _arrange(module_files, 31)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, BEFORE_SYNCHRONISATION, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        response = test_client.post(
            "/field_register/get_register_erasure_preview",
            json={"coordinator": str(COORDINATOR)},
            headers=HEADERS,
        )

    # A core that reaches no storage has no trusted time, so the bin waits and the call goes on.
    assert response.status_code == 200
    assert _notes(module_files) == {
        old: (BINNED, to_column(START - 31 * DAY), "Note binned 31 days ago"),
    }
