"""A test world's kept digest follows each change of the file and is computed only then."""

import contextlib
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.media.tables import open_own_file
from pacha.shared_kernel.files import OwnRows, database_digest
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.values import Fingerprint
from tests.support import kept_digest
from tests.support.kept_digest import KeptDigest

_INSERT = "INSERT INTO probe VALUES (2)"


class _RollbackError(Exception):
    """Ends a transaction without a commit."""


@pytest.fixture(name="own")
def fixture_own(tmp_path: Path) -> Iterator[OwnRows]:
    """Give Media's file with one more table of one row."""
    with open_own_file(tmp_path) as own:
        with own.transaction() as connection:
            connection.execute("CREATE TABLE probe (number INTEGER NOT NULL) STRICT")
            connection.execute("INSERT INTO probe VALUES (1)")
        yield own


def _computed_now(own: OwnRows) -> Fingerprint:
    with own.transaction() as connection:
        return database_digest(connection)


def _insert_and_roll_back(own: OwnRows, meanwhile: Callable[[], object]) -> None:
    """Insert a row, act inside the open transaction, and end it with _RollbackError."""
    with own.transaction() as connection:
        connection.execute(_INSERT)
        meanwhile()
        raise _RollbackError


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_INSERT, id="an insert"),
        pytest.param("UPDATE probe SET number = 3", id="an update"),
        pytest.param("DELETE FROM probe", id="a delete"),
        pytest.param("CREATE TABLE other (number INTEGER) STRICT", id="a new table"),
        pytest.param("PRAGMA user_version = 99", id="a new version of the tables"),
    ],
)
def test_a_change_of_the_file_gives_the_digest_of_the_changed_file(
    own: OwnRows, change: str
) -> None:
    kept = KeptDigest(own)
    before = kept.current()

    with own.transaction() as connection:
        connection.execute(change)

    after = kept.current()
    assert after != before
    assert after == _computed_now(own)


def test_a_commit_through_another_connection_gives_the_digest_of_the_changed_file(
    own: OwnRows,
) -> None:
    kept = KeptDigest(own)
    before = kept.current()

    with contextlib.closing(open_file(Path(own.database.database))) as other:
        other.execute(_INSERT)
        other.commit()

    after = kept.current()
    assert after != before
    assert after == _computed_now(own)


def test_a_rolled_back_change_gives_the_digest_of_the_rows_as_they_are(own: OwnRows) -> None:
    kept = KeptDigest(own)
    before = kept.current()

    with pytest.raises(_RollbackError):
        _insert_and_roll_back(own, lambda: None)

    assert kept.current() == before


def test_a_digest_taken_inside_an_open_transaction_is_not_kept_past_its_rollback(
    own: OwnRows,
) -> None:
    kept = KeptDigest(own)
    before = kept.current()

    inside: list[Fingerprint] = []

    with pytest.raises(_RollbackError):
        _insert_and_roll_back(own, lambda: inside.append(kept.current()))

    assert inside != [before]
    assert kept.current() == before


def test_without_a_change_the_digest_is_not_computed_again(
    own: OwnRows, monkeypatch: pytest.MonkeyPatch
) -> None:
    computed: list[Fingerprint] = []

    def counted(connection: sqlite3.Connection) -> Fingerprint:
        """Compute the digest as KeptDigest would, and keep count of the computations."""
        computed.append(database_digest(connection))
        return computed[-1]

    monkeypatch.setattr(kept_digest, "database_digest", counted)
    kept = KeptDigest(own)

    first, second = kept.current(), kept.current()

    assert first == second
    assert len(computed) == 1
