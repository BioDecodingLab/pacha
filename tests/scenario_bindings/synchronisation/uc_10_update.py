"""The steps of UC-10 that look for a new version of PACHA: flows V5 and E6.

Iker's laptop runs a real Desktop shell over the data folder that holds its Synchronisation file and
its outbox, with a fake behind the folder of releases and an invented release key (D-592; C50 of
D-1075). The exchange runs through the real record-file check, so a file of a newer format meets
the check that refuses it. Every step's text is the feature file's.

A step whose effect another task builds reports pending where the scenario reaches it (D-1114):

- E6, the restart that installs version 1.1, and the files that version 1.1 applies after it: the
  record files that the check refused for their format are never read again, and no task makes
  the check read a second format (UC-10 E6.2; contract B3 of synchronise).

The install itself belongs to the window, which no scenario drives. The scenarios check what the
install takes: the version that the core names after it checks the kept record and the package
again (``find_ready_version``). The window's own tests cover the install and its waits, and an
installed PACHA updates itself in tests/integration/installer/test_update.py (D-592).
"""

import datetime as dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, NoReturn

import pytest

from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.install_check import ReadyVersion, find_ready_version
from pacha.desktop_shell.releases import Releases, result_of
from pacha.shared_kernel.dtos import UpdateOffer
from pacha.shared_kernel.enumerations import SynchronisationTrigger, TaskKind, TaskState
from pacha.shared_kernel.services import OUTBOX_FILE
from pacha.shared_kernel.views import OutboxView, OwnerFile
from pacha.synchronisation.exchange_store import FileState
from tests.acceptance.steps.scenario import Step
from tests.support.clock import START
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.exchange_world import SHARED, Computer
from tests.support.newer_format import rewrite_the_only_file
from tests.support.releases import (
    FakeReleaseFiles,
    InventedReleaseKey,
    Release,
    let_the_copies_end,
    real_parts,
    release,
)

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

UPDATE_FLOWS: Final = frozenset({"V5", "E6"})
"""The flows of UC-10 whose steps this module performs."""

_NOTES: Final = "The batch screen shows the sequences that wait."
_RUNNING: Final = Version(1, 0)
_DAY: Final = START.replace(hour=0, minute=0)
_AFTER_RESTART: Final = (
    "the task that makes the check read a second record format and read again the files that it "
    "refused for their format (UC-10 E6.2; contract B3 of synchronise)"
)

type Handler = Callable[["Uc10World", Step], bool]


def _at(hour: int, minute: int) -> dt.datetime:
    return _DAY.replace(hour=hour, minute=minute)


@dataclass
class UpdateEpisode:
    """Iker's laptop with a Desktop shell beside its exchange, and the folder of releases.

    Attributes:
        laptop: Iker's computer, whose outbox the shell reads.
        shell: The shell over the laptop's data folder.
        files: The folder of releases, which holds version 1.1.
        offered: Version 1.1 as the folder holds it.
        key: The release key that checks each record.
    """

    laptop: Computer
    shell: ShellSetup
    files: FakeReleaseFiles
    offered: Release
    key: InventedReleaseKey
    parts: Releases | None = None

    def start(self) -> None:
        """Make the shell's parts over the laptop's files, as PACHA's start does."""
        folder = self.laptop.folder
        self.parts = real_parts(
            self.files,
            self.key,
            self.shell.work,
            folder / "updates",
            OutboxView(OwnerFile(folder / OUTBOX_FILE)),
        )
        self.shell.use_releases(self.parts)

    def let_the_download_end(self) -> None:
        """Wait for the copy on its thread; the next look at the list delivers its end."""
        assert self.parts is not None  # nosec B101 # ``start`` makes the parts first.
        let_the_copies_end(self.parts)

    def offer(self) -> UpdateOffer:
        """Ask what the shell offers now, once a download that began has ended."""
        self.let_the_download_end()
        return self.shell.service.get_update_offer(self.shell.member)

    def downloads(self) -> list[TaskState]:
        """List the states of the downloads of a version that the shell lists, once they end."""
        self.let_the_download_end()
        return [
            task.state
            for task in self.shell.service.list_background_tasks(self.shell.member)
            if task.kind is TaskKind.DOWNLOAD
        ]

    def named_for_install(self) -> ReadyVersion | None:
        """Ask what the installed PACHA would install at its next start, as its window does."""
        self.let_the_download_end()
        return find_ready_version(self.laptop.folder / "updates", self.key, _RUNNING)

    def kept_ready(self) -> bool:
        """Tell whether the verified package of version 1.1 waits for the next start."""
        self.let_the_download_end()
        kept = self.laptop.folder / "updates" / "1.1" / self.offered.record.package
        (finished,) = (
            task
            for task in self.shell.service.list_background_tasks(self.shell.member)
            if task.kind is TaskKind.DOWNLOAD
        )
        return (
            kept.is_file()
            and kept.read_bytes() == self.offered.package
            and finished.state is TaskState.FINISHED
            and finished.result == result_of(Version(1, 1))
        )


