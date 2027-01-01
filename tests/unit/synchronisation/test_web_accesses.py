"""Who can open a folder of Google Drive or OneDrive, read and changed through each storage's API.

Two fakes play the storages by their public documents (``tests.support.web_accesses``), since the
agents hold no account of Google or Microsoft (choice 6 of the test strategy). The tests hold what
each kind of permission opens, what PACHA removes and where, and what it does when the storage
refuses a change or falls silent. The abuser tests of row RF-4 run the whole access check over the
same fakes.
"""

from collections.abc import Callable, Mapping
from typing import Final, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.adapters.store_changes import DRIVE_API, GRAPH_API, ApiChange, ApiReply
from pacha.synchronisation.adapters.web_accesses import (
    FolderAccesses,
    GoogleDriveAccesses,
    OneDriveAccesses,
)
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreTokenRefusedError,
    CloudStoreUnreachableError,
    FolderAccess,
    FolderAccessId,
    StoredFileMissingError,
)
from pacha.synchronisation.records import Audience
from tests.support.shared_folder_replies import ScriptedApi
from tests.support.web_accesses import (
    FOLDER,
    FakeGoogleDrive,
    FakeOneDrive,
    Silence,
    SilentError,
    core_store_over,
    drive_entry,
    graph_entry,
    graph_link_entry,
    graph_owner,
    refusal,
)

_IKER: Final = StorageAccountId("iker@example.org")
_GRETA: Final = StorageAccountId("greta@example.org")
_OLGA: Final = StorageAccountId("olga@example.org")
_DRIVE_ADDRESS: Final = f"{DRIVE_API}files/{FOLDER}"
_GRAPH_ADDRESS: Final = f"{GRAPH_API}drives/b%219x/items/{FOLDER}"
_SHARED_DRIVE: Final = "0AInvented"
_ALL_DRIVES: Final = {"supportsAllDrives": "true"}
"""The one parameter of each change that PACHA sends to Drive."""

type _Fake = FakeGoogleDrive | FakeOneDrive


def _accesses(fake: _Fake) -> FolderAccesses:
    """Give PACHA's side of the folder that the fake holds."""
    if isinstance(fake, FakeGoogleDrive):
        return GoogleDriveAccesses(fake, _DRIVE_ADDRESS)
    return OneDriveAccesses(fake, _GRAPH_ADDRESS)


def _access(
    name: str, audience: Audience, address: str | None, *, owner: bool = False
) -> FolderAccess:
    account = None if address is None else StorageAccountId(address)
    return FolderAccess(FolderAccessId(name), audience, account, owner=owner)


def _google(*addresses: str) -> FakeGoogleDrive:
    entries = [drive_entry("user", address) for address in addresses]
    return FakeGoogleDrive(entries={FOLDER: [drive_entry("user", _GRETA, "owner"), *entries]})


def _one_drive(*addresses: str) -> FakeOneDrive:
    entries = [graph_entry(address) for address in addresses]
    return FakeOneDrive(entries={FOLDER: [graph_owner(_GRETA), *entries]})


_BOTH: Final = pytest.mark.parametrize(
    "fake_with", [_google, _one_drive], ids=["google drive", "onedrive"]
)
"""Runs a test over the fake of each storage, whose folder Greta owns."""


def _of_iker(fake: _Fake) -> FolderAccess:
    """Give Iker's access as PACHA read it."""
    return next(access for access in _accesses(fake).read() if access.account == _IKER)


def test_each_kind_of_permission_of_drive_opens_the_folder_to_its_audience() -> None:
    fake = FakeGoogleDrive(
        entries={
            FOLDER: [
                drive_entry("user", _GRETA, "owner"),
                drive_entry("user", _IKER),
                drive_entry("group", "team@example.org"),
                drive_entry("domain", domain="example.org"),
                drive_entry("anyone"),
                drive_entry("aKindOfTomorrow"),
                # One entry with an empty address leaves the others of the folder read.
                drive_entry("user", ""),
                drive_entry("domain", domain="", id="p-empty"),
                # Neither the account that somebody deleted nor whoever sees the folder's name
                # alone opens it.
                drive_entry("user", "gone@example.org", deleted=True),
                drive_entry("user", "above@example.org", view="metadata"),
            ]
        }
    )

    assert _accesses(fake).read() == [
        _access(f"p-{_GRETA}", Audience.ACCOUNT, _GRETA, owner=True),
        _access(f"p-{_IKER}", Audience.ACCOUNT, _IKER),
        _access("p-team@example.org", Audience.GROUP, "team@example.org"),
        _access("p-domain", Audience.GROUP, "example.org"),
        _access("p-anyone", Audience.ANYONE, None),
        _access("p-aKindOfTomorrow", Audience.GROUP, None),
        _access("p-user", Audience.ACCOUNT, None),
        _access("p-empty", Audience.GROUP, None),
    ]


