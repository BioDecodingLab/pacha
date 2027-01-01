"""Integration test of CardFolder on the organisation's real cards, kept out of the repository.

The test reads the folder that PACHA_PRIVATE_DATA names and skips without it, so it runs only in
the nightly run on the node (D-1107, D-1119). It checks that every photo and clip of each real
card has its kind and a readable time, that a clip ends after it starts, and that no file is
marked unreadable.
"""

import os
from pathlib import Path

import pytest

from pacha.media.adapters import CardFolder
from pacha.media.readers import PHOTO_READERS
from pacha.shared_kernel.enumerations import MediaKind
from tests.conftest import PRIVATE_DATA

pytestmark = pytest.mark.private_data

_CLIP_EXTENSIONS = frozenset({".mp4", ".avi", ".mov"})


def _card_folders() -> list[Path]:
    root = Path(os.environ.get(PRIVATE_DATA, "/nonexistent"))
    media = (path for path in root.rglob("*") if path.suffix.lower() in _CLIP_EXTENSIONS)
    photos = (path for path in root.rglob("*") if path.suffix.lower() in PHOTO_READERS)
    return sorted({path.parent for path in (*media, *photos)})


def test_every_photo_and_clip_of_the_real_cards_shows_its_time_and_kind() -> None:
    folders = _card_folders()
    assert folders, f"{PRIVATE_DATA} holds no card folder"

    for folder in folders:
        for file in CardFolder().files(str(folder)).files:
            suffix = Path(file.file_name).suffix.lower()
            if suffix not in PHOTO_READERS and suffix not in _CLIP_EXTENSIONS:
                continue
            kind = MediaKind.STILL if suffix in PHOTO_READERS else MediaKind.CLIP
            assert (file.reading.kind, file.reading.unreadable) == (kind, None), file.file
            assert file.time is not None, file.file
            # A clip ends after it starts, since its length comes from its own index (D-260).
            assert kind is MediaKind.STILL or (file.end or file.time) > file.time, file.file
