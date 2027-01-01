"""A real rclone asks for the sign-in, keeps the token and ends the page (D-263, D-264).

rclone runs as PACHA starts it, and a web server on the loopback address plays the storage: it
hands out the tokens and names the account. No test reaches Google or Microsoft, for which the
agents hold no account (choice 6 of the test strategy).

rclone's page has one fixed port on a computer, so these tests take turns at it through
``alone_at_rclone_page`` (D-1119).
"""

import dataclasses
import json
import logging
import shutil
import time
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.adapters.browser import Browser
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from pacha.synchronisation.adapters.rclone_sign_in import stop_open_sign_in
from pacha.synchronisation.adapters.store_changes import ApiReply, ProviderApi, RcloneCalls
from pacha.synchronisation.adapters.web_accounts import (
    WebAccounts,
    WebServices,
    api_of,
    status_of,
)
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from pacha.synchronisation.ports import (
    ClientNotRecognisedError,
    CloudStoreError,
    SignInRefusedError,
)
from tests.support.shared_folder_replies import ReadingApi
from tests.support.storage_server import (
    CONSENT,
    PersonAtPage,
    StorageServer,
    at_server,
    served_storage,
)
from tests.support.web_sign_in import ACCOUNTS, WEB_CLIENT, alone_at_rclone_page

_WEB: Final = (StorageKind.GOOGLE_DRIVE, StorageKind.ONE_DRIVE)
_LOOK_SECONDS: Final = 0.05


@dataclasses.dataclass
class _Quitter(Browser):
    """A person who quits PACHA while the page is open."""

    control: RcloneCalls

    def open(self, address: str) -> None:
        """Leave the page, and stop the sign-in as the end of the core does."""
        del address
        stop_open_sign_in(self.control)


@dataclasses.dataclass
class _LocalApi(ReadingApi):
    """Sends the calls of the storage's real API to the test's server, with rclone's token."""

    real: ProviderApi
    address: str

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Ask the test's server for the same resource."""
        return self.real.get(at_server(url, self.address), params)


@pytest.fixture
def storage(rclone_control: RcloneControl) -> Iterator[StorageServer]:
    """Serve a storage, whose page only this test may open meanwhile."""
    with alone_at_rclone_page(rclone_control), served_storage() as served:
        yield served


def _accounts(control: RcloneControl, storage: StorageServer, person: Browser) -> WebAccounts:
    return WebAccounts(
        control,
        WebServices(
            browser=person,
            pause=lambda _: time.sleep(_LOOK_SECONDS),
            api=lambda calls, remote: _LocalApi(api_of(calls, remote), storage.address),
            status=lambda url: status_of(at_server(url, storage.address)),
            storages=storage.rows(),
        ),
    )


def _kept(control: RcloneControl) -> dict[str, object]:
    """Read every remote of rclone's configuration file."""
    return control.call("config/dump", {})


