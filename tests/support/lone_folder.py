"""A folder «shared» that Google Drive shares alone, played by a link on a network drive.

The agents hold no account of Google (choice 6 of the test strategy), so a link stands for the
storage: it opens the founder's folder under an identifier that no computer chose. Only the three
answers of the storage are played, so PACHA's own search reads them.
"""

from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.adapters.folder_lookup import ListedFolder
from pacha.synchronisation.adapters.network_drives import (
    NETWORK_DRIVES_VARIABLE,
    SystemNetworkDrives,
    store_path,
)
from pacha.synchronisation.adapters.web_accounts import WebAccounts
from pacha.synchronisation.domain import SHARED_FOLDER

LONE_FOLDER: Final = "1AbC-invented"
"""The invented identifier under which the storage gives the lone folder."""


def drives_with_a_lone_folder(
    shared: Path, mount: Path, monkeypatch: pytest.MonkeyPatch
) -> SystemNetworkDrives:
    """Let a computer reach a shared folder by its identifier alone.

    Args:
        shared: The founder's folder «shared».
        mount: A new folder of the test, which this function creates and the link lies in.
        monkeypatch: Plays the storage's answers, and takes them back after the test.

    Returns:
        The network drives of the computer, whose one drive is ``mount``.
    """
    mount.mkdir()
    (mount / LONE_FOLDER).symlink_to(shared, target_is_directory=True)
    lone = ListedFolder(
        SHARED_FOLDER, store_path(mount / LONE_FOLDER), held_by="celia", shared_by="Celia Ibarra"
    )
    played = {
        "storages_of": lambda *_: [StorageKind.GOOGLE_DRIVE],
        "shared_folders": lambda *_: [lone],
        "places_for": lambda *_: [],
    }
    for question, answer in played.items():
        monkeypatch.setattr(WebAccounts, question, answer)
    return SystemNetworkDrives({NETWORK_DRIVES_VARIABLE: str(mount)})
