"""The tables that guide the founder: what each storage offers, warns and asks her to do.

The tables hold the numbers and the order of UC-46 main.1, V4 and E2. Each test names one rule of
a result, so a changed number or a lost step fails by name (D-263, D-772, D-781, D-812, D-813).
"""

from urllib.parse import urlsplit

import pytest

from pacha.shared_kernel.dtos import AudienceOption
from pacha.shared_kernel.enumerations import (
    AccountKind,
    AdmittedAccounts,
    ClientAudience,
    PlaceKind,
    RequiredAccount,
    StorageKind,
)
from pacha.synchronisation import guide
from pacha.synchronisation.guide import GuideInstruction, PlaceWarning

GOOGLE = StorageKind.GOOGLE_DRIVE
ONE_DRIVE = StorageKind.ONE_DRIVE
NETWORK = StorageKind.NETWORK_DRIVE
PERSONAL = AccountKind.PERSONAL
WORKSPACE = AccountKind.ORGANISATION


def test_a_personal_google_account_offers_15_gb_and_the_two_limits_of_a_google_client() -> None:
    facts = guide.storage_facts(GOOGLE, PERSONAL)

    assert facts.quota == 15_000_000_000
    assert facts.people_limit == 100
    assert facts.item_limit == 500_000
    assert facts.files_per_season == 390_000
    assert facts.alert_share == 0.8


def test_the_alert_share_of_the_item_limit_is_the_400_000_items_the_use_case_names() -> None:
    facts = guide.storage_facts(GOOGLE, PERSONAL)

    assert facts.item_limit is not None
    assert facts.alert_share is not None
    assert facts.item_limit * facts.alert_share == pytest.approx(400_000)


def test_a_workspace_account_has_the_room_its_plan_gives_so_the_quota_stays_empty() -> None:
    assert guide.storage_facts(GOOGLE, WORKSPACE).quota is None


@pytest.mark.parametrize("kind", [PERSONAL, WORKSPACE])
def test_a_cloud_storage_needs_a_client_and_a_join_code_and_keeps_no_login(
    kind: AccountKind,
) -> None:
    for storage in (GOOGLE, ONE_DRIVE):
        facts = guide.storage_facts(storage, kind)

        assert (facts.needs_client, facts.needs_join_code, facts.keeps_own_login) == (
            True,
            True,
            False,
        )
        assert facts.account_kind is kind


def test_a_network_drive_needs_no_client_and_no_join_code_and_keeps_its_own_login() -> None:
    facts = guide.storage_facts(NETWORK, None)

    assert (facts.needs_client, facts.needs_join_code, facts.keeps_own_login) == (
        False,
        False,
        True,
    )
    assert facts.account_kind is None
    assert facts.people_limit is None
    assert facts.item_limit is None
    assert facts.alert_share is None


def test_onedrive_requires_an_azure_account_and_no_other_storage_does() -> None:
    assert (
        guide.storage_facts(ONE_DRIVE, PERSONAL).required_account is RequiredAccount.AZURE_ACCOUNT
    )
    assert guide.storage_facts(GOOGLE, PERSONAL).required_account is None
    assert guide.storage_facts(NETWORK, None).required_account is None


def test_a_season_brings_390_000_files_to_every_storage() -> None:
    assert guide.storage_facts(ONE_DRIVE, WORKSPACE).files_per_season == 390_000
    assert guide.storage_facts(NETWORK, None).files_per_season == 390_000


@pytest.mark.parametrize(
    ("storage", "kind"), [(GOOGLE, None), (ONE_DRIVE, None), (NETWORK, PERSONAL)]
)
def test_an_account_kind_that_does_not_fit_the_storage_is_refused(
    storage: StorageKind, kind: AccountKind | None
) -> None:
    with pytest.raises(ValueError, match="only a storage with accounts has one"):
        guide.storage_facts(storage, kind)


def test_an_own_drive_warns_that_the_founder_owns_every_file_and_recommends_a_shared_drive() -> (
    None
):
    advice = guide.place_advice(PlaceKind.OWN_DRIVE)

    assert advice.kind is PlaceKind.OWN_DRIVE
    assert advice.warnings == (
        PlaceWarning.OWN_DRIVE_FOUNDER_OWNS_EVERY_FILE,
        PlaceWarning.OWN_DRIVE_OWNER_CANNOT_BE_REMOVED,
        PlaceWarning.OWN_DRIVE_CLOSING_ACCOUNT_DELETES_FILES,
        PlaceWarning.OWN_DRIVE_SHARED_DRIVE_RECOMMENDED,
    )


def test_a_shared_drive_warns_that_its_members_open_every_folder() -> None:
    advice = guide.place_advice(PlaceKind.SHARED_DRIVE)

    assert advice.warnings[:2] == (
        PlaceWarning.SHARED_DRIVE_MEMBERS_OPEN_EVERY_FOLDER,
        PlaceWarning.SHARED_DRIVE_MEMBERS_ONLY_COORDINATORS,
    )
    assert PlaceWarning.SHARED_DRIVE_OTHERS_ARE_CONTRIBUTORS in advice.warnings
    assert PlaceWarning.SHARED_DRIVE_EXPERTS_GET_RESTRICTED_FOLDER in advice.warnings


def test_a_network_drive_folder_warns_that_only_the_drives_permissions_close_the_coordinators() -> (
    None
):
    advice = guide.place_advice(PlaceKind.NETWORK_DRIVE_FOLDER)

    assert advice.warnings == (
        PlaceWarning.NETWORK_DRIVE_PERMISSIONS_KEEP_COORDINATORS_CLOSED,
        PlaceWarning.NETWORK_DRIVE_ACCESS_CHECK_READS_PERMISSIONS,
    )


