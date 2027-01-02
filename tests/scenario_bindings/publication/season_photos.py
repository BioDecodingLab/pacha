"""Two photos of the export's season that an annotator answers and that a package may carry.

UC-11 V5 and UC-02 V8 follow the same photos through three modules: Media imports their card,
Annotation keeps the answers and the marks «not public», and Publication writes the packages. The
card comes from the season's open station, so a package of the season's survey reaches the photos.
"""

import csv
import io
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.media.domain import Card
from pacha.publication.destination import LOCKED_SUFFIX, key_for, read_locked
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import CaptureMethod, MediaContent, MediaKind, TrackOrigin
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import CardId, MediaId, ModelId, SequenceId
from pacha.shared_kernel.values import Interval
from tests.scenario_bindings.publication.uc_11_world import ExportWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import AnswerScene
from tests.support.export_scope import EAST, PERSON_TRACK, update
from tests.support.marks import proposal_mark
from tests.support.media_samples import photo
from tests.support.media_world import burst, deployment_view, local
from tests.support.publication_season import END, START, moment

_CARD: Final = "/cards/ST04_R1"


@dataclass(frozen=True)
class SeasonPhotos:
    """The two photos of one sequence.

    Attributes:
        card: The card that Media imported them from.
        sequence: Their sequence.
        media: The two photos.
    """

    card: CardId
    sequence: SequenceId
    media: tuple[MediaId, MediaId]


def import_photos(world: ExportWorld) -> SeasonPhotos:
    """Import a card of the season's open station, whose two photos make one sequence.

    Args:
        world: The world of the export.

    Returns:
        The photos.
    """
    reads = world.media.reads
    reads.visit = reads.visit.model_copy(update={"deployment": EAST, "moment": END})
    reads.deployment = deployment_view(Interval(START, END))
    world.media.source.add_card(_CARD, burst(local(2025, 3, 20, 9, 0), [4]))
    world.media.import_card(_CARD)
    card = Card.id_of(_CARD)
    rows = [row for row in world.media.card_media() if row.card == str(card)]
    first, second = (MediaId(uuid.UUID(row.id)) for row in rows)
    (sequence,) = {row.sequence for row in rows}
    return SeasonPhotos(card, SequenceId(uuid.UUID(sequence)), (first, second))


def take_photos(world: ExportWorld, photos: SeasonPhotos) -> AnswerScene:
    """Cut a batch that holds the sequence of the photos, and let an annotator take it.

    Args:
        world: The world of the export.
        photos: The photos.

    Returns:
        Her scene, whose one track has a box on each photo.
    """
    annotation = world.annotation
    # The founding gives the organisation its fixed fields and its rule, which then rules alone.
    with annotation.own.transaction() as connection:
        connection.execute("UPDATE consensus_rule SET organisation_ruled = NULL")
    annotation.arrive(founding_record(annotation.clock))
    scene = AnswerScene.take(annotation, held=(photos.sequence,), media=photos.media)
    annotation.media.orders[photos.sequence] = photos.media
    return scene


def detect_person(scene: AnswerScene) -> None:
    """Let the detector propose the scene's track as a person, which marks its photos (D-966).

    Args:
        scene: The annotator's scene.
    """
    world = scene.world
    with world.own.transaction() as connection:
        connection.execute("UPDATE track SET origin = ?", (TrackOrigin.DETECTED.value,))
    scene.propose(scene.person, 0.9, ModelId(uuid.uuid4()))
    world.arrive(*(proposal_mark(world, medium, scene.holder) for medium in scene.media))


def land(scene: AnswerScene) -> None:
    """Land every record that Annotation wrote and that has not arrived yet, in order.

    Args:
        scene: The annotator's scene.
    """
    arrived = {item.record.identifier for item in scene.world.history.arrivals.values()}
    written = [record for batch in scene.world.outbox.appended for record in batch]
    scene.world.arrive(*(each for each in written if each.identifier not in arrived))


def arrange_still(
    world: ExportWorld, medium: uuid.UUID, sequence: uuid.UUID, file_name: str, taken_at: datetime
) -> None:
    """Add a photo of the season's first deployment, whose file PACHA still keeps.

    Args:
        world: The world of the export.
        medium: The identifier of the photo.
        sequence: The sequence that holds the photo.
        file_name: The name of its file.
        taken_at: When the camera took it.
    """
    world.files.arrange(
        Module.MEDIA, "media", {"id": medium, "kind": "still", "file_state": "available"}
    )
    world.files.arrange(
        Module.MEDIA,
        "card_medium",
        {
            "id": medium,
            "file_name": file_name,
            "capture_method": CaptureMethod.ACTIVITY_DETECTION,
            "timestamp": taken_at,
            "camera_timestamp": taken_at,
            "deployment": world.season.east,
            "sequence": sequence,
            "store_path": f"cards/{file_name}",
        },
    )


def show_people(world: ExportWorld, count: int) -> None:
    """Let some media of the season show people, each with a mark «not public».

    The season holds one medium of the person track, so the function adds the others.

    Args:
        world: The world of the export.
        count: How many media show people in all.
    """
    season = world.season
    for number in range(count - 1):
        medium = uuid.UUID(int=500_000 + number)
        taken_at = moment(12, 10 + number % 40)
        arrange_still(world, medium, season.person, f"PERSON_{number:04d}.JPG", taken_at)
        world.files.arrange(
            Module.ANNOTATION,
            "bounding_box",
            {"medium": medium, "track": PERSON_TRACK, "observation": uuid.uuid4()},
        )
        world.files.arrange(
            Module.ANNOTATION, "not_public_mark", {"medium": medium, "lifted": False}
        )


def write_package(world: ExportWorld, name: str, **changes: object) -> Path:
    """Export the survey with its media files, into a destination of its own.

    Args:
        world: The world of the export.
        name: The name of the destination's folder.
        **changes: The fields of the request that the scenario is about.

    Returns:
        The package's folder.
    """
    _bring_files(world)
    request = _request(world, name, **changes)
    world.publication.service.export_package(world.coordinator, request)
    (package,) = Path(request.destination).iterdir()
    return package


def _request(world: ExportWorld, name: str, **changes: object) -> ExportRequest:
    destination = str(world.files.folder / "packages" / name)
    return world.asked(media_content=MediaContent.FILES, destination=destination, **changes)


def _bring_files(world: ExportWorld) -> None:
    # The export copies real files, so each medium of the scope has one on this computer. The
    # season's one clip has the name of a photo, so the steps make it a photo.
    (clip,) = world.season.media[world.season.genus]
    update(world.files, Module.MEDIA, "media", clip, kind=MediaKind.STILL)
    store = world.files.folder / MEDIA_STORE_FOLDER
    for row in world.media.card_media():
        path = store / row.store_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(photo("JPEG"))


def files_in(package: Path, password: str | None = None) -> dict[MediaId, bool]:
    """Read which media a package names, and whether it carries the file of each.

    Args:
        package: The package's folder.
        password: The password that locks the package, or None for an open one.

    Returns:
        Each medium of the package's table, with whether the package holds its file.
    """
    suffix = "" if password is None else LOCKED_SUFFIX
    table = package / f"media.csv{suffix}"
    content = (
        table.read_bytes() if password is None else read_locked(table, key_for(table, password))
    )
    rows = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    return {
        MediaId(uuid.UUID(row["mediaID"])): (package / f"{row['filePath']}{suffix}").is_file()
        for row in rows
    }


__all__ = [
    "SeasonPhotos",
    "detect_person",
    "files_in",
    "import_photos",
    "land",
    "show_people",
    "take_photos",
    "write_package",
]
