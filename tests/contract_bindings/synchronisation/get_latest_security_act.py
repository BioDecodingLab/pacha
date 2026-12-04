"""The contract binding of get_latest_security_act, read in the scene of the people queries.

The call reads the arrival of Nuno's inactive status.

The binding never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of the people queries share their scene.

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import SecurityActRecord
from pacha.shared_kernel.enumerations import SecurityAct
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people_queries import Scene, exists, open_people_world


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer with the scene of the people queries.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with open_people_world(
        folder,
        lambda scene: {"member": scene.founder, "person": scene.nuno},
        {
            "P1": exists("member"),
            "P2": exists("person"),
            "P3": lambda world, scene, _arguments: (
                world.own.connection.execute(
                    'SELECT 1 FROM "record" WHERE "author" = ? AND "type" = ?',
                    (str(scene.founder), "Person"),
                ).fetchone()
                is not None
            ),
        },
        _result,
    ) as world:
        yield world


def _result(
    world: FoundingWorld, scene: Scene, arguments: Mapping[str, object], result: object
) -> bool:
    del arguments  # The scene gives the expected act.
    return (
        isinstance(result, SecurityActRecord)
        and result.act is SecurityAct.PERSON_SET_INACTIVE
        and result.made_by == _founder_name(world, scene)
    )


def _founder_name(world: FoundingWorld, scene: Scene) -> str:
    row = world.own.connection.execute(
        'SELECT "display_name" FROM "person" WHERE "id" = ?', (str(scene.founder),)
    ).fetchone()
    return str(row[0])
