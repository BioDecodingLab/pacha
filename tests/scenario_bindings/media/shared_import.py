"""The claims of UC-14 E16, which read both computers that import one card at once.

The scenario binding of UC-14 hands each Then step of E16 to these claims, which read the two
computers' rows, copies and records, and change nothing (UC-14 E16.1, V15.2).
"""

import datetime as dt
from collections.abc import Callable

from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.records import Record
from tests.support.media_exchange import TwoComputers, fingerprints_recorded
from tests.support.media_world import MediaWorld


class SharedClaims:
    """The claims of UC-14 E16 over the two computers of the scenario."""

    def __init__(self, pair: Callable[[], TwoComputers], folder: Callable[[], str]) -> None:
        """Keep the way to the two computers and to the card folder.

        Every flow of UC-14 lists these claims, and a flow without a card, such as E9, never
        runs one. The folder is therefore read only when a claim runs.

        Args:
            pair: Gives the two computers of the flow.
            folder: Gives the path of the card folder that the scenario's Given arranged.
        """
        self.pair = pair
        self.folder = folder

    def split(self, office: int, laptop: int) -> bool:
        """Tell whether each computer recorded its share of the files, and no file twice."""
        pair = self.pair()
        here = fingerprints_recorded(pair.office.outbox.appended)
        there = fingerprints_recorded(pair.laptop.outbox.appended)
        available = all(
            row.file_state == FileState.AVAILABLE
            for w in (pair.office, pair.laptop)
            for row in w.media()
        )
        return (
            (len(here), len(there)) == (office, laptop) and not set(here) & set(there) and available
        )

    def shown_from_office(self) -> bool:
        """Tell whether the laptop lists exactly the office's files, as the office imported them.

        Greta imports on both computers, so only the files tell the two imports apart: a list
        that also held the laptop's own files would call them another computer's (UC-14 E16.1).
        """
        pair = self.pair()
        shown = pair.laptop.service.list_files_recorded_by_other_import(
            pair.laptop.coordinator, self.folder()
        )
        office = fingerprints_recorded(pair.office.outbox.appended)
        prints = {f.file: str(f.fingerprint) for f in pair.laptop.source.files(self.folder()).files}
        times = {
            str(row.fingerprint): dt.datetime.fromisoformat(str(row.imported_at))
            for row in pair.office.media()
        }
        return sorted(prints[f.file] for f in shown) == sorted(office) and all(
            f.imported_by == pair.office.coordinator and f.imported_at == times[prints[f.file]]
            for f in shown
        )

    def laptop_recorded_last(self) -> bool:
        """Tell whether the laptop's last recorded file came right before its sequences."""
        kinds = [r.type for r in self.pair().laptop.outbox.appended]
        first_sequence = kinds.index("Sequence") if "Sequence" in kinds else 0
        return first_sequence > 0 and kinds[first_sequence - 1] == "CardMedium"

    def laptop_alone_grouped(self) -> bool:
        """Tell whether only the laptop wrote the sequences, which start its models' run (D-833)."""
        pair = self.pair()
        office = [r for r in pair.office.outbox.appended if r.type == "Sequence"]
        laptop = {str(r.body["id"]) for r in pair.laptop.outbox.appended if r.type == "Sequence"}
        grouped = {row.sequence for row in pair.laptop.card_media()}
        return not office and laptop == grouped and len(pair.laptop.card_media()) == 1980

    def both_show(self) -> bool:
        """Tell whether both computers show the result of the import, with every file."""
        pair = self.pair()
        return all(
            w.service.get_card_import_result(
                w.coordinator, self.folder(), w.reads.visit.visit
            ).media_recorded
            == 1980
            for w in (pair.office, pair.laptop)
        )

    def recorded_once(self) -> bool:
        """Tell whether each file has one medium on both computers and one counted recording."""
        pair = self.pair()
        kept = counted(pair.office) + counted(pair.laptop)
        rows = all(
            len(w.card_media()) == len({r.fingerprint for r in w.media()}) == 1980
            for w in (pair.office, pair.laptop)
        )
        return rows and len(kept) == len(set(kept)) == 1980

    def office_discarded(self) -> bool:
        """Tell whether the office removed its copies and withdrew every record it made (V15.2)."""
        office = self.pair().office
        named = {
            name for r in office.outbox.appended if r.type == "DiscardedCard" for name in names(r)
        }
        sent = {str(r.identifier) for r in office.outbox.sent if r.type != "DiscardedCard"}
        waiting = [r for r in office.outbox.waiting.made if r.type != "DiscardedCard"]
        return not office.store.copies and bool(sent) and named == sent and not waiting

    def laptop_copied_all(self) -> bool:
        """Tell whether the laptop recorded every file itself, the skipped ones included."""
        laptop = self.pair().laptop
        mine = fingerprints_recorded(laptop.outbox.appended)
        return len(mine) == len(set(mine)) == len(laptop.store.copies) == 1980


def names(record: Record) -> list[str]:
    """Read the records that a discarded card names."""
    named = record.body["records"]
    assert isinstance(named, list)
    return [str(name) for name in named]


def counted(world: MediaWorld) -> list[str]:
    """List the fingerprints of the files that a computer recorded and whose records still count.

    A record taken back never left, and a record that a discarded card names stops counting.
    """
    left = {r.identifier for r in [*world.outbox.sent, *world.outbox.waiting.made]}
    named = {n for r in world.outbox.appended if r.type == "DiscardedCard" for n in names(r)}
    kept = [
        r for r in world.outbox.appended if r.identifier in left and str(r.identifier) not in named
    ]
    return fingerprints_recorded(kept)
