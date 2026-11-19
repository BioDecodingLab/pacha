"""A founding record as Annotation's tests need it, and a reader of the rows it gives.

The subscriber of Annotation reads only the organisation that the record names, so the body of
the record here holds that and the first coordinator. The integration test founds a real
organisation through Synchronisation and membership and checks the real body (D-1098).
"""

import uuid
from typing import Final

from pacha.annotation.subscriber import FOUNDING_RECORD
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import KEY, PartitionWorld
from tests.support.clock import FakeClock

# The tables that a founding fills in Annotation's own file, in the order that tests count them:
# the rule, the fields, the unit of the count, the dependencies and the starting values.
FOUNDING_TABLES: Final = (
    "consensus_rule",
    "observation_field",
    "number_field",
    "observation_field_dependents",
    "field_value",
)

# The organisation that the other helpers of this world already use, and an invented founder.
ORGANISATION: Final = OrganisationId(uuid.UUID(int=3))
FOUNDER: Final = PersonId(uuid.UUID(int=1))


def founding_record(
    clock: FakeClock,
    *,
    organisation: OrganisationId = ORGANISATION,
    founder: PersonId = FOUNDER,
) -> Record:
    """Make a founding record at the clock's instant, without a verdict.

    Args:
        clock: The clock that gives the record's time and the time part of its identifier.
        organisation: The organisation that the record founds.
        founder: The first coordinator, who is also the record's author.

    Returns:
        The record, as its author made it.
    """
    now = clock.now()
    return Record(
        identifier=RecordId(new_record_id(now)),
        type=FOUNDING_RECORD,
        version=1,
        author=founder,
        key=KEY,
        time=now,
        superseded_record=None,
        body={"organisation": str(organisation), "coordinator": str(founder)},
    )


def row_of(world: PartitionWorld, table: str) -> dict[str, object]:
    """Read the one row of a table as a dictionary of its columns.

    Args:
        world: The world whose file holds the table.
        table: A table name of this test module's own choosing, never input.

    Returns:
        The columns and their values.

    Raises:
        AssertionError: When the table does not hold exactly one row.
    """
    statement = f'SELECT * FROM "{table}"'  # noqa: S608  # nosec B608 # The test names the table.
    cursor = world.own.connection.execute(statement)
    rows = cursor.fetchall()
    assert len(rows) == 1, f"{table} holds {len(rows)} rows, not one"
    names = [column[0] for column in cursor.description]
    return dict(zip(names, rows[0], strict=True))
