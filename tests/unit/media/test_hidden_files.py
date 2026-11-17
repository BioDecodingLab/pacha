"""Unit tests of the rule that leaves out of a card the files that no camera writes."""

import stat

import pytest

from pacha.media.adapters import is_hidden


@pytest.mark.parametrize(
    ("name", "attributes", "hidden"),
    [
        ("IMG_0001.JPG", 0, False),
        ("DCIM", stat.FILE_ATTRIBUTE_DIRECTORY, False),
        ("IMG_0001.JPG", stat.FILE_ATTRIBUTE_ARCHIVE | stat.FILE_ATTRIBUTE_READONLY, False),
        ("._IMG_0001.JPG", 0, True),
        (".Trashes", stat.FILE_ATTRIBUTE_DIRECTORY, True),
        ("Thumbs.db", stat.FILE_ATTRIBUTE_HIDDEN, True),
        ("System Volume Information", stat.FILE_ATTRIBUTE_SYSTEM, True),
    ],
)
def test_a_name_with_a_dot_first_or_a_hidden_or_system_mark_is_hidden(
    name: str, attributes: int, *, hidden: bool
) -> None:
    assert is_hidden(name, attributes) is hidden
