"""The contract binding of replace_epicollect_client_app: a new client app opens the project."""

from pacha.shared_kernel.enumerations import EpicollectConnectionState
from tests.contract_bindings.field_register.epicollect import (
    NEW_CLIENT,
    PROJECT,
    connected,
    connection_world,
    connections,
)
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    connected(world)
    client_id, client_secret = NEW_CLIENT
    return {"coordinator": COORDINATOR, "client_id": client_id, "client_secret": client_secret}


def _holds(world: RegisterWorld, _args: Arguments) -> bool:
    return (
        connections(world, EpicollectConnectionState.CONNECTED) == [PROJECT]
        and world.epicollect.checked[-1] == NEW_CLIENT[0]
        and world.secrets.secret == NEW_CLIENT
        and world.folder_secrets.secret == NEW_CLIENT
    )


open_world = connection_world(_call, connected_before=True, holds=_holds)
