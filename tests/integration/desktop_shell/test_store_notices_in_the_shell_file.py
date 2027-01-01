"""The store's notices in the shell's own file, read back through ``list_notices`` (D-591).

Each exchange of a coordinator hands the shell the store's notices again, so the shell's file must
list one notice for each person, kind and episode of the store's state. A notice that she marked
read stays read while its episode lasts (UC-10 E3.2, E27.1, UC-51 V2; D-1059).
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Final

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.shared_kernel.dtos import Notice
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.identifiers import NoticeId, PersonId
from tests.support.desktop_shell import ShellSetup, shell_in

FULL_SINCE: Final = "2030-01-07T10:00:00+00:00"
FULL_AGAIN_SINCE: Final = "2030-01-21T08:30:00+00:00"
OTHER_COORDINATOR: Final = PersonId(uuid.UUID("7c2e9a40-1b5d-4f86-a3c7-5e0d8b1f2a64"))


def _listed(shell: ShellSetup) -> list[Notice]:
    return shell.service.list_notices(shell.member, None)


def _told(shell: ShellSetup, notices: ShellStoreNotices, episode: str) -> None:
    # Each exchange hands the notice again, twenty minutes after the one before.
    notices.tell(shell.member, NoticeKind.STORE_FULL, None, episode)
    shell.clock.advance(dt.timedelta(minutes=20))


def test_two_exchanges_of_one_episode_list_one_notice_and_a_new_episode_a_second(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        notices = ShellStoreNotices(shell.own, shell.clock)
        _told(shell, notices, FULL_SINCE)
        _told(shell, notices, FULL_SINCE)
        once = _listed(shell)

        _told(shell, notices, FULL_AGAIN_SINCE)

        assert [notice.kind for notice in once] == [NoticeKind.STORE_FULL]
        assert [notice.kind for notice in _listed(shell)] == [NoticeKind.STORE_FULL] * 2


def test_a_notice_she_read_stays_read_while_its_episode_lasts(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        notices = ShellStoreNotices(shell.own, shell.clock)
        _told(shell, notices, FULL_SINCE)
        (row,) = shell.own.connection.execute("SELECT notice FROM notice").fetchall()
        first = NoticeId(uuid.UUID(row[0]))
        shell.service.mark_notices_read(shell.member, {first})

        _told(shell, notices, FULL_SINCE)

        (kept,) = _listed(shell)
        assert kept.notice == first
        assert kept.read


def test_the_items_notice_keeps_the_count_that_began_its_episode(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        notices = ShellStoreNotices(shell.own, shell.clock)
        notices.tell(shell.member, NoticeKind.ITEMS_REMAINING, "100000", FULL_SINCE)
        notices.tell(shell.member, NoticeKind.ITEMS_REMAINING, "99900", FULL_SINCE)

        (listed,) = _listed(shell)

        assert (listed.kind, listed.text) == (NoticeKind.ITEMS_REMAINING, "100000")


def test_each_kind_and_each_coordinator_of_one_episode_lists_its_own_notice(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        notices = ShellStoreNotices(shell.own, shell.clock)
        notices.tell(shell.member, NoticeKind.STORE_FULL, None, FULL_SINCE)
        notices.tell(shell.member, NoticeKind.ROOM_RUNNING_OUT, None, FULL_SINCE)
        notices.tell(OTHER_COORDINATOR, NoticeKind.STORE_FULL, None, FULL_SINCE)

        rows = shell.own.connection.execute("SELECT person, kind FROM notice").fetchall()

        assert sorted(rows) == sorted(
            [
                (str(shell.member), NoticeKind.STORE_FULL.value),
                (str(shell.member), NoticeKind.ROOM_RUNNING_OUT.value),
                (str(OTHER_COORDINATOR), NoticeKind.STORE_FULL.value),
            ]
        )


def test_ending_a_kind_spares_the_occasion_that_lasts_and_every_other_kind(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        notices = ShellStoreNotices(shell.own, shell.clock)
        silent = NoticeKind.NO_COORDINATOR_SYNCHRONISED
        notices.tell(shell.member, NoticeKind.STORE_FULL, None, FULL_SINCE)
        for since in ("first", "second"):
            notices.tell(shell.member, silent, since, since)

        notices.end(shell.member, silent, spared="second")
        spared = {notice.text for notice in _listed(shell) if notice.kind is silent}
        notices.end(shell.member, silent, spared="third")

        assert spared == {"second"}
        assert [notice.kind for notice in _listed(shell)] == [NoticeKind.STORE_FULL]


def test_a_notice_counts_as_listed_from_its_telling_on_and_for_its_own_occasion_alone(
    tmp_path: Path,
) -> None:
    kind, key, other_key = NoticeKind.KEY_REGISTRATION_REFUSED, "ab" * 32, "cd" * 32
    with shell_in(tmp_path) as shell:
        notices = ShellStoreNotices(shell.own, shell.clock)
        before = notices.lists(shell.member, kind, key)

        notices.tell(shell.member, kind, "{}", key)

        assert not before
        assert notices.lists(shell.member, kind, key)
        assert not notices.lists(shell.member, kind, other_key)
        assert not notices.lists(OTHER_COORDINATOR, kind, key)
