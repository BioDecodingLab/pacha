"""Make Media's read-only view for the builders of the other modules and for the line of runs.

The view keeps a file of its own, since ``media_parts`` takes the start-up's parts, which hold the
lines, and a line reads the view (D-1114). No builder may import ``core.py``, which imports them
all.
"""

from pathlib import Path

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView, OwnerFile


def media_view(folder: Path) -> MediaView:
    """Make Media's read-only view over the files of Media, Annotation and the Field register.

    Args:
        folder: PACHA's data folder, which holds one file per module.

    Returns:
        The view, which looks for each medium's file in the folder of Media's store.
    """
    # Media's view reads the sequences of a batch through Annotation's view and a camera's
    # deployments through the Field register's, since only their files keep them; every view
    # opens its file read-only (D-1057). Media's view looks for each medium's file in the
    # folder that Media's store uses, so the view and the store agree on what lies here.
    batches = BatchView(OwnerFile.of(folder, Module.ANNOTATION))
    deployments = DeploymentView(OwnerFile.of(folder, Module.FIELD_REGISTER))
    media = OwnerFile.of(folder, Module.MEDIA)
    return MediaView(media, batches, deployments, local_store=folder / MEDIA_STORE_FOLDER)