@pytest.mark.parametrize(
    ("kind", "drive"),
    [
        (StorageKind.GOOGLE_DRIVE, {}),
        (StorageKind.ONE_DRIVE, {"drive_id": "b!drive", "drive_type": "business"}),
    ],
)
def test_a_finished_sign_in_leaves_one_remote_with_its_token_in_rclone_s_file(
    kind: StorageKind,
    drive: dict[str, str],
    rclone_control: RcloneControl,
    storage: StorageServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    person = PersonAtPage(CONSENT)
    accounts = _accounts(rclone_control, storage, person)

    with caplog.at_level(logging.DEBUG):
        account = accounts.signed_in_account(kind, WEB_CLIENT)

    ((name, settings),) = _kept(rclone_control).items()
    config = Path(str(rclone_control.call("config/paths", {})["config"])).read_text("utf-8")
    accounts.forget_account(kind, account)
    assert account == ACCOUNTS[kind]
    assert name == WEB_STORAGES[kind].remote_of(account)
    assert isinstance(settings, dict)
    assert settings.items() >= {**WEB_STORAGES[kind].settings, **drive}.items()
    (token,) = storage.tokens
    assert json.loads(settings["token"])["access_token"] == token
    # The trial remote and its copy of the token are gone.
    assert config.count(token) == 1
    assert token not in caplog.text
    assert not _kept(rclone_control)


def test_each_storage_s_page_asks_for_the_access_that_pacha_names(
    rclone_control: RcloneControl, storage: StorageServer
) -> None:
    person = PersonAtPage(CONSENT)
    accounts = _accounts(rclone_control, storage, person)
    asked = {}

    for kind in _WEB:
        account = accounts.signed_in_account(kind, WEB_CLIENT)
        accounts.forget_account(kind, account)
        asked[kind] = person.asked["scope"]
        assert person.asked["client_id"] == WEB_CLIENT.client_id

    assert asked == {
        StorageKind.GOOGLE_DRIVE: "https://www.googleapis.com/auth/drive",
        StorageKind.ONE_DRIVE: "Files.ReadWrite.All User.Read offline_access",
    }


def test_a_second_sign_in_of_an_account_replaces_its_token(
    rclone_control: RcloneControl, storage: StorageServer
) -> None:
    accounts = _accounts(rclone_control, storage, PersonAtPage(CONSENT))
    kind = StorageKind.GOOGLE_DRIVE
    accounts.signed_in_account(kind, WEB_CLIENT)

    account = accounts.signed_in_account(kind, WEB_CLIENT)

    (settings,) = _kept(rclone_control).values()
    accounts.forget_account(kind, account)
    assert isinstance(settings, dict)
    assert json.loads(settings["token"])["access_token"] == storage.tokens[1]


@pytest.mark.parametrize(
    ("kind", "sent_back", "blocked"),
    [
        (StorageKind.GOOGLE_DRIVE, {"error": "access_denied"}, False),
        (StorageKind.GOOGLE_DRIVE, {"error": "admin_policy_enforced"}, True),
        (StorageKind.ONE_DRIVE, {"error": "access_denied"}, False),
        (
            StorageKind.ONE_DRIVE,
            {
                "error": "access_denied",
                "error_description": "the user canceled the authentication",
            },
            False,
        ),
        (
            StorageKind.ONE_DRIVE,
            {
                "error": "access_denied",
                "error_description": "AADSTS90094: An administrator must consent first.",
            },
            True,
        ),
    ],
    ids=[
        "Google, declined",
        "Google, blocked",
        "Microsoft, declined",
        "Microsoft, declined with a description",
        "Microsoft, blocked",
    ],
)
def test_a_refusal_on_the_storage_s_page_reaches_pacha_through_rclone(
    kind: StorageKind,
    sent_back: dict[str, str],
    blocked: bool,  # noqa: FBT001  # A parameter of the table above.
    rclone_control: RcloneControl,
    storage: StorageServer,
) -> None:
    accounts = _accounts(rclone_control, storage, PersonAtPage(sent_back))

    with pytest.raises(SignInRefusedError):
        accounts.signed_in_account(kind, WEB_CLIENT)

    assert accounts.access_reach(kind).blocked_by_administrator is blocked
    assert not storage.tokens
    assert not _kept(rclone_control)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"secret": None}, "invalid_request"),
        ({"secret": "another-client-secret"}, "invalid_client"),
        ({"client_id": "another-client.example.org"}, "invalid_client"),
    ],
    ids=["no secret", "a wrong secret", "an unknown identifier"],
)
def test_a_client_that_google_s_token_service_refuses_is_not_recognised(
    change: dict[str, str | None],
    code: str,
    rclone_control: RcloneControl,
    storage: StorageServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    accounts = _accounts(rclone_control, storage, PersonAtPage(CONSENT))
    client = WEB_CLIENT.model_copy(update=change)

    with (
        caplog.at_level(logging.DEBUG, logger="pacha"),
        pytest.raises(ClientNotRecognisedError, match=f"with {code}$"),
    ):
        accounts.signed_in_account(StorageKind.GOOGLE_DRIVE, client)

    assert caplog.messages == [f"GoogleDrive refused a sign-in with {code}"]
    assert not storage.tokens
    assert not _kept(rclone_control)


@pytest.mark.parametrize("kind", _WEB)
def test_the_exchange_and_the_renewal_of_a_token_carry_the_client_s_secret(
    kind: StorageKind, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = shutil.which("rclone")
    assert binary is not None, "the cloud store's tests need rclone on the PATH (D-263)"
    with served_storage() as storage:
        # rclone renews this token at its next use, and then asks the real storage for the quota.
        # Its proxy ends that request on this computer; Go sends no loopback request to a proxy.
        storage.lifetime = 5
        monkeypatch.setenv("HTTPS_PROXY", storage.address)
        monkeypatch.setenv("RCLONE_LOW_LEVEL_RETRIES", "1")
        with RcloneDaemon(Path(binary), tmp_path / "rclone.conf") as control:
            accounts = _accounts(control, storage, PersonAtPage(CONSENT))
            with alone_at_rclone_page(control):
                account = accounts.signed_in_account(kind, WEB_CLIENT)
            remote = WEB_STORAGES[kind].remote_of(account)
            with pytest.raises(CloudStoreError, match="Bad Gateway"):
                control.call("operations/about", {"fs": f"{remote}:"})

    client = (WEB_CLIENT.client_id, WEB_CLIENT.secret)
    assert [(asked.client_id, asked.secret) for asked in storage.accepted] == [client, client]
    assert [asked.kind for asked in storage.accepted] == ["authorization_code", "refresh_token"]


def test_a_stopped_sign_in_ends_and_frees_the_page_for_the_next(
    rclone_control: RcloneControl, storage: StorageServer
) -> None:
    kind = StorageKind.GOOGLE_DRIVE

    with pytest.raises(SignInRefusedError, match="stopped"):
        _accounts(rclone_control, storage, _Quitter(rclone_control)).signed_in_account(
            kind, WEB_CLIENT
        )

    accounts = _accounts(rclone_control, storage, PersonAtPage(CONSENT))
    account = accounts.signed_in_account(kind, WEB_CLIENT)
    accounts.forget_account(kind, account)
    assert account == ACCOUNTS[kind]
