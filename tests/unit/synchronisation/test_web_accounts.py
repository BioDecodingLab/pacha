"""The sign-in to Google Drive and OneDrive, their places, their access and their connection.

Every reply is invented in the form that rclone v1.76.0 and the storages' documentation give; no
test here reaches a real storage (choice 6 of the test strategy).
"""

import json
import logging
from collections.abc import Callable
from io import BytesIO
from typing import Final

import pytest
import requests

from pacha.shared_kernel.dtos import ConnectionState, StorageAccess, StoragePlace
from pacha.shared_kernel.enumerations import ClientAudience, PlaceKind, StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId, StoragePlaceId
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.adapters.rclone_sign_in import SIGN_IN_SECONDS, TRIAL_REMOTE
from pacha.synchronisation.adapters.store_changes import DRIVE_API, GRAPH_API, ApiReply
from pacha.synchronisation.adapters.web_accounts import WebAccounts, api_of
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from pacha.synchronisation.ports import (
    ClientNotRecognisedError,
    CloudStoreError,
    CloudStoreUnreachableError,
    ListingOccasion,
    ProgramInterfaceNotSwitchedOnError,
    SignInRefusedError,
)
from tests.support.synchronisation import FakeCloudStore
from tests.support.web_sign_in import (
    ACCOUNTS,
    DECLINED,
    PAGE,
    RENEWED_TOKEN,
    STOPPED,
    TOKEN,
    WEB_CLIENT,
    SignInRclone,
    SignInWorld,
    StorageServers,
    chain_of,
    refused_with,
    token_text,
)

_GOOGLE: Final = StorageKind.GOOGLE_DRIVE
_ONE_DRIVE: Final = StorageKind.ONE_DRIVE
_WEB: Final = (_GOOGLE, _ONE_DRIVE)
_BOTH_ANSWER: Final = ConnectionState(network_answers=True, storage_answers=True)
_ONLY_NETWORK: Final = ConnectionState(network_answers=True, storage_answers=False)
_NOTHING: Final = ConnectionState(network_answers=False, storage_answers=False)
_ABOUT: Final = f"{DRIVE_API}about"
_ME: Final = f"{GRAPH_API}me"
_MY_DRIVE: Final = f"{GRAPH_API}me/drive"


# A storage's words that hold what no log line and no error may repeat (QA-0).
_QUOTED: Final = f"{ACCOUNTS[StorageKind.ONE_DRIVE]} {WEB_CLIENT.secret} {TOKEN}"

# A folder without an identifier, which PACHA cannot read, so it reaches the error path.
_STRANGER_S_FOLDER: Final = {
    "name": "Fotos de la boda",
    "remoteItem": {"name": "Fotos de la boda"},
}


def _accounts(world: SignInWorld) -> WebAccounts:
    return WebAccounts(world.rclone, world.services())


def _place(path: str, name: str, kind: PlaceKind) -> StoragePlace:
    return StoragePlace(place=StoragePlaceId(path), name=name, kind=kind)


def _failure_of(act: Callable[[], object]) -> Exception:
    with pytest.raises(CloudStoreError) as caught:
        act()
    return caught.value


# signed_in_account ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("storage", "asked"),
    [
        (_GOOGLE, {"type": "drive", "scope": "drive"}),
        (
            _ONE_DRIVE,
            {
                "type": "onedrive",
                "access_scopes": "Files.ReadWrite.All User.Read offline_access",
                "drive_id": "b!drive",
                "drive_type": "business",
            },
        ),
    ],
    ids=["Google Drive", "OneDrive"],
)
def test_a_sign_in_gives_the_storage_s_account_and_keeps_one_remote_for_it(
    storage: StorageKind, asked: dict[str, str]
) -> None:
    world = SignInWorld()

    account = _accounts(world).signed_in_account(storage, WEB_CLIENT)

    assert account == ACCOUNTS[storage]
    (name,) = world.rclone.remotes
    kept = world.rclone.remotes[name]
    assert name != TRIAL_REMOTE
    token = json.loads(str(kept.pop("token")))["access_token"]
    client = {"client_id": WEB_CLIENT.client_id, "client_secret": WEB_CLIENT.secret}
    assert (kept, token) == ({**asked, **client}, TOKEN)


