"""A fake of the view that tells which exchange brought a record (UC-10 main.2, D-1114).

Annotation notes the fields that an exchange changed, and the kernel's view reads the exchange
from Synchronisation's file. A test of the notes says itself which records each exchange brought.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from typing import Self

from pacha.annotation.ports import ExchangesOfRecords
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import ExchangeLog
from tests.support.clock import START


@dataclass
class FakeExchanges(ExchangesOfRecords):
    """The exchange that brought each record, as the test said it.

    Attributes:
        begun: How many exchanges the test began; each one starts an hour after the one before.
        brought: The exchange of each record.
        counted: The exchange since which a decision counts each late act.
        rest: The exchange of every record that the test names in none, or None for no exchange.
    """

    begun: int = 0
    brought: dict[RecordId, ExchangeLog] = field(default_factory=dict)
    counted: dict[RecordId, ExchangeLog] = field(default_factory=dict)
    rest: ExchangeLog | None = None

    @classmethod
    def in_one(cls) -> Self:
        """Give the fake in which one exchange brings every record that the test names in none."""
        exchanges = cls()
        exchanges.rest = exchanges.bring()
        return exchanges

    def bring(self, *records: Record) -> ExchangeLog:
        """Begin the next exchange, and say which records it brings.

        Args:
            *records: The records.

        Returns:
            The exchange.
        """
        self.begun += 1
        exchange = ExchangeLog(
            identifier=uuid.uuid4(), started_at=START + dt.timedelta(hours=self.begun)
        )
        self.brought.update({record.identifier: exchange for record in records})
        return exchange

    def that_brought(self, record: RecordId) -> ExchangeLog | None:
        """Give the exchange that the test named for the record, or the one of the rest."""
        return self.brought.get(record, self.rest)

    def that_counted(self, record: RecordId) -> ExchangeLog | None:
        """Give the exchange that the test named for the late act, or None for no exchange."""
        return self.counted.get(record)
