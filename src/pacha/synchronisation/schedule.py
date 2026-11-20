"""When an exchange runs and when it sends: the schedule, apart from the exchange itself.

A computer receives every five minutes and sends at most every fifteen, and only when its outbox
holds something. An urgent act, a request, quitting PACHA and a returning connection send at
once (D-583). Keeping the timing here and the six steps in ``exchange`` leaves each rule one
place to change (C15 of D-1066).
"""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.services import TrustedClock

_AT_ONCE: Final = frozenset(
    {
        SynchronisationTrigger.URGENT_ACT,
        SynchronisationTrigger.CLOSING,
        SynchronisationTrigger.CONNECTION_RETURNED,
    }
)


@dataclass(frozen=True, slots=True)
class ExchangePolicy:
    """The intervals of the exchange (D-583, D-589).

    Attributes:
        receive_every: How often the clock starts an exchange.
        send_every: How long a computer waits between two sends that the clock starts.
        request_floor: The shortest time after this computer's last send, whatever started it,
            before a person's request sends again, so that a request within the minute only
            receives.
    """

    receive_every: dt.timedelta = dt.timedelta(minutes=5)
    send_every: dt.timedelta = dt.timedelta(minutes=15)
    request_floor: dt.timedelta = dt.timedelta(minutes=1)

    def sends(self, trigger: SynchronisationTrigger, since_last_send: dt.timedelta | None) -> bool:
        """Say whether an exchange that a trigger starts sends what waits in the outbox.

        For example, at 10:10 with the last send at 9:55, a clock exchange sends, because 15
        minutes have passed; at 10:05 it only receives, with 10 minutes passed.

        Args:
            trigger: What started the exchange.
            since_last_send: The time since this computer's last send, or None before its first.

        Returns:
            True when the exchange sends.
        """
        if trigger in _AT_ONCE or since_last_send is None:
            return True
        if trigger is SynchronisationTrigger.REQUEST:
            return since_last_send >= self.request_floor
        return since_last_send >= self.send_every


class ExchangeTimer:
    """Starts a clock exchange each time the receive interval has passed.

    The core's start calls ``tick`` often, for example once a minute, and the timer starts an
    exchange only when five minutes have passed since the last one. The trusted clock gives the
    time, never the computer's own (D-371).
    """

    def __init__(
        self,
        clock: TrustedClock,
        start: Callable[[SynchronisationTrigger], None],
        policy: ExchangePolicy = ExchangePolicy(),
    ) -> None:
        """Set the timer, which has started no exchange yet.

        Args:
            clock: The trusted clock.
            start: What runs an exchange for a trigger.
            policy: The intervals.
        """
        self._clock = clock
        self._start = start
        self._policy = policy
        self._last: dt.datetime | None = None

    def tick(self) -> bool:
        """Start a clock exchange when the receive interval has passed.

        Returns:
            True when an exchange started.
        """
        now = self._clock.now()
        if self._last is not None and now - self._last < self._policy.receive_every:
            return False
        self._last = now
        self._start(SynchronisationTrigger.CLOCK)
        return True
