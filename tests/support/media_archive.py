"""An invented archive of two cards at one station, which the archive import's tests share.

The archive's top folder holds a campaign folder, a locality folder and two card folders. CAM03_R4
follows the pattern «{station}_R{revision}», and ODD_7 matches nothing until the coordinator maps it
to the station. CAM03_R4's first photo comes before the deployment's revision, and ODD_7's before
its retrieval, so each card takes its own visit (D-683).
"""

import datetime as dt
import uuid
from typing import Final

from pacha.shared_kernel.dtos import (
    ArchiveConfirmation,
    ArchiveSource,
    CardVisit,
    FolderMapping,
    SurveyChoice,
)
from pacha.shared_kernel.enumerations import DeploymentState, VisitAction
from pacha.shared_kernel.identifiers import VisitId
from tests.support.media_samples import clip
from tests.support.media_world import (
    CAMERA,
    DEPLOYMENT,
    FIRST_PHOTO,
    STATION,
    MediaWorld,
    jpeg,
    local,
)

PATTERN: Final = "{station}_R{revision}"
TOP: Final = "/archive"
SOURCE: Final = ArchiveSource(location="this computer", top_folder=TOP)
FOLDERS: Final = f"{TOP}/Survey 2025/Valley"
PATTERNED: Final = f"{FOLDERS}/CAM03_R4"
MAPPED: Final = f"{FOLDERS}/ODD_7"
REVISION: Final = VisitId(uuid.UUID(int=52))
REVISED_AT: Final = dt.datetime(2025, 11, 2, 23, 0, tzinfo=dt.UTC)
BROKEN: Final = "DCIM/100MEDIA/MOV_0001.MP4"
CLIP: Final = "DCIM/100MEDIA/MOV_0002.MP4"
GPS: Final = ("DCIM/100MEDIA/IMG_0001.JPG", "DCIM/100MEDIA/IMG_0002.JPG")


def patterned_card() -> dict[str, bytes]:
    """Make CAM03_R4: two photos ten seconds apart with GPS, one two minutes later, two clips.

    Returns:
        The bytes of each file, by its path inside the card folder.
    """
    return {
        GPS[0]: jpeg(FIRST_PHOTO, gps=True),
        GPS[1]: jpeg(FIRST_PHOTO + dt.timedelta(seconds=10), gps=True),
        "DCIM/100MEDIA/IMG_0003.JPG": jpeg(FIRST_PHOTO + dt.timedelta(seconds=130)),
        BROKEN: b"this is no video",
        CLIP: clip("mp4", "mpeg4", tags={"creation_time": "2025-11-02T10:30:00.000000Z"}),
    }


def mapped_card() -> dict[str, bytes]:
    """Make ODD_7: two photos of 3 November, five seconds apart.

    Returns:
        The bytes of each file, by its path inside the card folder.
    """
    first = local(2025, 11, 3, 8, 0)
    return {
        "DCIM/100MEDIA/IMG_0101.JPG": jpeg(first),
        "DCIM/100MEDIA/IMG_0102.JPG": jpeg(first + dt.timedelta(seconds=5)),
    }


def revision_visit() -> CardVisit:
    """Make the revision of the deployment on 2 November, which took a card out.

    Returns:
        The visit.
    """
    return CardVisit(
        visit=REVISION,
        action=VisitAction.REVISION,
        moment=REVISED_AT,
        camera=CAMERA,
        deployment=DEPLOYMENT,
        deployment_state=DeploymentState.ACTIVE,
        station="CAM03",
    )


def arrange_archive(world: MediaWorld, *, add_cards: bool = True) -> dict[str, dict[str, bytes]]:
    """Save the pattern, give the station its two visits and, by default, add both card folders.

    Each call of ``jpeg`` makes other bytes, so a test that counts bytes reads the cards that
    this function returns.

    Args:
        world: The test's world.
        add_cards: Whether to add the card folders to the fake source folder.

    Returns:
        The files of each card folder, by the folder's path.
    """
    world.service.save_folder_name_pattern(world.coordinator, PATTERN)
    revision = revision_visit()
    world.reads.moments[REVISION] = revision
    world.reads.station_visits[STATION] = [revision, world.reads.visit]
    cards = {PATTERNED: patterned_card(), MAPPED: mapped_card()}
    if add_cards:
        for folder, files in cards.items():
            world.source.add_card(folder, files)
    return cards


def confirmation(**changes: object) -> ArchiveConfirmation:
    """Make what the coordinator confirms: the deployment, no survey and ODD_7 mapped.

    Args:
        **changes: Fields to set in place of the plain ones.

    Returns:
        The confirmation.
    """
    fields: dict[str, object] = {
        "source": SOURCE,
        "confirmed_deployments": frozenset({str(DEPLOYMENT)}),
        "survey_choices": (SurveyChoice(deployment=str(DEPLOYMENT), survey=None),),
        "folder_mappings": (FolderMapping(folder_name="ODD_7", station=STATION),),
        "skipped_folders": frozenset(),
    }
    fields.update(changes)
    return ArchiveConfirmation.model_validate(fields)