def test_pacha_opens_the_page_once_and_keeps_rclone_from_opening_it() -> None:
    world = SignInWorld(SignInRclone(looks_before_page=3))

    _accounts(world).signed_in_account(_GOOGLE, WEB_CLIENT)

    assert world.person.pages == [PAGE]
    assert world.rclone.answer["parameters"] == {"config_auth_no_browser": "true"}
    assert world.rclone.answer["opt"] == {
        "nonInteractive": True,
        "continue": True,
        "state": "*oauth-islocal,,,",
        "result": "true",
    }


@pytest.mark.parametrize("mail", [None, ""])
def test_a_microsoft_account_without_a_mailbox_goes_by_its_principal_name(mail: str | None) -> None:
    world = SignInWorld()
    world.replies[_ME] = ApiReply(200, {"mail": mail, "userPrincipalName": "lia@example.com"})

    assert _accounts(world).signed_in_account(_ONE_DRIVE, WEB_CLIENT) == "lia@example.com"


def test_a_client_without_a_secret_sends_an_empty_one() -> None:
    world = SignInWorld()
    client = WEB_CLIENT.model_copy(update={"secret": None})

    _accounts(world).signed_in_account(_GOOGLE, client)

    assert [kept["client_secret"] for kept in world.rclone.remotes.values()] == [""]


def test_the_name_of_a_remote_hides_the_account_and_tells_accounts_and_storages_apart() -> None:
    lia, ana = StorageAccountId("lia@example.org"), StorageAccountId("ana@example.org")

    names = [WEB_STORAGES[storage].remote_of(each) for storage in _WEB for each in (lia, ana)]

    assert len(set(names)) == len(names)
    assert not any("lia" in name or "ana" in name for name in names)
    assert names[0] == WEB_STORAGES[_GOOGLE].remote_of(lia)


def test_a_finished_sign_in_counts_when_rclone_fails_to_delete_the_trial() -> None:
    world = SignInWorld(SignInRclone(silent_on="config/delete"))

    assert _accounts(world).signed_in_account(_GOOGLE, WEB_CLIENT) == ACCOUNTS[_GOOGLE]


# a sign-in without an account -------------------------------------------------------------------


@pytest.mark.parametrize("storage", _WEB)
@pytest.mark.parametrize(
    "status", [None, 302, 503], ids=["silent", "a web filter's redirect", "a failure of its own"]
)
def test_a_sign_in_to_a_storage_that_does_not_answer_opens_no_page(
    storage: StorageKind, status: int | None
) -> None:
    world = SignInWorld()
    address = WEB_STORAGES[storage].account_address
    del world.statuses[address]
    if status is not None:
        world.statuses[address] = status

    with pytest.raises(CloudStoreUnreachableError):
        _accounts(world).signed_in_account(storage, WEB_CLIENT)

    assert not world.person.pages
    assert not world.rclone.calls


@pytest.mark.parametrize("storage", _WEB)
@pytest.mark.parametrize(
    "words",
    [DECLINED, STOPPED],
    ids=["declined", "stopped as PACHA quits"],
)
def test_a_refused_sign_in_leaves_the_account_s_earlier_remote_as_it_was(
    storage: StorageKind, words: str
) -> None:
    world = SignInWorld()
    accounts = _accounts(world)
    accounts.signed_in_account(storage, WEB_CLIENT)
    before = {name: dict(kept) for name, kept in world.rclone.remotes.items()}
    world.rclone.failure = words

    with pytest.raises(SignInRefusedError):
        accounts.signed_in_account(storage, WEB_CLIENT)

    assert world.rclone.remotes == before
    assert not accounts.access_reach(storage).blocked_by_administrator


def test_a_sign_in_whose_drive_onedrive_does_not_name_keeps_the_account_s_earlier_remote() -> None:
    world = SignInWorld()
    accounts = _accounts(world)
    accounts.signed_in_account(_ONE_DRIVE, WEB_CLIENT)
    before = {name: dict(kept) for name, kept in world.rclone.remotes.items()}
    world.replies[_MY_DRIVE] = ApiReply(404, {"error": {"code": "itemNotFound"}})

    _failure_of(lambda: accounts.signed_in_account(_ONE_DRIVE, WEB_CLIENT))

    assert world.rclone.remotes == before


def test_a_declined_sign_in_stays_declined_when_rclone_fails_to_delete_the_trial() -> None:
    world = SignInWorld(SignInRclone(failure=DECLINED, silent_on="config/delete"))

    with pytest.raises(SignInRefusedError, match="declined"):
        _accounts(world).signed_in_account(_GOOGLE, WEB_CLIENT)


