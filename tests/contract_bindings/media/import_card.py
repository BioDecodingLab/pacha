"""The contract binding of import_card: a card of photos, a clip and a file that no reader opens.

One rich card serves every clause. The card holds photos that group into two sequences, two of
them with GPS, a photo taken at the retrieval's time that the coordinator calls the arrival photo,
a clip, and a recording that no reader opens, which she imports with its file-system date. The
card's size and the deployment vary only for the two exceptions.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import datetime as dt
import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.shared_copies import shared_copy_of
from pacha.media.tables import CardMediumRow
from pacha.shared_kernel.dtos import ArrivalPhotoAnswer, CardImportConfirmation
from pacha.shared_kernel.enumerations import FileProblem, FilesWithoutTimeChoice
from pacha.shared_kernel.values import Interval
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_samples import SERIAL_NUMBER, clip
from tests.support.media_world import (
    DEPLOYMENT,
    FIRST_PHOTO,
    RETRIEVAL,
    RETRIEVED_AT,
    UTC_MINUS_5,
    MediaWorld,
    deployment_view,
    jpeg,
)

CARD: Final = "/cards/CAM03_R4"
FIRST: Final = FIRST_PHOTO
ARRIVAL: Final = "DCIM/100MEDIA/IMG_0004.JPG"
BROKEN: Final = "DCIM/100MEDIA/MOV_0001.MP4"
CLIP: Final = "DCIM/100MEDIA/MOV_0002.MP4"
GPS: Final = ("DCIM/100MEDIA/IMG_0001.JPG", "DCIM/100MEDIA/IMG_0002.JPG")


def _rich_card() -> dict[str, bytes]:
    """Make the card.

    IMG_0001 and IMG_0002 lie ten seconds apart, IMG_0003 two minutes after them, and IMG_0004
    at the time of the retrieval.
    """
    local = RETRIEVED_AT.astimezone(dt.timezone(UTC_MINUS_5)).replace(tzinfo=None)
    return {
        GPS[0]: jpeg(FIRST, gps=True),
        GPS[1]: jpeg(FIRST + dt.timedelta(seconds=10), gps=True),
        "DCIM/100MEDIA/IMG_0003.JPG": jpeg(FIRST + dt.timedelta(seconds=130)),
        ARRIVAL: jpeg(local),
        BROKEN: b"this is no video",
        CLIP: clip("mp4", "mpeg4", tags={"creation_time": "2025-11-02T10:30:00.000000Z"}),
    }


class ImportCardWorld:
    """A world with one card to import, read after the call through the module's own rows."""

    def __init__(self, world: MediaWorld) -> None:
        """Keep the world; ``arrange`` adds the card."""
        self.world = world
        self.card = _rich_card()

    def arrange(self, clause: Clause) -> Call:
        """Add the rich card; X1 leaves it one byte short of room and X2 deletes the deployment."""
        world = self.world
        world.source.add_card(CARD, self.card)
        size = sum(len(content) for content in self.card.values())
        if clause.identifier == "X1":
            world.store.free_bytes = MINIMUM_FREE_BYTES + size - 1
        if clause.identifier == "X2":
            world.reads.deployment = deployment_view(deleted_at=RETRIEVED_AT)
        answers = (
            (ArrivalPhotoAnswer(visit=RETRIEVAL, arrival_photo=ARRIVAL, shows_team_arriving=True),)
            if clause.identifier == "Q26"
            else ()
        )
        confirmation = world.confirmation(
            CARD,
            arrival_photo_answers=answers,
            files_without_time=FilesWithoutTimeChoice.IMPORT_WITH_FILE_SYSTEM_DATE,
        )
        return Call(world.service, {"coordinator": world.coordinator, "confirmation": confirmation})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P6 in the arranged state."""
        confirmation = call.arguments["confirmation"]
        assert isinstance(confirmation, CardImportConfirmation)
        files = self.world.source.files(CARD).files
        period = self.world.reads.deployment.period
        outside = [f for f in files if f.time is not None and not _inside(f.time, period)]
        checks: dict[str, Callable[[], bool]] = {
            "P1": lambda: call.arguments["coordinator"] == self.world.coordinator,
            "P2": lambda: confirmation.visit == self.world.reads.visit.visit,
            "P3": lambda: all(
                a.visit == self.world.reads.visit.visit for a in confirmation.arrival_photo_answers
            ),
            "P4": lambda: (
                confirmation.time_lapse
                or (
                    confirmation.grouping_interval is not None
                    and confirmation.grouping_interval > dt.timedelta(0)
                )
            ),
            "P5": lambda: all(
                f.fingerprint in confirmation.excluded_files
                or any(p.file == f.file for p in confirmation.file_placements)
                for f in outside
            ),
            "P6": lambda: (
                not any(f.problem is FileProblem.NO_READABLE_TIME for f in files)
                or confirmation.files_without_time is not None
            ),
        }
        return checks[precondition.identifier]()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read each postcondition Q1 to Q29 from the module's rows and the card's bytes."""
        del call
        world = self.world
        cards, sequences = world.cards(), world.sequences()
        rows = {row.file_name: row for row in world.card_media()}
        media = {row.id: row for row in world.media()}
        offset = dt.timezone(UTC_MINUS_5)
        photo_names = [name for name in self.card if name.endswith(".JPG")]
        card = cards[0] if cards else None
        by_file = {Path(path).name: content for path, content in self.card.items()}
        checks: dict[str, Callable[[], bool]] = {
            "Q1": lambda: len(cards) == 1,
            "Q2": lambda: card is not None and card.label == "CAM03_R4",
            "Q3": lambda: card is not None and card.deployment == str(DEPLOYMENT),
            "Q4": lambda: card is not None and card.grouping_interval == 30_000_000,
            "Q5": lambda: card is not None and card.taken_out_at == str(RETRIEVAL),
            "Q6": lambda: len(rows) == len(self.card),
            "Q7": lambda: all(
                media[r.id].kind == ("clip" if r.file_name.startswith("MOV") else "still")
                for r in rows.values()
            ),
            "Q8": lambda: all(
                media[r.id].fingerprint == hashlib.sha256(by_file[n]).hexdigest()
                for n, r in rows.items()
            ),
            "Q9": lambda: all(media[r.id].size_bytes == len(by_file[n]) for n, r in rows.items()),
            "Q10": lambda: all(
                dt.datetime.fromisoformat(media[r.id].imported_at) == world.shell.clock.current
                for r in rows.values()
            ),
            "Q11": lambda: set(rows) == set(by_file),
            "Q12": lambda: all(r.capture_method == "activityDetection" for r in rows.values()),
            "Q13": lambda: (
                dt.datetime.fromisoformat(rows["IMG_0001.JPG"].camera_timestamp)
                == FIRST.replace(tzinfo=offset)
            ),
            "Q14": lambda: all(r.timestamp == r.camera_timestamp for r in rows.values()),
            "Q15": lambda: (
                {n for n, r in rows.items() if r.carries_gps} == {Path(p).name for p in GPS}
            ),
            "Q16": lambda: all(
                media[r.id].imported_by == str(world.coordinator) for r in rows.values()
            ),
            "Q17": lambda: all(r.deployment == str(DEPLOYMENT) for r in rows.values()),
            "Q18": lambda: card is not None and all(r.card == card.id for r in rows.values()),
            "Q19": lambda: rows["IMG_0003.JPG"].sequence != rows["IMG_0001.JPG"].sequence,
            "Q20": lambda: {s.id for s in sequences} == {r.sequence for r in rows.values()},
            "Q21": lambda: rows["IMG_0002.JPG"].sequence == rows["IMG_0001.JPG"].sequence,
            "Q22": lambda: all(
                media[r.id].file_state == "available"
                for n, r in rows.items()
                if n != "MOV_0001.MP4"
            ),
            "Q23": lambda: (
                media[rows["MOV_0001.MP4"].id].file_state == "unreadable"
                and media[rows["MOV_0001.MP4"].id].file_state_reason == "FormatNotRead"
            ),
            "Q24": lambda: all(rows[Path(n).name].time_confirmed for n in photo_names),
            "Q25": lambda: bool(rows["MOV_0001.MP4"].time_unrecoverable),
            "Q26": lambda: bool(rows["IMG_0004.JPG"].marked_camera_setup),
            "Q27": lambda: all(
                rows[Path(p).name].shared_copy_fingerprint
                == hashlib.sha256(_stripped(self.card[p])).hexdigest()
                for p in GPS
            ),
            "Q28": lambda: all(
                rows[Path(n).name].camera_serial_number == SERIAL_NUMBER for n in photo_names
            ),
            "Q29": lambda: _is_clip_with_length(rows["MOV_0002.MP4"]),
        }
        return result is None and checks[clause.identifier]()

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the copies, leaving the list apart.

        An import lists its own task even when it changes nothing else, and a refused one lists
        the task as failed, so the list is no data that a refusal must leave as it was.
        """
        return self.world.snapshot(with_list=False)


def _inside(moment: dt.datetime, period: Interval[dt.datetime]) -> bool:
    """Tell whether a camera time, read at the deployment's offset, lies in its period."""
    start, end = period.start, period.end
    aware = moment.replace(tzinfo=dt.timezone(UTC_MINUS_5))
    return aware >= start and (end is None or aware <= end)


def _stripped(content: bytes) -> bytes:
    """Give the photo without its tags, which the contract's shared copy is."""
    copy = shared_copy_of(content)
    assert copy is not None, "an invented JPEG has a shared copy"
    return copy


def _is_clip_with_length(row: CardMediumRow) -> bool:
    """Tell whether a clip's row keeps its length."""
    return row.duration is not None and row.duration > 0


@contextmanager
def open_world(folder: Path) -> Iterator[ImportCardWorld]:
    """Open a world in the folder."""
    with MediaWorld.open(folder) as world:
        yield ImportCardWorld(world)
