"""The domain rules of recording, changing and signing up a person, with no file and no network.

Each rule has its own test with its classes and boundaries, and the pure rules (what a coordinator's
roles become, the last instant of a day, a person's version, the login check) have a property test
beside the examples (D-1047, D-1119).
"""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import PersonChanges, PersonData
from pacha.shared_kernel.enumerations import InterfaceLanguage, PersonStatus, Role, RoleGrantState
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId, TaxonomicGroupId
from pacha.synchronisation import records
from pacha.synchronisation.domain import (
    ComputerKey,
    LocalLogin,
    Organisation,
    Person,
    RoleGrant,
    last_instant_of,
)
from pacha.synchronisation.records import RecordMaker
from tests.support.clock import START, FakeClock
from tests.support.people import (
    BIRDS,
    IRIS,
    RODENTS,
    grant_of,
    no_changes,
    specialist_grant_of,
)

_GROUPS = st.frozensets(st.uuids().map(TaxonomicGroupId), max_size=4)
_ROLES = st.frozensets(st.sampled_from([role for role in Role if role is not Role.SPECIALIST]))
_DAYS = st.dates(min_value=dt.date(2000, 1, 1), max_value=dt.date(2100, 12, 30))


def _organisation(clock: FakeClock) -> Organisation:
    return Organisation.create("Andean Camera Group", clock=clock)


def _maker(clock: FakeClock, person: PersonId) -> RecordMaker:
    return RecordMaker(clock, ComputerKey.create(person, clock=clock).computer_key)


def _person(clock: FakeClock, *, specialties: frozenset[TaxonomicGroupId] = frozenset()) -> Person:
    return Person.create(
        "Iris Calderon",
        contact="iris@example.org",
        language=InterfaceLanguage.ENGLISH,
        organisation=_organisation(clock),
        specialties=specialties,
        clock=clock,
    )


# -- Recording a person -------------------------------------------------------------------


@given(roles=_ROLES, groups=_GROUPS)
def test_admitting_a_person_gives_one_open_grant_for_each_role_and_her_specialty(
    roles: frozenset[Role], groups: frozenset[TaxonomicGroupId]
) -> None:
    clock = FakeClock()
    data = PersonData(
        full_name="Iris Calderon", contact="iris@example.org", roles=roles, specialty=groups
    )

    admitted = _organisation(clock).admit(data, InterfaceLanguage.SPANISH, clock=clock)

    assert [grant.role for grant in admitted.grants] == sorted(roles)
    assert all(grant.person is admitted.person for grant in admitted.grants)
    assert all(
        grant.validity.start == START and grant.validity.end is None for grant in admitted.grants
    )
    assert admitted.person.specialties == groups
    assert admitted.person.language is InterfaceLanguage.SPANISH
    assert admitted.person.role_grants == list(admitted.grants)


def test_admitting_a_person_refuses_the_specialist_role_that_needs_an_end_date() -> None:
    clock = FakeClock()
    data = IRIS.model_copy(update={"roles": frozenset({Role.SPECIALIST})})

    with pytest.raises(ValueError, match="end date"):
        _organisation(clock).admit(data, InterfaceLanguage.ENGLISH, clock=clock)


@pytest.mark.parametrize("full_name", ["", "   "])
def test_admitting_a_person_without_a_full_name_is_refused(full_name: str) -> None:
    clock = FakeClock()

    with pytest.raises(ValueError, match="full name"):
        _organisation(clock).admit(
            IRIS.model_copy(update={"full_name": full_name}), InterfaceLanguage.ENGLISH, clock=clock
        )


def test_a_person_record_that_a_coordinator_made_has_no_display_name_and_her_author() -> None:
    clock = FakeClock()
    coordinator = PersonId(uuid.uuid4())
    admitted = _organisation(clock).admit(IRIS, InterfaceLanguage.ENGLISH, clock=clock)

    record = admitted.person.record_of(_maker(clock, coordinator), author=coordinator)

    body = records.read_body(records.PersonBody, record)
    assert record.author == coordinator
    assert body.display_name is None
    assert body.specialties == IRIS.specialty
    assert body.status is None


