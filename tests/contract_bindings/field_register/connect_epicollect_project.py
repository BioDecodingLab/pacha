"""The contract binding of connect_epicollect_project: the organisation connects its project."""

from pacha.shared_kernel.enumerations import EpicollectConnectionState
from tests.contract_bindings.field_register.epicollect import (
    CLIENT,
    PROJECT,
    connection_world,
    connections,
)
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(_world: RegisterWorld) -> Arguments:
    client_id, client_secret = CLIENT
    return {
        "coordinator": COORDINATOR,
        "project_name": PROJECT,
        "client_id": client_id,
        "client_secret": client_secret,
    }


def _holds(world: RegisterWorld, _args: Arguments) -> bool:
    return (
        connections(world, EpicollectConnectionState.CONNECTED) == [PROJECT]
        and world.secrets.secret == CLIENT
        and world.folder_secrets.secret == CLIENT
        and all(CLIENT[1] not in str(r.body) for r in world.outbox.waiting.made)
    )


open_world = connection_world(_call, connected_before=False, holds=_holds)
