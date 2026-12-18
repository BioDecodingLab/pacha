"""Tests of the people view's list of the active people who hold a role in force (UC-19 E1)."""

import uuid

from pacha.shared_kernel.enumerations import PersonStatus, Role, RoleGrantState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.values import RoleHolder
from pacha.shared_kernel.views import PeopleView
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

_ESCALATION = frozenset({Role.EXPERT, Role.SPECIALIST})


def _person(
    files: ModuleFiles,
    name: str | None,
    *grants: tuple[Role, RoleGrantState],
    active: bool = True,
    identifier: uuid.UUID | None = None,
) -> PersonId:
    person = PersonId(uuid.uuid4() if identifier is None else identifier)
    status = PersonStatus.ACTIVE if active else PersonStatus.INACTIVE
    files.arrange(
        Module.SYNCHRONISATION,
        "person",
        {"id": str(person), "display_name": name, "status": status},
    )
    for role, state in grants:
        files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(person, role, state))
    return person


def _view(files: ModuleFiles) -> PeopleView:
    return PeopleView(files.owner_file(Module.SYNCHRONISATION), FakeClock())


def test_an_active_person_comes_once_for_each_role_she_holds_in_force(
    module_files: ModuleFiles,
) -> None:
    both = _person(
        module_files,
        "Nadia",
        (Role.EXPERT, RoleGrantState.GRANTED),
        (Role.SPECIALIST, RoleGrantState.GRANTED),
        (Role.COORDINATOR, RoleGrantState.GRANTED),
    )

    holders = _view(module_files).active_holders(_ESCALATION)

    assert holders == [
        RoleHolder(person=both, display_name="Nadia", role=Role.EXPERT),
        RoleHolder(person=both, display_name="Nadia", role=Role.SPECIALIST),
    ]


def test_an_inactive_person_and_a_role_that_ended_or_was_withdrawn_give_no_entry(
    module_files: ModuleFiles,
) -> None:
    _person(module_files, "Iker", (Role.EXPERT, RoleGrantState.GRANTED), active=False)
    _person(module_files, "Greta", (Role.EXPERT, RoleGrantState.EXPIRED))
    _person(module_files, "Wanda", (Role.SPECIALIST, RoleGrantState.WITHDRAWN))
    _person(module_files, "Ana", (Role.ANNOTATOR, RoleGrantState.GRANTED))

    assert _view(module_files).active_holders(_ESCALATION) == []


def test_the_holders_come_in_the_order_of_their_display_names(module_files: ModuleFiles) -> None:
    # Henrik holds the other role, so his place between two experts shows that the name comes
    # before the role.
    for name, role in (
        ("Wanda", Role.EXPERT),
        ("Henrik", Role.SPECIALIST),
        ("Greta", Role.EXPERT),
    ):
        _person(module_files, name, (role, RoleGrantState.GRANTED))

    names = [each.display_name for each in _view(module_files).active_holders(_ESCALATION)]

    assert names == ["Greta", "Henrik", "Wanda"]


def test_two_people_of_one_name_come_in_the_order_of_their_identifiers(
    module_files: ModuleFiles,
) -> None:
    # The higher identifier is saved first, so only the sort puts the lower one first.
    for number in (9, 2):
        _person(
            module_files,
            "Ana",
            (Role.EXPERT, RoleGrantState.GRANTED),
            identifier=uuid.UUID(int=number),
        )

    people = [each.person for each in _view(module_files).active_holders(_ESCALATION)]

    assert people == [PersonId(uuid.UUID(int=2)), PersonId(uuid.UUID(int=9))]


def test_a_person_whose_file_has_no_name_comes_with_an_empty_name(
    module_files: ModuleFiles,
) -> None:
    unnamed = _person(module_files, None, (Role.EXPERT, RoleGrantState.GRANTED))

    (holder,) = _view(module_files).active_holders(_ESCALATION)

    assert holder == RoleHolder(person=unnamed, display_name="", role=Role.EXPERT)