def test_a_person_without_specialties_leaves_the_field_out_of_her_record() -> None:
    clock = FakeClock()
    person = _person(clock)

    body = records.read_body(records.PersonBody, person.record_of(_maker(clock, person.id)))

    assert body.specialties is None


# -- Signing up ---------------------------------------------------------------------------


def test_enrolling_a_member_makes_a_person_without_a_grant_who_belongs_to_the_organisation() -> (
    None
):
    clock = FakeClock()
    organisation = _organisation(clock)

    member = organisation.enrol("Lena Arce", "Lena A.", InterfaceLanguage.SPANISH, clock=clock)

    assert (member.full_name, member.display_name) == ("Lena Arce", "Lena A.")
    assert member.language is InterfaceLanguage.SPANISH
    assert member.organisation is organisation
    assert not member.role_grants
    assert member.status is PersonStatus.ACTIVE


def test_adopting_changes_the_display_name_and_the_language_and_nothing_else() -> None:
    clock = FakeClock()
    person = _person(clock, specialties=frozenset({TaxonomicGroupId(uuid.uuid4())}))
    before = (person.specialties, person.status, person.full_name)

    person.adopt("Iris C.", InterfaceLanguage.SPANISH)

    assert (person.display_name, person.language) == ("Iris C.", InterfaceLanguage.SPANISH)
    assert (person.specialties, person.status, person.full_name) == before


def test_the_record_of_an_adoption_carries_only_her_display_name_and_her_language() -> None:
    clock = FakeClock()
    person = _person(clock, specialties=frozenset({TaxonomicGroupId(uuid.uuid4())}))
    person.adopt("Iris C.", InterfaceLanguage.SPANISH)

    body = records.read_body(
        records.PersonBody, person.adoption_record_of(_maker(clock, person.id))
    )

    assert (body.display_name, body.language) == ("Iris C.", InterfaceLanguage.SPANISH)
    assert body.specialties is None
    assert body.status is None


def test_a_key_record_names_the_person_the_computer_and_the_public_key() -> None:
    clock = FakeClock()
    person = _person(clock)
    key = ComputerKey.create(person.id, clock=clock)

    record = key.record_of(RecordMaker(clock, key.computer_key))

    body = records.read_body(records.ComputerKeyRegistrationBody, record)
    assert record.type == records.COMPUTER_KEY_REGISTRATION
    assert record.author == person.id
    assert (body.person, body.computer, body.computer_key) == (
        person.id,
        key.computer,
        key.computer_key,
    )
    assert bytes.fromhex(body.public_key) == key.public_key


# -- Changing a person --------------------------------------------------------------------


def _held(person: Person, role: Role, clock: FakeClock) -> RoleGrant:
    grant = RoleGrant.create(role, clock.now(), person=person)
    grant.record_of(_maker(clock, person.id), person.id)
    person.role_grants.append(grant)
    return grant


def test_applying_a_removal_ends_the_grant_and_its_record_supersedes_the_grant_record() -> None:
    clock = FakeClock()
    person = _person(clock)
    held = _held(person, Role.EXPERT, clock)
    clock.advance(dt.timedelta(hours=1))
    changes = PersonChanges.model_validate(
        {**no_changes(), "roles_to_remove": frozenset({Role.EXPERT})}
    )

    record = person.apply(changes, maker=_maker(clock, person.id), author=person.id)[0]

    assert held.removed_at == clock.now()
    assert held.state is RoleGrantState.WITHDRAWN
    assert record.superseded_record == held.record
    assert records.read_body(records.RoleGrantBody, record).removed_at == clock.now()


def test_applying_a_grant_creates_a_grant_that_starts_now() -> None:
    clock = FakeClock()
    person = _person(clock)
    changes = PersonChanges.model_validate(
        {**no_changes(), "roles_to_grant": (grant_of(Role.COORDINATOR),)}
    )

    record = person.apply(changes, maker=_maker(clock, person.id), author=person.id)[0]

    grant = person.role_grants[0]
    assert (grant.role, grant.validity.start, grant.validity.end) == (Role.COORDINATOR, START, None)
    assert record.superseded_record is None
    assert grant.record == record.identifier


