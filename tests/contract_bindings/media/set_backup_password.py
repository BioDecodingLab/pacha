"""The contract binding of set_backup_password: the organisation's first backup password."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.media.tables import BackupPasswordRow
from pacha.shared_kernel.files import to_column
from tests.contract_bindings.media.backups import PASSWORD, BackupScene, scene_in
from tests.contracts.operations.contract import Call, Clause
from tests.support.field_register import ORGANISATION


class PasswordWorld:
    """A world whose organisation has no backup password yet (UC-15 V8.1)."""

    def __init__(self, scene: BackupScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the command has no exception."""
        del clause
        world = self.scene.world
        return Call(
            world.service,
            {
                "coordinator": world.coordinator,
                "backup_password": PASSWORD,
                "repeated_password": PASSWORD,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3: the coordinator opened PACHA, the entries match, no password exists."""
        with self.scene.world.own.bound():
            none_yet = BackupPasswordRow.get_or_none() is None
        return {
            "P1": call.arguments["coordinator"] == self.scene.world.coordinator,
            "P2": call.arguments["backup_password"] == call.arguments["repeated_password"],
            "P3": none_yet,
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2 from the password's row and from the waiting records."""
        del call
        world = self.scene.world
        with world.own.bound():
            rows = list(BackupPasswordRow.select())
        if result is not None or len(rows) != 1:
            return False
        row = rows[0]
        # The clear text reaches the destination only; no record carries it (D-354, D-861).
        clear = all(PASSWORD not in repr(record.body) for record in world.outbox.waiting.made)
        return {
            "Q1": world.destination.passwords == [PASSWORD]
            and clear
            and row.organisation == str(ORGANISATION),
            "Q2": row.given_on == to_column(world.ports.clock.now()),
        }[clause.identifier]

    def snapshot(self) -> bytes:
        """Digest the module's file and the waiting records."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[PasswordWorld]:
    """Open a world in the folder."""
    with scene_in(folder) as scene:
        yield PasswordWorld(scene)
