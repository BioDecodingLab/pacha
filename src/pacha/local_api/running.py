"""The core that ``serve`` starts: its cloud store, its clock, its key and its folder rule.

The parts follow what this computer knows at each call, because a founding and a sign-up happen
while the core runs (UC-46 main.1, UC-44 main.1). The following parts make that composition:

- One ``SignedInStore`` serves the founding, the exchange and every later part (D-263, D-583).
- ``NamedFolderStore`` hands that store to the exchange and to Media by the names of the
  organisation's folders, which every computer shares (D-581).
- One ``StoreClock`` asks the three time servers and keeps the computer's error (D-371).
- This computer's key comes from the secure store before each act (D-580, D-885).
- The folder of releases lies in the organisation's shared folder, read through the same store
  (D-1074).
- The folder rule files each record into the organisation's folders once this computer keeps
  their folder, keeps the coordinators' records out of the shared folder (D-354), and files each
  answer to a restricted field into the folder that the field's readers admit (D-955).
"""

import functools
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from pacha.desktop_shell.changes import ListChanges
from pacha.desktop_shell.domain import Version
from pacha.local_api.core import (
    Core,
    KernelPorts,
    PartsOf,
    SignedInParts,
    folder_rule_of,
)
from pacha.local_api.key_in_force import NO_COMPUTER_KEY
from pacha.local_api.no_record_file_read import OrganisationFolderUnknownError
from pacha.local_api.outside import OutsideServices
from pacha.local_api.release_files import StoreReleaseFiles
from pacha.local_api.shell_releases import UNBUILT
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import FieldView, OwnerFile, PeopleView
from pacha.synchronisation.adapters import ADAPTERS
from pacha.synchronisation.adapters.clock import (
    KeptClockError,
    KeptEpisodeStart,
    MonotonicStopwatch,
    StoreClock,
    SystemClock,
    TimeSources,
)
from pacha.synchronisation.adapters.first_download import FirstDownload, RclonePace
from pacha.synchronisation.adapters.named_folder_store import NamedFolderStore
from pacha.synchronisation.adapters.notaries import NotaryList, Rfc3161StampChecker
from pacha.synchronisation.adapters.organisation_folder import (
    KeptOrganisationFolder,
    kept_paths_in,
)
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStorageProvider
from pacha.synchronisation.adapters.shared_folder_search import SharedFolderSearch
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.adapters.web_accounts import ANSWER_SECONDS, WebAccounts, api_of
from pacha.synchronisation.asked_ahead import AnswersAtHand, HandedTime
from pacha.synchronisation.clock_rule import CheckedClockError, ClockEpisodes
from pacha.synchronisation.exchange_sources import (
    ORGANISATION_FOLDERS,
    ExchangeServices,
    NoExtraKeys,
    ThisComputersKey,
)
from pacha.synchronisation.ports import NetworkDrives, OrganisationFolderStore
from pacha.synchronisation.restricted_fields import AnswerFolderRule, FieldReadersSource
from pacha.synchronisation.role_folders import RoleFolders


class KeptFolderRule:
    """Files each record into the folders of the organisation whose folder this computer keeps.

    The rule reads the kept folder at each record, since a founding or a sign-up keeps it while
    the core runs.
    """

    def __init__(self, kept: OrganisationFolderStore, fields: FieldReadersSource) -> None:
        """Read the organisation's folder from the module's file.

        Args:
            kept: The kept paths of the organisation's folders, which tell whether this computer
                founded or joined.
            fields: The readers of each field, which Annotation's ``FieldView`` gives.
        """
        self._kept = kept
        self._fields = fields

    def folders(self) -> Mapping[FolderKind, SharedFolder] | None:
        """Name the organisation's folders by kind.

        Returns:
            The shared, the coordinators' and the third folder, or None before this computer
            founded or joined an organisation.
        """
        return None if self._kept.last() is None else ORGANISATION_FOLDERS

    def folder_of(self, record: Record) -> SharedFolder:
        """Name the folder of an answer or a message by its field's readers, and of others by type.

        ``AnswerFolderRule`` files the answers, the messages and the decisions on late acts
        (D-955), and hands every other record to the rule of ``folder_rule_of`` (D-354).

        Args:
            record: The record to file.

        Returns:
            The folder that the field's readers admit for an answer or a message, and the folder
            that a decision on late acts names. For any other record, the coordinators' folder for
            a type that only coordinators read and the shared folder otherwise.

        Raises:
            OrganisationFolderUnknownError: Before this computer founded or joined.
        """
        folders = self.folders()
        if folders is None:
            message = f"record {record.identifier} has no folder before an organisation exists"
            raise OrganisationFolderUnknownError(message)
        return AnswerFolderRule(folders, self._fields, folder_rule_of(folders)).folder_of(record)