def test_a_specialist_grant_ends_on_the_last_instant_of_its_day_with_its_time_limits() -> None:
    clock = FakeClock()
    person = _person(clock)
    given_grant = grant_of(
        Role.SPECIALIST, ends_on=dt.date(2030, 6, 30), escalation_days=3, review_batch_days=14
    )
    changes = PersonChanges.model_validate({**no_changes(), "roles_to_grant": (given_grant,)})

    person.apply(changes, maker=_maker(clock, person.id), author=person.id)

    grant = person.role_grants[0]
    assert grant.validity.end == dt.datetime(2030, 6, 30, 23, 59, 59, 999999, tzinfo=dt.UTC)
    assert (grant.escalation_days, grant.review_batch_days) == (3, 14)


@given(day=_DAYS)
def test_the_last_instant_of_a_day_is_in_that_day_and_before_the_next(day: dt.date) -> None:
    last = last_instant_of(day)

    midnight = dt.datetime.combine(day + dt.timedelta(days=1), dt.time.min, tzinfo=dt.UTC)
    assert last.date() == day
    assert last.utcoffset() == dt.timedelta(0)
    assert last + dt.timedelta(microseconds=1) == midnight


@pytest.mark.parametrize(
    ("status", "granted", "expected"),
    [
        (PersonStatus.INACTIVE, True, PersonStatus.ACTIVE),
        (PersonStatus.INACTIVE, False, PersonStatus.INACTIVE),
        (PersonStatus.ACTIVE, True, PersonStatus.ACTIVE),
    ],
)
def test_a_role_granted_to_an_inactive_person_makes_her_active_again(
    *, status: PersonStatus, granted: bool, expected: PersonStatus
) -> None:
    clock = FakeClock()
    person = _person(clock)
    person.status = status
    fields = no_changes()
    fields["roles_to_grant"] = (grant_of(Role.ANNOTATOR),) if granted else ()
    fields["specialty"] = frozenset() if not granted else None

    person.apply(
        PersonChanges.model_validate(fields), maker=_maker(clock, person.id), author=person.id
    )

    assert person.status is expected


def test_a_status_chosen_with_a_grant_stays_as_chosen() -> None:
    clock = FakeClock()
    person = _person(clock)
    person.status = PersonStatus.INACTIVE
    fields = {**no_changes(), "roles_to_grant": (grant_of(Role.ANNOTATOR),)}
    fields["status"] = PersonStatus.INACTIVE

    made = person.apply(
        PersonChanges.model_validate(fields), maker=_maker(clock, person.id), author=person.id
    )
    record = made[-1]

    assert person.status is PersonStatus.INACTIVE
    assert records.read_body(records.PersonBody, record).status is PersonStatus.INACTIVE


def test_a_change_that_names_nothing_makes_no_record() -> None:
    clock = FakeClock()
    person = _person(clock)

    made = person.apply(
        PersonChanges.model_validate(no_changes()), maker=_maker(clock, person.id), author=person.id
    )

    assert not made


def test_removing_and_granting_the_same_role_ends_the_old_grant_and_begins_a_new_one() -> None:
    clock = FakeClock()
    person = _person(clock)
    old = _held(person, Role.EXPERT, clock)
    clock.advance(dt.timedelta(minutes=5))
    fields = {
        **no_changes(),
        "roles_to_remove": frozenset({Role.EXPERT}),
        "roles_to_grant": (grant_of(Role.EXPERT),),
    }

    person.apply(
        PersonChanges.model_validate(fields), maker=_maker(clock, person.id), author=person.id
    )

    standing = [g for g in person.role_grants if g.removed_at is None]
    assert old.removed_at == clock.now()
    assert len(standing) == 1
    assert standing[0] is not old


