"""Unit tests of who may see and answer a restricted field at an arrival (D-955, UC-18 V5.2)."""

import datetime as dt
import uuid
from typing import Final

import pytest

from pacha.annotation.consensus.experts import experts_who_may_see, people_admitted
from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.consensus import FakeExperts

_ORGANISATION: Final = OrganisationId(uuid.UUID(int=3))
_SINCE: Final = dt.datetime(2030, 1, 5, tzinfo=dt.UTC)
_NOW: Final = ArrivalKey(_SINCE + dt.timedelta(days=1), RecordId(uuid.UUID(int=9)))
_NADIA, _GRETA, _ULLA = (PersonId(uuid.UUID(int=number)) for number in (11, 12, 13))


def _people() -> FakeExperts:
    """Give a coordinator, an expert and a specialist, each with one role."""
    since = ArrivalKey(_SINCE, RecordId(uuid.UUID(int=0)))
    experts = FakeExperts(organisation=_ORGANISATION)
    experts.grants += [
        (_NADIA, Role.COORDINATOR, _SINCE, since),
        (_GRETA, Role.EXPERT, _SINCE, since),
        (_ULLA, Role.SPECIALIST, _SINCE, since),
    ]
    return experts


@pytest.mark.parametrize(
    ("readers", "admitted"),
    [
        (FieldReaders.EVERY_MEMBER, None),
        (FieldReaders.COORDINATORS_ONLY, {_NADIA}),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, {_NADIA, _GRETA, _ULLA}),
    ],
)
def test_a_field_admits_the_people_whose_role_its_mark_names(
    readers: FieldReaders, admitted: set[PersonId] | None
) -> None:
    assert people_admitted(_people(), _ORGANISATION, readers, _NOW) == admitted


def test_a_field_kept_to_the_coordinators_leaves_no_expert_or_specialist_to_answer_it() -> None:
    on_hand = experts_who_may_see(_people(), _ORGANISATION, FieldReaders.COORDINATORS_ONLY, _NOW)

    assert (on_hand.experts, on_hand.specialists) == (frozenset(), frozenset())
