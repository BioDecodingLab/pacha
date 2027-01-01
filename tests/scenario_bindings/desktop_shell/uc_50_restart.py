"""The Synchronisation side of a computer that loses power, for the scenario of UC-50 V3.

The shell keeps the list of background work, and Synchronisation and membership holds the rest of
what a start asks of a computer: whom it signs in, whether its disk is locked, which records still
wait in the outbox and the exchange that the core's timer starts (UC-50 V3.1; D-959, D-577). This
module founds an organisation on the computer, so the two operations of Synchronisation and
membership that a start calls, ``get_signed_in_person`` and ``get_disk_lock_advice``, run on the
real service, and it plays the cut of the power: it drops every service without closing it and
opens new ones over the same files, as a new start of the core does (D-1057).

The founded computer composes ``NoExchange``, which fails any exchange, so no exchange service
runs on it, and a recording stand-in plays the service behind the core's timer (C12 of D-1066).
The timer itself is the real ``AutomaticExchanges``, so the scenario reads when the exchange runs
and for whom, and UC-10 E2 reads what the exchange then sends from the outbox.
"""

import datetime as dt
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import SignedInPerson
from pacha.shared_kernel.enumerations import (
    DiskLockAdvice,
    DiskLockState,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.automatic import AutomaticExchanges, FoundedMember
from pacha.synchronisation.schedule import UrgentActs
from pacha.synchronisation.service import Synchronisation
from tests.support.clock import FakeClock
from tests.support.founding import (
    DETAILS,
    PLACE,
    SHARED,
    FoundingWorld,
    access,
    founder_id,
    founding_world,
)

_DETAILS: Final = DETAILS.model_copy(
    update={
        "organisation_name": "Aurora Foundation",
        "full_name": "Valeria Montes Cruz",
        "display_name": "Valeria Montes",
    }
)
"""The founding of the coordinator whose computer loses power; every name is invented (D-1082)."""


@dataclass(frozen=True)
class ExchangeRun:
    """One exchange that the core's timer started.

    Attributes:
        at: When the timer started it, by the trusted clock (D-371).
        member: The person for whom it ran.
        trigger: What started it.
        scope: Whether it carried the media too.
    """

    at: dt.datetime
    member: PersonId
    trigger: SynchronisationTrigger
    scope: SynchronisationScope


@dataclass
class ExchangeRuns:
    """The service behind the core's timer, which notes each exchange and sends nothing.

    Attributes:
        clock: The trusted clock that dates each run.
        runs: Each exchange, in order, from before and after every cut of the power.
    """

    clock: FakeClock
    runs: list[ExchangeRun] = field(default_factory=list)

    def synchronise(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Note the exchange that the timer started.

        Args:
            member: The person for whom the exchange runs.
            trigger: What started it.
            scope: Whether it carries the media too.
        """
        self.runs.append(ExchangeRun(self.clock.now(), member, trigger, scope))


class RestartingSynchronisation:
    """Synchronisation and membership on one computer, founded and then cut from its power.

    Attributes:
        founder: The coordinator who founded the organisation and uses this computer.
        exchanges: The exchanges that the core's timer started, before and after the cut.
    """

    def __init__(self, stack: ExitStack, folder: Path, world: FoundingWorld) -> None:
        """Keep the open computer, which a cut replaces with a new one over the same files.

        Args:
            stack: Closes every computer that this one opens, at the end of the scenario.
            folder: The data folder that holds the module's file and the outbox.
            world: The computer that has founded its organisation.
        """
        self._stack = stack
        self._folder = folder
        self._world = world
        self.founder: Final[PersonId] = founder_id(world)
        self.exchanges: Final = ExchangeRuns(world.clock)
        self._timer = self._new_timer()

    @classmethod
    def founded(cls, stack: ExitStack, folder: Path, clock: FakeClock) -> Self:
        """Found the organisation on a computer whose disk is locked.

        Args:
            stack: Closes the computer at the end of the scenario.
            folder: The data folder, which must exist.
            clock: The computer's trusted clock, which the shell reads too.

        Returns:
            The computer, with its founder signed in.
        """
        world = stack.enter_context(founding_world(folder, clock=clock))
        world.service.found_organisation(access(), PLACE, _DETAILS)
        world.disk_lock.lock = DiskLockState.LOCKED
        return cls(stack, folder, world)

    @property
    def service(self) -> Synchronisation:
        """The service of the computer as it is now, before or after a cut."""
        return self._world.service

    def waiting(self) -> list[str]:
        """List the records that wait in the outbox, in the order they were saved.

        Returns:
            Each record's identifier.
        """
        return [str(record.identifier) for record in self._world.outbox.records_for(SHARED)]

    def advice(self, signed_in: SignedInPerson) -> DiskLockAdvice | None:
        """Ask for the advice to lock the disk, as the window asks it at each start.

        Args:
            signed_in: The person that the start found.

        Returns:
            None while the disk is locked, and the lock that the system offers otherwise.
        """
        return self._world.service.get_disk_lock_advice(signed_in.this_computer)

    def tick(self) -> bool:
        """Let the core's timer give the exchange that is due, and run it.

        Returns:
            True when one was due.
        """
        due = self._timer.tick()
        if due is None:
            return False
        due()
        return True

    def power_cut(self) -> None:
        """Drop the service without closing it and open a new one over the same files.

        The new computer keeps the files, the cloud store, the secure store and the clock, as a
        restart does, and has a timer that has started no exchange yet. The old computer stays
        open until the scenario ends, as a process that lost its power closes nothing (QA-4).
        """
        old = self._world
        reopened = self._stack.enter_context(
            founding_world(
                self._folder,
                cloud=old.cloud,
                secrets=old.secrets,
                console=old.console,
                clock=old.clock,
            )
        )
        reopened.disk_lock.lock = old.disk_lock.lock
        self._world = reopened
        self._timer = self._new_timer()

    def snapshot(self) -> bytes:
        """Digest the module's file, the outbox, the cloud store and the secure store."""
        return self._world.snapshot()

    def _new_timer(self) -> AutomaticExchanges:
        # The timer is the core's own, so the scenario reads the rule that the exchanges follow
        # at a start. Its service is the recording stand-in, since the founded computer composes
        # NoExchange, which fails any exchange, so no exchange service runs on it (C12 of D-1066).
        return AutomaticExchanges(
            exchange=self.exchanges,
            member=FoundedMember(self._world.own, self._world.secrets),
            clock=self._world.clock,
            urgent=UrgentActs(),
        )
