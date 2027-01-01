"""The exchanges that nobody asks for: by the clock, after an urgent act, at opening and at closing.

PACHA synchronises by itself, with no interval to set (D-565, D-583). The core's thread asks
``AutomaticExchanges`` what is due about once a minute, right after each call that saved an urgent
act, and once more before the core closes. It also asks when PACHA opens after a power cut that left
an act undecided (UC-01 E9). Each exchange runs ``synchronise`` for the person whose key
this computer holds, so it appears in her list of background work (UC-10 V1). The timing lives
in ``schedule``. The thread that asks this class and runs what it gives lives in the local API, so
the rules here know nothing of threads (C15 of D-1066).
"""

import functools
import uuid
from collections.abc import Callable
from typing import Protocol

from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.exchange_sources import this_computer
from pacha.synchronisation.exchange_store import ExchangeOutcome, ExchangeStore
from pacha.synchronisation.ports import SecretStore
from pacha.synchronisation.schedule import ExchangePolicy, ExchangeTimer, UrgentActs, clock_trigger


class Synchronises(Protocol):
    """Runs one exchange, as the operation ``synchronise`` of the module's service does."""

    def synchronise(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Run one exchange.

        Args:
            member: The person who sees the exchange in her list of background work.
            trigger: What started the exchange.
            scope: Whether the exchange carries media too, or the records only.
        """


class ThisComputersMember(Protocol):
    """Who this computer exchanges for, and how its last exchange ended."""

    def member(self) -> PersonId | None:
        """Name the person whose computer key this computer holds.

        Returns:
            The person, or None while this computer belongs to no organisation or holds no key.
        """

    def last_outcome(self) -> ExchangeOutcome | None:
        """Give how this computer's last exchange ended.

        Returns:
            The outcome, or None before this computer's first exchange.
        """


class FoundedMember(ThisComputersMember):
    """Reads this computer's person from the module's own file and the secure store.

    A founding or a sign-up gives this computer its key while the core runs (UC-46, UC-44), so
    each call reads the rows again.
    """

    def __init__(self, own: OwnFile, secrets: SecretStore) -> None:
        """Keep where this computer's key and person lie.

        Args:
            own: The module's own file.
            secrets: The operating system's secure store, which holds the key's private part.
        """
        self._own = own
        self._secrets = secrets

    def member(self) -> PersonId | None:
        """Name the person whose computer key this computer holds.

        Returns:
            The person, or None while this computer belongs to no organisation or holds no key.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        computer = this_computer(self._own, self._secrets)
        if computer is None:
            return None
        row = self._own.connection.execute(
            "SELECT person FROM computer_key WHERE computer_key = ? ORDER BY id LIMIT 1",
            (to_column(computer.key),),
        ).fetchone()
        return None if row is None else PersonId(uuid.UUID(str(row[0])))

    def last_outcome(self) -> ExchangeOutcome | None:
        """Give how this computer's last exchange ended.

        Returns:
            The outcome, or None before this computer's first exchange or before it has a key.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        computer = this_computer(self._own, self._secrets)
        if computer is None:
            return None
        return ExchangeStore(self._own).last_outcome(computer.key)


type DueExchange = Callable[[], None]
"""Runs one exchange that is due, once the local API has asked the cloud store apart."""


class AutomaticExchanges:
    """Decides which exchanges PACHA starts by itself, and gives each one to run.

    A decision and its exchange are apart, because the core's thread answers the window while the
    cloud store is asked (UC-10 E1). Each method decides at once and gives the exchange that is
    due, or None.

    A clock exchange carries the media too, as the main flow of UC-10 does. The others carry the
    records only: the act's records must reach the store at once, an act of hers may wait behind
    the exchange at opening, and quitting should not wait for photos that the next start uploads.
    """

    def __init__(
        self,
        *,
        exchange: Synchronises,
        member: ThisComputersMember,
        clock: TrustedClock,
        urgent: UrgentActs,
        policy: ExchangePolicy | None = None,
    ) -> None:
        """Set the timer, from which no exchange was taken yet.

        Args:
            exchange: The module's service, whose ``synchronise`` runs each exchange.
            member: Who this computer exchanges for.
            clock: The trusted clock, which the timer reads (D-371).
            urgent: The listener on the bus that notes each urgent act.
            policy: The intervals of the exchange; those of D-583 when None.
        """
        self._exchange = exchange
        self._member = member
        self._urgent = urgent
        self._timer = ExchangeTimer(clock, ExchangePolicy() if policy is None else policy)

    @property
    def urgent_owed(self) -> bool:
        """Whether an urgent act waits for its exchange."""
        return self._urgent.owed

    def last_completed(self) -> bool:
        """Tell whether this computer's last exchange completed.

        A clock exchange that could not reach the store, or that the store refused or found full,
        still ran, since the timer counts it (D-583). Work that needs the cloud store reads this,
        so an offline computer leaves that work undone until an exchange completes (CE-4).

        Returns:
            True only when the last exchange ended Completed.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        return self._member.last_outcome() is ExchangeOutcome.COMPLETED

    def last_reached(self) -> bool:
        """Tell whether the cloud store answered this computer's last exchange.

        After a silent store, PACHA makes no other attempt until the next exchange (UC-10 V1), so
        other work that would ask the store reads this first.

        Returns:
            False only when the last exchange ended Unreachable; True before the first exchange.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        return self._member.last_outcome() is not ExchangeOutcome.UNREACHABLE

    def tick(self) -> DueExchange | None:
        """Give the clock exchange once five minutes have passed since the last one.

        A computer of no organisation owes nothing, and its first tick after a founding or a
        sign-up exchanges at once.

        Returns:
            The exchange that is due, or None.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        if self._member.member() is None or not self._timer.take():
            return None
        return self._by_clock

    def after_act(self) -> DueExchange | None:
        """Give the exchange that an urgent act owes, which then owes no other.

        Returns:
            The exchange that is due, or None.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        return self._of_records(SynchronisationTrigger.URGENT_ACT) if self._urgent.take() else None

    def send_now(self) -> DueExchange | None:
        """Give the exchange of an act that needs the cloud store, which no table names urgent.

        The exchange sends everything that waits, so an urgent act owes none after it (D-583).

        Returns:
            The exchange that is due, or None on a computer of no organisation.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        self._urgent.take()
        return self._of_records(SynchronisationTrigger.URGENT_ACT)

    def at_opening(self) -> DueExchange | None:
        """Give the exchange that decides, at PACHA's opening, what a power cut left open.

        Returns:
            The exchange that is due, or None on a computer of no organisation.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        # The cut also stopped the last exchange, so this one sends what waits as well (UC-10 V1).
        return self._of_records(clock_trigger(self._member.last_outcome()))

    def closing(self) -> DueExchange | None:
        """Give the last exchange before the core stops (D-565).

        Returns:
            The exchange that is due, or None on a computer of no organisation.

        Raises:
            SecretStoreError: When the secure store refuses to answer.
        """
        return self._of_records(SynchronisationTrigger.CLOSING)

    def _by_clock(self) -> None:
        # The exchange reads how the last one ended when it runs, since another exchange may have
        # run in the wait. One after an outage sends what waits (UC-10 V1).
        trigger = clock_trigger(self._member.last_outcome())
        self._run(trigger, SynchronisationScope.RECORDS_AND_MEDIA)

    def _of_records(self, trigger: SynchronisationTrigger) -> DueExchange | None:
        if self._member.member() is None:
            return None
        return functools.partial(self._run, trigger, SynchronisationScope.RECORDS_ONLY)

    def _run(self, trigger: SynchronisationTrigger, scope: SynchronisationScope) -> None:
        # The key may have gone in the wait, such as a revoked one, and no exchange runs without.
        member = self._member.member()
        if member is not None:
            self._exchange.synchronise(member, trigger, scope)
