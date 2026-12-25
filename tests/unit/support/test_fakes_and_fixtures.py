"""Tests of the shared fakes and fixtures, which every other test trusts to isolate it.

A fixture that leaked a folder, a port, a random stream or the time between tests would make
parallel runs flaky, so each promise of tests/support is checked here (D-1119).
"""

import datetime as dt
import os
import random
import socket
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import keyring
import pytest
from hypothesis import given
from hypothesis import strategies as st
from keyring import core as keyring_core

from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.own_lock import DataFolderId, FileKey, open_file
from pacha.shared_kernel.services import MarkedTime, TimeMark
from pacha.synchronisation.adapters.key_store import KeyringSecretStore
from pacha.synchronisation.domain import ComputerKey, SpareKey
from tests.support.clock import START, FakeClock
from tests.support.fixtures import DATA_FOLDER_VARIABLE, SqliteFileMaker
from tests.support.secret_stores import FakeClientSecretStore, FakeComputerKeyStore
from tests.support.synchronisation import FakeComputerClock


def test_the_fake_clock_starts_at_an_invented_instant_in_utc(fake_clock: FakeClock) -> None:
    assert fake_clock.now() == START
    assert fake_clock.now().utcoffset() == dt.timedelta(0)


def test_the_fake_clock_stands_still_until_advanced(fake_clock: FakeClock) -> None:
    before = fake_clock.now()

    after = fake_clock.advance(dt.timedelta(minutes=10))

    assert fake_clock.now() == after == before + dt.timedelta(minutes=10)


@given(steps=st.lists(st.timedeltas(min_value=dt.timedelta(0), max_value=dt.timedelta(days=9))))
def test_the_fake_clock_moves_by_the_sum_of_its_steps(steps: list[dt.timedelta]) -> None:
    clock = FakeClock()

    for step in steps:
        clock.advance(step)

    assert clock.now() == START + sum(steps, dt.timedelta(0))


def test_the_fake_clock_refuses_to_go_back_and_stays_where_it_was(fake_clock: FakeClock) -> None:
    with pytest.raises(ValueError, match="never goes back"):
        fake_clock.advance(dt.timedelta(seconds=-1))

    assert fake_clock.now() == START


def test_the_fake_clock_turns_another_zone_into_utc_and_refuses_a_naive_instant() -> None:
    quito = dt.timezone(dt.timedelta(hours=-5))

    assert FakeClock(dt.datetime(2030, 1, 7, 4, 30, tzinfo=quito)).now() == START
    with pytest.raises(ValueError, match="needs an instant with a time zone"):
        FakeClock(dt.datetime(2030, 1, 7, 9, 30))  # noqa: DTZ001  # The naive instant is the case.


def test_the_fake_clock_marks_its_time_checked_until_the_test_sets_another_mark(
    fake_clock: FakeClock,
) -> None:
    before = fake_clock.marked_now()

    fake_clock.mark = TimeMark.ESTIMATED

    assert before == MarkedTime(START, TimeMark.CHECKED)
    assert fake_clock.marked_now() == MarkedTime(START, TimeMark.ESTIMATED)


def test_the_fake_clock_gives_its_instant_with_the_mark_it_started_with() -> None:
    clock = FakeClock(mark=TimeMark.UNCHECKED)

    clock.advance(dt.timedelta(minutes=3))

    assert clock.marked_now() == MarkedTime(START + dt.timedelta(minutes=3), TimeMark.UNCHECKED)


def test_the_fake_clock_counts_each_check_and_moves_nothing(fake_clock: FakeClock) -> None:
    first = fake_clock.check()

    second = fake_clock.check()

    assert fake_clock.checks == 2
    assert first == second == MarkedTime(START, TimeMark.CHECKED)


def test_the_fake_computer_clock_shows_the_time_that_the_test_set_in_utc() -> None:
    quito = dt.timezone(dt.timedelta(hours=-5))
    computer = FakeComputerClock(dt.datetime(2030, 1, 7, 4, 30, tzinfo=quito))
    before = computer.reading()

    computer.shown = START + dt.timedelta(hours=2)

    assert before == START
    assert before.utcoffset() == dt.timedelta(0)
    assert computer.reading() == START + dt.timedelta(hours=2)


def _computer_key() -> ComputerKey:
    return ComputerKey.create(PersonId(uuid4()), clock=FakeClock())


def test_the_computer_key_store_keeps_each_key_under_its_fingerprint(
    computer_key_store: FakeComputerKeyStore,
) -> None:
    key = _computer_key()

    computer_key_store.store_key(key)

    assert computer_key_store.keys == {key.computer_key: key}


def test_the_computer_key_store_notes_each_recovery_code_shown(
    computer_key_store: FakeComputerKeyStore,
) -> None:
    spare = SpareKey.create(PersonId(uuid4()))

    computer_key_store.show_recovery_code(spare)

    assert computer_key_store.recovery_codes_shown == [spare]
    assert computer_key_store.take_recovery_code(spare.fingerprint) == spare.recovery_code


def test_the_client_secret_store_keeps_replaces_and_removes_one_secret(
    client_secret_store: FakeClientSecretStore,
) -> None:
    client_secret_store.keep_secret("client-1", "invented-secret-1")
    client_secret_store.replace_secret("client-2", "invented-secret-2")
    kept = client_secret_store.client

    client_secret_store.remove_secret()

    assert kept == ("client-2", "invented-secret-2")
    assert client_secret_store.client is None


def test_the_data_folder_is_empty_inside_the_test_folder_and_named_by_the_variable(
    data_folder: Path,
    tmp_path: Path,
) -> None:
    assert data_folder.parent == tmp_path
    assert not any(data_folder.iterdir())
    assert os.environ[DATA_FOLDER_VARIABLE] == str(data_folder)


def test_each_sqlite_file_starts_empty_and_in_wal_mode(sqlite_file: SqliteFileMaker) -> None:
    path = sqlite_file("media")

    with closing(open_file(path)) as connection:
        mode = connection.execute("PRAGMA journal_mode").fetchone()
        tables = connection.execute("SELECT name FROM sqlite_master").fetchall()

    assert path.name == "media.sqlite3"
    assert mode == ("wal",)
    assert tables == []


def test_each_test_has_a_secure_store_of_its_own_that_keeps_a_key() -> None:
    folder, key = DataFolderId(uuid4()), FileKey.random()

    KeyringSecretStore().keep_folder_key(folder, key)

    assert KeyringSecretStore().folder_key_of(folder) == key
    # keyring's own choice is one backend for the whole process, which the tests would share.
    assert keyring.get_keyring() is not keyring_core.get_keyring()


def test_the_loopback_socket_holds_a_port_that_the_system_chose(
    loopback_socket: socket.socket,
) -> None:
    host, port = loopback_socket.getsockname()

    assert host == "127.0.0.1"
    assert port > 0


def test_the_seeded_stream_repeats_for_the_same_seed_and_test(
    seeded_random: random.Random,
    request: pytest.FixtureRequest,
) -> None:
    seed = request.config.getoption("randomly_seed", default=0)
    again = random.Random(f"{seed}:{request.node.nodeid}")  # noqa: S311  # It repeats a test stream.

    drawn = [seeded_random.random() for _ in range(3)]

    assert drawn == [again.random() for _ in range(3)]
