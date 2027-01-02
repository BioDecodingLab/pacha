"""The real photo reader against invented files: what it refuses and what it opens (UC-49 E5, E7).

The scenarios of UC-49 E5 and E7 prove that a refused photo saves nothing and that the refusal
names the file.
"""

from pathlib import Path

import pytest

from pacha.local_api.photo_files import DecodedPhotoFiles
from tests.support.media_world import jpeg, local

_WHOLE = jpeg(local(2025, 5, 16, 14, 11))


@pytest.mark.parametrize(
    ("content", "opens"),
    [
        (_WHOLE, True),
        (_WHOLE[: len(_WHOLE) // 2], False),
        (b"This is a note about the bear, not a photo.", False),
    ],
    ids=["whole", "cut short", "text named as a photo"],
)
def test_only_a_whole_image_opens(tmp_path: Path, content: bytes, *, opens: bool) -> None:
    path = tmp_path / "photo.jpg"
    path.write_bytes(content)

    assert DecodedPhotoFiles().opens_as_image(str(path)) is opens


@pytest.mark.parametrize("name", ["gone.jpg", "nul\0.jpg"], ids=["missing", "a NUL in the path"])
def test_a_path_that_names_no_file_does_not_open(tmp_path: Path, name: str) -> None:
    assert DecodedPhotoFiles().opens_as_image(str(tmp_path / name)) is False
