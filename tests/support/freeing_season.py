"""A season of media that a coordinator frees, whole in the cloud store and backed up (UC-41).

The rows are clones of the first imported card's rows, each with a path, a fingerprint and a
content of its own, since the fake store and the fake cloud store key a file by its path and its
medium. The files that carry GPS lie, as the original, in the coordinators' folder, and any other
file in the shared folder (D-881).
"""

# pylint: disable=duplicate-code  # The rows clone those of arrange_season, with a path and a fingerprint each.

import hashlib
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Final, cast

import peewee

from pacha.media.tables import CardMediumRow, CardRow, MediaRow, VerifiedCopyRow
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import DeploymentId, MediaId
from tests.support.restores import RestoreScene

_CHUNK: Final = 1_000
"""How many rows one statement writes, under SQLite's cap on the parameters of a statement."""


@dataclass(frozen=True)
class FreedSeason:
    """The media of one deployment that a test arranged for freeing.

    Attributes:
        deployment: The deployment.
        media: Each medium with the folder of the cloud store that holds its copy.
        contents: The bytes of each medium's file.
    """

    deployment: DeploymentId
    media: Mapping[MediaId, FolderKind]
    contents: Mapping[MediaId, bytes]


# pylint: disable-next=too-many-locals  # One local per column list that the cloned rows share.
def arrange_season_to_free(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per fact.
    scene: RestoreScene,
    *,
    label: str,
    files: int,
    size: int,
    with_gps: int,
    backed_up: bool = True,
) -> FreedSeason:
    """Arrange the files of a new deployment, on this computer, backed up and whole in the cloud.

    The scene must have backed its card up, so a place exists that verifies each file.

    Args:
        scene: The imported, backed-up card whose rows the new rows clone.
        label: The label of the new card, such as RIO03_R1.
        files: How many files the deployment holds.
        size: Each file's size in bytes, as its row records it.
        with_gps: How many of the files, the first ones, carry GPS coordinates.
        backed_up: Whether a verified copy of each file lies on the scene's place.

    Returns:
        The season.
    """
    world = scene.world
    place = scene.place
    assert place is not None, "back the card up first, so a place verifies each file"
    deployment = DeploymentId(uuid.uuid4())
    card = str(uuid.uuid4())
    now = to_column(world.ports.clock.now())
    identifiers = [MediaId(uuid.uuid4()) for _ in range(files)]
    contents = {medium: f"{label}:{medium}".encode() for medium in identifiers}
    folders = {
        medium: FolderKind.COORDINATORS_FOLDER if number < with_gps else FolderKind.SHARED_FOLDER
        for number, medium in enumerate(identifiers)
    }
    with world.own.bound():
        card_row, medium_row, media_row = (
            _first_row(model) for model in (CardRow, CardMediumRow, MediaRow)
        )
    with world.own.transaction():
        card_row.update(id=card, label=label, deployment=str(deployment), backed_up=backed_up)
        # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's insert as a function.
        CardRow.insert(card_row).execute()
        for start in range(0, files, _CHUNK):
            chunk = list(enumerate(identifiers[start : start + _CHUNK], start=start))
            # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's insert as a function.
            MediaRow.insert_many(
                [
                    {
                        **media_row,
                        "id": str(medium),
                        "size_bytes": size,
                        "fingerprint": hashlib.sha256(contents[medium]).hexdigest(),
                    }
                    for _, medium in chunk
                ]
            ).execute()
            # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's insert as a function.
            CardMediumRow.insert_many(
                [
                    {
                        **medium_row,
                        "id": str(medium),
                        "card": card,
                        "deployment": str(deployment),
                        "carries_gps": number < with_gps,
                        "shared_copy_fingerprint": None,
                        "file_name": f"{label}_{number:05}.JPG",
                        "store_path": f"{label}/{number:05}.JPG",
                    }
                    for number, medium in chunk
                ]
            ).execute()
            if not backed_up:
                continue
            # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's insert as a function.
            VerifiedCopyRow.insert_many(
                [
                    {
                        "id": str(uuid.uuid4()),
                        "verified_at": now,
                        "counts_as_verified": True,
                        "media": str(medium),
                        "backup_place": str(place),
                    }
                    for _, medium in chunk
                ]
            ).execute()
    for number, medium in enumerate(identifiers):
        world.store.copies[PurePosixPath(f"{label}/{number:05}.JPG")] = contents[medium]
        world.cloud.restored[medium, folders[medium]] = contents[medium]
    return FreedSeason(deployment, folders, contents)


def _first_row(model: type[peewee.Model]) -> dict[str, object]:
    """Read a table's first row as its columns, to clone it."""
    # Peewee's stubs type a query of dictionaries as a query of rows.
    row: Mapping[str, object] = cast("Mapping[str, object]", model.select().dicts().get())
    return dict(row)