def _episode_of(world: "Uc10World", *names: str, start: dt.datetime) -> UpdateEpisode:
    """Open an episode whose first computer is Iker's laptop, with its shell and the releases."""
    world.open_episode(start, *names)
    laptop = world.computers[names[0]]
    shell = world.keep_open(shell_in(laptop.folder, running=_RUNNING))
    files = FakeReleaseFiles()
    offered = release("1.1", notes=_NOTES, store_needs="1.1")
    files.add(offered)
    episode = UpdateEpisode(laptop, shell, files, offered, InventedReleaseKey())
    episode.start()
    world.update = episode
    return episode


def _update(world: "Uc10World") -> UpdateEpisode:
    assert world.update is not None  # nosec B101 # The Given above sets it.
    return world.update


# V5: she looks for a new version of PACHA ----------------------------------------------------


def _iker_runs_one_zero_with_three_answers_waiting(world: "Uc10World", _step: Step) -> bool:
    episode = _episode_of(world, "iker", start=_at(10, 0))
    episode.laptop.append(3)
    return True


def _iker_asks_whether_a_new_version_exists(world: "Uc10World", _step: Step) -> bool:
    shell = _update(world).shell
    shell.service.download_new_version(shell.member)
    return True


def _pacha_downloads_one_one_and_checks_its_signature(world: "Uc10World", _step: Step) -> bool:
    episode = _update(world)
    # One download of the version is listed under his login and has finished. The folder's reader
    # checks the record's signature when it offers the record, and the service checks it again
    # before it downloads (D-592), so the release key made two checks, and both held.
    return episode.downloads() == [TaskState.FINISHED] and episode.key.checked == [True, True]


def _pacha_shows_what_changed_when_version_one_one_is_ready(
    world: "Uc10World", _step: Step
) -> bool:
    episode = _update(world)
    offer = episode.offer()
    return (
        episode.downloads() == [TaskState.FINISHED]
        and not offer.is_latest
        and (offer.new_version, offer.release_notes) == ("1.1", _NOTES)
    )


def _pacha_warns_that_three_answers_are_not_sent(world: "Uc10World", _step: Step) -> bool:
    offer = _update(world).offer()
    return (offer.records_not_sent, offer.background_work_running) == (3, 0)


def _iker_waits_for_the_next_send_and_restarts(world: "Uc10World", _step: Step) -> bool:
    episode = _update(world)
    episode.laptop.synchronise(SynchronisationTrigger.REQUEST)
    # A restart makes the shell's parts again over the same files, and a new look runs.
    episode.start()
    return True


def _iker_does_not_restart(_world: "Uc10World", _step: Step) -> bool:
    return True


def _the_next_start_installs_one_one(episode: UpdateEpisode) -> bool:
    """Tell whether the install at the next start takes the version that the key signed."""
    ready = episode.named_for_install()
    return (
        ready is not None
        and ready.version == Version(1, 1)
        and ready.package.read_bytes() == episode.offered.package
    )


def _version_one_one_waits_after_the_send(world: "Uc10World", _step: Step) -> bool:
    episode = _update(world)
    offer = episode.offer()
    # The package that the release key signed waits in the folder of versions, the offer still
    # names it, and the answers left before anything could install it (D-592).
    return (
        episode.kept_ready()
        and _the_next_start_installs_one_one(episode)
        and offer.new_version == "1.1"
        and offer.records_not_sent == 0
    )


def _version_one_one_waits_for_the_next_start(world: "Uc10World", _step: Step) -> bool:
    episode = _update(world)
    offer = episode.offer()
    # Nothing installed during the session: the answers still wait, and the package is ready.
    return (
        episode.kept_ready()
        and _the_next_start_installs_one_one(episode)
        and offer.new_version == "1.1"
        and offer.records_not_sent == 3
    )


# E6: the cloud store holds files of a newer version -------------------------------------------


def _ikers_laptop_runs_one_zero(world: "Uc10World", _step: Step) -> bool:
    episode = _episode_of(world, "iker", "olga", start=_at(9, 30))
    episode.laptop.append(2)
    return True


def _olgas_newest_files_are_in_the_newer_format(world: "Uc10World", _step: Step) -> bool:
    olga = world.computers["olga"]
    olga.append(2)
    olga.synchronise(SynchronisationTrigger.REQUEST)
    # The file that version 1.1 writes differs in its first line, which names the format.
    rewrite_the_only_file(world.world.store, olga.signer, number=2)
    world.world.advance(5)
    return True


