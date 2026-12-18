"""get_display_name_conflict reads the module's real SQLite file after the name records arrive.

Two computers may each let one member take a display name before either hears of the other. The
member whose record of the name comes first in the record series keeps it, and only the other
member hears of the clash (UC-44 E13.1 and E13.2, D-933). Every person and name is invented
(D-1082).
"""

import uuid
from pathlib import Path
from typing import Final

from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.synchronisation.records import PERSON, PersonBody, RecordMaker
from tests.support.bus import arrival
from tests.support.people import founded_world, organisation_of

_NAME: Final = "Laia"
_KEY: Final = ComputerKeyId("5a" * 32)
"""The key of the members' own computers, which this computer does not hold."""


def _person_at(millisecond: int) -> PersonId:
    """Make a person's identifier whose time part orders it, as a UUID version 7 does."""
    return PersonId(uuid.UUID(f"{millisecond:08x}-0000-7000-8000-000000000000"))


def test_only_the_member_whose_name_record_comes_later_hears_of_the_clash(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _founder):
        # The member with the later identifier writes the name in the earlier file, so an order by
        # identifier would count the other member.
        first, later = _person_at(3), _person_at(2)
        maker = RecordMaker(world.clock, _KEY)
        named = {
            person: maker.make(
                PERSON,
                PersonBody(person=person, organisation=organisation_of(world), display_name=_NAME),
                author=person,
            )
            for person in (first, later)
        }
        world.arrivals.land(arrival(named[later], 7), arrival(named[first], 5))
        world.bus.catch_up()

        clash_of_first = world.service.get_display_name_conflict(first)
        clash_of_later = world.service.get_display_name_conflict(later)

        assert clash_of_first is None
        assert clash_of_later == _NAME
