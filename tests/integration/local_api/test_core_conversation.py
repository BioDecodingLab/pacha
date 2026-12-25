"""A coordinator erases a message's text through the composed core, which wires its two ports.

The core gives Annotation the adapter of its local store, which drops a text from the module's
own file, and the adapter of the backups, which checks the erasure's row (D-1057, D-957). The test
arranges an invented message in its own data folder and erases it at the address of
erase_message_text (S1 of D-1061).
"""

import uuid
from collections.abc import Iterator
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from typing import Final

from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

LAUNCH_KEY: Final = "a-launch-key-for-the-conversation-tests-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}


@contextmanager
def _local_api(folder: Path) -> Iterator[TestClient]:
    # The core composes its modules over the test's data folder, as at a launch (S9 of D-1061).
    changes = ChangeFeed()
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    with ExitStack() as stack:
        composed = stack.enter_context(CoreThread(lambda: Core.open(folder, ports, changes)))
        app = create_app(LaunchKey(LAUNCH_KEY), composed, changes)
        yield stack.enter_context(TestClient(app))


def test_a_coordinator_erases_a_text_through_the_core_and_its_row_keeps_the_mark(
    module_files: ModuleFiles,
) -> None:
    coordinator = PersonId(uuid.uuid4())
    module_files.arrange(
        Module.SYNCHRONISATION, "person", {"id": coordinator, "status": PersonStatus.ACTIVE}
    )
    module_files.arrange(
        Module.SYNCHRONISATION, "role_grant", grant_row(coordinator, Role.COORDINATOR)
    )
    [message] = module_files.arrange(
        Module.ANNOTATION,
        "message",
        {
            "text": "call 0991234567",
            "written_at": "2030-01-07T09:30:00.000000+00:00",
            "author_role": "expert",
            "erased": 0,
            "sequence": uuid.uuid4(),
            "author": uuid.uuid4(),
            "field_of_a_sequence": uuid.uuid4(),
        },
    )
    body = {"coordinator": str(coordinator), "message": message, "reason": "a phone number"}

    with _local_api(module_files.folder) as api:
        answer = api.post("/annotation/erase_message_text", json=body, headers=AUTHORIZED)
        # Media reads the moment of the erasure from Annotation's file, through its view.
        uncleaned = api.post(
            "/media/list_backups_not_cleaned",
            json={"coordinator": str(coordinator), "message": message},
            headers=AUTHORIZED,
        )

    with closing(open_file(module_files.path(Module.ANNOTATION))) as annotation:
        row = annotation.execute(
            "SELECT text, erased, author_role FROM message WHERE id = ?", (message,)
        ).fetchone()
        erasures = annotation.execute("SELECT message, reason FROM message_erasure").fetchall()
    with RecordOutbox(module_files.folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
        waiting = [record.type for record in outbox.records_for(SHARED_FOLDER)]
    assert answer.status_code == 204
    assert (uncleaned.status_code, uncleaned.json()) == (200, [])
    assert row == (None, 1, "expert")
    assert erasures == [(message, "a phone number")]
    assert waiting == ["MessageErasure"]