def _ikers_laptop_synchronises(world: "Uc10World", _step: Step) -> bool:
    episode = _update(world)
    episode.laptop.synchronise(SynchronisationTrigger.REQUEST)
    episode.shell.service.download_new_version(episode.shell.member)
    # Version 1.1 runs on Olga's computer, which reads the answers that his laptop sent.
    world.world.advance(5)
    world.computers["olga"].synchronise(SynchronisationTrigger.REQUEST)
    return True


def _pacha_says_version_one_one_is_needed_and_downloads_it(world: "Uc10World", _step: Step) -> bool:
    episode = _update(world)
    offer = episode.offer()
    return offer.version_needed == "1.1" and episode.downloads() == [TaskState.FINISHED]


def _ikers_laptop_applies_none_of_the_newer_files(world: "Uc10World", _step: Step) -> bool:
    laptop = _update(world).laptop
    refused = laptop.store.files_in(FileState.REJECTED)
    olga = world.computers["olga"].key
    return (
        len(refused) == 1
        and "format" in (refused[0].reason or "")
        and all(arrival.record.key != olga for arrival in laptop.arrived())
    )


def _a_banner_urges_iker_to_update(world: "Uc10World", _step: Step) -> bool:
    offer = _update(world).offer()
    # The window shows its banner while the offer names a version needed that is newer than the
    # one that runs.
    return not offer.is_latest and offer.version_needed is not None


def _ikers_answers_keep_going_up_and_version_one_one_reads_them(
    world: "Uc10World", _step: Step
) -> bool:
    iker, olga = _update(world).laptop, world.computers["olga"]
    read = [arrival for arrival in olga.arrived() if arrival.record.key == iker.key]
    # His two answers left the outbox in a file of the old format, and Olga's computer, which
    # runs version 1.1, applied them.
    return iker.outbox.records_for(SHARED) == [] and len(read) == 2


def _iker_restarts_at_the_end_of_the_day(_world: "Uc10World", step: Step) -> NoReturn:
    pytest.skip(f"pending: the step «{step.text}» of UC-10 {step.flow} waits for {_AFTER_RESTART}")


def _version_one_one_applies_what_it_left_unread(_world: "Uc10World", step: Step) -> NoReturn:
    pytest.skip(f"pending: the step «{step.text}» of UC-10 {step.flow} waits for {_AFTER_RESTART}")


GIVEN: Final[Mapping[str, Handler]] = {
    "Iker, an annotator, runs version 1.0 and three of his answers are not yet sent": (
        _iker_runs_one_zero_with_three_answers_waiting
    ),
    "Iker's laptop runs PACHA 1.0": _ikers_laptop_runs_one_zero,
    "Olga's newest files are in the format that version 1.1 writes": (
        _olgas_newest_files_are_in_the_newer_format
    ),
}
WHEN: Final[Mapping[str, Handler]] = {
    "Iker asks whether a new version of PACHA exists": _iker_asks_whether_a_new_version_exists,
    "Iker waits for the next send and restarts": _iker_waits_for_the_next_send_and_restarts,
    "Iker does not restart": _iker_does_not_restart,
    "Iker's laptop synchronises": _ikers_laptop_synchronises,
    "Iker restarts at the end of the day": _iker_restarts_at_the_end_of_the_day,
    "the next synchronisation runs": _iker_restarts_at_the_end_of_the_day,
}
THEN: Final[Mapping[str, Handler]] = {
    "PACHA downloads version 1.1 in the background and checks its signature": (
        _pacha_downloads_one_one_and_checks_its_signature
    ),
    "when version 1.1 is ready, PACHA shows what changed": (
        _pacha_shows_what_changed_when_version_one_one_is_ready
    ),
    "PACHA warns that three of Iker's answers are not yet sent": (
        _pacha_warns_that_three_answers_are_not_sent
    ),
    "version 1.1 installs at the restart": _version_one_one_waits_after_the_send,
    "version 1.1 installs the next time PACHA starts": _version_one_one_waits_for_the_next_start,
    "PACHA says version 1.1 is needed and downloads it": (
        _pacha_says_version_one_one_is_needed_and_downloads_it
    ),
    "Iker's laptop applies none of the newer files": _ikers_laptop_applies_none_of_the_newer_files,
    "a banner urges Iker to update": _a_banner_urges_iker_to_update,
    "Iker's answers keep going up as he makes them, and version 1.1 reads them": (
        _ikers_answers_keep_going_up_and_version_one_one_reads_them
    ),
    "version 1.1 applies all the newer files it had left unread": (
        _version_one_one_applies_what_it_left_unread
    ),
    "version 1.1 reads the older files as well, so nothing in the cloud is rewritten for the "
    "new format": _version_one_one_applies_what_it_left_unread,
}