def test_each_link_of_onedrive_opens_the_folder_to_its_audience() -> None:
    fake = FakeOneDrive(
        entries={
            FOLDER: [
                graph_link_entry("anonymous", "anonymous", _IKER),
                # Graph's documented answers leave the scope out of both forms that follow.
                graph_link_entry("personal", None),
                graph_link_entry("people", None, _IKER, _OLGA),
                graph_link_entry("named", "users", _GRETA),
                graph_link_entry("emptied", "users"),
                graph_link_entry("company", "organization"),
                graph_link_entry("tomorrow", "aScopeOfTomorrow"),
                graph_link_entry("known", "existingAccess", _IKER),
                {**graph_link_entry("sent", "anonymous"), "invitation": {"email": _IKER}},
            ]
        }
    )

    assert _accesses(fake).read() == [
        _access("link-anonymous", Audience.ANYONE, None),
        _access("link-personal", Audience.ANYONE, None),
        _access("link-people", Audience.ACCOUNT, _IKER),
        _access("link-people", Audience.ACCOUNT, _OLGA),
        _access("link-named", Audience.ACCOUNT, _GRETA),
        _access("link-company", Audience.GROUP, None),
        _access("link-tomorrow", Audience.GROUP, None),
        _access("link-sent", Audience.ANYONE, None),
    ]


_BY_NAME: Final[Mapping[str, object]] = {
    "grantedToV2": {"user": {"displayName": "Iker"}, "siteUser": {"loginName": "Iker"}}
}
"""A holder as Graph's own examples give one: by name alone."""

_PERSONAL_LINK: Final[Mapping[str, object]] = {"link": {"webUrl": "https://x.test/s"}}
"""The link without a scope that a personal OneDrive writes into the entry of an invited person."""


