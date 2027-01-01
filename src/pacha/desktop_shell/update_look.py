"""When PACHA looks for a new version of itself: when it opens and then every day (D-592).

The timing sits apart from the look itself, as the exchange's schedule sits apart from its steps
(C15 of D-1066). The core's clock calls ``tick`` every minute, and the look runs only when a day
has passed since the last one.
"""

import datetime as dt
from collections.abc import Callable
from typing import Final

from pacha.shared_kernel.services import TrustedClock

DAY: Final = dt.timedelta(days=1)
"""The time between two looks (UC-10 V5; D-592)."""


class UpdateLook:
    """Starts the look for a new version at the first tick and then when a day has passed.

    The trusted clock gives the time, never the computer's own (D-371). A look that fails still
    counts, so a store that drops during the look delays the next one by a day instead of starting
    one at every tick; the person's own request looks at once (UC-10 V5.1). The core calls ``tick``
    only while its last exchange reached the store, so a silent store uses up no day's look.
    """

    def __init__(self, clock: TrustedClock, every: dt.timedelta = DAY) -> None:
        """Set the timer, which has looked nowhere yet.

        Args:
            clock: The trusted clock.
            every: The time between two looks.
        """
        self._clock = clock
        self._every = every
        self._last: dt.datetime | None = None

    def tick(self, look: Callable[[], None]) -> bool:
        """Look for a new version when PACHA has just opened or a day has passed since the look.

        Args:
            look: What looks for a new version and downloads it. Each tick hands over its own,
                so a look acts for the person that its caller has just read (C14 of D-1066).

        Returns:
            True when a look started.
        """
        now = self._clock.now()
        if self._last is not None and now - self._last < self._every:
            return False
        self._last = now
        look()
        return True
