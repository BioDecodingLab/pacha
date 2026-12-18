"""Tests of the counts that Media's view gives the Field register for a deployment's media.

Each test arranges Media's rows with ModuleFiles, then reads them through the view, which opens
Media's file read-only (D-1038, D-1057). The counts serve the warning before a deletion and the
check of a period without work (UC-13 E3, E12).
"""

import datetime as dt
import itertools
import uuid
from typing import Final

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.enumerations import FileState, MediaKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import DeploymentId, MediaId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView
from tests.support.module_files import ModuleFiles

DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600104"))
OTHER_DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600105"))
_NUMBERS = itertools.count(1)


def _day(day: int, hour: int = 12) -> dt.datetime:
    return dt.datetime(2029, 3, day, hour, 0, tzinfo=dt.UTC)


def _arrange(
    files: ModuleFiles,
    deployment: DeploymentId,
    taken: dt.datetime,
    kind: MediaKind = MediaKind.STILL,
    state: FileState = FileState.AVAILABLE,
) -> None:
    """Record one medium of a deployment in Media's file, taken at the time given."""
    medium = MediaId(uuid.UUID(int=next(_NUMBERS)))
    files.arrange(Module.MEDIA, "media", {"id": str(medium), "kind": kind, "file_state": state})
    files.arrange(
        Module.MEDIA,
        "card_medium",
        {"id": str(medium), "deployment": str(deployment), "timestamp": taken},
    )


def _view(files: ModuleFiles) -> MediaView:
    batches = BatchView(files.owner_file(Module.ANNOTATION))
    deployments = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
    store = files.folder / MEDIA_STORE_FOLDER
    return MediaView(files.owner_file(Module.MEDIA), batches, deployments, local_store=store)


def test_a_deployment_counts_its_photos_and_its_videos_apart_from_another_deployment_s(
    module_files: ModuleFiles,
) -> None:
    for taken in (_day(1), _day(2), _day(3)):
        _arrange(module_files, DEPLOYMENT, taken)
    _arrange(module_files, DEPLOYMENT, _day(4), MediaKind.CLIP)
    _arrange(module_files, OTHER_DEPLOYMENT, _day(1), MediaKind.CLIP)
    view = _view(module_files)

    counts = (
        view.media_count(DEPLOYMENT),
        view.photo_count(DEPLOYMENT),
        view.video_count(DEPLOYMENT),
    )

    assert counts == (4, 3, 1)


def test_a_medium_in_the_recycle_bin_or_erased_still_counts_for_its_deployment(
    module_files: ModuleFiles,
) -> None:
    _arrange(module_files, DEPLOYMENT, _day(1), state=FileState.IN_THE_RECYCLE_BIN)
    _arrange(module_files, DEPLOYMENT, _day(2), state=FileState.ERASED)

    assert _view(module_files).photo_count(DEPLOYMENT) == 2


def test_a_deployment_without_media_counts_zero(module_files: ModuleFiles) -> None:
    _arrange(module_files, OTHER_DEPLOYMENT, _day(1))
    view = _view(module_files)

    counts = (
        view.media_count(DEPLOYMENT),
        view.photo_count(DEPLOYMENT),
        view.video_count(DEPLOYMENT),
    )

    assert counts == (0, 0, 0)


def test_a_period_counts_the_media_from_its_start_up_to_its_end_and_leaves_the_end_out(
    module_files: ModuleFiles,
) -> None:
    # A photo at the start counts; a video at the end belongs to the next period.
    _arrange(module_files, DEPLOYMENT, _day(5, 0))
    _arrange(module_files, DEPLOYMENT, _day(5, 12))
    _arrange(module_files, DEPLOYMENT, _day(6), MediaKind.CLIP)
    _arrange(module_files, DEPLOYMENT, _day(7, 0), MediaKind.CLIP)
    _arrange(module_files, DEPLOYMENT, _day(4, 23))
    _arrange(module_files, OTHER_DEPLOYMENT, _day(6))
    view = _view(module_files)
    period = Interval(_day(5, 0), _day(7, 0))

    counts = (
        view.media_count_in(DEPLOYMENT, period),
        view.photo_count_in(DEPLOYMENT, period),
        view.video_count_in(DEPLOYMENT, period),
    )

    assert counts == (3, 2, 1)


def test_a_period_without_an_end_counts_every_medium_from_its_start(
    module_files: ModuleFiles,
) -> None:
    _arrange(module_files, DEPLOYMENT, _day(4))
    _arrange(module_files, DEPLOYMENT, _day(8))
    _arrange(module_files, DEPLOYMENT, _day(20), MediaKind.CLIP)

    assert _view(module_files).media_count_in(DEPLOYMENT, Interval(_day(5), None)) == 2