@pytest.mark.parametrize(
    ("holder", "audience", "address"),
    [
        ({"grantedToV2": {"user": {"email": _IKER}}}, Audience.ACCOUNT, _IKER),
        (
            {
                "grantedToV2": {
                    "user": {"displayName": "Iker"},
                    "siteUser": {"loginName": f"i:0#.f|membership|{_IKER}"},
                }
            },
            Audience.ACCOUNT,
            _IKER,
        ),
        (
            {"grantedToV2": {"user": {"email": _IKER, "loginName": f"i:0#.f|membership|{_OLGA}"}}},
            Audience.ACCOUNT,
            _IKER,
        ),
        # Graph's own examples hold a name in «loginName», which names no account.
        (_BY_NAME, Audience.ACCOUNT, None),
        (
            {"grantedToV2": {"siteUser": {"loginName": "i:0#.f|membership|iker"}}},
            Audience.ACCOUNT,
            None,
        ),
        # The two logins that follow end in an address that is not the person's own.
        (
            {"grantedToV2": {"siteUser": {"loginName": "i:0h.f|membership|00037@live.com"}}},
            Audience.ACCOUNT,
            None,
        ),
        (
            {
                "grantedToV2": {
                    "siteUser": {"loginName": "i:0#.f|membership|iker_example.org#ext#@team.test"}
                }
            },
            Audience.ACCOUNT,
            None,
        ),
        # No page shows the three logins that follow, so PACHA takes no address from them.
        (
            {"grantedToV2": {"siteUser": {"loginName": f"i:0#.f|otherprovider|{_IKER}"}}},
            Audience.ACCOUNT,
            None,
        ),
        (
            {"grantedToV2": {"siteUser": {"loginName": f"x|i:0#.f|membership|{_IKER}"}}},
            Audience.ACCOUNT,
            None,
        ),
        (
            {"grantedToV2": {"siteUser": {"loginName": f"i:0#.f|membership|{_IKER}|x"}}},
            Audience.ACCOUNT,
            None,
        ),
        ({"grantedTo": {"user": {"email": _IKER}}}, Audience.ACCOUNT, _IKER),
        ({"invitation": {"email": _IKER}}, Audience.ACCOUNT, _IKER),
        ({**_BY_NAME, "invitation": {"email": _IKER}}, Audience.ACCOUNT, _IKER),
        # The person accepted with another account, which is the one that opens the folder.
        (
            {"grantedToV2": {"user": {"email": _OLGA}}, "invitation": {"email": _IKER}},
            Audience.ACCOUNT,
            _OLGA,
        ),
        (
            {"grantedToV2": {"user": {"email": ""}}, "invitation": {"email": ""}},
            Audience.ACCOUNT,
            None,
        ),
        # The link of a personal OneDrive is the invited person's own only where the person must
        # sign in. Otherwise it opens the folder to whoever holds it (UC-10 E10.2).
        (
            {
                **_BY_NAME,
                **_PERSONAL_LINK,
                "invitation": {"email": _IKER, "signInRequired": True},
            },
            Audience.ACCOUNT,
            _IKER,
        ),
        (
            {**_PERSONAL_LINK, "invitation": {"email": _IKER, "signInRequired": True}},
            Audience.ACCOUNT,
            _IKER,
        ),
        (
            {
                **_BY_NAME,
                **_PERSONAL_LINK,
                "invitation": {"email": _IKER, "signInRequired": False},
            },
            Audience.ANYONE,
            None,
        ),
        ({**_PERSONAL_LINK, "invitation": {"email": _IKER}}, Audience.ANYONE, None),
        ({**_BY_NAME, **_PERSONAL_LINK}, Audience.ANYONE, None),
        ({"invitation": {"email": _IKER, "signInRequired": False}}, Audience.ANYONE, None),
        (
            {"link": {"scope": "users"}, "grantedToIdentities": [{"user": {"email": _IKER}}]},
            Audience.ACCOUNT,
            _IKER,
        ),
        (
            {"grantedToV2": {"group": {"email": "team@example.org"}}},
            Audience.GROUP,
            "team@example.org",
        ),
        (
            {
                "grantedToV2": {"group": {"displayName": "Team"}},
                "invitation": {"email": "team@example.org"},
            },
            Audience.GROUP,
            "team@example.org",
        ),
        ({"grantedToV2": {"siteGroup": {"displayName": "Owners"}}}, Audience.GROUP, None),
        ({}, Audience.GROUP, None),
    ],
    ids=[
        "account",
        "login name",
        "email before login name",
        "account without an address",
        "login without an address",
        "login of a personal account",
        "login of a guest",
        "login of another provider",
        "login after another text",
        "login before another text",
        "older field",
        "invitation",
        "accepted invitation",
        "invitation accepted by another account",
        "empty addresses",
        "accepted invitation of a personal onedrive",
        "invitation of a personal onedrive",
        "accepted invitation of a personal onedrive without a sign-in",
        "invitation of a personal onedrive that says nothing of a sign-in",
        "holder of a link without an invitation",
        "invitation without a sign-in",
        "older field of a link",
        "group",
        "invited group",
        "group of a site",
        "nobody named",
    ],
)
def test_an_entry_of_onedrive_opens_the_folder_to_an_account_a_group_or_anyone(
    holder: dict[str, object], audience: Audience, address: str | None
) -> None:
    fake = FakeOneDrive(entries={FOLDER: [{"id": "p", "roles": ["write"], **holder}]})

    assert _accesses(fake).read() == [_access("p", audience, address)]


def test_the_owner_of_a_onedrive_folder_reads_as_its_owner() -> None:
    # The check never asks the storage to remove an owner's access (UC-10 E10.2).
    assert _accesses(_one_drive()).read() == [
        _access(f"p-{_GRETA}", Audience.ACCOUNT, _GRETA, owner=True)
    ]


@pytest.mark.parametrize(
    ("reply", "expected", "named"),
    [
        (
            refusal(403, "insufficientFilePermissions"),
            CloudStoreRefusedError,
            "403, insufficientFilePermissions",
        ),
        # Drive also answers 403 to an account that asks too often, and that right is not lost.
        (
            refusal(403, "sharingRateLimitExceeded"),
            CloudStoreUnreachableError,
            "403, sharingRateLimitExceeded",
        ),
        (refusal(403, "rateLimitExceeded"), CloudStoreUnreachableError, "rateLimitExceeded"),
        (refusal(403, "userRateLimitExceeded"), CloudStoreUnreachableError, "userRateLimit"),
        (refusal(403, "dailyLimitExceeded"), CloudStoreUnreachableError, "dailyLimitExceeded"),
        (refusal(404, "notFound"), StoredFileMissingError, "404, notFound"),
        (refusal(401, "authError"), CloudStoreTokenRefusedError, "401, authError"),
        (ApiReply(429, {"error": {"code": "tooMany"}}), CloudStoreUnreachableError, "429, tooMany"),
        (ApiReply(502, {}), CloudStoreUnreachableError, "502, no code"),
        (ApiReply(403, {"error": {"code": _IKER}}), CloudStoreRefusedError, "403, no code"),
    ],
)
def test_a_failed_reading_names_the_status_and_the_code_and_no_address(
    reply: ApiReply, expected: type[CloudStoreError], named: str
) -> None:
    with pytest.raises(CloudStoreError, match=named) as failed:
        GoogleDriveAccesses(ScriptedApi([reply]), _DRIVE_ADDRESS).read()

    assert failed.type is expected
    assert _IKER not in str(failed.value)