@pytest.mark.parametrize(
    ("storage", "code"),
    [
        (_GOOGLE, "admin_policy_enforced"),
        (_GOOGLE, "org_internal"),
        (_ONE_DRIVE, "AADSTS90094"),
        (_ONE_DRIVE, "AADSTS90095"),
        (_ONE_DRIVE, "AADSTS50105"),
        (_ONE_DRIVE, "AADSTS53003"),
    ],
)
def test_a_block_shows_in_the_reach_of_its_storage_until_the_next_sign_in(
    storage: StorageKind, code: str
) -> None:
    world = SignInWorld(SignInRclone(failure=refused_with(f"{code}: closed to this client")))
    accounts = _accounts(world)
    (other,) = set(_WEB) - {storage}

    with pytest.raises(SignInRefusedError):
        accounts.signed_in_account(storage, WEB_CLIENT)

    assert accounts.access_reach(storage).blocked_by_administrator
    assert not accounts.access_reach(other).blocked_by_administrator
    world.rclone.failure = DECLINED
    with pytest.raises(SignInRefusedError):
        accounts.signed_in_account(storage, WEB_CLIENT)
    assert not accounts.access_reach(storage).blocked_by_administrator


@pytest.mark.parametrize(
    ("storage", "audience", "may_be_full"),
    [
        (_GOOGLE, ClientAudience.EXTERNAL, True),
        (_GOOGLE, None, True),
        (_GOOGLE, ClientAudience.INTERNAL, False),
        (_ONE_DRIVE, None, False),
    ],
    ids=["external", "unnamed", "internal", "azure"],
)
def test_a_page_without_an_answer_may_mean_a_full_client_only_where_google_counts_people(
    storage: StorageKind,
    audience: ClientAudience | None,
    may_be_full: bool,  # noqa: FBT001  # A parameter of the table above.
) -> None:
    world = SignInWorld()
    world.person.away = True
    accounts = _accounts(world)

    with pytest.raises(SignInRefusedError):
        accounts.signed_in_account(storage, WEB_CLIENT.model_copy(update={"audience": audience}))

    assert accounts.access_reach(storage).client_may_be_full is may_be_full


@pytest.mark.parametrize(
    ("words", "may_be_full"),
    [
        (STOPPED, True),
        (DECLINED, False),
        (refused_with("admin_policy_enforced"), False),
        ('failed to get token: oauth2: "invalid_client"', False),
    ],
    ids=["stopped", "declined", "blocked", "client refused"],
)
def test_a_reason_that_google_gave_rules_a_full_client_out(
    words: str,
    may_be_full: bool,  # noqa: FBT001  # A parameter of the table above.
) -> None:
    world = SignInWorld(SignInRclone(failure=words))
    accounts = _accounts(world)

    with pytest.raises((SignInRefusedError, CloudStoreError)):
        accounts.signed_in_account(_GOOGLE, WEB_CLIENT)

    assert accounts.access_reach(_GOOGLE).client_may_be_full is may_be_full


def test_a_full_client_of_google_says_nothing_of_a_client_of_microsoft() -> None:
    accounts = _accounts(SignInWorld(SignInRclone(failure=STOPPED)))

    with pytest.raises(SignInRefusedError):
        accounts.signed_in_account(_GOOGLE, WEB_CLIENT)

    assert not accounts.access_reach(_ONE_DRIVE).client_may_be_full


def test_the_next_sign_in_forgets_that_the_client_may_be_full() -> None:
    world = SignInWorld(SignInRclone(failure=STOPPED))
    accounts = _accounts(world)
    with pytest.raises(SignInRefusedError):
        accounts.signed_in_account(_GOOGLE, WEB_CLIENT)
    world.rclone.failure = ""

    accounts.signed_in_account(_GOOGLE, WEB_CLIENT)

    assert not accounts.access_reach(_GOOGLE).client_may_be_full


def test_an_organisation_that_closes_drive_s_api_blocks_the_access_and_leaves_no_token() -> None:
    world = SignInWorld()
    # Drive may list several reasons in one answer, and the block need not come first.
    reasons = [{"reason": "forbidden"}, {"reason": "domainPolicy"}]
    world.replies[_ABOUT] = ApiReply(403, {"error": {"code": 403, "errors": reasons}})
    accounts = _accounts(world)

    with pytest.raises(SignInRefusedError):
        accounts.signed_in_account(_GOOGLE, WEB_CLIENT)

    assert accounts.access_reach(_GOOGLE).blocked_by_administrator
    assert not world.rclone.remotes


