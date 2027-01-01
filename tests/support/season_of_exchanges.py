"""The exchange log of a season, as a computer of the organisation holds it (QA-4, D-596).

Annotation asks Synchronisation's file, for each record that it judges, which exchange brought the
record (UC-10 main.2). A benchmark of the judgement therefore needs the real file at its real size:
2,000 exchanges that brought the 16,000 record files of a season, with ten records in each file.
The rows are generated, and the real view reads them.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.files import Module, OwnFile, to_column
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.views import ExchangeLogView, OwnerFile
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import stamp_at

EXCHANGES: Final = 2_000
FILES: Final = 16_000
RECORDS_PER_FILE: Final = 10

_NAMESPACE: Final = uuid.UUID(int=77)
_RECORD: Final = (
    "INSERT INTO record"
    " (id, identifier, type, version, author, key, time, body, verdict, arrived_at, file, line)"
    " VALUES (?1, ?1, 'Answer', 1, ?1, 'key', ?2, '{}', ?4, ?2, ?3, ?1)"
)


def _exchange(number: int) -> str:
    return str(uuid.uuid5(_NAMESPACE, f"exchange {number}"))


def _file(number: int) -> str:
    return f"file {number}"


@dataclass(frozen=True)
class SeasonOfExchanges:
    """Synchronisation's file after a season.

    Attributes:
        own: The file.
        view: The view through which Annotation reads the exchange of a record.
    """

    own: OwnFile
    view: ExchangeLogView

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Write the season in a new folder, and close the file at the end of the with block.

        Args:
            folder: The folder, which this call makes.

        Yields:
            The season.
        """
        folder.mkdir()
        # The core holds the file open for the reads of every record, as the second block does.
        with (
            open_own_file(folder) as own,
            OwnerFile.of(folder, Module.SYNCHRONISATION).held_open() as held,
        ):
            season = cls(own, ExchangeLogView(held))
            season._fill()
            yield season

    def _fill(self) -> None:
        # The season ended before the records of a test, whose exchanges come after these.
        start = stamp_at(0) - dt.timedelta(days=180)
        begun = [to_column(start + dt.timedelta(hours=2 * place)) for place in range(EXCHANGES)]
        with self.own.transaction() as connection:
            connection.executemany(
                "INSERT INTO exchange_log (id, computer_key, started_at, finished_at, trigger,"
                " scope, sent_files, sent_records, received_files, received_records, outcome)"
                " VALUES (?1, 'key', ?2, ?2, ?3, ?4, 0, 0, 8, 80, ?5)",
                (
                    (
                        _exchange(place),
                        started,
                        SynchronisationTrigger.CLOCK.value,
                        SynchronisationScope.RECORDS_ONLY.value,
                        ExchangeOutcome.COMPLETED.value,
                    )
                    for place, started in enumerate(begun)
                ),
            )
            connection.executemany(
                "INSERT INTO brought_file (file, exchange) VALUES (?, ?)",
                ((_file(place), _exchange(place % EXCHANGES)) for place in range(FILES)),
            )
            connection.executemany(
                _RECORD,
                (
                    (
                        str(uuid.uuid5(_NAMESPACE, f"record {place}")),
                        begun[place % FILES % EXCHANGES],
                        _file(place % FILES),
                        Verdict.COUNTS.value,
                    )
                    for place in range(FILES * RECORDS_PER_FILE)
                ),
            )

    def bring(self, *records: Record) -> None:
        """Hold records as the last exchange of the season brought them, in its last file.

        Args:
            *records: The records, which a test then lands in Annotation.
        """
        with self.own.transaction() as connection:
            connection.executemany(
                _RECORD,
                (
                    (
                        str(record.identifier),
                        to_column(record.time),
                        _file(FILES - 1),
                        Verdict.COUNTS.value,
                    )
                    for record in records
                ),
            )