def test_an_answer_in_another_form_fails_without_the_address_that_it_holds() -> None:
    # Each entry lacks a field that every documented one has.
    drive = ScriptedApi([ApiReply(200, {"permissions": [{"id": _IKER}]})])
    graph = ScriptedApi([ApiReply(200, {"value": [{"invitation": {"email": _IKER}}]})])

    for accesses in (
        GoogleDriveAccesses(drive, _DRIVE_ADDRESS),
        OneDriveAccesses(graph, _GRAPH_ADDRESS),
    ):
        with pytest.raises(CloudStoreError, match="does not read") as failed:
            accesses.read()

        assert _IKER not in str(failed.value)


def test_a_next_page_outside_microsoft_s_address_receives_no_token() -> None:
    api = ScriptedApi([ApiReply(200, {"@odata.nextLink": "https://example.net/next"})])

    with pytest.raises(CloudStoreError, match="outside its address"):
        OneDriveAccesses(api, _GRAPH_ADDRESS).read()


@_BOTH
def test_a_removal_takes_one_access_out_with_one_request(
    fake_with: Callable[..., _Fake],
) -> None:
    fake = fake_with(_IKER, _OLGA)
    access = _of_iker(fake)
    # One reading tells what gives the access. A confirmed removal needs no other.
    fake.reads_after = 1

    removed = _accesses(fake).remove(access)

    assert removed
    assert fake.held(FOLDER) == {f"p-{_GRETA}", f"p-{_OLGA}"}
    assert [change for change, *_ in fake.sent] == [ApiChange.DELETE]


@_BOTH
def test_an_access_that_somebody_removed_first_counts_as_gone(
    fake_with: Callable[..., _Fake],
) -> None:
    fake = fake_with(_IKER)
    access = _of_iker(fake)
    fake.without(FOLDER, access.access)

    assert _accesses(fake).remove(access)


@_BOTH
@pytest.mark.parametrize(
    ("silence", "gone"), [(Silence.AFTER, True), (Silence.BEFORE, False)], ids=["done", "not done"]
)
def test_a_removal_without_an_answer_is_looked_for_and_never_sent_again(
    fake_with: Callable[..., _Fake], silence: Silence, *, gone: bool
) -> None:
    fake = fake_with(_IKER)
    access = _of_iker(fake)
    fake.silence = silence

    assert _accesses(fake).remove(access) is gone
    assert len(fake.sent) == 1


@_BOTH
def test_a_storage_that_stays_silent_after_a_removal_tells_nothing(
    fake_with: Callable[..., _Fake],
) -> None:
    fake = fake_with(_IKER)
    access = _of_iker(fake)
    fake.silence = Silence.AFTER
    # The removal reads the accesses first, and one page holds them here.
    fake.reads_after = 1

    with pytest.raises(SilentError):
        _accesses(fake).remove(access)


def test_an_owner_s_access_stays_in_drive() -> None:
    fake = _google()
    (owner,) = _accesses(fake).read()

    assert not _accesses(fake).remove(owner)
    assert fake.held(FOLDER) == {f"p-{_GRETA}"}


def _google_with_both() -> FakeGoogleDrive:
    """Give a folder that Iker opens by its own share and by a membership of the shared drive."""
    return FakeGoogleDrive(
        entries={
            FOLDER: [drive_entry("user", _IKER)],
            _SHARED_DRIVE: [
                drive_entry("user", _GRETA, "organizer"),
                drive_entry("user", _IKER, "organizer"),
            ],
        },
        drives={FOLDER: _SHARED_DRIVE},
    )


def test_the_folder_s_own_access_and_the_membership_of_the_drive_end_apart() -> None:
    fake = _google_with_both()
    access = _of_iker(fake)

    assert _accesses(fake).remove_from_drive(access)
    assert (fake.held(FOLDER), fake.held(_SHARED_DRIVE)) == ({f"p-{_IKER}"}, {f"p-{_GRETA}"})
    assert _accesses(fake).remove(access)
    assert fake.held(FOLDER) == set()
    assert fake.sent == [
        (ApiChange.DELETE, f"{address}/permissions/p-iker%40example.org", _ALL_DRIVES, None)
        for address in (f"{DRIVE_API}files/{_SHARED_DRIVE}", _DRIVE_ADDRESS)
    ]


