"""The contract binding of back_up_media: one card of three photos onto one disk.

The plain run copies the card onto a fresh place. Q4 checks the copies again after a first run.
Q5 runs again after a first run in which one photo failed its check and another was erased since,
so the second run copies the first and drops the second. X1 leaves the place one byte free.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.tables import BackupPasswordRow, BackupPlaceRow, BackupRunRow, MediaRow
from pacha.shared_kernel.dtos import BackupRequest
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import MediaId
from tests.contract_bindings.media.backups import BackupScene, scene_in
from tests.contracts.operations.contract import Call, Clause

ERASED: Final = "IMG_0002.JPG"
"""The photo that a coordinator erases with «Borrar el archivo» before the run of Q5."""

FAILED: Final = "IMG_0001.JPG"
"""The photo whose copy fails its check in the first run of Q5, which the place therefore lacks."""


def _request_of(call: Call) -> BackupRequest:
    """Give the request of an arranged call."""
    request = call.arguments["request"]
    assert isinstance(request, BackupRequest)  # The call's argument, as arrange gave it.
    return request


class BackupWorld:
    """A world with one imported card, a disk and the coordinators' password."""

    def __init__(self, scene: BackupScene) -> None:
        """Keep the scene."""
        self.scene = scene
        self.first_copies = 0

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause's state and give the call."""
        scene = self.scene
        world = scene.world
        scene.import_card()
        place = scene.place()
        scene.password()
        # The run starts an hour after the password, so Q8 tells the password's day from the run's.
        world.shell.clock.advance(dt.timedelta(hours=1))
        changes: dict[str, object] = {}
        failed = MediaId(uuid.UUID(world.media_by_name()[FAILED].id))
        if clause.identifier in {"Q4", "Q5"}:
            if clause.identifier == "Q5":
                world.destination.failing.add(failed)
            world.service.back_up_media(world.coordinator, scene.request(place))
            world.destination.failing.clear()
            self.first_copies = len(world.destination.copies[place])
            world.shell.clock.advance(dt.timedelta(days=1))
        if clause.identifier == "Q4":
            changes["verify_again"] = True
        if clause.identifier == "Q5":
            erased = world.media_by_name()[ERASED].id
            with world.own.transaction():
                # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
                MediaRow.update(file_state=FileState.ERASED.value).where(
                    MediaRow.id == erased
                ).execute()
        if clause.identifier == "X1":
            world.destination.free[place] = 1
        return Call(
            world.service,
            {"coordinator": world.coordinator, "request": scene.request(place, **changes)},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P5 in the arranged state."""
        world = self.scene.world
        request = _request_of(call)
        with world.own.bound():
            place = BackupPlaceRow.get_or_none(BackupPlaceRow.id == str(request.backup_place))
            password = BackupPasswordRow.get_or_none() is not None
        counting = [row for row in self.scene.copies() if row.counts_as_verified]
        return {
            "P1": call.arguments["coordinator"] == world.coordinator,
            "P2": place is not None
            and {str(card) for card in request.cards} <= {row.id for row in world.cards()},
            "P3": world.destination.locations.get(request.backup_place) is not None,
            "P4": password,
            "P5": request.verify_again or len(counting) < len(world.card_media()),
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read each postcondition from the rows and from what the place holds."""
        world = self.scene.world
        place = _request_of(call).backup_place
        now = to_column(world.ports.clock.now())
        copies = self.scene.copies()
        held = world.destination.copies.get(place, {})
        media = {row.id for row in world.card_media()}
        with world.own.bound():
            place_row = BackupPlaceRow.get(BackupPlaceRow.id == str(place))
            runs = list(BackupRunRow.select())
            given_on = BackupPasswordRow.get().given_on
        counted = {row.media for row in copies if row.counts_as_verified}
        checks = {
            "Q1": counted == media and {str(medium) for medium in held} == media,
            "Q2": len(copies) == len(media),
            "Q3": all(row.verified_at == now for row in copies),
            "Q4": all(row.verified_at == now for row in copies) and len(held) == self.first_copies,
            "Q5": str(world.media_by_name()[ERASED].id) not in counted | {str(m) for m in held}
            and ERASED not in {row.file_name for row in world.card_media() if row.id in counted},
            "Q6": place_row.last_run_at == now,
            "Q7": [run.backup_place for run in runs][-1:] == [str(place)],
            "Q8": [run.given_on for run in runs][-1:] == [given_on],
        }
        return result is None and checks[clause.identifier]

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[BackupWorld]:
    """Open a world in the folder."""
    with scene_in(folder) as scene:
        yield BackupWorld(scene)
