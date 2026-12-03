"""When PACHA looks for a new version of itself: when it opens and then every day (D-592).

The timing sits apart from the look itself, as the exchange's schedule sits apart from its steps
(C15 of D-1066). The core's start calls ``tick`` often, and the look runs only when a day has
passed since the last one. The release tasks, which build the adapters of the folder of releases
and of the release key, wire the timer into the core's start, since until then every look would
answer that its adapters are not built.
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
    counts, so a cloud store that does not answer delays the next look by a day instead of
    starting one at every tick; the person's own request looks at once (UC-10 V5.1).
    """

    def __init__(
        self, clock: TrustedClock, look: Callable[[], None], every: dt.timedelta = DAY
    ) -> None:
        """Set the timer, which has looked nowhere yet.

        Args:
            clock: The trusted clock.
            look: What looks for a new version and downloads it, such as ``download_new_version``.
            every: The time between two looks.
        """
        self._clock = clock
        self._look = look
        self._every = every
        self._last: dt.datetime | None = None

    def tick(self) -> bool:
        """Look for a new version when PACHA has just opened or a day has passed since the look.

        Returns:
            True when a look started.
        """
        now = self._clock.now()
        if self._last is not None and now - self._last < self._every:
            return False
        self._last = now
        self._look()
        return True
