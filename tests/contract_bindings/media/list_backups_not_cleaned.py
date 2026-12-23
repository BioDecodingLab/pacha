"""The contract binding of list_backups_not_cleaned: the backups still holding a text (UC-45 V7).

The scene is Media's backup scene (tests/contract_bindings/media/backups.py): a place that a
backup run has written to, one that none has, and one that a run wrote to after the erasure.
"""

import datetime as dt
import hashlib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.tables import BackupPlaceRow
from pacha.shared_kernel.identifiers import MessageId
from tests.contract_bindings.media.backups import BackupScene
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_world import MediaWorld

_ERASED: Final = dt.datetime(2030, 3, 1, 12, 0, tzinfo=dt.UTC)


class NotCleanedBinding:
    """Arranges and reads the clauses of list_backups_not_cleaned."""

    def __init__(self, scene: BackupScene) -> None:
        """Keep the backup scene and name the erased message."""
        self.scene = scene
        self.message = MessageId(uuid.uuid4())

    def arrange(self, clause: Clause) -> Call:
        """Record three places around one erasure; no exception clause exists."""
        del clause
        for name, last_run in (
            ("Disco A", _ERASED - dt.timedelta(days=1)),
            ("Disco B", None),
            ("Disco C", _ERASED + dt.timedelta(days=1)),
        ):
            self.scene.place(name)
            with self.scene.world.own.bound():
                BackupPlaceRow.update(last_run_at=last_run).where(
                    BackupPlaceRow.name == name
                ).execute()
        self.scene.world.queries.erasures[self.message] = _ERASED
        return Call(
            self.scene.world.service,
            {"coordinator": self.scene.world.coordinator, "message": self.message},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the caller coordinates and the message was erased."""
        if precondition.param == "coordinator":
            return call.arguments["coordinator"] == self.scene.world.coordinator
        return self.message in self.scene.world.queries.erasures

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the places run before the erasure, or never, are listed."""
        del clause, call
        return result == ["Disco A", "Disco B"]

    def snapshot(self) -> bytes:
        """Digest Media's file and its records."""
        return hashlib.sha256(self.scene.world.snapshot()).digest()


@contextmanager
def open_world(folder: Path) -> Iterator[NotCleanedBinding]:
    """Open Media with its backup scene, in a folder of its own."""
    with MediaWorld.open(folder) as world:
        yield NotCleanedBinding(BackupScene(world))
