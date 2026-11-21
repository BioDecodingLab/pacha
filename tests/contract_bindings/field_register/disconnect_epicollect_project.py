"""The contract binding of disconnect_epicollect_project: the project's secret leaves PACHA."""

from pacha.shared_kernel.enumerations import EpicollectConnectionState
from tests.contract_bindings.field_register.epicollect import (
    PROJECT,
    connected,
    connection_world,
    connections,
)
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    connected(world)
    return {"coordinator": COORDINATOR}


def _holds(world: RegisterWorld, _args: Arguments) -> bool:
    return (
        connections(world, EpicollectConnectionState.DISCONNECTED) == [PROJECT]
        and not connections(world, EpicollectConnectionState.CONNECTED)
        and world.secrets.secret is None
        and world.folder_secrets.secret is None
    )


open_world = connection_world(_call, connected_before=True, holds=_holds)
