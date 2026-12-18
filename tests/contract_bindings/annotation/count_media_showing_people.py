"""The contract binding of count_media_showing_people: the season's person track lights one medium.

The service reads Media's real view over the season's files, so the sequences of the scope and the
media that lie in it come from Media's own rows, and the person track's box from Annotation's
(UC-11 E2.1). The medium in «Papelera» lights nobody.
"""

import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.export_scope import arrange_scope_state, media_view, scope_exists, season_scope
from tests.support.module_files import ModuleFiles


@dataclass
class ScopeBinding:
    """The world of the count: a coordinator and the season's files beside Annotation's module."""

    world: PartitionWorld
    files: ModuleFiles
    coordinator: PersonId
    expected: object

    @classmethod
    def opening(cls, expected: object) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for the query.

        Args:
            expected: What the query returns on the season.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
                yield cls(world, ModuleFiles(folder), coordinator, expected)

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the season, and give the call on a service that reads Media's real view."""
        del clause
        arrange_scope_state(self.files)
        service = self.world.wired(media_view(self.world.folder))
        return Call(service, {"coordinator": self.coordinator, "scope": season_scope()})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition before the call."""
        if precondition.param == "coordinator":
            reading = self.world.people.readings.get(self.coordinator)
            return reading is not None and Role.COORDINATOR in reading.roles_in_force
        return scope_exists(self.files, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result against what the season holds."""
        del clause, call
        return result == self.expected

    def snapshot(self) -> bytes:
        """Digest Annotation's file and what the outbox kept."""
        digest = database_digest(self.world.own.connection)
        return f"{digest}:{len(self.world.outbox.appended)}".encode()


open_world = ScopeBinding.opening(1)
