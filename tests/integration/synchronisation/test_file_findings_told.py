"""Each tampered record file leaves one notice in the shell's file of a coordinator's computer.

Iker's computer and Olga's write files; someone edits, forges, deletes, renames or copies one of
them in the cloud store. The computers of Lena, a coordinator, and of Greta, an annotator, then
exchange through real record files, the Rust check and the shell's own file (UC-10 E13, E14,
E15, E21, E22; D-591, D-1059). A rename may come after Lena's computer received the file. The
people are invented.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.shared_kernel.dtos import Notice, SharedFolder
from pacha.shared_kernel.enumerations import NoticeKind, Role, SynchronisationTrigger
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.file_parts import last_line_of, lines_of
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.exchange_world import PERSON, SHARED, World, world_in
from tests.support.membership import grant
from tests.support.store_room import grant_role

REQUEST: Final = SynchronisationTrigger.REQUEST
COORDINATORS: Final = SharedFolder(folder="coordinators", shared_by="the founder")

# Each tampering changes the first file of a computer in the store and gives the notice it
# leaves: its kind, and the number of the file that the notice names.
type Tampering = Callable[[World], tuple[NoticeKind, int]]


def _first_of_two(world: World) -> str:
    iker = world.computer("iker")
    for _ in range(2):
        iker.append(1)
        iker.synchronise(REQUEST)
        world.advance()
    return min(path for path in world.store.files if iker.key[:16] in path)


def _edited(world: World) -> tuple[NoticeKind, int]:
    path = _first_of_two(world)
    lines = lines_of(world.store.files[path])
    lines[1] = lines[1].replace(b'"n":0', b'"n":7')
    world.store.write_file(path, b"\n".join(lines) + b"\n")
    return NoticeKind.RECORD_FILE_REJECTED, 1


def _forged(world: World) -> tuple[NoticeKind, int]:
    path = _first_of_two(world)
    content = world.store.files[path]
    last = json.loads(last_line_of(content).model_dump_json())
    last["signature"] = ("0" if last["signature"][0] != "0" else "1") + last["signature"][1:]
    lines = lines_of(content)
    lines[-1] = json.dumps(last, separators=(",", ":")).encode()
    world.store.write_file(path, b"\n".join(lines) + b"\n")
    return NoticeKind.RECORD_FILE_REJECTED, 1


def _deleted(world: World) -> tuple[NoticeKind, int]:
    del world.store.files[_first_of_two(world)]
    return NoticeKind.RECORD_FILE_MISSING, 1


def _renamed(world: World) -> tuple[NoticeKind, int]:
    files = world.store.files
    files["shared/records/2030-01-07/renamed.jsonl"] = files.pop(_first_of_two(world))
    return NoticeKind.FILE_NAME_MISMATCH, 1


def _renamed_after_receipt(world: World) -> tuple[NoticeKind, int]:
    path = _first_of_two(world)
    for name in ("lena", "greta"):
        world.computers[name].synchronise(REQUEST)
    world.advance()
    # Each computer holds the file under its first name, so it keeps the new name as a copy.
    files = world.store.files
    files["shared/records/2030-01-07/renamed.jsonl"] = files.pop(path)
    return NoticeKind.FILE_NAME_MISMATCH, 1


def _misplaced(world: World) -> tuple[NoticeKind, int]:
    olga = world.computer("olga", plan=FolderList((COORDINATORS,)))
    olga.append(1)
    olga.synchronise(REQUEST)
    (path,) = list(world.store.files)
    world.store.files[path.replace("coordinators/", "shared/", 1)] = world.store.files[path]
    return NoticeKind.MISPLACED_FILE, 1


def _listed(shell: ShellSetup) -> list[Notice]:
    return shell.service.list_notices(PERSON, None)


@pytest.mark.parametrize(
    "tamper",
    [_edited, _forged, _deleted, _renamed, _renamed_after_receipt, _misplaced],
    ids=["edited", "forged", "deleted", "renamed", "renamed-after-receipt", "misplaced"],
)
def test_a_tampered_file_leaves_one_notice_for_the_coordinator_and_none_for_the_annotator(
    tmp_path: Path, tamper: Tampering
) -> None:
    with (
        world_in(tmp_path / "world") as world,
        shell_in(_folder(tmp_path / "lena-shell")) as lenas_shell,
        shell_in(_folder(tmp_path / "greta-shell")) as gretas_shell,
    ):
        lena = world.computer(
            "lena",
            plan=FolderList((SHARED, COORDINATORS)),
            notices=ShellStoreNotices(lenas_shell.own, world.clock),
        )
        greta = world.computer("greta", notices=ShellStoreNotices(gretas_shell.own, world.clock))
        grant_role(lena.own, PERSON, Role.COORDINATOR)
        grant_role(greta.own, PERSON, Role.ANNOTATOR)
        for shell in (lenas_shell, gretas_shell):
            shell.readings.allowed.add(PERSON)
        kind, number = tamper(world)

        for _ in range(2):
            lena.synchronise(REQUEST)
            greta.synchronise(REQUEST)
            world.advance()

        # Both computers find the file, and a second exchange lists nothing again (D-370).
        (notice,) = _listed(lenas_shell)
        assert notice.kind is kind
        assert json.loads(notice.text or "{}")["number"] == number
        assert not _listed(gretas_shell)


def test_a_coordinator_whose_role_arrives_with_an_edited_file_hears_of_it_in_that_exchange(
    tmp_path: Path,
) -> None:
    with (
        world_in(tmp_path / "world") as world,
        shell_in(_folder(tmp_path / "lena-shell")) as lenas_shell,
    ):
        lena = world.computer(
            "lena", reacts=True, notices=ShellStoreNotices(lenas_shell.own, world.clock)
        )
        lenas_shell.readings.allowed.add(PERSON)
        kind, number = _edited(world)
        olga = world.computer("olga")
        grant(olga, PERSON, Role.COORDINATOR, world.clock.now())
        olga.synchronise(REQUEST)
        world.advance()

        lena.synchronise(REQUEST)

        # Lena's computer applies the grant before it tells, so she hears at once (D-591).
        (notice,) = _listed(lenas_shell)
        assert (notice.kind, json.loads(notice.text or "{}")["number"]) == (kind, number)


def _folder(folder: Path) -> Path:
    folder.mkdir()
    return folder
