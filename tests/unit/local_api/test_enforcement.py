"""Tests of the one enforcement point: the role matrix and the store's state (D-190, CE-4)."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.local_api.enforcement import (
    ActOutsideRole,
    EnforcementPoint,
    LoggedRefusals,
    RefusedAct,
)
from pacha.local_api.operations import catalog_operations
from pacha.shared_kernel.enumerations import Role, StoreWrites
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.domain import RoleMatrix
from pacha.synchronisation.ports import CloudStoreUnreachableError
from pacha.synchronisation.role_matrix import ROLE_MATRIX
from pacha.synchronisation.store_room import STORE_ACTS
from pacha.synchronisation.store_silence import ActWhileStoreSilent

PERSON: Final = PersonId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"))
COORDINATORS: Final = frozenset({Role.COORDINATOR})
MATRIX: Final = RoleMatrix(
    MappingProxyType(
        {
            "create_person": (COORDINATORS,),
            "get_field_disagreements": (COORDINATORS, frozenset({Role.EXPERT})),
        },
    ),
)


@dataclass
class FakeRoles:
    """Gives every person the same roles, and counts the reads."""

    held: set[Role] = field(default_factory=set)
    reads: int = 0

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Give the fake's roles, whoever the person."""
        del person  # Every person of the fake holds the same roles.
        self.reads += 1
        return set(self.held)


@dataclass
class FakeRefusals:
    """Keeps each refused attempt in a list."""

    kept: list[RefusedAct] = field(default_factory=list)

    def record(self, refused: RefusedAct) -> None:
        """Keep the attempt."""
        self.kept.append(refused)


@dataclass(frozen=True)
class FakeStore:
    """Gives a set state of the cloud store."""

    silent: bool
    state: StoreWrites = StoreWrites.ACCEPTED

    def writes(self) -> StoreWrites:
        """Give the set state of the writes."""
        return self.state

    def answers(self) -> bool:
        """Tell whether the store answers, as the test set."""
        return not self.silent


def _point(held: set[Role]) -> tuple[EnforcementPoint, FakeRoles, FakeRefusals]:
    roles, refusals = FakeRoles(held), FakeRefusals()
    return EnforcementPoint(MATRIX, roles, refusals), roles, refusals


def _refused_for_silence(operations: Iterable[str], store: FakeStore) -> set[str]:
    no_roles = RoleMatrix(MappingProxyType({}))
    point = EnforcementPoint(no_roles, FakeRoles(), FakeRefusals(), store)
    refused = set()
    for operation in operations:
        try:
            point.admit(operation, PERSON)
        except CloudStoreUnreachableError:
            refused.add(operation)
    return refused


def test_an_act_without_a_row_passes_without_reading_roles() -> None:
    point, roles, refusals = _point(set())

    point.admit("list_background_tasks", PERSON)

    assert (roles.reads, refusals.kept) == (0, [])


def test_an_act_inside_the_actor_s_roles_passes() -> None:
    point, _, refusals = _point({Role.ANNOTATOR, Role.COORDINATOR})

    point.admit("create_person", PERSON)

    assert not refusals.kept


def test_an_act_outside_the_actor_s_roles_is_refused_and_kept() -> None:
    point, _, refusals = _point({Role.ANNOTATOR})

    with pytest.raises(ActOutsideRole):
        point.admit("create_person", PERSON)

    assert refusals.kept == [RefusedAct(actor=PERSON, action="create_person")]


def test_an_act_that_asks_two_roles_needs_both() -> None:
    point, _, refusals = _point({Role.COORDINATOR})

    with pytest.raises(ActOutsideRole):
        point.admit("get_field_disagreements", PERSON)

    assert [kept.action for kept in refusals.kept] == ["get_field_disagreements"]


def test_an_act_with_a_row_and_no_person_is_refused() -> None:
    point, roles, _ = _point({Role.COORDINATOR})

    with pytest.raises(ActOutsideRole):
        point.admit("create_person", None)

    assert roles.reads == 0


def test_only_a_silent_store_refuses_each_operation_that_needs_it_and_no_other() -> None:
    # The catalog is a finite list, so the test asks for every operation of it and samples none.
    catalog = [operation.name for operation in catalog_operations()]
    needs = {
        name for name, row in STORE_ACTS.items() if row.while_silent is ActWhileStoreSilent.REFUSES
    }

    assert _refused_for_silence(catalog, FakeStore(silent=True)) == needs
    assert _refused_for_silence(catalog, FakeStore(silent=False)) == set()


def test_a_silent_store_is_named_before_the_room_that_it_last_reported() -> None:
    store = FakeStore(silent=True, state=StoreWrites.FULL)
    point = EnforcementPoint(MATRIX, FakeRoles({Role.COORDINATOR}), FakeRefusals(), store)

    with pytest.raises(CloudStoreUnreachableError):
        point.admit("create_person", PERSON)


def test_an_act_outside_a_role_is_refused_for_the_role_while_the_store_is_silent() -> None:
    refusals = FakeRefusals()
    point = EnforcementPoint(MATRIX, FakeRoles({Role.ANNOTATOR}), refusals, FakeStore(silent=True))

    with pytest.raises(ActOutsideRole):
        point.admit("create_person", PERSON)

    assert [kept.action for kept in refusals.kept] == ["create_person"]


@given(
    held=st.frozensets(st.sampled_from(Role)),
    needs=st.lists(st.frozensets(st.sampled_from(Role), min_size=1), max_size=3),
)
def test_the_matrix_admits_exactly_who_holds_one_role_of_every_set(
    held: frozenset[Role], needs: list[frozenset[Role]]
) -> None:
    matrix = RoleMatrix(MappingProxyType({"an_act": tuple(needs)}))

    admitted = matrix.admits("an_act", held)

    assert admitted == all(held & needed for needed in needs)


def test_the_logged_refusal_names_actor_and_action(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="pacha.local_api.refusals"):
        LoggedRefusals().record(RefusedAct(actor=PERSON, action="create_person"))

    # The log file's test in tests/integration/local_api/test_start.py checks the UTC time.
    (entry,) = caplog.records
    # The logging module sets the fields of «extra» as the entry's own attributes.
    assert (entry.__dict__["actor"], entry.__dict__["action"]) == (PERSON, "create_person")
    assert str(PERSON) in entry.getMessage()


def test_the_code_s_matrix_names_only_operations_whose_actor_is_a_person() -> None:
    actors = {operation.name: operation.actor for operation in catalog_operations()}

    assert [name for name in ROLE_MATRIX.rows if actors.get(name) is None] == []
    assert len(ROLE_MATRIX.rows) > len(actors) // 2
