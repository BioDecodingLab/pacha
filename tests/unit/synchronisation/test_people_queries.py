"""Unit tests of the rules that shape the results of the people queries (UC-36)."""

import datetime as dt
import uuid

from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import PersonChanges, RoleHeld
from pacha.shared_kernel.enumerations import FolderKind, InterfaceLanguage, PersonStatus, Role
from pacha.shared_kernel.identifiers import ComputerId, ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.records import new_record_id
from pacha.shared_kernel.values import Interval
from pacha.synchronisation.domain import (
    ComputerKey,
    KeyRevocation,
    Organisation,
    Person,
    PersonFacts,
    RoleGrant,
    folders_of,
)
from pacha.synchronisation.role_use_cases import (
    OWN_RECORD,
    ROLE_USE_CASES,
    SURVEY_DESIGN,
    role_permissions,
)

_PERSON = PersonId(uuid.UUID("0193a5f0-7c11-7000-8000-000000000001"))
_MADE = dt.datetime(2026, 11, 2, 19, 15, tzinfo=dt.UTC)
_KEY = ComputerKeyId("ab" * 32)


_ORGANISATION = Organisation(
    OrganisationId(uuid.UUID("0193a5f0-7c11-7000-8000-0000000000aa")), "Bosque Alto"
)
_NO_WORK = PersonFacts(assignments=(), devices=(), imported=0, started=0, accepted=0)
_SET_INACTIVE = PersonChanges(
    roles_to_grant=(), roles_to_remove=frozenset(), specialty=None, status=PersonStatus.INACTIVE
)
_GRANT_ENDS = _MADE + dt.timedelta(days=30)
_SPECIALIST_HELD = RoleHeld(
    role=Role.SPECIALIST,
    granted_by="Beatriz S.",
    granted_at=_MADE,
    ends_on=_GRANT_ENDS.date(),
    escalation_days=14,
    review_batch_days=None,
)


def _laptop(*, revoked: bool = False) -> ComputerKey:
    computer = ComputerId(uuid.UUID(str(new_record_id(_MADE))))
    return ComputerKey.stored(_PERSON, computer, _KEY, revoked=revoked)


def _specialist_until(end: dt.datetime) -> Person:
    person = Person(
        _PERSON,
        "Alba Reyes",
        contact="alba@example.org",
        display_name="Alba R.",
        language=InterfaceLanguage.SPANISH,
        organisation=_ORGANISATION,
        specialties=frozenset(),
    )
    grant = RoleGrant(
        Role.SPECIALIST,
        Interval(_MADE, end),
        person,
        escalation_days=14,
        review_batch_days=None,
    )
    person.role_grants.append(grant)
    return person


def test_a_persons_record_shows_her_names_her_work_and_the_folders_of_her_roles() -> None:
    person = _specialist_until(_GRANT_ENDS)
    facts = PersonFacts(assignments=(), devices=(), imported=12, started=2, accepted=1)

    detail = person.describe(_MADE + dt.timedelta(days=1), [_SPECIALIST_HELD], facts)

    assert (detail.full_name, detail.contact, detail.display_name) == (
        "Alba Reyes",
        "alba@example.org",
        "Alba R.",
    )
    assert detail.roles == (_SPECIALIST_HELD,)
    assert (detail.imported, detail.started, detail.accepted) == (12, 2, 1)
    assert detail.shared_folders == {FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER}


def test_a_specialist_whose_grant_ended_holds_no_folder_on_her_record() -> None:
    person = _specialist_until(_GRANT_ENDS)

    detail = person.describe(_GRANT_ENDS + dt.timedelta(days=1), [], _NO_WORK)

    assert detail.shared_folders == frozenset()


def test_an_inactive_person_keeps_her_roles_and_holds_no_folder_on_her_record() -> None:
    person = _specialist_until(_GRANT_ENDS).revise(_SET_INACTIVE)

    detail = person.describe(_MADE + dt.timedelta(days=1), [_SPECIALIST_HELD], _NO_WORK)

    assert detail.status is PersonStatus.INACTIVE
    assert detail.roles == (_SPECIALIST_HELD,)
    assert detail.shared_folders == frozenset()


def test_an_anonymised_persons_record_shows_no_names() -> None:
    person = _specialist_until(_GRANT_ENDS).blank()

    detail = person.describe(_MADE, [], _NO_WORK)

    assert (detail.full_name, detail.contact, detail.display_name) == ("", None, None)


@given(st.sets(st.sampled_from(Role)))
def test_every_role_holds_the_shared_folder_and_only_coordinators_hold_theirs(
    roles: set[Role],
) -> None:
    folders = folders_of(roles)

    assert (FolderKind.SHARED_FOLDER in folders) is bool(roles)
    assert (FolderKind.COORDINATORS_FOLDER in folders) is (Role.COORDINATOR in roles)
    third = {Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST}
    assert (FolderKind.THIRD_FOLDER in folders) is bool(third & roles)


def test_a_person_without_a_role_holds_no_folder() -> None:
    assert folders_of(set()) == frozenset()


def test_role_permissions_name_each_role_once_with_its_folders() -> None:
    permissions = role_permissions()

    assert [item.role for item in permissions] == list(Role)
    assert all(item.folders == folders_of({item.role}) for item in permissions)


def test_the_expert_changes_only_a_surveys_design_and_everyone_keeps_her_own_record() -> None:
    surveys = {a.part for a in ROLE_USE_CASES[Role.EXPERT] if a.use_case == "UC-35"}
    own = [a for role in Role for a in ROLE_USE_CASES[role] if a.use_case == "UC-36"]

    assert surveys == {SURVEY_DESIGN}
    assert all(a.part in {None, OWN_RECORD} for a in own)
    assert len(own) == len(Role)


def test_no_role_starts_a_use_case_twice() -> None:
    for allowances in ROLE_USE_CASES.values():
        names = [a.use_case for a in allowances]
        assert len(names) == len(set(names))


def test_a_computer_whose_files_never_arrived_shows_when_its_key_was_made() -> None:
    device = _laptop().describe(_KEY, None, None)

    assert device.last_synchronised == _MADE
    assert device.in_use
    assert not device.revoked
    assert device.revoked_by is None


def test_a_computer_shows_its_last_arrival_and_its_revocation() -> None:
    arrived = _MADE + dt.timedelta(days=3)
    revoked_at = arrived + dt.timedelta(hours=1)

    device = _laptop(revoked=True).describe(
        ComputerKeyId("cd" * 32), arrived, KeyRevocation("Beatriz S.", revoked_at)
    )

    assert device.last_synchronised == arrived
    assert not device.in_use
    assert device.revoked
    assert (device.revoked_by, device.revoked_at) == ("Beatriz S.", revoked_at)


def test_a_revocation_that_waits_here_shows_the_key_revoked_without_its_arrival() -> None:
    device = _laptop().describe(_KEY, None, KeyRevocation("Beatriz S.", None))

    assert device.revoked
    assert (device.revoked_by, device.revoked_at) == ("Beatriz S.", None)


def test_no_computer_is_in_use_when_this_computer_holds_none_of_her_keys() -> None:
    device = _laptop().describe(None, None, None)

    assert not device.in_use