def _short_wait(control: RcloneControl | None) -> RcloneControl | None:
    """Give a control that gives up on a silent storage long before an exchange would.

    A person waits before her screen while PACHA looks for the folders shared with her (UC-44 E4).
    The window also waits while the access check asks who can open each folder, which it does after
    an exchange that lost the connection halfway too (UC-10 E2, E10).
    """
    return None if control is None else control.giving_up_after(ANSWER_SECONDS)


@dataclass(frozen=True, slots=True)
class _Timekeeping:
    """The parts that read and keep the one trusted time of the core (D-371).

    Attributes:
        clock: Gives every act its time.
        at_hand: What was asked ahead of the exchange that runs.
        check: Checks the time by the answers at hand.
        error: Checks the time in the same way, and gives the error of the computer's clock.
    """

    clock: StoreClock
    at_hand: AnswersAtHand
    check: HandedTime
    error: CheckedClockError


def _timekeeping(own: OwnFile, sources: TimeSources, stopwatch: MonotonicStopwatch) -> _Timekeeping:
    # Every check keeps its error through the episodes of a clock that is off, so one ClockOff
    # notice covers one episode (D-602, UC-10 E19.2).
    errors = ClockEpisodes(KeptClockError(own), KeptEpisodeStart(own))
    clock = StoreClock(sources, stopwatch, SystemClock(), errors)
    # The exchange and the witness of files check the time through the answers at hand, so neither
    # waits for a source on the core's thread (D-371).
    at_hand = AnswersAtHand()
    check = HandedTime(clock, at_hand)
    return _Timekeeping(clock, at_hand, check, CheckedClockError(check, errors))


def _shared_folder_search(
    control: RcloneControl | None, drives: NetworkDrives
) -> SharedFolderSearch:
    """Give the search for the folders that a web storage shares with a person."""
    return SharedFolderSearch(SignedInStore(control, drives), WebAccounts(control))


