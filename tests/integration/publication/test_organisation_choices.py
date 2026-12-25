"""The organisation's two choices that decide which media files leave a package (D-961, D-1006).

Synchronisation and membership owns the choices in its own file, and Publication reads them
through the real, read-only view. Both are off for an organisation that no coordinator has signed
anything for.
"""

from contextlib import closing
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import OrganisationView
from tests.support.module_files import ModuleFiles
from tests.support.publication import PublicationWorld

_STATEMENTS: Final = {
    "allows_clip_sound": 'UPDATE "organisation" SET "allows_clip_sound" = ?',
    "includes_people_media": 'UPDATE "organisation" SET "includes_people_media" = ?',
}


def _set(world: PublicationWorld, column: str, value: int) -> None:
    """Set one choice in the organisation's row, as the arrival of a signed choice would."""
    path = world.files.path(Module.SYNCHRONISATION)
    with closing(open_file(path)) as connection:
        connection.execute(_STATEMENTS[column], (value,))
        connection.commit()


def test_a_new_organisation_allows_neither_the_sound_of_clips_nor_the_files_of_people(
    tmp_path: Path,
) -> None:
    with PublicationWorld.open(tmp_path / "data") as world:
        assert world.organisations.allows_clip_sound() is False
        assert world.organisations.includes_people_media() is False


@pytest.mark.parametrize(
    ("column", "expected"),
    [("allows_clip_sound", (True, False)), ("includes_people_media", (False, True))],
)
def test_each_choice_reads_its_own_column_of_the_organisation(
    tmp_path: Path, column: str, expected: tuple[bool, bool]
) -> None:
    with PublicationWorld.open(tmp_path / "data") as world:
        _set(world, column, 1)

        assert (
            world.organisations.allows_clip_sound(),
            world.organisations.includes_people_media(),
        ) == expected

        _set(world, column, 0)

        assert (
            world.organisations.allows_clip_sound(),
            world.organisations.includes_people_media(),
        ) == (False, False)


def test_a_computer_with_no_organisation_cannot_read_the_choices(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    files.create(Module.SYNCHRONISATION)
    view = OrganisationView(files.owner_file(Module.SYNCHRONISATION))

    with pytest.raises(UnknownIdentifierError):
        view.allows_clip_sound()
    with pytest.raises(UnknownIdentifierError):
        view.includes_people_media()
