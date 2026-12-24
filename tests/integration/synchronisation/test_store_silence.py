"""How an exchange finds whether the cloud store answers, and keeps it for the acts (CE-4, D-583).

The exchange of ``exchange_world`` runs over a real Synchronisation file, and the tests read the
finding through ``StoreRoomView``, as the enforcement point does (D-1057). The rule that a
silence refuses acts is tested in tests/unit/local_api/test_enforcement.py, and a network drive
that goes away under a running core in tests/integration/local_api/test_running_core.py.
"""

from pathlib import Path
from typing import Final, NoReturn

import pytest

from pacha.shared_kernel.enumerations import Role, SynchronisationTrigger
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.synchronisation.errors import KeyFilesNotRemembered
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    StoredFileMissingError,
)
from tests.support.exchange_world import PERSON, world_in
from tests.support.misplaced_copy import copy_found
from tests.support.store_room import answers_of, grant_role, keep_silence

REQUEST = SynchronisationTrigger.REQUEST
_KEY_BEFORE: Final = ComputerKeyId("b" * 64)
_UNREACHABLE: Final = CloudStoreUnreachableError("no reply")
_REFUSED: Final = CloudStoreRefusedError("permission denied")


@pytest.mark.parametrize(
    ("failure", "answers"),
    [
        (_UNREACHABLE, False),
        # rclone answers in the place of a drive that is gone, with a failure that no row names.
        (CloudStoreError("no drive holds the path"), False),
        (_REFUSED, True),
        (CloudStoreFullError("disk quota exceeded"), True),
        (StoredFileMissingError("object not found"), True),
    ],
    ids=["unreachable", "gone", "refused", "full", "missing"],
)
def test_only_a_store_that_does_not_answer_the_listing_is_silent_until_the_next_exchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: CloudStoreError, *, answers: bool
) -> None:
    def fail(_folder: str) -> NoReturn:
        raise failure

    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        before = answers_of(iker.folder, iker.key)
        with monkeypatch.context() as patch:
            patch.setattr(world.store, "list_files", fail)
            iker.synchronise(REQUEST)
        found = answers_of(iker.folder, iker.key)
        world.advance()
        iker.synchronise(REQUEST)
        after = answers_of(iker.folder, iker.key)

    assert (before, found, after) == (True, answers, True)


def test_a_connection_that_drops_halfway_through_the_send_leaves_the_store_silent(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append()
        world.store.cut_next_write = True

        iker.synchronise(REQUEST)

        assert not answers_of(iker.folder, iker.key)


@pytest.mark.parametrize(
    ("failures", "answers"),
    [
        ((_UNREACHABLE, _REFUSED), True),
        ((_REFUSED, _UNREACHABLE), False),
    ],
    ids=["refused last", "silent last"],
)
def test_the_last_failure_of_an_exchange_says_whether_the_store_is_silent(
    tmp_path: Path, failures: tuple[CloudStoreError, CloudStoreError], *, answers: bool
) -> None:
    with copy_found(tmp_path) as scene:
        lena, store = scene.lena, scene.world.store
        grant_role(lena.own, PERSON, Role.COORDINATOR)
        lena.append()
        failing = iter(failures)
        store.refuse = lambda: next(failing)

        # The send of her answer fails first. The exchange still removes the misplaced copy, and
        # the send of that act's record fails too (UC-10 E22.1, D-970).
        lena.synchronise(REQUEST)

        assert not list(failing)
        assert answers_of(lena.folder, lena.key) is answers


def test_a_module_that_cannot_apply_what_arrived_leaves_no_silence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail() -> NoReturn:
        message = "a module failed"
        raise ExceptionGroup(message, [ValueError("the module's fault")])

    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        monkeypatch.setattr(iker.bus, "catch_up", fail)

        iker.synchronise(REQUEST)

        # The store served the whole exchange, which stopped inside this computer.
        assert iker.store.last_outcome(iker.key) is ExchangeOutcome.STOPPED
        assert answers_of(iker.folder, iker.key)


def test_a_silence_that_a_new_key_meets_replaces_the_one_of_the_key_before_it(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        keep_silence(iker.folder, _KEY_BEFORE)
        world.store.unreachable = True

        iker.synchronise(REQUEST)

        assert not answers_of(iker.folder, iker.key)
        assert answers_of(iker.folder, _KEY_BEFORE)


def test_a_restored_computer_that_needs_a_new_key_ends_the_silence_of_its_backup(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        sender = world.computer("sender")
        sender.append()
        sender.synchronise(REQUEST)
        # The backup kept the silence of its last exchange, and the key that signed since.
        restored = world.computer("restored", signer=sender.signer)
        keep_silence(restored.folder, restored.key)

        with pytest.raises(KeyFilesNotRemembered):
            restored.synchronise(REQUEST)

        # Otherwise the point would refuse make_computer_key, the only way out (UC-10 E12.1).
        assert answers_of(restored.folder, restored.key)
