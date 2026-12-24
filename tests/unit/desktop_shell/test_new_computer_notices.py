"""The shell tells the coordinators of a new computer key once its registration counts.

A coordinator's exchange may tell her of the key while the key still waits for a countersignature,
so the reaction must name its notice as the exchange does (UC-10 E12.3, UC-44 V4.1, D-954). These
tests have a file of their own, because ``test_shell_reactions.py``, which holds the tests of the
other reactions, would exceed Pylint's limit of 1,000 lines with them.
"""

from pathlib import Path

import pytest

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from tests.support.bus import History, Waiting, arrival
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.notice_audience import (
    ANNOTATOR,
    COORDINATOR_ONE,
    COORDINATOR_TWO,
    FakeAudience,
    registration,
)

type Told = tuple[str, str, str | None]
"""A notice as the file keeps it: the person, the kind and the text."""


def _count(shell: ShellSetup, audience: FakeAudience, *registrations: Record) -> None:
    """Hand the registrations to the shell's subscriber as arrivals that count."""
    history = History()
    for minute, registered in enumerate(registrations, 1):
        history.land(arrival(registered, minute))
    DesktopShellSubscriber(shell.own, audience).subscriber.catch_up(history, Waiting(history))


def _told(shell: ShellSetup) -> set[Told]:
    rows = shell.own.connection.execute("SELECT person, kind, text FROM notice").fetchall()
    return {(str(person), str(kind), text) for person, kind, text in rows}


def _text(command: str, person: PersonId) -> str:
    # By the command, the window tells a restored computer from a second one.
    return f'{{"act":"{command}","person":"{person}"}}'


def _to(coordinator: PersonId, text: str) -> Told:
    return str(coordinator), NoticeKind.COMPUTER_ADDED.value, text


@pytest.mark.parametrize("command", ["register_computer_key", "make_computer_key"])
def test_a_new_computer_tells_the_coordinators_other_than_the_person_who_added_it(
    tmp_path: Path, command: str
) -> None:
    with shell_in(tmp_path) as shell:
        _count(shell, FakeAudience(), registration(command, COORDINATOR_ONE))

        assert _told(shell) == {_to(COORDINATOR_TWO, _text(command, COORDINATOR_ONE))}


def test_a_computer_that_another_member_adds_under_a_coordinators_record_tells_her_too(
    tmp_path: Path,
) -> None:
    registered = registration("register_computer_key", ANNOTATOR, person=COORDINATOR_ONE)
    with shell_in(tmp_path) as shell:
        _count(shell, FakeAudience(), registered)

        # The text names the person of the key, never the member who wrote the registration.
        text = _text("register_computer_key", COORDINATOR_ONE)
        assert _told(shell) == {_to(COORDINATOR_ONE, text), _to(COORDINATOR_TWO, text)}


def test_a_new_key_that_her_exchange_told_her_of_stays_one_read_notice_once_it_counts(
    tmp_path: Path,
) -> None:
    registered = registration("make_computer_key", ANNOTATOR, 3)
    with shell_in(tmp_path) as shell:
        shell.readings.allowed.add(COORDINATOR_ONE)
        # Her exchange found the registration waiting, and names its notice by the new key.
        text = _text("make_computer_key", ANNOTATOR)
        waited = (NoticeKind.COMPUTER_ADDED, text, f"{3:064x}")
        ShellStoreNotices(shell.own, shell.clock).tell(COORDINATOR_ONE, *waited)
        (listed,) = shell.service.list_notices(COORDINATOR_ONE, None)
        assert listed.notice is not None
        shell.service.mark_notices_read(COORDINATOR_ONE, {listed.notice})

        _count(shell, FakeAudience(), registered)
        ShellStoreNotices(shell.own, shell.clock).tell(COORDINATOR_ONE, *waited)

        (kept,) = shell.service.list_notices(COORDINATOR_ONE, None)
        assert (kept.notice, kept.kind, kept.text) == (listed.notice, listed.kind, text)
        assert kept.read
        # Coordinator two's computer keeps a file of its own, and its reaction tells her.
        assert _to(COORDINATOR_TWO, text) in _told(shell)


def test_two_new_keys_of_one_person_tell_each_coordinator_twice(tmp_path: Path) -> None:
    keys = (registration("register_computer_key", ANNOTATOR, number) for number in (1, 2))
    with shell_in(tmp_path) as shell:
        _count(shell, FakeAudience(coordinator_set=frozenset({COORDINATOR_ONE})), *keys)

        shell.readings.allowed.add(COORDINATOR_ONE)
        assert len(shell.service.list_notices(COORDINATOR_ONE, None)) == 2


@pytest.mark.parametrize("command", ["sign_up", None])
def test_the_first_key_of_a_sign_up_tells_the_coordinators_no_computer_was_added(
    tmp_path: Path, command: str | None
) -> None:
    audience = FakeAudience()
    with shell_in(tmp_path) as shell:
        _count(shell, audience, registration(command, ANNOTATOR))

        assert not _told(shell)
        assert not audience.asked
