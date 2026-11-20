"""The contract binding of correct_clock: a card of five photos and the clock's two readings.

The photos lie 10, 10, 40 and 10 seconds apart, so the import made two sequences: the first
three photos and the last two. The coordinator gives the real time of the first photo, a control
photo that she picks on the card, and the retrieval's answer gives the clock's error on arrival.
For Q1 and Q2 both readings show the clock one hour fast, so every photo moves back one hour.
For every other clause the control photo shows no error and the arrival shows the clock two
hours behind. No step between the photos explains that change, so the four photos after the
control photo keep the camera's time, marked unrecoverable, each in a sequence of its own.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import datetime as dt
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.domain import Card
from pacha.shared_kernel.dtos import ControlPhotoTime
from pacha.shared_kernel.enumerations import VisitAction
from pacha.shared_kernel.views import Visit
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_world import FIRST_PHOTO, RETRIEVAL, RETRIEVED_AT, MediaWorld, burst

CARD: Final = "/cards/CAM03_R4"
CONTROL: Final = "DCIM/100MEDIA/IMG_0001.JPG"
FAST: Final = dt.timedelta(hours=1)
BEHIND: Final = dt.timedelta(hours=-2)


def retrieval(error: dt.timedelta) -> Visit:
    """Make the retrieval as the Field register shows it, with the clock's error on arrival.

    Args:
        error: The camera's time minus the real time when the team arrived.

    Returns:
        The visit.
    """
    return Visit(
        moment=RETRIEVED_AT,
        action=VisitAction.RETRIEVAL,
        camera_found=True,
        camera_on=True,
        photo_dates=None,
        clock_found_wrong=error != dt.timedelta(0),
        camera_time_before_correction=None,
        added_by_hand=False,
        clock_disagrees=False,
        clock_offset_on_arrival=error,
        card_taken_out=None,
        card_put_in=None,
    )


class CorrectClockWorld:
    """A world with one imported card, read after the call through the module's own rows."""

    def __init__(self, world: MediaWorld) -> None:
        """Keep the world; ``arrange`` imports the card."""
        self.world = world
        self.before: dict[str, str] = {}

    def arrange(self, clause: Clause) -> Call:
        """Import the card, then give the retrieval its answer on the clock."""
        world = self.world
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 10, 40, 10]))
        world.import_card(CARD)
        # The coordinator acts after the import, so the act's record of each medium places it
        # later than the import's grouping did, which the medium's row follows (MI19).
        world.shell.later()
        self.before = {m.file_name: m.sequence for m in world.card_media()}
        fast = clause.identifier in {"Q1", "Q2"}
        world.reads.visits = {RETRIEVAL: retrieval(FAST if fast else BEHIND)}
        shown = FIRST_PHOTO - (FAST if fast else dt.timedelta(0))
        control = ControlPhotoTime(control_photo=CONTROL, real_time=shown)
        return Call(
            world.service,
            {
                "coordinator": world.coordinator,
                "card": Card.id_of("CAM03_R4"),
                "control_photo_times": [control],
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 in the arranged state."""
        media = self.world.card_media()
        checks: dict[str, Callable[[], bool]] = {
            "P1": lambda: call.arguments["coordinator"] == self.world.coordinator,
            "P2": lambda: bool(media) and all(m.card == str(call.arguments["card"]) for m in media),
            "P3": lambda: any(m.store_path.endswith(CONTROL) for m in media),
        }
        return checks[precondition.identifier]()

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q7 from the medium and sequence rows."""
        del call
        world = self.world
        media = {m.file_name: m for m in world.card_media()}
        later = [m for name, m in media.items() if name != "IMG_0001.JPG"]
        after = {row.id for row in world.sequences()}

        def moved_back(name: str) -> bool:
            row = media[name]
            gap = dt.datetime.fromisoformat(row.camera_timestamp) - dt.datetime.fromisoformat(
                row.timestamp
            )
            return gap == FAST

        checks: dict[str, Callable[[], bool]] = {
            "Q1": lambda: all(moved_back(name) for name in media),
            "Q2": lambda: all(m.time_confirmed for m in media.values()),
            "Q3": lambda: all(
                m.time_unrecoverable and m.timestamp == m.camera_timestamp for m in later
            ),
            "Q4": lambda: bool(media["IMG_0001.JPG"].marked_camera_setup),
            "Q5": lambda: len({m.sequence for m in later}) == len(later),
            "Q6": lambda: all(m.sequence != self.before[m.file_name] for m in later),
            "Q7": lambda: (
                self.before["IMG_0004.JPG"] not in after and self.before["IMG_0001.JPG"] in after
            ),
        }
        return result is None and checks[clause.identifier]()

    def snapshot(self) -> bytes:
        """Digest the module's file and the waiting records, leaving the list of tasks apart."""
        return self.world.snapshot(with_list=False)


@contextmanager
def open_world(folder: Path) -> Iterator[CorrectClockWorld]:
    """Open a world in the folder."""
    with MediaWorld.open(folder) as world:
        yield CorrectClockWorld(world)