def test_removing_a_role_ends_only_the_grants_that_stand_and_leaves_the_withdrawn_one_alone() -> (
    None
):
    clock = FakeClock()
    person = _person(clock)
    withdrawn = _held(person, Role.EXPERT, clock)
    clock.advance(dt.timedelta(hours=1))
    first_removal = clock.now()
    withdrawn.end(first_removal)
    standing = _held(person, Role.EXPERT, clock)
    clock.advance(dt.timedelta(hours=1))
    changes = PersonChanges.model_validate(
        {**no_changes(), "roles_to_remove": frozenset({Role.EXPERT})}
    )

    made = person.apply(changes, maker=_maker(clock, person.id), author=person.id)

    assert [record.superseded_record for record in made] == [standing.record]
    assert standing.removed_at == clock.now()
    assert withdrawn.removed_at == first_removal


def test_the_groups_of_a_granted_role_join_the_specialties_she_holds() -> None:
    clock = FakeClock()
    person = _person(clock, specialties=frozenset({BIRDS}))
    grant = specialist_grant_of(frozenset({RODENTS}))
    changes = PersonChanges.model_validate({**no_changes(), "roles_to_grant": (grant,)})

    made = person.apply(changes, maker=_maker(clock, person.id), author=person.id)

    assert person.specialties == {BIRDS, RODENTS}
    assert records.read_body(records.PersonBody, made[-1]).specialties == frozenset(
        {BIRDS, RODENTS}
    )


def test_a_specialty_that_the_changes_name_decides_over_the_groups_of_a_grant() -> None:
    clock = FakeClock()
    person = _person(clock, specialties=frozenset({BIRDS}))
    fields = {
        **no_changes(),
        "roles_to_grant": (grant_of(Role.EXPERT, specialty=frozenset({RODENTS})),),
        "specialty": frozenset({BIRDS}),
    }

    made = person.apply(
        PersonChanges.model_validate(fields), maker=_maker(clock, person.id), author=person.id
    )

    assert person.specialties == {BIRDS}
    assert records.read_body(records.PersonBody, made[-1]).specialties == frozenset({BIRDS})


def test_a_grant_whose_groups_she_already_holds_makes_no_person_record() -> None:
    clock = FakeClock()
    person = _person(clock, specialties=frozenset({BIRDS}))
    grant = grant_of(Role.EXPERT, specialty=frozenset({BIRDS}))

    made = person.apply(
        PersonChanges.model_validate({**no_changes(), "roles_to_grant": (grant,)}),
        maker=_maker(clock, person.id),
        author=person.id,
    )

    assert [record.type for record in made] == [records.ROLE_GRANT]


@given(held=_GROUPS, granted=_GROUPS, named=st.one_of(st.none(), _GROUPS))
def test_the_specialties_after_a_change_are_the_named_ones_or_the_held_ones_and_the_granted(
    held: frozenset[TaxonomicGroupId],
    granted: frozenset[TaxonomicGroupId],
    named: frozenset[TaxonomicGroupId] | None,
) -> None:
    clock = FakeClock()
    person = _person(clock, specialties=held)
    fields = {
        **no_changes(),
        "roles_to_grant": (grant_of(Role.EXPERT, specialty=granted),),
        "specialty": named,
    }

    after = person.specialties_after(PersonChanges.model_validate(fields))

    assert after == (held | granted if named is None else named)


def test_ending_a_grant_that_no_record_gave_is_refused() -> None:
    clock = FakeClock()
    person = _person(clock)
    grant = RoleGrant.create(Role.EXPERT, clock.now(), person=person)

    with pytest.raises(ValueError, match="record gave"):
        grant.end(clock.now()).record_of(_maker(clock, person.id), person.id)


# -- The version a coordinator read -------------------------------------------------------


def test_a_person_changed_by_a_coordinator_is_superseded_and_by_herself_is_not() -> None:
    clock = FakeClock()
    person = _person(clock)
    read = person.version()

    person.adopt("Iris C.", InterfaceLanguage.SPANISH)
    assert not person.superseded_since(read)
    person.status = PersonStatus.INACTIVE

    assert person.superseded_since(read)


def test_a_grant_removed_after_the_version_was_read_supersedes_it() -> None:
    clock = FakeClock()
    person = _person(clock)
    held = _held(person, Role.EXPERT, clock)
    read = person.version()

    held.end(clock.now() + dt.timedelta(hours=1))

    assert person.superseded_since(read)


