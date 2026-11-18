"""The fixtures that the integration tests of Synchronisation and membership share."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon


@pytest.fixture(scope="module")
def rclone_control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the cloud store's tests need rclone on the PATH (D-263)"
    folder = tmp_path_factory.mktemp("rclone")
    with RcloneDaemon(Path(binary), folder / "rclone.conf") as control:
        yield control
