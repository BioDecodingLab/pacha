"""The adapters that serve the local store's drop of a text and the backups' note (UC-45 V7.3).

Each test runs against the module's real SQLite file, in a folder of its own (D-957, D-958).
"""

import sqlite3
import uuid
from pathlib import Path

import pytest

from pacha.annotation.adapters import (
    ADAPTERS,
    AnnotationLocalStore,
    ErasedTextNotes,
    LocalStoreDisk,
    MessageTexts,
)
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.identifiers import MessageId

_TIME = "2030-01-07T09:30:00.000000+00:00"


def _insert_message(connection: sqlite3.Connection, text: str) -> MessageId:
    identifier = uuid.uuid4()
    connection.execute(
        "INSERT INTO message (id, text, written_at, author_role, instant, erased, sequence,"
        " author, addressed_to, points_to, replies_to, flagged_answer, escalation,"
        " field_of_a_sequence, counted) VALUES (?, ?, ?, 'expert', NULL, 0, ?, ?, NULL, NULL,"
        " NULL, NULL, NULL, ?, 1)",
        (str(identifier), text, _TIME, str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())),
    )
    return MessageId(identifier)


def test_dropping_a_text_empties_that_message_and_keeps_its_place_and_the_others(
    tmp_path: Path,
) -> None:
    with open_own_file(tmp_path) as own:
        with own.transaction() as connection:
            erased = _insert_message(connection, "call 0991234567")
            kept = _insert_message(connection, "I see two guans")

        MessageTexts(own).drop_text(erased)

        rows = dict(own.connection.execute("SELECT id, text FROM message").fetchall())
        role = own.connection.execute(
            "SELECT author_role FROM message WHERE id = ?", (str(erased),)
        ).fetchone()
    assert rows == {str(erased): None, str(kept): "I see two guans"}
    assert role == ("expert",)


def test_the_backups_are_told_only_of_a_message_whose_erasure_the_file_keeps(
    tmp_path: Path,
) -> None:
    with open_own_file(tmp_path) as own:
        with own.transaction() as connection:
            erased = _insert_message(connection, "call 0991234567")
            untouched = _insert_message(connection, "I see two guans")
            connection.execute(
                "INSERT INTO message_erasure (id, erased_at, reason, erased_by, message)"
                " VALUES (?, ?, 'a phone number', ?, ?)",
                (str(uuid.uuid4()), _TIME, str(uuid.uuid4()), str(erased)),
            )
        notes = ErasedTextNotes(own)

        notes.note_erased_text(erased)

        with pytest.raises(LookupError, match="no erasure of message"):
            notes.note_erased_text(untouched)


class _Disk(LocalStoreDisk):
    """A disk with a room that the test sets, since a real disk's room changes while tests write."""

    def free_bytes(self) -> int:
        return 42


def test_the_store_that_joins_the_two_methods_gives_the_disk_s_room_and_drops_the_text(
    tmp_path: Path,
) -> None:
    with open_own_file(tmp_path) as own:
        with own.transaction() as connection:
            message = _insert_message(connection, "call 0991234567")
        store = AnnotationLocalStore(_Disk(tmp_path), MessageTexts(own))

        store.drop_text(message)

        assert store.free_bytes() == 42
        assert own.connection.execute("SELECT text FROM message").fetchone() == (None,)


def test_the_table_makes_the_store_over_the_folder_and_the_file_it_is_given(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        with own.transaction() as connection:
            message = _insert_message(connection, "call 0991234567")

        store = ADAPTERS.local_store(tmp_path, own)
        store.drop_text(message)

        assert store.free_bytes() > 0
        assert own.connection.execute("SELECT text FROM message").fetchone() == (None,)
        assert isinstance(ADAPTERS.backups(own), ErasedTextNotes)
