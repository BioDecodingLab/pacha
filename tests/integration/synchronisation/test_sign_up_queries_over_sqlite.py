"""Integration test of get_display_name_conflict over the module's real SQLite file.

Two computers may each let one member take the same display name before either hears of the
other, and the member whose record comes first counts (UC-44 E13, I-01). The test writes the two
people's rows into the file itself, as the arrival of their records would, and reads the clash
through the service.
"""

import uuid
from pathlib import Path

from pacha.shared_kernel.identifiers import PersonId
from tests.support.people import founded_world


def _uuid7_at(millisecond: int) -> PersonId:
    """Make a person identifier whose time part orders it, as a UUID version 7 does."""
    return PersonId(uuid.UUID(f"{millisecond:08x}-0000-7000-8000-000000000000"))


def test_only_the_later_member_learns_that_her_display_name_clashes(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        first, later = _uuid7_at(1), _uuid7_at(2)
        with world.own.transaction() as connection:
            # Each new row copies the founder's row, so it keeps every column a person has.
            for person in (later, first):
                connection.execute(
                    'CREATE TEMP TABLE "copy" AS SELECT * FROM "person" WHERE "id" = ?',
                    (str(founder),),
                )
                connection.execute(
                    'UPDATE "copy" SET "id" = ?, "display_name" = ?', (str(person), "Laia")
                )
                connection.execute('INSERT INTO "person" SELECT * FROM "copy"')
                connection.execute('DROP TABLE "copy"')

        clash_of_later = world.service.get_display_name_conflict(later)
        clash_of_first = world.service.get_display_name_conflict(first)

        assert clash_of_later == "Laia"
        assert clash_of_first is None
