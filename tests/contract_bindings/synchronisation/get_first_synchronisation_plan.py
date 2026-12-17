"""The contract binding of get_first_synchronisation_plan, on the founder's computer.

The storage's script gives 1.4 GB to download in three minutes, and the plan names the key that
the computer's secure store holds for the founder. The binding never calls the operation under
test (D-1047).
"""

import datetime as dt
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import DiskSpace, FirstSynchronisationPlan
from pacha.shared_kernel.enumerations import StorageUnit
from pacha.shared_kernel.identifiers import ComputerKeyId
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld, founder_id, founding_world
from tests.support.query_world import QueryWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open a computer whose founder has not synchronised yet.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        yield QueryWorld(
            world,
            arguments=lambda founded: {"member": founder_id(founded)},
            preconditions={"P1": _person_exists, "P2": _never_synchronised},
            result=_result,
            founded=True,
        )


def _person_exists(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    row = world.own.connection.execute(
        'SELECT COUNT(*) FROM "person" WHERE "id" = ?', (str(arguments["member"]),)
    ).fetchone()
    return bool(row[0])


def _never_synchronised(world: FoundingWorld, _arguments: Mapping[str, object]) -> bool:
    return world.own.connection.execute("SELECT 1 FROM exchange_log").fetchone() is None


def _result(world: FoundingWorld, arguments: Mapping[str, object], result: object) -> bool:
    keys = world.own.connection.execute(
        'SELECT "computer_key" FROM "computer_key" WHERE "person" = ?', (str(arguments["member"]),)
    ).fetchall()
    return (
        result
        == FirstSynchronisationPlan(
            computer_key=ComputerKeyId(str(keys[0][0])),
            volume_to_receive=DiskSpace(amount=1.4, unit=StorageUnit.GIGABYTE),
            time_to_receive=dt.timedelta(minutes=3),
        )
        and len(keys) == 1
    )