@pytest.mark.parametrize(
    ("refused", "code"),
    [
        ({"details": [{"reason": "SERVICE_DISABLED"}]}, "SERVICE_DISABLED"),
        ({"errors": [{"reason": "accessNotConfigured"}]}, "accessNotConfigured"),
        (
            {
                "errors": [{"reason": "accessNotConfigured"}],
                "details": [{"reason": "SERVICE_DISABLED"}],
            },
            "SERVICE_DISABLED",
        ),
    ],
    ids=["the newer form", "the older form", "both forms"],
)
def test_a_client_without_drive_s_interface_is_named_and_leaves_no_token(
    refused: dict[str, object], code: str, caplog: pytest.LogCaptureFixture
) -> None:
    world = SignInWorld()
    world.replies[_ABOUT] = ApiReply(403, {"error": {"code": 403, **refused}})
    accounts = _accounts(world)

    with pytest.raises(ProgramInterfaceNotSwitchedOnError):
        accounts.signed_in_account(_GOOGLE, WEB_CLIENT)

    assert caplog.messages == [f"GoogleDrive refused a sign-in with {code}"]
    assert not accounts.access_reach(_GOOGLE).blocked_by_administrator
    assert not world.rclone.remotes


@pytest.mark.parametrize(
    ("storage", "address", "reply", "code"),
    [
        (
            _GOOGLE,
            _ABOUT,
            ApiReply(403, {"error": {"code": 403, "errors": [{"reason": "rateLimitExceeded"}]}}),
            "rateLimitExceeded",
        ),
        (
            _ONE_DRIVE,
            _ME,
            ApiReply(403, {"error": {"code": "accessDenied", "message": _QUOTED}}),
            "accessDenied",
        ),
        (
            _ONE_DRIVE,
            _MY_DRIVE,
            ApiReply(404, {"error": {"code": "itemNotFound", "message": _QUOTED}}),
            "itemNotFound",
        ),
        (_GOOGLE, _ABOUT, ApiReply(503, {}), "503"),
        (_ONE_DRIVE, _ME, ApiReply(400, {"error": {"code": _QUOTED}}), "400"),
    ],
    ids=[
        "Drive's reason",
        "Graph's code for the account",
        "Graph's code for the drive",
        "an empty answer",
        "a code that quotes an account",
    ],
)
def test_any_other_refusal_of_the_api_is_the_storage_s_failure(
    storage: StorageKind,
    address: str,
    reply: ApiReply,
    code: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = SignInWorld()
    world.replies[address] = reply
    accounts = _accounts(world)

    with pytest.raises(CloudStoreError) as failed:
        accounts.signed_in_account(storage, WEB_CLIENT)

    assert failed.type is CloudStoreError
    assert caplog.messages == [f"{storage.value} refused a sign-in with {code}"]
    assert _QUOTED not in chain_of(failed.value)
    assert not accounts.access_reach(storage).blocked_by_administrator


def test_an_account_whose_address_holds_a_code_is_no_block() -> None:
    world = SignInWorld()
    world.replies[_ABOUT] = ApiReply(200, {"user": {"emailAddress": "org_internal@example.org"}})

    account = _accounts(world).signed_in_account(_GOOGLE, WEB_CLIENT)

    assert account == "org_internal@example.org"


def test_a_page_left_open_ends_after_four_minutes_and_frees_rclone_s_port() -> None:
    world = SignInWorld()
    world.person.away = True

    with pytest.raises(SignInRefusedError):
        _accounts(world).signed_in_account(_GOOGLE, WEB_CLIENT)

    assert world.stopwatch.seconds() == SIGN_IN_SECONDS == 240
    assert world.person.pages == [PAGE]
    assert world.rclone.calls[-2:] == ["config/oauthstop", "config/delete"]
    assert not world.rclone.remotes


@pytest.mark.parametrize("silent", ["job/status", "config/oauthstatus"])
def test_a_sign_in_that_loses_rclone_midway_still_closes_the_page(silent: str) -> None:
    world = SignInWorld(SignInRclone(silent_on=silent))

    _failure_of(lambda: _accounts(world).signed_in_account(_GOOGLE, WEB_CLIENT))

    assert world.rclone.calls[-2:] == ["config/oauthstop", "config/delete"]


@pytest.mark.parametrize("finished", [True, False], ids=["a command that ended", "one that runs"])
def test_a_sign_in_fails_once_a_later_run_of_rclone_answers_for_its_job(*, finished: bool) -> None:
    # rclone ended while the person read the page. The run that follows counts its commands from 1
    # again, so one of them carries the number of the sign-in (D-1114).
    other = {"executeId": "a later run", "finished": finished, "success": finished, "error": ""}
    world = SignInWorld(SignInRclone(odd={"job/status": other}))

    error = _failure_of(lambda: _accounts(world).signed_in_account(_GOOGLE, WEB_CLIENT))

    assert isinstance(error, CloudStoreUnreachableError)
    assert world.stopwatch.seconds() == 0
    assert not world.rclone.remotes


@pytest.mark.parametrize("asks", ["config_type", None], ids=["another question", "no question"])
def test_an_unexpected_reply_of_rclone_gets_no_answer(asks: str | None) -> None:
    world = SignInWorld(SignInRclone(asks=asks))

    _failure_of(lambda: _accounts(world).signed_in_account(_ONE_DRIVE, WEB_CLIENT))

    assert not world.rclone.answer


@pytest.mark.parametrize(
    ("command", "answer"),
    [
        ("config/create", {"State": TOKEN}),
        ("config/oauthstatus", {"authUrl": [TOKEN]}),
        (
            "job/status",
            {"executeId": "r", "finished": True, "success": True, "error": {"token": TOKEN}},
        ),
    ],
)
def test_an_answer_of_rclone_in_another_form_is_the_storage_s_failure(
    command: str, answer: dict[str, object]
) -> None:
    world = SignInWorld(SignInRclone(odd={command: answer}))

    error = _failure_of(lambda: _accounts(world).signed_in_account(_GOOGLE, WEB_CLIENT))

    assert TOKEN not in chain_of(error)


@pytest.mark.parametrize(
    ("storage", "address", "reply"),
    [
        (_GOOGLE, _ABOUT, {"user": {"emailAddress": ""}}),
        (_ONE_DRIVE, _ME, {"mail": None, "userPrincipalName": ""}),
        (_ONE_DRIVE, _MY_DRIVE, {"id": "", "driveType": "personal"}),
        (_ONE_DRIVE, _MY_DRIVE, {"id": "b!drive", "driveType": ""}),
        (_GOOGLE, _ABOUT, {"user": ACCOUNTS[_GOOGLE]}),
        (_ONE_DRIVE, _ME, {"mail": ACCOUNTS[_ONE_DRIVE]}),
        (_ONE_DRIVE, _MY_DRIVE, {"id": "b!drive", "name": ACCOUNTS[_ONE_DRIVE]}),
    ],
    ids=[
        "Google's account",
        "Microsoft's account",
        "OneDrive's identifier",
        "OneDrive's kind",
        "Google's account in another form",
        "Microsoft's account without its principal name",
        "OneDrive without its kind, under the account's name",
    ],
)
def test_an_answer_that_pacha_cannot_read_leaves_no_sign_in_and_no_account_in_the_error(
    storage: StorageKind, address: str, reply: dict[str, object]
) -> None:
    world = SignInWorld()
    world.replies[address] = ApiReply(200, reply)

    error = _failure_of(lambda: _accounts(world).signed_in_account(storage, WEB_CLIENT))

    assert not world.rclone.remotes
    assert ACCOUNTS[storage] not in chain_of(error)


@pytest.mark.parametrize("storage", _WEB)
@pytest.mark.parametrize(
    ("code", "meaning"),
    [
        ("invalid_client", ClientNotRecognisedError),
        ("invalid_request", ClientNotRecognisedError),
        ("unauthorized_client", ClientNotRecognisedError),
        ("invalid_grant", CloudStoreError),
        ("invalid_scope", CloudStoreError),
        ("deleted_client", CloudStoreError),
    ],
)
def test_each_code_of_the_token_service_gives_its_error_and_one_line_of_the_log(
    code: str,
    meaning: type[CloudStoreError],
    storage: StorageKind,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # The description quotes another code in rclone's words for a page, and the first code counts.
    words = f'failed to get token: oauth2: "{code}" "by remote server: access_denied: {_QUOTED}"'
    world = SignInWorld(SignInRclone(failure=words))

    accounts = _accounts(world)

    with pytest.raises(CloudStoreError) as failed:
        accounts.signed_in_account(storage, WEB_CLIENT)

    assert failed.type is meaning
    assert str(failed.value).endswith(f"with {code}")
    assert caplog.messages == [f"{storage.value} refused a sign-in with {code}"]
    assert _QUOTED not in chain_of(failed.value)


@pytest.mark.parametrize("code", ["unauthorized_client", "invalid_request"])
def test_a_client_that_the_storage_s_page_refuses_is_named_as_at_the_token_service(
    code: str, caplog: pytest.LogCaptureFixture
) -> None:
    world = SignInWorld(SignInRclone(failure=DECLINED.replace("access_denied", code)))

    with pytest.raises(ClientNotRecognisedError, match=f"with {code}$"):
        _accounts(world).signed_in_account(_ONE_DRIVE, WEB_CLIENT)

    assert caplog.messages == [f"OneDrive refused a sign-in with {code}"]


@pytest.mark.parametrize(
    "words",
    [
        f'failed to get token: oauth2: "{_QUOTED}"',
        f"failed to get token: oauth2: cannot fetch token: 500\nResponse: {_QUOTED}",
    ],
    ids=["no form of a code", "no code"],
)
def test_a_sign_in_that_fails_without_a_code_says_so_and_repeats_nothing(
    words: str, caplog: pytest.LogCaptureFixture
) -> None:
    world = SignInWorld(SignInRclone(failure=words))

    error = _failure_of(lambda: _accounts(world).signed_in_account(_GOOGLE, WEB_CLIENT))

    assert str(error).endswith("for a reason that names no code")
    assert _QUOTED not in chain_of(error)
    assert not caplog.messages


@pytest.mark.parametrize(
    "kept",
    [
        {"token": {"access_token": TOKEN}},
        {"token": f'{{"access_token": "{TOKEN}"'},
        {"token": json.dumps({"access_token": [TOKEN]})},
        {"token": json.dumps({"access_token": "", "refresh_token": TOKEN})},
    ],
    ids=["not a text", "not JSON", "another form", "an empty token"],
)
def test_no_log_line_and_no_error_repeats_a_token_that_pacha_cannot_read(
    kept: dict[str, object], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    rclone = SignInRclone(remotes={"pacha-drive-1": kept})

    error = _failure_of(lambda: api_of(rclone, "pacha-drive-1").get(_ABOUT, {"fields": "user"}))

    assert TOKEN not in chain_of(error)
    assert TOKEN not in caplog.text


def test_a_sign_in_writes_no_token_and_no_secret_to_the_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)

    _accounts(SignInWorld()).signed_in_account(_GOOGLE, WEB_CLIENT)

    assert TOKEN not in caplog.text
    assert str(WEB_CLIENT.secret) not in caplog.text


def test_a_forgotten_account_leaves_no_sign_in_on_the_computer() -> None:
    world = SignInWorld()
    accounts = _accounts(world)
    account = accounts.signed_in_account(_GOOGLE, WEB_CLIENT)

    accounts.forget_account(_GOOGLE, account)

    assert not world.rclone.remotes


# places_for -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("shared", "listed"),
    [
        (None, []),
        (
            [
                {"id": "0Afauna", "name": "Fauna", "kind": "drive#drive"},
                {"id": "0Aflora", "name": "Flora", "kind": "drive#drive"},
            ],
            [("0Afauna", "Fauna"), ("0Aflora", "Flora")],
        ),
    ],
    ids=["no shared drive", "two shared drives"],
)
def test_google_drive_lists_the_own_drive_and_then_each_shared_drive(
    shared: list[dict[str, str]] | None, listed: list[tuple[str, str]]
) -> None:
    world = SignInWorld(SignInRclone(shared_drives=shared))
    accounts = _accounts(world)
    account = accounts.signed_in_account(_GOOGLE, WEB_CLIENT)

    places = accounts.places_for(_GOOGLE, account)

    (remote,) = world.rclone.remotes
    assert places == [
        _place(f"{remote}/0Aroot", "Mi unidad", PlaceKind.OWN_DRIVE),
        *(_place(f"{remote}/{drive}", name, PlaceKind.SHARED_DRIVE) for drive, name in listed),
    ]


@pytest.mark.parametrize(
    ("named", "shown"),
    [({"name": "Archivos de Lia"}, "Archivos de Lia"), ({}, "OneDrive")],
    ids=["a name", "no name"],
)
def test_onedrive_lists_the_account_s_own_drive(named: dict[str, str], shown: str) -> None:
    world = SignInWorld()
    drive = {"id": "b!drive", "driveType": "personal", **named}
    world.replies[_MY_DRIVE] = ApiReply(200, drive)
    accounts = _accounts(world)
    account = accounts.signed_in_account(_ONE_DRIVE, WEB_CLIENT)

    places = accounts.places_for(_ONE_DRIVE, account)

    (remote,) = world.rclone.remotes
    assert places == [_place(f"{remote}/b!drive", shown, PlaceKind.OWN_DRIVE)]


def test_a_drive_without_an_identifier_is_no_place() -> None:
    world = SignInWorld()
    world.replies[f"{DRIVE_API}files/root"] = ApiReply(200, {"id": "", "name": "Mi unidad"})
    accounts = _accounts(world)
    account = accounts.signed_in_account(_GOOGLE, WEB_CLIENT)

    _failure_of(lambda: accounts.places_for(_GOOGLE, account))


@pytest.mark.parametrize(
    "listed",
    ["none", [{"id": "", "name": "Fauna"}]],
    ids=["another form", "a drive without an identifier"],
)
def test_a_list_of_shared_drives_that_pacha_cannot_read_is_the_storage_s_failure(
    listed: object,
) -> None:
    world = SignInWorld(SignInRclone(odd={"backend/command": {"result": listed}}))
    accounts = _accounts(world)
    account = accounts.signed_in_account(_GOOGLE, WEB_CLIENT)

    _failure_of(lambda: accounts.places_for(_GOOGLE, account))


@pytest.mark.parametrize("storage", _WEB)
@pytest.mark.parametrize("account", [None, StorageAccountId("ana@example.org")])
def test_an_account_that_never_signed_in_here_lists_no_place(
    storage: StorageKind, account: StorageAccountId | None
) -> None:
    accounts = _accounts(SignInWorld())
    accounts.signed_in_account(storage, WEB_CLIENT)

    _failure_of(lambda: accounts.places_for(storage, account))


# access_reach -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("storage", "wording"),
    [
        (_GOOGLE, "Permite ver y administrar todos tus archivos de Drive"),
        (
            _ONE_DRIVE,
            (
                "Permite que la aplicación lea, cree, actualice y elimine todos los archivos a "
                "los que puede tener acceso"
            ),
        ),
    ],
)
def test_the_reach_gives_the_storage_s_own_words(storage: StorageKind, wording: str) -> None:
    assert WebAccounts(None).access_reach(storage).wording == wording