def test_the_folder_s_own_access_ends_while_the_membership_stands() -> None:
    # Drive lets only a manager of the drive end a membership, and the coordinator whose computer
    # checks may be none.
    fake = _google_with_both()

    assert _accesses(fake).remove(_of_iker(fake))

    assert (fake.held(FOLDER), fake.held(_SHARED_DRIVE)) == (
        set(),
        {f"p-{_GRETA}", f"p-{_IKER}"},
    )
    assert [url for _, url, *_ in fake.sent] == [
        f"{_DRIVE_ADDRESS}/permissions/p-iker%40example.org"
    ]


def _google_with_member(silence: Silence | None = None) -> FakeGoogleDrive:
    """Give a shared drive whose member Iker opens the folder by her membership alone."""
    return FakeGoogleDrive(
        entries={_SHARED_DRIVE: [drive_entry("user", _IKER, "organizer")]},
        drives={FOLDER: _SHARED_DRIVE},
        silence=silence,
    )


@pytest.mark.parametrize(
    ("silence", "gone"), [(Silence.AFTER, True), (Silence.BEFORE, False)], ids=["done", "not done"]
)
def test_a_membership_that_ends_without_an_answer_is_looked_for_and_never_asked_again(
    silence: Silence, *, gone: bool
) -> None:
    fake = _google_with_member(silence)

    assert _accesses(fake).remove_from_drive(_of_iker(fake)) is gone
    assert len(fake.sent) == 1


def test_a_folder_that_only_a_membership_opens_has_no_access_of_its_own_to_remove() -> None:
    fake = _google_with_member()

    # Drive refuses to end a membership at the folder, so PACHA asks the folder for nothing.
    assert _accesses(fake).remove(_of_iker(fake))
    assert not fake.sent


def test_an_account_that_left_the_shared_drive_first_is_no_member() -> None:
    fake = _google_with_member()
    access = _of_iker(fake)
    fake.without(_SHARED_DRIVE, access.access)

    assert _accesses(fake).remove_from_drive(access)
    assert not fake.sent


@_BOTH
def test_a_folder_outside_every_shared_drive_has_no_member_to_remove(
    fake_with: Callable[..., _Fake],
) -> None:
    fake = fake_with(_IKER)

    assert _accesses(fake).remove_from_drive(_of_iker(fake))
    assert not fake.sent


def test_an_access_that_a_folder_above_gives_stays() -> None:
    google = FakeGoogleDrive(above=[drive_entry("user", _IKER)], drives={FOLDER: _SHARED_DRIVE})
    one_drive = FakeOneDrive(above=[graph_entry(_IKER)])

    assert not _accesses(google).remove(_of_iker(google))
    assert not _accesses(one_drive).remove(_of_iker(one_drive))
    # That folder may hold more than the organisation's files, so PACHA asks for nothing there.
    permission = "permissions/p-iker%40example.org"
    assert google.sent == [(ApiChange.DELETE, f"{_DRIVE_ADDRESS}/{permission}", _ALL_DRIVES, None)]
    assert one_drive.sent == [(ApiChange.DELETE, f"{_GRAPH_ADDRESS}/{permission}", {}, None)]


def test_an_access_that_graph_keeps_is_not_gone_once_its_address_is() -> None:
    # Graph may give an address in one answer and leave it out of the next.
    kept = graph_entry(_IKER)
    fake = FakeOneDrive(above=[kept])
    access = _of_iker(fake)
    del kept["invitation"]

    assert not _accesses(fake).remove(access)
    assert [change for change, *_ in fake.sent] == [ApiChange.DELETE]


def _with_link(*people: str) -> FakeOneDrive:
    """Give a OneDrive whose folder Greta owns and one link opens to certain people."""
    entries = [graph_owner(_GRETA), graph_link_entry("team@1", "users", *people)]
    return FakeOneDrive(entries={FOLDER: entries})


_LINK: Final = f"{_GRAPH_ADDRESS}/permissions/link-team%401"
"""The address of the link that ``_with_link`` gives."""


_SITE_GROUP: Final = {"siteGroup": {"displayName": "Owners"}}
"""A group on a link, which Graph gives without an address."""


def _opened_to(fake: _Fake) -> list[StorageAccountId | None]:
    """List the accounts to which the folder is open beside its owner's."""
    return [access.account for access in _accesses(fake).read() if not access.owner]


