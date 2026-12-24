"""The local API that service tests share, and the roles that the queries of Models meet.

Each test opens the core over its own data folder, as a launch does, and the roles come from
Synchronisation's file, as in a running PACHA. Every person and number here is invented (D-1082).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.bus import ArrivedRecords
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import OneFolder
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import FakeClock
from tests.support.models import COORDINATOR, EXPERT, PRACTITIONER
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

ORGANISATION: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f60f0b0"
ANNOTATOR: Final = PersonId(uuid.UUID(int=35))


@contextmanager
def local_api(
    folder: Path, launch_key: str, arrived: ArrivedRecords | None = None
) -> Iterator[TestClient]:
    """Open the core over the test's data folder and serve the local API of its launch.

    Args:
        folder: The data folder that the test arranged.
        launch_key: The key that the window would hold, which every request must carry (S9 of
            D-1061).
        arrived: The arrived records from which the test's scene derived its rows, so that the
            core keeps those rows; None for a folder whose rows no record gave.

    Yields:
        A client of the app, which answers inside this process.
    """
    # The core composes its modules over the test's data folder, as at a launch (S9 of D-1061).
    changes = ChangeFeed()
    nothing_to_read = NoRecordFileRead()
    ports = KernelPorts(
        nothing_to_read if arrived is None else arrived,
        nothing_to_read,
        OneFolder(SHARED_FOLDER),
        FakeClock(),
        KEY,
    )
    with (
        CoreThread(lambda: Core.open(folder, ports, changes)) as core,
        TestClient(create_app(LaunchKey(launch_key), core, changes)) as api,
    ):
        yield api


def grant_the_four_roles(files: ModuleFiles) -> ModuleFiles:
    """Arrange the organisation and one person for each role that the queries of Models meet.

    The persons are PRACTITIONER, EXPERT, ANNOTATOR and COORDINATOR, and each holds the role of
    its name.

    Args:
        files: The test's module files, which the core opens afterwards.

    Returns:
        The same module files, so a fixture may return the call.
    """
    files.arrange(Module.SYNCHRONISATION, "organisation", {"id": ORGANISATION})
    for person, role in (
        (PRACTITIONER, Role.ML_PRACTITIONER),
        (EXPERT, Role.EXPERT),
        (ANNOTATOR, Role.ANNOTATOR),
        (COORDINATOR, Role.COORDINATOR),
    ):
        files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(person, role))
    return files