# connection_state -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("storage", "statuses", "state"),
    [
        (_GOOGLE, {_ABOUT: 401}, _BOTH_ANSWER),
        (_ONE_DRIVE, {_ME: 401}, _BOTH_ANSWER),
        (_GOOGLE, {_ABOUT: 299}, _BOTH_ANSWER),
        (_GOOGLE, {_ABOUT: 300}, _ONLY_NETWORK),
        (_GOOGLE, {_ABOUT: 399}, _ONLY_NETWORK),
        (_GOOGLE, {_ABOUT: 400}, _BOTH_ANSWER),
        (_GOOGLE, {_ABOUT: 499}, _BOTH_ANSWER),
        (_GOOGLE, {_ABOUT: 500}, _ONLY_NETWORK),
        (_GOOGLE, {_ME: 401}, _ONLY_NETWORK),
        (_ONE_DRIVE, {_ABOUT: 503}, _ONLY_NETWORK),
        (_GOOGLE, {}, _NOTHING),
    ],
    ids=[
        "Google refuses without a token",
        "Microsoft refuses without a token",
        "the last success",
        "the first redirect",
        "the last redirect",
        "the first refusal",
        "the last refusal",
        "the first failure of the service",
        "only the other storage answers",
        "only the other storage answers, with a failure",
        "nothing answers",
    ],
)
def test_the_connection_tells_the_network_and_the_service_apart(
    storage: StorageKind, statuses: dict[str, int], state: ConnectionState
) -> None:
    accounts = _accounts(SignInWorld(statuses=statuses))

    assert accounts.connection_state(storage) == state