def test_one_person_leaves_a_link_and_the_others_keep_it_until_the_last() -> None:
    fake = _with_link(_IKER, _OLGA)
    iker, olga = (access for access in _accesses(fake).read() if not access.owner)

    assert _accesses(fake).remove(iker)
    left_after_iker = _opened_to(fake)
    assert _accesses(fake).remove(olga)

    assert left_after_iker == [_OLGA]
    assert fake.held(FOLDER) == {f"p-{_GRETA}"}
    # A link without people and without a scope would read as one open to anyone, so the last
    # removal deletes the link.
    grantees = {"grantees": [{"email": _IKER}]}
    assert fake.sent == [
        (ApiChange.POST, f"{_LINK}/revokeGrants", {}, grantees),
        (ApiChange.DELETE, _LINK, {}, None),
    ]


def test_a_person_s_own_access_and_the_place_on_a_link_end_apart() -> None:
    fake = _with_link(_IKER, _OLGA)
    fake.entries[FOLDER].insert(1, graph_entry(_IKER))
    own, by_link = (access for access in _accesses(fake).read() if access.account == _IKER)

    assert _accesses(fake).remove(by_link)
    left_after_the_link = _opened_to(fake)
    assert _accesses(fake).remove(own)

    assert left_after_the_link == [_IKER, _OLGA]
    assert _opened_to(fake) == [_OLGA]


@pytest.mark.parametrize(
    ("silence", "revoked", "left"),
    [
        (Silence.AFTER, 200, [_OLGA]),
        (Silence.BEFORE, 200, [_IKER, _OLGA]),
        (None, 403, [_IKER, _OLGA]),
    ],
    ids=["silent after", "silent before", "refused"],
)
def test_a_link_that_others_hold_is_never_deleted_to_take_one_person_out(
    silence: Silence | None, revoked: int, left: list[StorageAccountId]
) -> None:
    fake = _with_link(_IKER, _OLGA)
    fake.silence, fake.revoked = silence, revoked
    iker = _of_iker(fake)

    gone = _accesses(fake).remove(iker)

    assert gone is (_IKER not in left)
    assert _opened_to(fake) == left
    assert [change for change, *_ in fake.sent] == [ApiChange.POST]


def _people_of_the_link(fake: FakeOneDrive) -> list[dict[str, dict[str, str]]]:
    """Give the list, in the fake itself, of those whom the link of ``_with_link`` admits."""
    (_, link) = fake.entries[FOLDER]
    return cast("list[dict[str, dict[str, str]]]", link["grantedToIdentitiesV2"])


@pytest.mark.parametrize("address_now", ["", "Iker@Example.org"], ids=["none", "other letters"])
@pytest.mark.parametrize("others", [(_OLGA,), ()], ids=["with others", "alone"])
def test_a_person_whose_address_changes_between_two_readings_still_leaves_a_link(
    others: tuple[str, ...], address_now: str
) -> None:
    fake = _with_link(_IKER, *others)
    iker = _of_iker(fake)
    _people_of_the_link(fake)[0]["user"]["email"] = address_now

    assert _accesses(fake).remove(iker)

    assert _opened_to(fake) == list(others)
    # PACHA cannot tell whether the person is alone on the link, so it deletes no link.
    grantees = {"grantees": [{"email": _IKER}]}
    assert fake.sent == [(ApiChange.POST, f"{_LINK}/revokeGrants", {}, grantees)]


def test_a_person_whom_somebody_took_out_of_a_link_first_counts_as_gone() -> None:
    iker = _of_iker(_with_link(_IKER, _OLGA))
    fake = _with_link(_OLGA)
    # A group without an address is not the person whom PACHA looks for.
    _people_of_the_link(fake).append(_SITE_GROUP)

    assert _accesses(fake).remove(iker)
    assert not fake.sent


@pytest.mark.parametrize(
    "group_now", [_SITE_GROUP, {"group": {"email": "team@example.org"}}], ids=["still", "no more"]
)
def test_a_group_without_an_address_stays_on_a_link_that_others_hold(
    group_now: dict[str, dict[str, str]],
) -> None:
    fake = _with_link(_OLGA)
    _people_of_the_link(fake).append(_SITE_GROUP)
    (group,) = (access for access in _accesses(fake).read() if access.audience is Audience.GROUP)
    _people_of_the_link(fake)[1] = group_now

    assert not _accesses(fake).remove(group)
    assert not fake.sent


_NAMES: Final = st.lists(
    st.sampled_from(["ana", "bea", "félix", "iker+x", "a/b", "o'k", "ñ?#"]), unique=True, max_size=6
)


