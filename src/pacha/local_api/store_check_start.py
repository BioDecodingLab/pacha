"""The start of the check of the cloud store after an exchange (UC-10 E20.1).

The core's clock runs an exchange every five minutes, and a coordinator's computer then checks
the media files of the cloud store against the fingerprints that each import recorded. The check
lives in Media (``pacha.media.store_check``); this module only composes its start, which Media's
composition in ``media_parts.py`` adds to the starts that follow each completed exchange. The
start took a file of its own when ``core.py`` neared Pylint's limit of 1,000 lines.
"""

from collections.abc import Callable
from typing import Protocol

from pacha.media.adapters import ADAPTERS as MEDIA_ADAPTERS
from pacha.media.ports import MediaPorts
from pacha.media.store_check import StoreCheck, is_coordinator
from pacha.media.store_ports import FindingNotices, StoreListing
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.work import WorkApart


class StoreReach(Protocol):
    """Fixes which folders of the cloud store this computer reaches, and lists them.

    Design source: C12 of D-1066 (a protocol for every outside service).
    """

    def listing_now(self) -> StoreListing:
        """Fix the folders that this computer reaches now, and give the listing over them.

        Returns:
            The listing and the deletion of files over the folders of this call.

        Raises:
            ConnectionError: Before a sign-in, when no store answers.
        """


def store_check_start(
    own: OwnRows,
    ports: MediaPorts,
    cloud: StoreReach,
    apart: WorkApart,
    notices: FindingNotices | None,
) -> Callable[[], bool]:
    """Make the start that the core calls after each exchange that completed.

    The start asks for the person's role first, so a member's computer reads no folder for a
    check that it never runs. A coordinator's computer then reads which folders it reaches on the
    core's thread, because that read uses Synchronisation's file, and lets the check list the
    store on a thread apart. Before a sign-in no store answers, so the start does nothing and the
    next exchange tries again.

    Args:
        own: Media's own file.
        ports: Media's ports.
        cloud: The cloud store that follows the sign-in.
        apart: Runs long work on a thread of its own (D-1059).
        notices: The Desktop shell's notices, which tell the coordinator what the check found
            (UC-10 E20.1, E24.1); None where no shell runs.

    Returns:
        The start, which gives True when a check started.
    """

    def start() -> bool:
        if not is_coordinator(ports):
            return False
        try:
            listing = cloud.listing_now()
        except ConnectionError:
            return False
        check = StoreCheck(own, ports, listing, MEDIA_ADAPTERS.in_store(own), notices)
        return check.start(apart)

    return start
