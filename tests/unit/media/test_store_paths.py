"""Tests of the path that the import chooses for a file's copy in both stores (MR9 of Media).

The cloud store and the local store share the path, and the medium's record carries it, so two
media of one path would share one file (UC-14 V1.3, D-584). Every fingerprint is invented.
"""

from pathlib import PurePosixPath
from typing import Final

import pytest

from pacha.media.store_paths import free_path
from pacha.shared_kernel.values import Fingerprint

FINGERPRINT: Final = Fingerprint("9f3a61c0" + "b" * 56)


@pytest.mark.parametrize(
    ("taken", "chosen"),
    [
        ((), "IMG_0042.JPG"),
        (("IMG_0042.JPG",), "IMG_0042-9f3a61c0.JPG"),
        (("IMG_0042.JPG", "IMG_0042-9f3a61c0.JPG"), f"IMG_0042-{FINGERPRINT}.JPG"),
        (
            ("IMG_0042.JPG", "IMG_0042-9f3a61c0.JPG", f"IMG_0042-{FINGERPRINT}.JPG"),
            f"IMG_0042-{FINGERPRINT}-{FINGERPRINT}.JPG",
        ),
    ],
    ids=["free path", "path taken", "short mark taken too", "whole fingerprint taken too"],
)
def test_a_new_file_takes_the_first_path_that_no_medium_holds(
    taken: tuple[str, ...], chosen: str
) -> None:
    folder = PurePosixPath("CAM03_R4/DCIM")

    path = free_path(
        folder / "IMG_0042.JPG", FINGERPRINT, {folder / name for name in taken}.__contains__
    )

    assert path == folder / chosen


@pytest.mark.parametrize(
    ("name", "chosen"),
    [("IMG_0042", "IMG_0042-9f3a61c0"), ("site.2.JPG", "site.2-9f3a61c0.JPG")],
    ids=["no extension", "two dots"],
)
def test_the_mark_stands_before_the_extension_alone(name: str, chosen: str) -> None:
    first = PurePosixPath("CAM03_R4") / name

    path = free_path(first, FINGERPRINT, {first}.__contains__)

    assert path == PurePosixPath("CAM03_R4") / chosen
