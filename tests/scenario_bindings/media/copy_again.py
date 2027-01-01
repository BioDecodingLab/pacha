"""The steps of UC-14 V1, in which a repeated import copies again what the first one cut short.

Card CAM05_R4 holds 14 bursts of four photos, ten seconds apart and ten minutes between bursts.
Bursts 4 to 14 each gain a fifth photo ten seconds after their fourth, and one more photo comes
ten minutes after the last burst. The first import never saw those 12 photos, and the copies of
its first 37 photos failed their check. Bursts 1 to 10 hold the 37 failed copies and bursts 4
to 14 the 11 added photos, so the repeated import changes all 14 sequences and opens one more.
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import PurePosixPath
from typing import Final

from pacha.shared_kernel.enumerations import CopyProblem
from pacha.shared_kernel.identifiers import PersonId, SequenceId
from tests.support.media_world import MediaWorld, jpeg, local

FOLDER: Final = "/cards/CAM05_R4"
NADIA: Final = PersonId(uuid.UUID(int=901))
BRUNO: Final = PersonId(uuid.UUID(int=902))
_BURSTS: Final = 14
_FIRST_WITH_A_FIFTH: Final = 3
_FAILED: Final = 37
_ANSWERED: Final = 3


def _cut_card() -> tuple[dict[str, bytes], list[str]]:
    """Make the card's 68 photos in the camera's numbering, and the paths of the 12 added ones."""
    start = local(2025, 11, 1, 8, 0)
    times: list[tuple[dt.datetime, bool]] = []
    for burst in range(_BURSTS):
        first = start + dt.timedelta(minutes=10 * burst)
        times.extend((first + dt.timedelta(seconds=10 * n), False) for n in range(4))
        if burst >= _FIRST_WITH_A_FIFTH:
            times.append((first + dt.timedelta(seconds=40), True))
    times.append((start + dt.timedelta(minutes=10 * _BURSTS), True))
    files: dict[str, bytes] = {}
    added: list[str] = []
    for number, (taken, later) in enumerate(times, start=1):
        path = f"DCIM/100MEDIA/IMG_{number:04d}.JPG"
        files[path] = jpeg(taken)
        if later:
            added.append(path)
    return files, added


@dataclasses.dataclass
class CopyAgain:
    """The card of UC-14 V1 and what its steps keep between them.

    Attributes:
        world: The office computer's world.
        failed: The paths of the photos whose first copy failed its check.
        added: The paths of the photos that the first import never saw.
        copied: The copies that the store had made before the repeated import.
        sequences: The card's sequences before the repeated import.
    """

    world: MediaWorld
    failed: frozenset[str] = frozenset()
    added: frozenset[str] = frozenset()
    copied: int = 0
    sequences: frozenset[str] = frozenset()

    def import_cut_short(self) -> None:
        """Import the card without its 12 later photos, with the first 37 copies spoiled."""
        world = self.world
        files, added = _cut_card()
        first = {path: content for path, content in files.items() if path not in added}
        self.failed = frozenset(sorted(first)[:_FAILED])
        self.added = frozenset(added)
        world.source.add_card(FOLDER, first)
        world.store.spoiled.update(self.failed)
        world.import_card(FOLDER)
        world.store.spoiled.clear()
        # The card folder now gives every photo, and the coordinator acts a day later (MI19).
        world.source.add_card(FOLDER, files)
        world.shell.later()

    def answer_three(self) -> None:
        """Hold the first three sequences by answers of two invented annotators (UC-14 V1.4)."""
        world = self.world
        for sequence in sorted({self._sequence_of(p) for p in self.failed}, key=str)[:_ANSWERED]:
            world.hold("Answer", sequence)
            # pylint: disable-next=no-member  # change_views narrows to the fake by an assert.
            world.change_views().authors[sequence] = frozenset({NADIA, BRUNO})

    def give_again(self) -> None:
        """Keep the copies and the sequences before she gives the card again."""
        self.copied = self.world.store.copied
        self.sequences = frozenset(row.id for row in self.world.sequences())

    def listed(self, count: int) -> bool:
        """Check that the failed copies and the files never copied are listed, and only those."""
        found = self.world.service.list_files_to_copy_again(self.world.coordinator, FOLDER)
        problems = {item.file.file: item.problem for item in found}
        expected = {
            **dict.fromkeys(self.failed, CopyProblem.FAILED_CHECK),
            **dict.fromkeys(self.added, CopyProblem.NEVER_COPIED),
        }
        return len(found) == count and problems == expected

    def copied_only(self, count: int) -> bool:
        """Check that the repeated import copied the listed files, each once."""
        return self.world.store.copied - self.copied == count

    def replaced_and_added(self, replaced: int, added: int) -> bool:
        """Check the result's counts and that no medium is recorded twice (UC-14 V1.3)."""
        world = self.world
        result = world.service.get_card_import_result(
            world.coordinator, FOLDER, world.reads.visit.visit
        )
        media = world.card_media()
        return (
            (result.replaced_files, result.added_files) == (replaced, added)
            and len(media)
            == len({row.id for row in media})
            == len(world.source.files(FOLDER).files)
            and {row.file_state for row in world.media()} == {"available"}
            and len(world.cards()) == 1
        )

    def joined(self, count: int) -> bool:
        """Check how many added photos joined a sequence that the first import made."""
        return sum(sequence in self.sequences for sequence in self._added_sequences()) == count

    def opened(self, count: int) -> bool:
        """Check how many added photos opened a sequence that holds only them."""
        media = self.world.card_media()
        opened = [s for s in self._added_sequences() if s not in self.sequences]
        return len(opened) == count and all(
            sum(row.sequence == sequence for row in media) == 1 for sequence in opened
        )

    def none_joined(self) -> bool:
        """Check that every earlier sequence stays and that only the new one came (UC-14 V1.3)."""
        now = {row.id for row in self.world.sequences()}
        return self.sequences <= now and len(now) == len(self.sequences) + 1

    def named(self, count: int) -> bool:
        """Check the changed sequences: every changed one, one new, and three with answers."""
        world = self.world
        changed = world.service.list_changed_sequences(
            world.coordinator, FOLDER, world.reads.visit.visit
        )
        answered = [item.authors for item in changed if item.carries_answers]
        return (
            len(changed) == count + 1
            and sum(item.is_new for item in changed) == 1
            and answered == [frozenset({NADIA, BRUNO})] * _ANSWERED
        )

    def _added_sequences(self) -> list[str]:
        """Give the sequence of each added photo."""
        return [
            str(row.sequence)
            for row in self.world.card_media()
            if PurePosixPath(row.store_path).name in {PurePosixPath(p).name for p in self.added}
        ]

    def _sequence_of(self, path: str) -> SequenceId:
        """Give the sequence that holds the medium of one photo of the card."""
        name = PurePosixPath(path).name
        [row] = [row for row in self.world.card_media() if row.file_name == name]
        return SequenceId(uuid.UUID(row.sequence))