@given(first=_ROLES, second=_ROLES)
def test_a_version_depends_on_the_grants_and_not_on_their_order(
    first: frozenset[Role], second: frozenset[Role]
) -> None:
    clock = FakeClock()
    person = _person(clock)
    grants = [RoleGrant.create(role, START, person=person) for role in sorted(first | second)]
    person.role_grants.extend(grants)
    version = person.version()

    person.role_grants.reverse()

    assert person.version() == version
    if grants:
        person.role_grants.pop()
        assert person.version() != version


@given(groups=_GROUPS, other=_GROUPS)
def test_a_version_changes_exactly_when_the_specialties_change(
    groups: frozenset[TaxonomicGroupId], other: frozenset[TaxonomicGroupId]
) -> None:
    clock = FakeClock()
    person = _person(clock, specialties=frozenset(groups))
    version = person.version()

    person.specialties = frozenset(other)

    assert (person.version() != version) == (groups != other)


# -- The login of this computer -----------------------------------------------------------


@given(
    holders=st.sets(st.uuids().map(PersonId), max_size=3),
    named=st.one_of(st.none(), st.uuids().map(PersonId)),
)
def test_the_login_is_held_by_another_when_a_key_belongs_to_someone_the_account_does_not_name(
    holders: set[PersonId], named: PersonId | None
) -> None:
    login = LocalLogin(lambda: frozenset(holders), lambda _account: named, account=None)

    others = {holder for holder in holders if holder != named}

    assert login.holds_another(None) is bool(others)


def test_a_computer_with_no_key_leaves_the_login_free() -> None:
    assert not LocalLogin(frozenset, lambda _account: None, account=None).holds_another(None)


_PEOPLE = st.uuids().map(PersonId)


@given(holders=st.frozensets(_PEOPLE, max_size=3), named=st.one_of(st.none(), _PEOPLE))
def test_the_person_of_the_login_always_holds_a_key_on_this_computer(
    holders: frozenset[PersonId], named: PersonId | None
) -> None:
    login = LocalLogin(lambda: holders, lambda _account: named, account=None)

    person = login.signed_in_person()

    assert person is None or person in holders


@given(holders=st.frozensets(_PEOPLE, min_size=1, max_size=3), data=st.data())
def test_the_person_whom_the_account_names_is_the_person_of_the_login_when_she_holds_a_key(
    holders: frozenset[PersonId], data: st.DataObject
) -> None:
    named = data.draw(st.sampled_from(sorted(holders)))
    login = LocalLogin(lambda: holders, lambda _account: named, account=None)

    assert login.signed_in_person() == named


def test_a_login_whose_account_names_nobody_takes_the_one_person_whose_key_it_holds() -> None:
    member = PersonId(uuid.uuid4())
    login = LocalLogin(lambda: frozenset({member}), lambda _account: None, account=None)

    assert login.signed_in_person() == member


def test_the_account_of_the_login_is_what_names_the_person() -> None:
    account = StorageAccountId("ana@example.org")
    founder, other = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    login = LocalLogin(
        lambda: frozenset({founder, other}),
        lambda given: founder if given == account else None,
        account=account,
    )

    assert login.signed_in_person() == founder


def test_a_login_whose_account_names_someone_without_a_key_here_names_nobody() -> None:
    held, named = PersonId(uuid.uuid4()), PersonId(uuid.uuid4())
    login = LocalLogin(lambda: frozenset({held}), lambda _account: named, account=None)

    assert login.signed_in_person() is None


def test_a_login_that_holds_keys_of_two_people_and_names_nobody_names_nobody() -> None:
    holders = frozenset({PersonId(uuid.uuid4()), PersonId(uuid.uuid4())})
    login = LocalLogin(lambda: holders, lambda _account: None, account=None)

    assert login.signed_in_person() is None


def test_a_computer_with_no_key_has_no_person_of_the_login() -> None:
    assert LocalLogin(frozenset, lambda _account: None, account=None).signed_in_person() is None