def running_parts(outside: OutsideServices, control: RcloneControl | None, folder: Path) -> PartsOf:
    """Give the maker of the running core's parts over Synchronisation and membership's file.

    Args:
        outside: The services outside PACHA.
        control: The control of the rclone that runs with the core, or None when PACHA has none.
        folder: PACHA's data folder, whose Annotation file gives the readers of each field.

    Returns:
        The maker, which the core calls once that file is open.
    """
    short_wait = _short_wait(control)

    def parts_of(own: OwnFile) -> SignedInParts:
        kept = KeptOrganisationFolder(own)
        secrets = ADAPTERS.secret_store()
        # One stopwatch carries the checked time and the notaries' pause, so both count the
        # same seconds (D-371).
        stopwatch = MonotonicStopwatch()
        timekeeping = _timekeeping(own, outside.time, stopwatch)
        store = SignedInStore(control, outside.drives)
        # The core hands the storage adapter the kept folder at every start, so a person keeps
        # her session after a restart without a new sign-in (D-361).
        storage = RcloneStorageProvider(
            store,
            (),
            organisation=kept.last(),
            drives=outside.drives,
            kept=kept,
            web=WebAccounts(control),
            search=_shared_folder_search(short_wait, outside.drives),
            accesses_at=SignedInStore(short_wait, outside.drives, api_of=api_of).accesses_at,
            first_download=FirstDownload(store, RclonePace(control), stopwatch),
        )
        # The folder rule reads each field's readers from Annotation's file, opened read-only,
        # since only Annotation writes its fields (D-1038, D-1057).
        fields = FieldView(OwnerFile.of(folder, Module.ANNOTATION))
        keys = ThisComputersKey(own, secrets)
        own_file = OwnerFile.of(folder, Module.SYNCHRONISATION)
        # The upload of media and the copy of an installer run on threads apart, so the kept paths
        # come through a read-only connection of their own (D-1057, D-1074).
        kept_paths = functools.partial(kept_paths_in, own_file)
        # The exchange and Media name a folder alike on every computer, and this one store joins
        # this computer's path to each name (D-581, UC-10 E22).
        named = NamedFolderStore(store, storage, kept_paths)
        exchange = ExchangeServices(
            cloud=named,
            # The folders follow the roles in force of this computer's person, which the people
            # view reads from the module's file, opened read-only (D-354, D-955, D-1057).
            folders=RoleFolders(
                kept,
                own,
                fields,
                PeopleView(own_file, timekeeping.clock),
                keys,
            ),
            # The process builds its one list of notaries here, so the pause of 15 seconds
            # holds for every exchange that the process runs (D-371).
            notary=NotaryList.from_table(outside.notaries, stopwatch),
            stamps=Rfc3161StampChecker.from_table(outside.notaries),
            extra_keys=NoExtraKeys(),
            time=timekeeping.check,
            # The one store also gives its storage's hashes, which check each medium after its
            # upload, and the media go into the kept organisation's folder (D-584, D-227).
            hashes=named,
            kept=kept,
            # The one store also reads the room of the storage that holds the organisation's folder,
            # from the root it reads the files from, so the reserve works on drive Z: of Windows
            # too (D-891). Task S2-STORE-ITEMS gives a shared drive its item limit.
            room=None if control is None else named,
            # The one store also asks the storage adapter who can open each folder, so the access
            # check runs at every exchange of a coordinator's computer (UC-10 E10, D-595).
            sharing=named,
            # Each exchange reminds this computer's person of a clock that is off, and a
            # coordinator's computer checks its clock before it witnesses a file marked stamp
            # pending (UC-10 E19.2, D-602).
            clock_error=timekeeping.error,
            # The one store also lists each folder with its files' times, so an exchange finds
            # what changed since its last listing (UC-10 main.2).
            changes=named,
            at_hand=timekeeping.at_hand,
        )
        ports = KernelPorts(
            None, None, KeptFolderRule(kept, fields), timekeeping.clock, NO_COMPUTER_KEY
        )
        return SignedInParts(
            ports,
            exchange,
            keys,
            storage,
            secrets,
            # Media calls rclone itself for its cloud store and its backup places, so the store of
            # the names also gives rclone's name of each folder, by the sign-in of the call
            # (D-1050, D-263).
            rclone=named,
            # The reader of the folder of releases joins the kept paths itself, so it takes the
            # store of the sign-in (D-1074).
            release_files=StoreReleaseFiles(store, kept_paths),
        )

    return parts_of


def open_running_core(  # pylint: disable=too-many-arguments  # One per part that ``serve`` hands over.
    folder: Path,
    outside: OutsideServices,
    changes: ListChanges,
    control: RcloneControl | None,
    running: Version = UNBUILT,
) -> Core:
    """Open the core that ``serve`` starts.

    Args:
        folder: PACHA's data folder.
        outside: The services outside PACHA.
        changes: Where the Desktop shell names each list that changed.
        control: The control of the rclone that runs with the core, or None when PACHA has none.
        running: The version of PACHA that runs, which the window handed the core.

    Returns:
        The core, with every subscriber caught up from its checkpoint.
    """
    return Core.compose(folder, changes, running_parts(outside, control, folder), running)
