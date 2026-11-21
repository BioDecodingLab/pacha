"""The contract binding of import_archive: an archive of two cards at one station.

CAM03_R4 follows the saved pattern and holds photos with GPS, a clip and a recording that no
reader opens; ODD_7 matches nothing until the confirmation maps it. Each card takes its own visit,
so one call meets every clause (tests/support/media_archive.py).
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import datetime as dt
import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.media.shared_copies import shared_copy_of
from pacha.media.tables import CardMediumRow, FolderMappingRow
from pacha.shared_kernel.dtos import ArchiveConfirmation
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_archive import (
    BROKEN,
    CLIP,
    GPS,
    MAPPED,
    PATTERNED,
    REVISION,
    arrange_archive,
    confirmation,
    mapped_card,
    patterned_card,
)
from tests.support.media_samples import SERIAL_NUMBER
from tests.support.media_world import (
    DEPLOYMENT,
    FIRST_PHOTO,
    RETRIEVAL,
    STATION,
    UTC_MINUS_5,
    MediaWorld,
)


class ImportArchiveWorld:
    """A world with an archive of two cards, read after the call through the module's own rows."""

    def __init__(self, world: MediaWorld) -> None:
        """Keep the world; ``arrange`` adds the archive."""
        self.world = world
        self.cards = {PATTERNED: patterned_card(), MAPPED: mapped_card()}

    def arrange(self, clause: Clause) -> Call:
        """Add the archive; the command has no exception, so every clause has the same state."""
        del clause
        world = self.world
        arrange_archive(world, add_cards=False)
        for folder, files in self.cards.items():
            world.source.add_card(folder, files)
        return Call(
            world.service, {"coordinator": world.coordinator, "confirmation": confirmation()}
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P4 in the arranged state."""
        given = call.arguments["confirmation"]
        assert isinstance(given, ArchiveConfirmation)
        reads = self.world.reads
        visits = reads.station_visits[STATION]
        checks: dict[str, Callable[[], bool]] = {
            "P1": lambda: call.arguments["coordinator"] == self.world.coordinator,
            "P2": lambda: (
                all(choice.survey is None for choice in given.survey_choices)
                and all(m.station in reads.stations.values() for m in given.folder_mappings)
            ),
            "P3": lambda: given.confirmed_deployments == {str(v.deployment) for v in visits},
            "P4": lambda: (
                {v.visit for v in visits} == {REVISION, RETRIEVAL}
                and reads.deployment.deleted_at is None
            ),
        }
        return checks[precondition.identifier]()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read each postcondition Q1 to Q31 from the module's rows and the cards' bytes."""
        del call
        world = self.world
        cards = {row.label: row for row in world.cards()}
        rows = {row.file_name: row for row in world.card_media()}
        media = {row.id: row for row in world.media()}
        files = {
            Path(path).name: content
            for card in self.cards.values()
            for path, content in card.items()
        }
        with world.own.bound():
            mappings = list(FolderMappingRow.select())
        checks: dict[str, Callable[[], bool]] = {
            "Q1": lambda: set(cards) == {"CAM03_R4", "ODD_7"},
            "Q2": lambda: all(card.label in {"CAM03_R4", "ODD_7"} for card in cards.values()),
            "Q3": lambda: all(card.deployment == str(DEPLOYMENT) for card in cards.values()),
            "Q4": lambda: all(card.grouping_interval == 30_000_000 for card in cards.values()),
            "Q5": lambda: (
                cards["CAM03_R4"].taken_out_at == str(REVISION)
                and cards["ODD_7"].taken_out_at == str(RETRIEVAL)
            ),
            "Q6": lambda: [m.folder_name for m in mappings] == ["ODD_7"],
            "Q7": lambda: [m.station for m in mappings] == [str(STATION)],
            "Q8": lambda: set(rows) == set(files),
            "Q9": lambda: all(
                media[r.id].kind == ("clip" if n.startswith("MOV") else "still")
                for n, r in rows.items()
            ),
            "Q10": lambda: all(
                media[r.id].fingerprint == hashlib.sha256(files[n]).hexdigest()
                for n, r in rows.items()
            ),
            "Q11": lambda: all(media[r.id].size_bytes == len(files[n]) for n, r in rows.items()),
            "Q12": lambda: all(
                dt.datetime.fromisoformat(media[r.id].imported_at) == world.shell.clock.current
                for r in rows.values()
            ),
            "Q13": lambda: {r.file_name for r in rows.values()} == set(files),
            "Q14": lambda: all(r.capture_method == "activityDetection" for r in rows.values()),
            "Q15": lambda: (
                dt.datetime.fromisoformat(rows["IMG_0001.JPG"].camera_timestamp)
                == FIRST_PHOTO.replace(tzinfo=dt.timezone(UTC_MINUS_5))
            ),
            "Q16": lambda: all(r.timestamp == r.camera_timestamp for r in rows.values()),
            "Q17": lambda: (
                {n for n, r in rows.items() if r.carries_gps} == {Path(p).name for p in GPS}
            ),
            "Q18": lambda: all(
                media[r.id].imported_by == str(world.coordinator) for r in rows.values()
            ),
            "Q19": lambda: all(r.deployment == str(DEPLOYMENT) for r in rows.values()),
            "Q20": lambda: (
                rows["IMG_0001.JPG"].card == cards["CAM03_R4"].id
                and rows["IMG_0101.JPG"].card == cards["ODD_7"].id
            ),
            "Q21": lambda: rows["IMG_0003.JPG"].sequence != rows["IMG_0001.JPG"].sequence,
            "Q22": lambda: {s.id for s in world.sequences()} == {r.sequence for r in rows.values()},
            "Q23": lambda: (
                rows["IMG_0002.JPG"].sequence == rows["IMG_0001.JPG"].sequence
                and rows["IMG_0102.JPG"].sequence == rows["IMG_0101.JPG"].sequence
            ),
            "Q24": lambda: all(
                media[r.id].file_state == "available"
                for n, r in rows.items()
                if n != Path(BROKEN).name
            ),
            "Q25": lambda: (
                media[rows[Path(BROKEN).name].id].file_state == "unreadable"
                and media[rows[Path(BROKEN).name].id].file_state_reason == "FormatNotRead"
            ),
            "Q26": lambda: all(r.time_confirmed for n, r in rows.items() if n.endswith(".JPG")),
            "Q27": lambda: bool(rows[Path(BROKEN).name].time_unrecoverable),
            "Q29": lambda: all(
                rows[Path(p).name].shared_copy_fingerprint
                == hashlib.sha256(_stripped(self.cards[PATTERNED][p])).hexdigest()
                for p in GPS
            ),
            "Q30": lambda: all(
                r.camera_serial_number == SERIAL_NUMBER
                for n, r in rows.items()
                if n.endswith(".JPG")
            ),
            "Q31": lambda: _is_clip_with_length(rows[Path(CLIP).name]),
        }
        return result is None and checks[clause.identifier]()

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the copies, leaving the list apart."""
        return self.world.snapshot(with_list=False)


def _stripped(content: bytes) -> bytes:
    """Give the photo without its tags, which the contract's shared copy is."""
    copy = shared_copy_of(content)
    assert copy is not None, "an invented JPEG has a shared copy"
    return copy


def _is_clip_with_length(row: CardMediumRow) -> bool:
    """Tell whether a clip's row keeps its length."""
    return row.duration is not None and row.duration > 0


@contextmanager
def open_world(folder: Path) -> Iterator[ImportArchiveWorld]:
    """Open a world in the folder."""
    with MediaWorld.open(folder) as world:
        yield ImportArchiveWorld(world)
