"""The contract binding of list_late_acts, read in the scene of ``tests/support/late_list.py``."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import LateAct, LateActsSummary
from tests.contracts.operations.contract import ContractWorld
from tests.support.exchange_queries import IKER, at
from tests.support.founding import FoundingWorld, founder_id, founding_world
from tests.support.late_list import (
    ANSWER,
    BATCH,
    FIELD,
    MESSAGE,
    REASON,
    SEQUENCE,
    arrange_late_acts,
    coordinator_in_force,
)
from tests.support.query_world import QueryWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer with the scene.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with founding_world(folder) as world:
        yield QueryWorld(
            world,
            arguments=lambda founded: {"coordinator": founder_id(founded)},
            preconditions={"P1": coordinator_in_force},
            result=_result,
            founded=True,
            preparations=dict.fromkeys(("P1", "R", "S"), arrange_late_acts),
        )


def _result(world: FoundingWorld, arguments: Mapping[str, object], result: object) -> bool:
    del world, arguments  # The scene gives the expected groups.
    return result == [
        LateActsSummary(
            author=IKER,
            author_name="",
            batch=batch,
            reason=REASON,
            left=False,
            acts=(
                LateAct(
                    record=record.identifier,
                    record_type=record.type,
                    sequence=SEQUENCE,
                    field=FIELD,
                    arrived_at=arrived,
                ),
            ),
        )
        for batch, record, arrived in ((None, MESSAGE, at(8, 40)), (BATCH, ANSWER, at(8, 50)))
    ]
