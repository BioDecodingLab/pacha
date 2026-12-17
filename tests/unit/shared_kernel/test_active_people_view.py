"""Unit tests of the people that the distribution of batches reads from Synchronisation (UC-07).

Each test arranges rows in the owner's file of its own data folder and reads them back through the
read-only view (D-1038, D-1057). A coordinator sees each active person with the roles that stand at
the trusted time, and a specialist with the end of her access and the days her review batches last.
"""

import datetime as dt
import uuid

from pacha.shared_kernel.enumerations import PersonStatus, Role, RoleGrantState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId, TaxonomicGroupId
from pacha.shared_kernel.values import ActivePerson, Interval
from pacha.shared_kernel.views import PeopleView
from tests.support.clock import START, FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import GIVEN_AT, grant_row


def _person(
    files: ModuleFiles,
    status: PersonStatus,
    *grants: dict[str, object],
    specialties: frozenset[TaxonomicGroupId] = frozenset(),
) -> PersonId:
    person = PersonId(uuid.uuid4())
    files.arrange(
        Module.SYNCHRONISATION,
        "person",
        {"id": person, "status": status, "specialties": specialties},
    )
    for grant in grants:
        files.arrange(Module.SYNCHRONISATION, "role_grant", {**grant, "person": person})
    return person


def _view(files: ModuleFiles) -> PeopleView:
    return PeopleView(files.owner_file(Module.SYNCHRONISATION), FakeClock())


def _only(files: ModuleFiles) -> ActivePerson:
    found = _view(files).get_active_people()
    assert len(found) == 1
    return found[0]


def test_only_active_people_are_listed_with_the_roles_in_force(module_files: ModuleFiles) -> None:
    placeholder = PersonId(uuid.uuid4())
    expert = _person(
        module_files,
        PersonStatus.ACTIVE,
        grant_row(placeholder, Role.EXPERT),
        grant_row(placeholder, Role.ANNOTATOR, RoleGrantState.WITHDRAWN),
    )
    _person(module_files, PersonStatus.INACTIVE, grant_row(placeholder, Role.ANNOTATOR))

    found = _view(module_files).get_active_people()

    assert [(each.person, each.roles_in_force) for each in found] == [
        (expert, frozenset({Role.EXPERT}))
    ]


def test_an_active_person_without_a_grant_is_listed_with_no_role(module_files: ModuleFiles) -> None:
    person = _person(module_files, PersonStatus.ACTIVE)

    found = _view(module_files).get_active_people()

    assert [(each.person, each.roles_in_force) for each in found] == [(person, frozenset())]


def test_a_specialist_shows_the_end_of_her_access_and_the_days_of_her_review_batches(
    module_files: ModuleFiles,
) -> None:
    placeholder = PersonId(uuid.uuid4())
    ends = START + dt.timedelta(days=30)
    group = TaxonomicGroupId(uuid.uuid4())
    grant = {
        **grant_row(placeholder, Role.SPECIALIST),
        "validity": Interval(GIVEN_AT, ends),
        "review_batch_days": 5,
    }
    specialist = _person(module_files, PersonStatus.ACTIVE, grant, specialties=frozenset({group}))

    found = _only(module_files)

    assert (found.person, found.access_end, found.time_limit, found.specialties) == (
        specialist,
        ends.date(),
        dt.timedelta(days=5),
        frozenset({group}),
    )


def test_a_specialist_whose_access_ended_is_listed_without_the_role(
    module_files: ModuleFiles,
) -> None:
    placeholder = PersonId(uuid.uuid4())
    _person(
        module_files,
        PersonStatus.ACTIVE,
        grant_row(placeholder, Role.SPECIALIST, RoleGrantState.EXPIRED),
    )

    found = _only(module_files)

    assert (found.roles_in_force, found.access_end, found.time_limit) == (frozenset(), None, None)


def test_a_person_who_is_no_specialist_shows_no_end_and_no_limit(
    module_files: ModuleFiles,
) -> None:
    placeholder = PersonId(uuid.uuid4())
    _person(module_files, PersonStatus.ACTIVE, grant_row(placeholder, Role.COORDINATOR))

    found = _only(module_files)

    assert (found.access_end, found.time_limit) == (None, None)


def test_the_latest_specialist_grant_in_force_gives_the_end_and_the_limit(
    module_files: ModuleFiles,
) -> None:
    placeholder = PersonId(uuid.uuid4())
    earlier = START + dt.timedelta(days=10)
    later = START + dt.timedelta(days=40)
    older = {
        **grant_row(placeholder, Role.SPECIALIST),
        "id": "00000000-0000-0000-0000-000000000001",
        "validity": Interval(GIVEN_AT, earlier),
        "review_batch_days": 2,
    }
    newer = {
        **grant_row(placeholder, Role.SPECIALIST),
        "id": "00000000-0000-0000-0000-000000000002",
        "validity": Interval(GIVEN_AT, later),
        "review_batch_days": 9,
    }
    _person(module_files, PersonStatus.ACTIVE, older, newer)

    found = _only(module_files)

    assert (found.access_end, found.time_limit) == (later.date(), dt.timedelta(days=9))


# --- The specialist whose access ended (UC-07 E2)


def _lost(files: ModuleFiles, person: PersonId) -> bool:
    return _view(files).has_lost_specialist_access(person)


def test_a_specialist_whose_grant_expired_or_was_removed_has_lost_her_access(
    module_files: ModuleFiles,
) -> None:
    placeholder = PersonId(uuid.uuid4())
    expired = _person(
        module_files,
        PersonStatus.ACTIVE,
        grant_row(placeholder, Role.SPECIALIST, RoleGrantState.EXPIRED),
    )
    removed = _person(
        module_files,
        PersonStatus.ACTIVE,
        grant_row(placeholder, Role.SPECIALIST, RoleGrantState.WITHDRAWN),
    )

    assert (_lost(module_files, expired), _lost(module_files, removed)) == (True, True)


def test_a_specialist_who_holds_the_role_now_has_not_lost_her_access(
    module_files: ModuleFiles,
) -> None:
    placeholder = PersonId(uuid.uuid4())
    # The first grant ended, the second one stands, so she holds the role at the trusted time.
    ended = {**grant_row(placeholder, Role.SPECIALIST, RoleGrantState.EXPIRED), "id": uuid.uuid4()}
    standing = {**grant_row(placeholder, Role.SPECIALIST), "id": uuid.uuid4()}
    person = _person(module_files, PersonStatus.ACTIVE, ended, standing)

    assert _lost(module_files, person) is False


def test_a_person_who_never_held_the_role_or_lost_another_one_has_not_lost_her_access(
    module_files: ModuleFiles,
) -> None:
    placeholder = PersonId(uuid.uuid4())
    never = _person(module_files, PersonStatus.ACTIVE)
    other = _person(
        module_files,
        PersonStatus.ACTIVE,
        grant_row(placeholder, Role.EXPERT, RoleGrantState.EXPIRED),
    )

    assert (_lost(module_files, never), _lost(module_files, other)) == (False, False)
