"""The offer of a new version over real files: the shell's SQLite file, the outbox and record files.

Iker's laptop keeps one data folder, whose outbox and shell file the offer reads, and exchanges
real signed record files through a fake cloud store, where the arrival check is the Rust loop
(D-1046). The folder of releases stays a fake behind its port, and the release key is invented
(D-592; C50 of D-1075).
"""

from pathlib import Path

from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.releases import Releases
from pacha.desktop_shell.tables import open_own_file
from pacha.shared_kernel.enumerations import SynchronisationTrigger, TaskKind, TaskState
from pacha.shared_kernel.services import OUTBOX_FILE
from pacha.shared_kernel.views import OutboxView, OwnerFile
from pacha.synchronisation.exchange_store import FileState
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.exchange_world import Computer, HalfWritingStore, World, world_in
from tests.support.newer_format import rewrite_the_only_file
from tests.support.releases import (
    FakeReleaseFiles,
    InventedReleaseKey,
    let_the_copies_end,
    real_parts,
    release,
)

_RUNNING = Version(1, 0)


def _shell_beside(laptop: Computer, files: FakeReleaseFiles, shell: ShellSetup) -> Releases:
    """Give the shell the real outbox of the laptop's folder and a real folder reader."""
    parts = real_parts(
        files,
        InventedReleaseKey(),
        shell.work,
        laptop.folder / "updates",
        OutboxView(OwnerFile(laptop.folder / OUTBOX_FILE)),
    )
    shell.use_releases(parts)
    return parts


def _let_the_download_end(parts: Releases) -> None:
    """Wait for the copy on its thread and deliver its end, as the window's next look does."""
    let_the_copies_end(parts)
    parts.downloads.deliver()


def _store_of(world: World) -> HalfWritingStore:
    return world.store


def _world_of_two(world: World) -> tuple[Computer, Computer]:
    return world.computer("iker"), world.computer("olga")


def test_the_offer_counts_the_answers_in_the_real_outbox_until_the_send(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker, olga = _world_of_two(world)
        files = FakeReleaseFiles()
        files.add(release("1.1"))
        with shell_in(iker.folder, running=_RUNNING) as shell:
            _shell_beside(iker, files, shell)
            iker.append(3)

            waiting = shell.service.get_update_offer(shell.member).records_not_sent
            iker.synchronise(SynchronisationTrigger.REQUEST)
            sent = shell.service.get_update_offer(shell.member).records_not_sent

            assert (waiting, sent) == (3, 0)
            assert olga.arrived() == []


def test_a_record_file_of_a_newer_format_is_refused_and_the_offer_names_the_version_needed(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, olga = _world_of_two(world)
        files = FakeReleaseFiles()
        files.add(release("1.1", store_needs="1.1"))
        olga.append(2)
        olga.synchronise(SynchronisationTrigger.REQUEST)
        rewrite_the_only_file(_store_of(world), olga.signer, number=2)
        world.advance(5)
        with shell_in(iker.folder, running=_RUNNING) as shell:
            parts = _shell_beside(iker, files, shell)

            iker.synchronise(SynchronisationTrigger.REQUEST)
            shell.service.download_new_version(shell.member)
            _let_the_download_end(parts)

            refused = iker.store.files_in(FileState.REJECTED)
            offer = shell.service.get_update_offer(shell.member)
            assert [file.reason for file in refused] == [
                "the file's format is not one that this version of PACHA reads"
            ]
            assert iker.arrived() == []
            assert (offer.new_version, offer.version_needed) == ("1.1", "1.1")


def test_a_download_survives_a_restart_and_the_next_look_lists_no_second_one(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        files = FakeReleaseFiles()
        offered = release("1.1")
        files.add(offered)
        with shell_in(iker.folder, running=_RUNNING) as shell:
            parts = _shell_beside(iker, files, shell)
            shell.service.download_new_version(shell.member)
            _let_the_download_end(parts)

        # A restart opens the shell's file again and makes its parts again over the same folder.
        with shell_in(iker.folder, running=_RUNNING) as restarted:
            _shell_beside(iker, files, restarted)
            restarted.service.download_new_version(restarted.member)
            listed = restarted.service.list_background_tasks(restarted.member)

        kept = iker.folder / "updates" / "1.1" / offered.record.package
        assert [(task.kind, task.state) for task in listed] == [
            (TaskKind.DOWNLOAD, TaskState.FINISHED)
        ]
        assert kept.read_bytes() == offered.package
        assert files.copies == [offered.record.package]


def test_the_shell_file_of_the_data_folder_keeps_the_download_as_a_started_task(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        files = FakeReleaseFiles()
        files.add(release("1.1"))
        with shell_in(iker.folder, running=_RUNNING) as shell:
            parts = _shell_beside(iker, files, shell)
            shell.service.download_new_version(shell.member)
            _let_the_download_end(parts)

        with open_own_file(iker.folder) as own:
            rows = own.connection.execute(
                "SELECT kind, state, listed_by, result FROM background_task"
            ).fetchall()

        assert rows == [("Download", "Finished", "Start", "PACHA 1.1")]