# the services of the running core ----------------------------------------------------------------


@pytest.fixture
def servers(monkeypatch: pytest.MonkeyPatch) -> StorageServers:
    """Put the storages' servers behind ``requests``, which the running core calls."""
    served = StorageServers()
    monkeypatch.setattr(
        requests.Session, "send", lambda _session, request, **_options: served.send(request)
    )
    return served


def _rclone_with_two_accounts(storage: StorageKind) -> SignInRclone:
    """Keep the sign-in of the storage's account beside another account's, whose token differs."""
    of = WEB_STORAGES[storage].remote_of
    return SignInRclone(
        remotes={
            of(StorageAccountId("ana@example.org")): {"token": token_text("the-token-of-ana")},
            of(StorageAccountId(ACCOUNTS[storage])): {"token": token_text(TOKEN)},
        }
    )


@pytest.mark.parametrize("storage", _WEB)
@pytest.mark.parametrize("accepted", [TOKEN, RENEWED_TOKEN], ids=["in force", "expired"])
def test_the_core_reads_the_places_with_the_account_s_token_and_renews_it(
    storage: StorageKind, accepted: str, servers: StorageServers
) -> None:
    servers.accepted = accepted
    accounts = WebAccounts(_rclone_with_two_accounts(storage))

    places = accounts.places_for(storage, StorageAccountId(ACCOUNTS[storage]))

    assert [place.kind for place in places] == [PlaceKind.OWN_DRIVE]


