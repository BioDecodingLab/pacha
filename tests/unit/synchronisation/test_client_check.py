"""What PACHA finds wrong with the organisation's client before anybody signs in (UC-46 E11).

Every reply is invented in the form that Google and Microsoft document; the nightly run asks the
real services with an invented client (``tests/integration/synchronisation/test_real_services.py``).
"""

from collections.abc import Mapping
from typing import Final

import pytest

from pacha.shared_kernel.dtos import ClientCheck, StorageClient
from pacha.shared_kernel.enumerations import ClientAudience, ClientProblem, StorageKind
from pacha.synchronisation.adapters.client_check import CLIENT_REFUSALS
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.adapters.store_changes import ApiReply
from pacha.synchronisation.adapters.web_accounts import WebAccounts
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from pacha.synchronisation.ports import CloudStoreError, CloudStoreUnreachableError
from tests.support.synchronisation import FakeCloudStore
from tests.support.web_sign_in import WEB_CLIENT, SignInWorld, chain_of

_GOOGLE: Final = StorageKind.GOOGLE_DRIVE
_ONE_DRIVE: Final = StorageKind.ONE_DRIVE
_WEB: Final = (_GOOGLE, _ONE_DRIVE)
_NO_PROBLEM: Final = ClientCheck(problems=frozenset(), page_to_open=None)
_CLIENTS_PAGE: Final = "https://console.developers.google.com/auth/clients"
_CONSENT_PAGE: Final = "https://console.cloud.google.com/apis/credentials/consent"
_AZURE_PAGE: Final = (
    "https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade"
)


def _google_refusal(code: str) -> ApiReply:
    return ApiReply(401, {"error": code, "error_description": "An invented reason."})


def _microsoft_refusal(code: int) -> ApiReply:
    return ApiReply(
        400,
        {
            "error": "invalid_request",
            "error_description": f"AADSTS{code}: An invented reason.",
            # Microsoft gives a list, whose first code names the refusal.
            "error_codes": [code, 90002],
            "correlation_id": "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607101",
        },
    )


_EMPTY_FIELDS: Final = {"error": "", "error_codes": [], "device_code": ""}
"""The fields that PACHA reads of either storage, each without a value."""

_REFUSALS: Final[Mapping[tuple[StorageKind, str], tuple[ApiReply, str]]] = {
    (_GOOGLE, "invalid_client"): (_google_refusal("invalid_client"), _CLIENTS_PAGE),
    (_GOOGLE, "invalid_request"): (_google_refusal("invalid_request"), _CLIENTS_PAGE),
    (_GOOGLE, "deleted_client"): (_google_refusal("deleted_client"), _CLIENTS_PAGE),
    (_ONE_DRIVE, "AADSTS50059"): (_microsoft_refusal(50059), _AZURE_PAGE),
    (_ONE_DRIVE, "AADSTS700016"): (_microsoft_refusal(700016), _AZURE_PAGE),
}
"""Each refusal of the table, as the storage writes it, with the page that mends the client."""


def _check(
    world: SignInWorld, storage: StorageKind, client: StorageClient = WEB_CLIENT
) -> ClientCheck:
    """Ask about a client on a computer whose rclone does not run, which the check never needs."""
    web = WebAccounts(None, world.services())
    return RcloneStorageProvider(FakeCloudStore(), (), web=web).check_client(storage, client)


def _world_that_answers(storage: StorageKind, reply: ApiReply) -> SignInWorld:
    world = SignInWorld()
    world.client_replies[WEB_STORAGES[storage].client_question.address] = reply
    return world


# The storage's answer ---------------------------------------------------------------------------


@pytest.mark.parametrize("storage", _WEB)
def test_a_client_that_the_storage_recognises_has_no_problem(storage: StorageKind) -> None:
    assert _check(SignInWorld(), storage) == _NO_PROBLEM


@pytest.mark.parametrize(
    ("storage", "reply", "page"),
    [(storage, *found) for (storage, _), found in _REFUSALS.items()],
    ids=[code for _, code in _REFUSALS],
)
def test_a_refused_client_is_not_recognised_and_opens_the_page_that_creates_it(
    storage: StorageKind, reply: ApiReply, page: str
) -> None:
    check = _check(_world_that_answers(storage, reply), storage)

    assert check == ClientCheck(
        problems=frozenset({ClientProblem.CLIENT_NOT_RECOGNISED}), page_to_open=page
    )


def test_each_refusal_that_pacha_knows_has_its_case_above() -> None:
    assert set(CLIENT_REFUSALS) == set(_REFUSALS)


@pytest.mark.parametrize(
    ("storage", "reply", "code"),
    [
        (_GOOGLE, _google_refusal("invalid_scope"), "invalid_scope"),
        (_ONE_DRIVE, _microsoft_refusal(50194), "AADSTS50194"),
    ],
    ids=["Google Drive", "OneDrive"],
)
def test_a_refusal_that_pacha_does_not_know_blames_no_client_and_names_only_its_code(
    storage: StorageKind, reply: ApiReply, code: str
) -> None:
    with pytest.raises(CloudStoreError, match=code) as caught:
        _check(_world_that_answers(storage, reply), storage)

    assert "An invented reason" not in chain_of(caught.value)


