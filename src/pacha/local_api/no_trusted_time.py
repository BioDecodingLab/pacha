"""The trusted clock that refuses every time, for a module that may not date anything yet.

The core composes it in the two following cases:

- ``BEFORE_A_KEY`` of ``key_in_force.py``: every module but Synchronisation and membership reads
  it on a computer that holds no key, since a record names its computer's key (D-580).
- ``BEFORE_SYNCHRONISATION`` and ``NO_STORE_SIGNED_IN`` of ``core.py``: a core that reaches no
  storage, as the tests compose it, reads it in every module and in the exchange.

The clock keeps a file of its own so that ``core.py`` stays under Pylint's limit of 1,000 lines
without a silenced check.
"""

import datetime as dt
from typing import Final

from pacha.shared_kernel.services import MarkedTime
from pacha.synchronisation.asked_ahead import TimeReading
from pacha.synchronisation.ports import TimeSourceError


class NoTrustedTime:
    """A trusted clock that refuses, so that an act that dates something answers 503.

    PACHA never takes the time from the computer's clock (D-371). In the running core,
    Synchronisation and membership reads ``StoreClock`` over the time servers from the first
    start, since a founding dates the records that make the key. The register's bin reads the
    same clock, since its erasure writes no record. This clock serves only where a module must
    not date anything yet: before the key exists, or in a core that reaches no storage. The local
    API answers its ``TimeSourceError`` with 503 ``TrustedTimeUnknown``.
    """

    _REFUSAL: Final = (
        "no trusted time before this computer holds a key, or in a core that reaches no storage"
    )

    def now(self) -> dt.datetime:
        """Refuse to give a time, since this module may not date anything yet.

        Raises:
            TimeSourceError: Always.
        """
        raise TimeSourceError(self._REFUSAL)

    def marked_now(self) -> MarkedTime:
        """Refuse to give a marked time, since this module may not date anything yet.

        Raises:
            TimeSourceError: Always.
        """
        raise TimeSourceError(self._REFUSAL)

    def check(self) -> MarkedTime:
        """Refuse to check the time, since this clock asks no time server.

        Raises:
            TimeSourceError: Always.
        """
        raise TimeSourceError(self._REFUSAL)

    def read(self) -> TimeReading:
        """Refuse to ask for the time, since this clock asks no time server.

        Raises:
            TimeSourceError: Always.
        """
        raise TimeSourceError(self._REFUSAL)

    def keep(self, reading: TimeReading) -> MarkedTime:
        """Refuse to keep a time, since this clock trusts none.

        Args:
            reading: The reading, which nobody can get from ``read``.

        Raises:
            TimeSourceError: Always.
        """
        del reading
        raise TimeSourceError(self._REFUSAL)