@pytest.mark.parametrize("storage", _WEB)
@pytest.mark.parametrize(
    "answer",
    [
        ApiReply(403, {"error": {"code": 403, "message": "Insufficient permissions"}}),
        ApiReply(200, {"files": [_STRANGER_S_FOLDER], "value": [_STRANGER_S_FOLDER]}),
    ],
    ids=["refused", "another form"],
)
def test_a_listing_of_shared_folders_that_fails_tells_neither_token_nor_folder(
    storage: StorageKind,
    answer: ApiReply,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def answered(_session: object, _request: object, **_options: object) -> requests.Response:
        response = requests.Response()
        response.status_code = answer.status
        response.raw = BytesIO(json.dumps(answer.body).encode())
        return response

    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(requests.Session, "send", answered)
    accounts = WebAccounts(_rclone_with_two_accounts(storage))
    account = StorageAccountId(ACCOUNTS[storage])

    error = _failure_of(lambda: accounts.shared_folders(storage, account, ListingOccasion.SIGN_IN))

    for told in (chain_of(error), caplog.text):
        assert TOKEN not in told
        assert "boda" not in told


@pytest.mark.parametrize("storage", _WEB)
def test_the_core_gives_up_on_a_silent_listing_after_ten_seconds(
    storage: StorageKind, monkeypatch: pytest.MonkeyPatch
) -> None:
    waited: list[object] = []

    def silent(_session: object, _request: object, **options: object) -> requests.Response:
        waited.append(options["timeout"])
        message = "no answer"
        raise requests.Timeout(message)

    monkeypatch.setattr(requests.Session, "send", silent)
    accounts = WebAccounts(_rclone_with_two_accounts(storage))
    account = StorageAccountId(ACCOUNTS[storage])

    _failure_of(lambda: accounts.shared_folders(storage, account, ListingOccasion.SIGN_IN))

    # A person waits before the screen, so one silence ends the look (UC-44 E4).
    assert waited == [10]


@pytest.mark.parametrize("storage", _WEB)
@pytest.mark.usefixtures("servers")
def test_the_core_asks_each_storage_whether_it_answers(storage: StorageKind) -> None:
    assert WebAccounts(None).connection_state(storage) == _BOTH_ANSWER


# a computer or a storage without a sign-in ------------------------------------------------------


def test_a_computer_without_rclone_signs_nobody_in() -> None:
    accounts = WebAccounts(None)

    _failure_of(lambda: accounts.signed_in_account(_GOOGLE, WEB_CLIENT))
    _failure_of(lambda: accounts.places_for(_GOOGLE, StorageAccountId(ACCOUNTS[_GOOGLE])))


def test_a_network_drive_has_no_account_to_sign_in_to() -> None:
    world = SignInWorld()

    _failure_of(lambda: _accounts(world).signed_in_account(StorageKind.NETWORK_DRIVE, WEB_CLIENT))

    assert not world.rclone.calls


# the port of the storage provider ---------------------------------------------------------------


@pytest.mark.parametrize("storage", _WEB)
def test_the_storage_provider_serves_a_web_storage_from_its_accounts(storage: StorageKind) -> None:
    world = SignInWorld(statuses={WEB_STORAGES[storage].account_address: 401})
    accounts = _accounts(world)
    # Any call that reached the network drives of this computer would fail on this store.
    provider = RcloneStorageProvider(FakeCloudStore(unreachable=True), (), web=accounts)

    account = provider.signed_in_account(storage, WEB_CLIENT)
    access = StorageAccess(storage=storage, client=WEB_CLIENT, account=account, login=None)

    assert account == ACCOUNTS[storage]
    assert provider.places_for(access) == accounts.places_for(storage, account)
    assert provider.access_reach(storage) == accounts.access_reach(storage)
    assert provider.connection_state(storage) == _BOTH_ANSWER
    provider.forget_account(storage, account)
    assert not world.rclone.remotes