@pytest.mark.parametrize("storage", _WEB)
@pytest.mark.parametrize(
    "reply",
    [
        ApiReply(200, {}),
        ApiReply(302, {}),
        ApiReply(503, {}),
        ApiReply(200, _EMPTY_FIELDS),
        ApiReply(400, _EMPTY_FIELDS),
    ],
    ids=["page", "redirect", "failure", "empty answer", "empty refusal"],
)
def test_an_answer_that_is_not_the_storage_s_own_tells_nothing_of_the_client(
    storage: StorageKind, reply: ApiReply
) -> None:
    with pytest.raises(CloudStoreError, match=str(reply.status)):
        _check(_world_that_answers(storage, reply), storage)


@pytest.mark.parametrize("storage", _WEB)
@pytest.mark.parametrize("status", [200, 400])
def test_an_answer_that_pacha_cannot_read_leaves_its_words_out_of_the_error(
    storage: StorageKind, status: int
) -> None:
    unread = {field: ["An invented reason"] for field in ("error", "error_codes", "device_code")}

    with pytest.raises(CloudStoreError) as caught:
        _check(_world_that_answers(storage, ApiReply(status, unread)), storage)

    assert "An invented reason" not in chain_of(caught.value)


@pytest.mark.parametrize("storage", _WEB)
def test_a_silent_storage_is_no_problem_of_the_client(storage: StorageKind) -> None:
    world = SignInWorld(client_replies={})

    with pytest.raises(CloudStoreUnreachableError):
        _check(world, storage)


def test_a_network_drive_has_no_client_to_check() -> None:
    with pytest.raises(CloudStoreError, match="no accounts"):
        _check(SignInWorld(), StorageKind.NETWORK_DRIVE)


# PACHA's question -------------------------------------------------------------------------------


def test_google_reads_the_identifier_and_the_secret_beside_a_token_of_nobody() -> None:
    world = SignInWorld()

    _check(world, _GOOGLE)

    ((address, fields),) = world.asked
    assert address == "https://oauth2.googleapis.com/token"
    token = fields.pop("refresh_token")
    assert token not in ("", WEB_CLIENT.secret)
    assert fields == {
        "grant_type": "refresh_token",
        "client_id": WEB_CLIENT.client_id,
        "client_secret": WEB_CLIENT.secret,
    }


@pytest.mark.parametrize("secret", [None, ""])
def test_a_google_client_without_a_secret_is_asked_about_without_the_field(
    secret: str | None,
) -> None:
    world = SignInWorld()

    _check(world, _GOOGLE, WEB_CLIENT.model_copy(update={"secret": secret}))

    ((_, fields),) = world.asked
    assert "client_secret" not in fields


def test_microsoft_reads_the_identifier_and_never_the_secret() -> None:
    world = SignInWorld()

    _check(world, _ONE_DRIVE)

    assert world.asked == [
        (
            "https://login.microsoftonline.com/common/oauth2/v2.0/devicecode",
            {
                "client_id": WEB_CLIENT.client_id,
                "scope": "Files.ReadWrite.All User.Read offline_access",
            },
        )
    ]


# The step that only the founder confirms ----------------------------------------------------------


@pytest.mark.parametrize(
    ("storage", "audience", "published"),
    [
        (_GOOGLE, ClientAudience.EXTERNAL, False),
        (_GOOGLE, None, False),
        (_GOOGLE, ClientAudience.INTERNAL, True),
        (_ONE_DRIVE, None, True),
        (_ONE_DRIVE, ClientAudience.EXTERNAL, True),
    ],
    ids=["external", "unnamed", "internal", "azure", "azure with a leftover audience"],
)
def test_only_a_google_client_open_to_everyone_waits_for_the_founder_to_confirm_it_published(
    storage: StorageKind,
    audience: ClientAudience | None,
    published: bool,  # noqa: FBT001  # A parameter of the table above.
) -> None:
    client = WEB_CLIENT.model_copy(update={"audience": audience, "published_confirmed": False})

    check = _check(SignInWorld(), storage, client)

    unpublished = ClientCheck(
        problems=frozenset({ClientProblem.CLIENT_NOT_PUBLISHED}), page_to_open=_CONSENT_PAGE
    )
    assert check == (_NO_PROBLEM if published else unpublished)


def test_the_page_mends_the_client_before_the_step_that_publishes_it() -> None:
    world = _world_that_answers(_GOOGLE, _google_refusal("invalid_client"))
    client = WEB_CLIENT.model_copy(update={"published_confirmed": False})

    check = _check(world, _GOOGLE, client)

    assert check == ClientCheck(
        problems=frozenset(
            {ClientProblem.CLIENT_NOT_RECOGNISED, ClientProblem.CLIENT_NOT_PUBLISHED}
        ),
        page_to_open=_CLIENTS_PAGE,
    )