def test_every_kind_of_place_has_advice() -> None:
    for kind in PlaceKind:
        assert guide.place_advice(kind).warnings


def test_a_google_workspace_account_picks_between_an_internal_and_an_external_client() -> None:
    internal, external = guide.client_audiences(GOOGLE, WORKSPACE)

    assert internal == AudienceOption(
        audience=ClientAudience.INTERNAL,
        shows_warning=False,
        people_limit=None,
        admits=AdmittedAccounts.WORKSPACE_ACCOUNTS_ONLY,
    )
    assert external == AudienceOption(
        audience=ClientAudience.EXTERNAL,
        shows_warning=True,
        people_limit=100,
        admits=AdmittedAccounts.ANY_GOOGLE_ACCOUNT,
    )


@pytest.mark.parametrize(
    ("storage", "kind"),
    [(GOOGLE, PERSONAL), (ONE_DRIVE, WORKSPACE), (ONE_DRIVE, PERSONAL)],
)
def test_only_a_google_workspace_account_has_audiences(
    storage: StorageKind, kind: AccountKind
) -> None:
    assert not guide.client_audiences(storage, kind)


def _instructions(
    storage: StorageKind, kind: AccountKind, audience: ClientAudience | None
) -> list[str]:
    return [step.instruction for step in guide.client_guide_steps(storage, kind, audience)]


def test_a_personal_google_account_follows_the_five_pages_that_end_with_publishing() -> None:
    assert _instructions(GOOGLE, PERSONAL, None) == [
        GuideInstruction.GOOGLE_CREATE_PROJECT,
        GuideInstruction.GOOGLE_SWITCH_ON_DRIVE_INTERFACE,
        GuideInstruction.GOOGLE_SET_UP_EXTERNAL_CONSENT_SCREEN,
        GuideInstruction.GOOGLE_CREATE_DESKTOP_CLIENT,
        GuideInstruction.GOOGLE_PUBLISH_CLIENT,
    ]


def test_an_internal_client_has_no_step_to_publish() -> None:
    steps = _instructions(GOOGLE, WORKSPACE, ClientAudience.INTERNAL)

    assert GuideInstruction.GOOGLE_PUBLISH_CLIENT not in steps
    assert steps[-1] == GuideInstruction.GOOGLE_CREATE_DESKTOP_CLIENT


def test_an_external_client_of_a_workspace_follows_the_steps_of_a_personal_account() -> None:
    assert _instructions(GOOGLE, WORKSPACE, ClientAudience.EXTERNAL) == _instructions(
        GOOGLE, PERSONAL, None
    )


def test_a_workspace_account_that_has_not_picked_yet_gets_the_longer_external_guide() -> None:
    assert _instructions(GOOGLE, WORKSPACE, None) == _instructions(
        GOOGLE, WORKSPACE, ClientAudience.EXTERNAL
    )


def test_the_step_that_creates_a_google_client_opens_the_page_that_also_adds_a_secret() -> None:
    steps = guide.client_guide_steps(GOOGLE, PERSONAL, None)

    pages = {step.instruction: step.page for step in steps}
    assert pages[GuideInstruction.GOOGLE_CREATE_DESKTOP_CLIENT] == (
        "https://console.developers.google.com/auth/clients"
    )


def test_onedrive_follows_the_azure_portal_and_ends_with_the_secret_to_renew() -> None:
    steps = guide.client_guide_steps(ONE_DRIVE, PERSONAL, None)

    assert steps[0].instruction == GuideInstruction.MICROSOFT_SIGN_IN_TO_AZURE
    assert steps[-1].instruction == GuideInstruction.MICROSOFT_CREATE_CLIENT_CREDENTIAL
    assert {urlsplit(step.page).hostname for step in steps} == {"portal.azure.com"}


def test_a_network_drive_has_no_guide_because_it_needs_no_client() -> None:
    assert guide.client_guide_steps(NETWORK, PERSONAL, None) == []


def test_no_step_of_a_new_guide_is_marked_done_and_each_names_a_page_to_open() -> None:
    for storage, kind in ((GOOGLE, PERSONAL), (ONE_DRIVE, WORKSPACE)):
        steps = guide.client_guide_steps(storage, kind, None)

        assert not any(step.confirmed_by_founder for step in steps)
        assert all(step.page.startswith("https://") for step in steps)


def test_the_checklist_has_the_seven_steps_in_the_order_of_the_decision() -> None:
    checklist = guide.founding_checklist(committed=False, invited=False)

    assert [item.step for item in checklist] == [
        "WriteConfidentialityCommitment",
        "InvitePeople",
        "GiveSpeciesTable",
        "ImportCameraRegister",
        "ConnectEpicollect",
        "ImportCardArchive",
        "ReviewConsensusRule",
    ]
    assert not any(item.marked for item in checklist)


@pytest.mark.parametrize(
    ("committed", "invited", "expected"),
    [
        (False, True, ["InvitePeople"]),
        (True, False, ["WriteConfidentialityCommitment"]),
        (True, True, ["WriteConfidentialityCommitment", "InvitePeople"]),
    ],
)
def test_a_written_commitment_and_an_invited_person_each_mark_their_own_step(
    *, committed: bool, invited: bool, expected: list[str]
) -> None:
    checklist = guide.founding_checklist(committed=committed, invited=invited)

    assert [item.step for item in checklist if item.marked] == expected
