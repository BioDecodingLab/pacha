"""Integration test for an invitation that lacks a part, over the module's own file (UC-36 E5)."""

from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import PersonData
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import InvalidInputError
from tests.support.founding import DETAILS, PLACE, access, founding_world
from tests.support.people import founder_of


@pytest.mark.parametrize(
    ("full_name", "contact", "missing"),
    [
        (" ", "felix.n@correo.example", "full name of the person to invite is missing"),
        ("Félix N.", " ", "address of Félix N.'s storage account is missing"),
    ],
    ids=["a blank name", "a blank address"],
)
def test_an_invitation_that_lacks_a_name_or_an_address_is_refused_and_records_nobody(
    tmp_path: Path, full_name: str, contact: str, missing: str
) -> None:
    invitation = PersonData(
        full_name=full_name,
        contact=contact,
        roles=frozenset({Role.ANNOTATOR}),
        specialty=frozenset(),
    )
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)
        before = world.snapshot()

        with pytest.raises(InvalidInputError, match=missing):
            world.service.create_person(founder_of(world), invitation)

        assert world.snapshot() == before
