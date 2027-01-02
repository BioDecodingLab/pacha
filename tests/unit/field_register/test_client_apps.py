"""Unit tests of the two places of the Epicollect5 client app and of the rule that picks one.

The secure store runs on an in-memory keyring, or on keyring's fail backend for its refusals,
and the coordinators' folder on a dictionary, so no test touches the computer's store or a cloud
store (C12 of D-1066). The rule of row FR7-9:
a computer whose store lacks the folder's current app takes it, and drops an app that the
folder no longer keeps.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import pytest
from keyring.errors import PasswordDeleteError, PasswordSetError

from pacha.field_register.client_apps import (
    CLIENT_APP_FILE,
    ClientApp,
    CurrentClientApp,
    FolderClientApp,
    KeyringClientApp,
    follow_folder_app,
)
from pacha.field_register.ports import SecureStoreError
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.work import ThreadApart
from tests.support.epicollect_server import FakeFolderFiles
from tests.support.media_upload import InlineApart
from tests.support.synchronisation import InMemoryKeyring, keyring_without_a_backend

OLD: Final = ClientApp("4012", "old-invented-secret")
NEW: Final = ClientApp("4013", "new-invented-secret")


@dataclass
class Places:
    """One computer's secure store and the organisation's coordinators' folder."""

    store: KeyringClientApp
    folder: FolderClientApp
    files: FakeFolderFiles
    current: CurrentClientApp


@pytest.fixture
def places() -> Places:
    store = KeyringClientApp(InMemoryKeyring())
    files = FakeFolderFiles()
    folder = FolderClientApp(files)
    return Places(store, folder, files, CurrentClientApp(store, folder))


def test_the_secure_store_keeps_replaces_and_forgets_the_app(places: Places) -> None:
    places.store.keep_secret(OLD.client_id, OLD.client_secret)
    kept = places.store.client_app()
    places.store.replace_secret(NEW.client_id, NEW.client_secret)
    replaced = places.store.client_app()
    places.store.remove_secret()
    places.store.remove_secret()

    assert (kept, replaced, places.store.client_app()) == (OLD, NEW, None)


def test_the_folder_keeps_the_app_in_one_file_and_a_removal_takes_it_away(places: Places) -> None:
    places.folder.keep_secret(OLD.client_id, OLD.client_secret)
    kept = places.folder.client_app()
    places.folder.remove_secret()

    assert (kept, places.files.files) == (OLD, {})


@pytest.mark.parametrize("answers", [True, False], ids=["store answers", "store silent"])
def test_the_private_values_of_an_import_write_nothing_to_the_folder(
    places: Places, *, answers: bool
) -> None:
    places.folder.keep_secret(OLD.client_id, OLD.client_secret)
    places.files.answers = answers
    reading = Position(latitude=-0.61, longitude=-78.29)

    # The act's records for coordinators carry these values already (point FREPI-6), so the
    # call succeeds even while the store does not answer.
    places.folder.keep_private_values(reading, ("ST41", 2140.0), ["Team member A"], ["Rain"])

    assert set(places.files.files) == {CLIENT_APP_FILE}


def test_a_computer_whose_store_lacks_the_app_takes_the_folder_s(places: Places) -> None:
    places.folder.keep_secret(NEW.client_id, NEW.client_secret)

    current = places.current.current()

    assert (current, places.store.client_app()) == (NEW, NEW)


def test_a_computer_that_keeps_the_old_app_takes_the_replaced_one(
    places: Places, caplog: pytest.LogCaptureFixture
) -> None:
    places.store.keep_secret(OLD.client_id, OLD.client_secret)
    places.folder.keep_secret(NEW.client_id, NEW.client_secret)
    caplog.set_level(logging.INFO, logger="pacha.field_register.client_apps")

    current = places.current.current()

    assert (current, places.store.client_app()) == (NEW, NEW)
    assert caplog.messages == ["this computer now keeps the client app 4013"]


def test_a_disconnected_project_leaves_the_computer_s_store_empty(
    places: Places, caplog: pytest.LogCaptureFixture
) -> None:
    places.store.keep_secret(OLD.client_id, OLD.client_secret)
    caplog.set_level(logging.INFO, logger="pacha.field_register.client_apps")

    current = places.current.current()

    assert (current, places.store.client_app()) == (None, None)
    assert caplog.messages == [
        "this computer no longer keeps a client app, since the coordinators' folder keeps none"
    ]


def test_an_unreachable_folder_leaves_the_computer_its_own_app(places: Places) -> None:
    places.store.keep_secret(OLD.client_id, OLD.client_secret)
    places.files.answers = False

    assert places.current.current() == OLD