@given(names=_NAMES, chosen=st.data(), page_size=st.integers(min_value=1, max_value=4))
@pytest.mark.parametrize("fake_with", [_google, _one_drive], ids=["google drive", "onedrive"])
def test_a_removal_takes_out_the_access_chosen_and_no_other_at_any_page_size(
    fake_with: Callable[..., _Fake], names: list[str], chosen: st.DataObject, page_size: int
) -> None:
    fake = fake_with(*(f"{name}@example.org" for name in names))
    fake.page_size = page_size
    before = _accesses(fake).read()
    access = chosen.draw(st.sampled_from(before))

    removed = _accesses(fake).remove(access)

    after = _accesses(fake).read()
    assert len(before) == len(names) + 1
    # Drive keeps an owner's access, and the fake of Graph removes hers, which PACHA never asks.
    kept = access.owner and isinstance(fake, FakeGoogleDrive)
    assert removed is not kept
    assert after == [each for each in before if kept or each != access]


def test_editors_can_share_goes_off_where_it_was_on() -> None:
    fake = FakeGoogleDrive(editors_can_share={FOLDER})

    first, second = _accesses(fake).lock_sharing(), _accesses(fake).lock_sharing()

    assert (first, second) == (True, False)
    assert fake.sent == [(ApiChange.PATCH, _DRIVE_ADDRESS, _ALL_DRIVES, {"writersCanShare": False})]


@pytest.mark.parametrize(
    "fake",
    [FakeGoogleDrive(drives={FOLDER: _SHARED_DRIVE}), FakeOneDrive()],
    ids=["shared drive", "onedrive"],
)
def test_a_folder_without_the_setting_has_nothing_to_turn_off(fake: _Fake) -> None:
    assert _accesses(fake).lock_sharing() is False
    assert not fake.sent


def test_a_setting_that_drive_keeps_on_is_no_setting_turned_off() -> None:
    fake = FakeGoogleDrive(
        editors_can_share={FOLDER}, refuses=refusal(403, "insufficientFilePermissions")
    )

    with pytest.raises(CloudStoreRefusedError):
        _accesses(fake).lock_sharing()


def test_a_setting_turned_off_without_an_answer_counts_once_it_reads_as_off() -> None:
    fake = FakeGoogleDrive(editors_can_share={FOLDER}, silence=Silence.AFTER)

    assert _accesses(fake).lock_sharing()
    assert len(fake.sent) == 1


def test_a_shared_folder_opens_to_the_account_with_the_right_to_write() -> None:
    google, one_drive = _google(), _one_drive()

    assert _accesses(google).share(_IKER)
    assert _accesses(one_drive).share(_IKER)

    # Neither request asks for a message or against one, so each storage keeps its own default.
    # Drive would take that choice among the parameters, and Graph in the body.
    assert google.sent == [
        (
            ApiChange.POST,
            f"{_DRIVE_ADDRESS}/permissions",
            _ALL_DRIVES,
            {"type": "user", "role": "writer", "emailAddress": _IKER},
        )
    ]
    assert one_drive.sent == [
        (
            ApiChange.POST,
            f"{_GRAPH_ADDRESS}/invite",
            {},
            {"recipients": [{"email": _IKER}], "requireSignIn": True, "roles": ["write"]},
        )
    ]
    assert _of_iker(google).audience is _of_iker(one_drive).audience is Audience.ACCOUNT


@_BOTH
def test_a_share_without_an_answer_is_looked_for_and_never_sent_again(
    fake_with: Callable[..., _Fake],
) -> None:
    done, not_done = fake_with(), fake_with()
    done.silence, not_done.silence = Silence.AFTER, Silence.BEFORE

    assert _accesses(done).share(_IKER)
    with pytest.raises(CloudStoreUnreachableError):
        _accesses(not_done).share(_IKER)
    assert (len(done.sent), len(not_done.sent)) == (1, 1)


@pytest.mark.parametrize(
    "fake",
    [
        FakeGoogleDrive(refuses=refusal(400, "invalidSharingRequest")),
        FakeGoogleDrive(refuses=refusal(403, "insufficientFilePermissions")),
        # Graph answers 207 when it invited none of those whom PACHA named.
        FakeOneDrive(invited=207),
        FakeOneDrive(invited=403),
    ],
    ids=["address without an account", "no right", "onedrive invites nobody", "onedrive refuses"],
)
def test_a_storage_that_refuses_to_share_says_so_without_the_address(fake: _Fake) -> None:
    with pytest.raises(CloudStoreRefusedError) as refused:
        _accesses(fake).share(_IKER)

    assert _IKER not in str(refused.value)


