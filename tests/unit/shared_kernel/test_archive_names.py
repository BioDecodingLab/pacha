"""How an archive's import task names its archive, by the one rule that Media and the shell share.

Media names the archive when its import's task joins the list, and the shell's view finds the
task by the same identifier when the import's result asks for it (UC-14 V9.4). Every archive is
invented.
"""

import uuid

import pytest

from pacha.shared_kernel.dtos import ArchiveSource
from pacha.shared_kernel.records import archive_named


def test_the_same_location_and_top_folder_give_the_same_identifier() -> None:
    # The import and its result each receive the source from the screen, as two equal values.
    started = ArchiveSource(location="this computer", top_folder="/archives/2029")
    asked = ArchiveSource(location="this computer", top_folder="/archives/2029")

    assert archive_named(started) == archive_named(asked)


def test_an_archive_keeps_its_identifier_from_one_version_to_the_next() -> None:
    # The list names an archive's import by this identifier for good, so a version that derived
    # another one would find no import that an earlier version listed (MQ19 of media.md). The
    # folder's name holds «ñ», which JSON can write as it is or as an escape, and each form gives
    # another identifier.
    archive = ArchiveSource(location="this computer", top_folder="/archives/Campaña 2029")

    assert archive_named(archive) == uuid.UUID("3bf82717-6fc7-582f-aea8-088d791b2214")


@pytest.mark.parametrize(
    ("first", "second"),
    [
        pytest.param(
            ("this computer", "/archives/2029"),
            ("this computer", "/archives/2030"),
            id="another top folder",
        ),
        pytest.param(
            ("this computer", "/archives/2029"),
            ("this computer", "/backup/2029"),
            id="top folders of one name in two places",
        ),
        pytest.param(
            ("this computer", "Survey 2029"),
            ("a shared drive", "Survey 2029"),
            id="another location",
        ),
        pytest.param(("disk/", "archives"), ("disk", "/archives"), id="texts that join into one"),
    ],
)
def test_two_archives_never_share_an_identifier(
    first: tuple[str, str], second: tuple[str, str]
) -> None:
    one, other = (
        ArchiveSource(location=location, top_folder=top_folder)
        for location, top_folder in (first, second)
    )

    assert archive_named(one) != archive_named(other)
