"""Contract test for the network drives, on the fake and on the reading of this computer (D-812).

The unit tests give each system's reading with set answers. This test runs the real reading of
the system that runs it, so that a change in Linux's list of mounts, in macOS's «mount» or in
Windows' shell fails here first. What it checks holds for every computer: each drive is an
absolute path, named once.
"""

from pathlib import PurePosixPath

import pytest

from pacha.synchronisation.adapters.network_drives import (
    NETWORK_DRIVES_VARIABLE,
    SystemNetworkDrives,
)
from pacha.synchronisation.ports import NetworkDrives
from tests.support.network_drive import FakeNetworkDrives


@pytest.fixture(params=["fake", "system"])
def network_drives(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> NetworkDrives:
    if request.param == "fake":
        return FakeNetworkDrives([PurePosixPath("/mnt/office"), PurePosixPath("/mnt/lab")])
    monkeypatch.delenv(NETWORK_DRIVES_VARIABLE, raising=False)
    return SystemNetworkDrives()


def test_each_drive_is_an_absolute_path_named_once(network_drives: NetworkDrives) -> None:
    drives = network_drives.drives()

    assert all(drive.is_absolute() for drive in drives)
    assert len(set(drives)) == len(drives)
