"""The scenario binding of UC-36, Manage people: the one flow whose operations all have a body.

Flow E13 calls only update_person, so it runs now. Every other flow of UC-36 calls a query that a
later task builds, and its scenario stays pending until then, as the harness reports it before it
reaches this binding. A later task adds its flows' steps beside E13's, as the tables of the steps
grow (D-1047, D-1114).
"""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation import errors
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.synchronisation.people_media import FLOWS as PEOPLE_MEDIA_FLOWS
from tests.scenario_bindings.synchronisation.people_media import PeopleMedia
from tests.support.founding import FoundingWorld
from tests.support.people import NUNO, add_person, founded_world, grant_of, no_changes, set_inactive

_ANONYMISED_NAME = "Persona anonimizada 1"


@contextmanager
def open_world(folder: Path) -> Iterator["_Uc36"]:
    """Open the computer of a coordinator in the folder of one scenario.

    Args:
        folder: The folder of the scenario; it holds the module's file and the outbox's file.

    Yields:
        The world, which the scenario arranges, acts on and reads.
    """
    with ExitStack() as stack, founded_world(folder) as (world, coordinator):
        yield _Uc36(world, coordinator, folder, stack)


class _Uc36:
    """The world of one scenario of UC-36, as the harness drives it."""

    def __init__(
        self, world: FoundingWorld, coordinator: PersonId, folder: Path, stack: ExitStack
    ) -> None:
        self._world = world
        self._coordinator = coordinator
        # V9 and V10 read Media's backups and media beside the people, on a second world.
        self._media = PeopleMedia.open(world, coordinator, folder, stack)
        self._person: PersonId | None = None
        self._refused: Exception | None = None

    def given(self, step: Step) -> None:
        """Arrange the person that E13 anonymised; every other flow waits for its queries."""
        if step.flow in PEOPLE_MEDIA_FLOWS:
            self._media.given(step)
            return
        if step.flow != "E13":
            pytest.skip(f"{PENDING} UC-36 flow {step.flow} waits for the queries of its steps")
        world = self._world
        self._person = add_person(world, self._coordinator, NUNO)
        world.own.connection.execute(
            'UPDATE "person" SET "anonymised" = 1, "display_name" = ?, "full_name" = NULL,'
            ' "contact" = NULL WHERE "id" = ?',
            (_ANONYMISED_NAME, str(self._person)),
        )
        world.own.connection.commit()
        set_inactive(world, self._coordinator, self._person)

    def when(self, step: Step) -> None:
        """Let the coordinator try to grant the anonymised person a role, and keep the refusal."""
        if step.flow in PEOPLE_MEDIA_FLOWS:
            self._media.when(step)
            return
        assert self._person is not None
        changes = PersonChanges.model_validate(
            {**no_changes(), "roles_to_grant": (grant_of(Role.ANNOTATOR),)}
        )
        try:
            self._world.service.update_person(self._coordinator, self._person, changes)
        except errors.AnonymisedStaysInactive as refusal:
            self._refused = refusal

    def then(self, step: Step) -> bool:
        """Read what E13 states: the refusal, then the status and what the person keeps."""
        if step.flow in PEOPLE_MEDIA_FLOWS:
            return self._media.then(step)
        if "refuses" in step.text:
            return isinstance(self._refused, errors.AnonymisedStaysInactive)
        assert self._person is not None
        row = self._world.own.connection.execute(
            'SELECT "status" FROM "person" WHERE "id" = ?', (str(self._person),)
        ).fetchone()
        inactive = bool(row[0] == PersonStatus.INACTIVE.value)
        if inactive:
            # The training runs belong to Models and datasets, whose view no task builds yet, so
            # the second half of this step cannot be read here.
            pytest.skip(f"{PENDING} the two training runs live in Models and datasets, not built")
        return inactive

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot() + b"|" + self._media.snapshot()
