"""The one enforcement point: every act outside the caller's roles stops here (D-190, QA-5).

The point reads the role matrix of Synchronisation and membership and the roles that the person
who acts holds in force, through Synchronisation's read-only view of people. An act outside her
roles never reaches its module, and the point records the attempt with actor, action and time.
A role that an operation asks for only for some inputs, such as an expert who changes only a
survey's design, stays a rule of that operation (D-606).

While the cloud store refuses this computer's writes or counts as full, the point also refuses,
before it saves anything, every command that the table of acts ``STORE_ACTS`` does not let
through. Answers, messages, the acts of the reserve and the acts without a record still save, and
queries still answer. Synchronisation and membership owns that table, and the point reads the
store's state through the module's view (D-594, D-891, D-1057).
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Protocol

from pacha.shared_kernel.enumerations import Role, StoreWrites
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.domain import RoleMatrix
from pacha.synchronisation.store_room import refuses_while

if TYPE_CHECKING:
    from collections.abc import Set as AbstractSet

REFUSALS: Final = logging.getLogger("pacha.local_api.refusals")
"""The log of refused acts, which a test or an operator reads to see every attempt."""


_NO_ARGUMENTS: Final[Mapping[str, object]] = MappingProxyType({})


class ActOutsideRole(Exception):  # noqa: N818  # The window shows the Spanish text of this name.
    """The person who acts holds none of the roles that the act asks for."""


class CloudNeeded(Exception):  # noqa: N818  # The window shows the Spanish text of this name.
    """The act needs the cloud store, which refuses this computer's writes or counts as full.

    Attributes:
        writes: The store's state, which the window names to the person (UC-10 E3.1).
    """

    def __init__(self, action: str, writes: StoreWrites) -> None:
        """Name the act and the store's state.

        Args:
            action: The catalog's name of the act.
            writes: The store's state.
        """
        super().__init__(f"{action} needs the cloud store, whose state is {writes.value}")
        self.writes = writes


class StoreState(Protocol):
    """Gives whether the cloud store takes this computer's writes; StoreRoomView serves it."""

    def writes(self) -> StoreWrites:
        """Read the state that this computer's last exchange found.

        Returns:
            The state.
        """


@dataclass(frozen=True, slots=True)
class RefusedAct:
    """One attempt that the enforcement point refused.

    The entry names the person and the act, never the act's input, because a log holds no
    exact coordinate (QA-0).

    Attributes:
        actor: The person who tried the act, or None when the act names no person.
        action: The catalog's name of the act.
    """

    actor: PersonId | None
    action: str


class RolesInForce(Protocol):
    """Gives the roles that a person holds in force; PeopleView serves it (D-1038)."""

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Read a person's roles in force.

        Args:
            person: The person who acts.

        Returns:
            The roles of her grants in force.
        """


class RefusalLog(Protocol):
    """Keeps each refused attempt with its actor, its action and its time (QA-5)."""

    def record(self, refused: RefusedAct) -> None:
        """Keep one refused attempt.

        Args:
            refused: The attempt.
        """


class LoggedRefusals:
    """Writes each refused attempt as one line of the log ``pacha.local_api.refusals``.

    The log's own time stamp gives the attempt's time. A log line informs a person and decides
    nothing, so the computer's clock may date it; no act's validity rests on it (D-371).
    """

    def record(self, refused: RefusedAct) -> None:
        """Write the attempt as a warning, with its actor and its action.

        Args:
            refused: The attempt.
        """
        REFUSALS.warning(
            "refused act: actor %s, action %s",
            refused.actor,
            refused.action,
            extra={"actor": refused.actor, "action": refused.action},
        )


class EnforcementPoint:
    """Checks every act against the role matrix before the act reaches its module.

    Attributes:
        matrix: The role matrix of Synchronisation and membership.
    """

    def __init__(
        self,
        matrix: RoleMatrix,
        roles: RolesInForce,
        refusals: RefusalLog,
        store: StoreState | None = None,
    ) -> None:
        """Make the point.

        Args:
            matrix: The role matrix of Synchronisation and membership.
            roles: The view that gives each person's roles in force.
            refusals: Where each refused attempt is kept.
            store: The view of the store's state; None admits every act whatever the store.
        """
        self.matrix = matrix
        self._roles = roles
        self._refusals = refusals
        self._store = store

    def admit(
        self,
        action: str,
        actor: PersonId | None,
        arguments: Mapping[str, object] = _NO_ARGUMENTS,
    ) -> None:
        """Let an act pass, or refuse it; an act outside a role is kept as an attempt.

        Args:
            action: The catalog's name of the act.
            actor: The person who acts, or None when the act names no person.
            arguments: The act's arguments, which tell whether a change of a person only
                removes roles or ends her access (UC-36 E12.1).

        Raises:
            ActOutsideRole: When the act asks for a role that the actor does not hold in force.
            CloudNeeded: When the store refuses writes or counts as full and the table of acts
                ``STORE_ACTS`` does not let the command through (D-594, D-891).
        """
        self._admit_role(action, actor)
        if self._store is None:
            return
        writes = self._store.writes()
        if refuses_while(writes, action, arguments):
            raise CloudNeeded(action, writes)

    def _admit_role(self, action: str, actor: PersonId | None) -> None:
        if action not in self.matrix.rows:
            return
        held: AbstractSet[Role] = self._roles.roles_in_force(actor) if actor is not None else set()
        if self.matrix.admits(action, held):
            return
        self._refusals.record(RefusedAct(actor=actor, action=action))
        raise ActOutsideRole(action)
