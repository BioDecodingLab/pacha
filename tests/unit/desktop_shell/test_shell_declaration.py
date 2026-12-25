"""The Desktop shell's subscriber names every reaction it composes (C13 of D-1066).

The shell hands one record type to several reactions in turn, so a version that adds a reaction
to a type must change the declaration that the shell's file keeps, and the shell then replays
every record (pacha.shared_kernel.bus).
"""

from pathlib import Path

import pytest

from pacha.desktop_shell import subscriber as shell
from pacha.desktop_shell.reactions import REACTIONS, GiveBackNotice
from pacha.desktop_shell.runs import RUN_REACTIONS
from pacha.desktop_shell.subscriber import DesktopShellSubscriber, InOrder
from pacha.shared_kernel.bus import reaction_name
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.desktop_shell import shell_in
from tests.support.notice_audience import FakeAudience

_SHELL = "pacha.desktop_shell"


class _First:
    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        del record, arrival  # The test reads only the handler's name.


class _Second:
    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        del record, arrival  # The test reads only the handler's name.


def test_in_order_names_each_handler_it_composes_in_their_order() -> None:
    here = __name__

    name = reaction_name(InOrder([_First(), _Second()]))

    assert name == f"{_SHELL}.subscriber.InOrder({here}._First, {here}._Second)"


def test_a_shell_that_learns_whom_to_tell_declares_it_and_replays_its_file(tmp_path: Path) -> None:
    # A file written while nobody was known holds no notice for the people whom the audience
    # names, so every reaction declares the audience and the file replays once.
    with shell_in(tmp_path) as setup:
        before = DesktopShellSubscriber(setup.own).subscriber.reactions
        after = DesktopShellSubscriber(setup.own, FakeAudience()).subscriber.reactions

    named = " asking tests.support.notice_audience.FakeAudience"
    assert after.handlers == {kind: name + named for kind, name in before.handlers.items()}


def test_the_shell_declares_its_refusal_notices_and_the_reactions_of_each_type(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as setup:
        declared = DesktopShellSubscriber(setup.own).subscriber.reactions

    assert declared.handlers["GiveBack"] == (
        f"{_SHELL}.subscriber.InOrder({_SHELL}.subscriber.RefusedActNotice,"
        f" {_SHELL}.kept_acts.KeptActsNotice,"
        f" {_SHELL}.reactions.GiveBackNotice,"
        f" {_SHELL}.reactions.SettledEscalationNotice)"
    )
    assert declared.handlers.keys() == REACTIONS.keys() | RUN_REACTIONS.keys()
    assert declared.refusals == f"{_SHELL}.subscriber.RefusalNotices"


def test_a_reaction_added_to_a_type_changes_the_shells_declaration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with shell_in(tmp_path) as setup:
        before = DesktopShellSubscriber(setup.own).subscriber.reactions
        twice = {**REACTIONS, "GiveBack": (GiveBackNotice, GiveBackNotice)}
        monkeypatch.setattr(shell, "REACTIONS", twice)

        after = DesktopShellSubscriber(setup.own).subscriber.reactions

    assert after.handlers["GiveBack"] != before.handlers["GiveBack"]
    assert {kind for kind in after.handlers if after.handlers[kind] != before.handlers[kind]} == {
        "GiveBack"
    }


def test_the_notice_of_a_new_computer_declares_that_the_new_key_names_it(tmp_path: Path) -> None:
    with shell_in(tmp_path) as setup:
        declared = DesktopShellSubscriber(setup.own).subscriber.reactions

    # The class alone named the notice by its record, so a file of that time must replay.
    heard = declared.handlers["ComputerKeyRegistration"]
    assert "ComputerAddedNotice named by the new key" in heard
