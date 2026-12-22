"""The parts that the core's start gives the Desktop shell to offer and download a version of PACHA.

The shell reads the folder of releases and checks each version record through ports. The files
come from the cloud store that PACHA already reads (D-1074), and the release key's check holds
the public half that the repository names (C50 of D-1075). The parts took a file of their own
when ``core.py`` neared Pylint's limit of 1,000 lines.
"""

from contextlib import ExitStack
from pathlib import Path
from typing import Final

from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.ports import ReleaseFilesPort
from pacha.desktop_shell.release_key import packed_release_key
from pacha.desktop_shell.releases import ReleaseFolder, Releases, package_suffix_of
from pacha.shared_kernel.services import OUTBOX_FILE
from pacha.shared_kernel.views import OutboxView, OwnerFile
from pacha.shared_kernel.work import BackgroundWork

UPDATES_FOLDER: Final = "updates"
"""The folder of PACHA's data folder that holds each downloaded version, one folder per version."""

UNBUILT: Final = Version(0)
"""The version of a core that no installer started: it counts as the first and offers every release.

The window hands the installed core its version at each launch (S9 of D-1061), so only a core that
runs from the source, as the tests start it, lacks one (C24 of D-1066)."""


def releases_of(
    folder: Path, work: BackgroundWork, running: Version, files: ReleaseFilesPort
) -> Releases:
    """Make the shell's parts for the data folder.

    Args:
        folder: PACHA's data folder, which holds the outbox's file and the downloaded versions.
        work: The shell's side of the kernel's background work, which the download reports through.
        running: The version of PACHA that runs, which the window handed the core at its launch.
        files: The folder of releases.

    Returns:
        The parts, with the folder's reader and the release key's check.
    """
    key = packed_release_key()
    cloud = ReleaseFolder(
        files,
        key,
        work,
        folder / UPDATES_FOLDER,
        running,
        package_suffix=package_suffix_of(),
    )
    # Synchronisation and membership owns the outbox, which keeps a file of its own (S2 of D-1061).
    outbox = OutboxView(OwnerFile(folder / OUTBOX_FILE))
    return Releases(cloud, key, outbox, running, cloud.downloads)


def releases_while(
    closing: ExitStack,
    folder: Path,
    work: BackgroundWork,
    running: Version,
    files: ReleaseFilesPort,
) -> Releases:
    """Make the shell's parts, whose copies stop and report when ``closing`` closes.

    The report writes the shell's file, so the copies end before the files close (D-577, D-1059).

    Args:
        closing: What closes the core's files; the copies stop first, as its callbacks run in the
            reverse order of their entry.
        folder: PACHA's data folder.
        work: The shell's side of the kernel's background work.
        running: The version of PACHA that runs.
        files: The folder of releases.

    Returns:
        The parts of ``releases_of``.
    """
    parts = releases_of(folder, work, running, files)
    closing.callback(parts.downloads.close)
    return parts
