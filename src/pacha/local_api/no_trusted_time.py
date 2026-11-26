"""The trusted clock that the core composes before a sign-in, which refuses to give a time.

``core.py`` hands it to ``KernelPorts`` and to the exchange's services until a sign-in gives the
storage's time (D-371). The clock keeps a file of its own so that ``core.py`` stays under
Pylint's limit of 1,000 lines without a silenced check.
"""

import datetime as dt
from typing import Final

from pacha.shared_kernel.services import MarkedTime
from pacha.synchronisation.ports import TimeSourceError


class NoTrustedTime:
    """The trusted time of a computer that belongs to no organisation yet.

    PACHA takes the time from the replies of the organisation's storage and never from the
    computer's clock (D-371). Before an organisation exists, no storage states the time, so an
    act that dates something waits until Synchronisation and membership gives the real clock.
    """

    _REFUSAL: Final = "no storage states the time before this computer joins an organisation"

    def now(self) -> dt.datetime:
        """Refuse to give a time, since no storage states one.

        Raises:
            TimeSourceError: Always.
        """
        raise TimeSourceError(self._REFUSAL)

    def marked_now(self) -> MarkedTime:
        """Refuse to give a marked time, since no storage states the time to mark.

        Raises:
            TimeSourceError: Always.
        """
        raise TimeSourceError(self._REFUSAL)

    def check(self) -> MarkedTime:
        """Refuse to check the time, since no source exists to ask.

        Raises:
            TimeSourceError: Always.
        """
        raise TimeSourceError(self._REFUSAL)