@pytest.mark.parametrize(
    "content",
    [b'{"client_id": 4012}', b'["4012", "invented"]', b"no JSON text", b"\xff\xfe"],
    ids=["a-number-for-the-id", "a-list", "no-json", "no-utf-8"],
)
def test_a_damaged_file_in_the_folder_holds_no_app(places: Places, content: bytes) -> None:
    places.files.files[CLIENT_APP_FILE] = content

    assert places.folder.client_app() is None


def test_no_text_of_an_app_shows_its_secret() -> None:
    assert NEW.client_secret not in f"{NEW!r} {NEW!s}"


@pytest.mark.parametrize(
    "act",
    [
        lambda store: store.keep_secret(NEW.client_id, NEW.client_secret),
        lambda store: store.replace_secret(NEW.client_id, NEW.client_secret),
        KeyringClientApp.remove_secret,
        KeyringClientApp.client_app,
    ],
    ids=["keep", "replace", "remove", "give"],
)
def test_a_keyring_without_a_backend_raises_the_secure_store_s_error(
    act: Callable[[KeyringClientApp], object],
) -> None:
    store = KeyringClientApp(keyring_without_a_backend())

    with pytest.raises(SecureStoreError, match="NoKeyringError"):
        act(store)


class _KeychainThatKeeps(InMemoryKeyring):
    """A secure store that refuses each removal as keyring's macOS backend reports it."""

    def delete_password(self, service: str, username: str) -> None:
        message = f"Can't delete password in keychain: {service}, {username}"
        raise PasswordDeleteError(message)


def test_a_store_that_refuses_a_removal_and_still_gives_the_app_raises_the_store_s_error() -> None:
    store = KeyringClientApp(_KeychainThatKeeps())
    store.keep_secret(OLD.client_id, OLD.client_secret)

    with pytest.raises(SecureStoreError, match="remove"):
        store.remove_secret()

    assert store.client_app() == OLD


class _QuotingKeyring(InMemoryKeyring):
    """A secure store whose refusal quotes the text that PACHA handed it."""

    def set_password(self, service: str, username: str, password: str) -> None:
        message = f"{service} {username} refused {password}"
        raise PasswordSetError(message)


def test_the_store_s_error_leaves_out_the_secret_that_keyring_s_message_quotes() -> None:
    with pytest.raises(SecureStoreError) as refused:
        KeyringClientApp(_QuotingKeyring()).keep_secret(NEW.client_id, NEW.client_secret)

    assert NEW.client_secret not in str(refused.value)


@pytest.mark.parametrize("kept", [None, OLD], ids=["keeps-none", "keeps-the-old-app"])
def test_only_a_computer_that_keeps_an_app_takes_the_folder_s_after_an_update(
    places: Places, kept: ClientApp | None
) -> None:
    # A volunteer's computer keeps no app and opens no coordinators' folder (UC-13 V13.2).
    if kept is not None:
        places.store.keep_secret(kept.client_id, kept.client_secret)
    places.folder.keep_secret(NEW.client_id, NEW.client_secret)

    started = follow_folder_app(places.store, lambda: places.folder, InlineApart())

    assert (started, places.store.client_app()) == (kept is not None, kept and NEW)


class _ChangedWhileRead(FakeFolderFiles):
    """A coordinators' folder during whose read she replaces or disconnects the app here."""

    def __init__(self, change: Callable[[], None]) -> None:
        super().__init__()
        self._change = change

    def read(self, name: str) -> bytes | None:
        content = super().read(name)
        self._change()
        return content


@pytest.mark.parametrize("replacement", [NEW, None], ids=["replaced", "disconnected"])
def test_an_app_that_she_changes_while_the_folder_is_read_stays_changed(
    replacement: ClientApp | None,
) -> None:
    store = KeyringClientApp(InMemoryKeyring())
    store.keep_secret(OLD.client_id, OLD.client_secret)

    def change() -> None:
        if replacement is None:
            store.remove_secret()
        else:
            store.replace_secret(replacement.client_id, replacement.client_secret)

    files = _ChangedWhileRead(change)
    files.write(CLIENT_APP_FILE, OLD.to_bytes())
    folder = FolderClientApp(files)

    shown = CurrentClientApp(store, folder).current()

    assert (shown, store.client_app()) == (replacement, replacement)


class _NeverRuns(InlineApart):
    """A thread apart that takes the work and has not run it yet."""

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        del name, work  # The test looks at the store before any thread runs the work.
        return True


def test_the_folder_is_read_on_the_thread_apart_and_not_before(places: Places) -> None:
    # The folder lies in the cloud store, so the core's thread must not wait for it (D-1059).
    places.store.keep_secret(OLD.client_id, OLD.client_secret)
    places.folder.keep_secret(NEW.client_id, NEW.client_secret)

    follow_folder_app(places.store, lambda: places.folder, _NeverRuns())

    assert places.store.client_app() == OLD