def _refusing_google(role: str, **more: object) -> FakeGoogleDrive:
    """Give a Drive that refuses every change, and whose folder Iker already opens."""
    entries = {FOLDER: [drive_entry("user", _IKER, role, **more)]}
    return FakeGoogleDrive(entries=entries, refuses=refusal(403, "insufficientFilePermissions"))


def _refusing_one_drive(role: str) -> FakeOneDrive:
    """Give a OneDrive that refuses every invitation, and whose folder Iker already opens."""
    return FakeOneDrive(entries={FOLDER: [graph_entry(_IKER, role)]}, invited=403)


@pytest.mark.parametrize(
    "fake",
    [
        _refusing_google("reader"),
        _refusing_google("commenter"),
        _refusing_google("writer", deleted=True),
        _refusing_one_drive("read"),
    ],
    ids=["drive reader", "drive commenter", "deleted account", "onedrive read"],
)
def test_a_refused_share_fails_for_an_account_that_can_only_read(fake: _Fake) -> None:
    with pytest.raises(CloudStoreRefusedError):
        _accesses(fake).share(_IKER)


@pytest.mark.parametrize(
    "fake",
    [
        _refusing_google("writer"),
        _refusing_google("fileOrganizer"),
        _refusing_google("organizer"),
        _refusing_google("owner"),
        _refusing_one_drive("write"),
        _refusing_one_drive("owner"),
    ],
    ids=[
        "drive writer",
        "drive content manager",
        "drive manager",
        "drive owner",
        "onedrive write",
        "onedrive owner",
    ],
)
def test_a_refused_share_stands_for_an_account_that_already_writes(fake: _Fake) -> None:
    # The storage may write an address in other letters than PACHA keeps it.
    assert _accesses(fake).share(StorageAccountId(str(_IKER).upper()))


def test_a_refused_membership_stands_for_a_manager_alone() -> None:
    members = [
        drive_entry("user", _GRETA, "organizer"),
        drive_entry("user", _IKER, "fileOrganizer"),
    ]
    fake = FakeGoogleDrive(
        entries={_SHARED_DRIVE: members},
        drives={FOLDER: _SHARED_DRIVE},
        refuses=refusal(403, "insufficientFilePermissions"),
    )

    assert _accesses(fake).add_drive_member(_GRETA)
    with pytest.raises(CloudStoreRefusedError):
        _accesses(fake).add_drive_member(_IKER)


def test_a_coordinator_becomes_a_manager_of_the_shared_drive_and_of_no_folder() -> None:
    fake = FakeGoogleDrive(drives={FOLDER: _SHARED_DRIVE})

    assert _accesses(fake).add_drive_member(_GRETA)
    assert fake.sent == [
        (
            ApiChange.POST,
            f"{DRIVE_API}files/{_SHARED_DRIVE}/permissions",
            _ALL_DRIVES,
            {"type": "user", "role": "organizer", "emailAddress": _GRETA},
        )
    ]


def test_the_core_shares_a_folder_at_the_folder_and_makes_a_manager_at_the_drive() -> None:
    fake = FakeGoogleDrive(drives=dict.fromkeys(("shared", "coordinators"), _SHARED_DRIVE))
    store = core_store_over(fake)

    shared = store.share_folder("shared", _IKER)
    after_the_share = (fake.held("shared"), fake.held(_SHARED_DRIVE))
    made = store.add_drive_member("coordinators", _GRETA)

    # An annotator who became a manager would open the coordinators' folder (D-878).
    assert (shared, after_the_share) == (True, ({f"p-{_IKER}"}, set()))
    assert (made, fake.held("coordinators")) == (True, set())
    assert fake.held(_SHARED_DRIVE) == {f"p-{_GRETA}"}


def test_a_membership_without_an_answer_is_looked_for_among_the_drive_s_members() -> None:
    # Greta already opens the folder itself, which says nothing about her membership.
    fake = FakeGoogleDrive(
        entries={FOLDER: [drive_entry("user", _GRETA)]}, drives={FOLDER: _SHARED_DRIVE}
    )
    fake.silence = Silence.BEFORE

    with pytest.raises(CloudStoreUnreachableError):
        _accesses(fake).add_drive_member(_GRETA)

    fake.silence = Silence.AFTER
    assert _accesses(fake).add_drive_member(_GRETA)


@_BOTH
def test_a_folder_outside_every_shared_drive_has_no_member_to_add(
    fake_with: Callable[..., _Fake],
) -> None:
    fake = fake_with()

    assert _accesses(fake).add_drive_member(_IKER) is False
    assert not fake.sent
