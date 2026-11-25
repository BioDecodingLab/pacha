"""The steps of UC-14 V8 and V14, which regroup a card and correct its clock after the import.

Card CAM06_R5 of V8 holds 418 lone photos and 45 visits of a deer, each two photos 45 seconds
apart. At 30 seconds each deer visit splits into two sequences, so the card holds 418 + 90 = 508
sequences; at 60 seconds each visit joins, and 418 + 45 = 463 remain. Card CAM03_R4 of V14
holds 2,412 photos in 702 bursts, 306 of four photos and 396 of three, 400 seconds apart.
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

from pacha.media.domain import Card
from pacha.shared_kernel.dtos import ClockCheck, ControlPhotoTime, ModelInUse, SequenceSummary
from pacha.shared_kernel.identifiers import ModelId, ObservationFieldId, SequenceId
from tests.contract_bindings.media.correct_clock import CONTROL, retrieval
from tests.support.media_world import (
    RETRIEVAL,
    FakeCardWork,
    MediaWorld,
    burst,
    jpeg,
    local,
)

REGROUPED: Final = "/cards/CAM06_R5"
CORRECTED: Final = "/cards/CAM03_R4"
_LONE: Final = 418
_DEER_VISITS: Final = 45
_DEER_GAP: Final = 45
_VISIT_GAP: Final = 400
_FAST: Final = dt.timedelta(hours=1)
_FIRST: Final = local(2025, 10, 20, 8, 0)
_DETECTOR: Final = ModelInUse(
    model=ModelId(uuid.UUID(int=601)),
    name="Invented detector",
    job=ObservationFieldId(uuid.UUID(int=602)),
    untested=False,
)


def _split_visits() -> dict[str, bytes]:
    """Make CAM06_R5: 418 lone photos, then 45 deer visits of two photos 45 seconds apart."""
    gaps = [_VISIT_GAP] * _LONE
    for visit in range(_DEER_VISITS):
        gaps.append(_DEER_GAP)
        if visit < _DEER_VISITS - 1:
            gaps.append(_VISIT_GAP)
    return burst(_FIRST, gaps)


def _bursts() -> dict[str, bytes]:
    """Make CAM03_R4: 306 bursts of four photos and 396 of three, ten seconds apart inside."""
    files: dict[str, bytes] = {}
    taken = _FIRST
    for size in [4] * 306 + [3] * 396:
        for _ in range(size):
            files[f"DCIM/100MEDIA/IMG_{len(files) + 1:04d}.JPG"] = jpeg(taken)
            taken += dt.timedelta(seconds=10)
        taken += dt.timedelta(seconds=_VISIT_GAP - 10)
    return files


@dataclasses.dataclass
class RegroupAndCorrect:
    """The cards of UC-14 V8 and V14 and what their steps keep between them.

    Attributes:
        world: The office computer's world.
        check: The clock check that she opens before the correction (UC-14 V14.1).
    """

    world: MediaWorld
    check: ClockCheck | None = None

    def import_split_visits(self) -> None:
        """Import CAM06_R5 at 30 seconds, which splits each deer visit in two (UC-14 V8)."""
        self.world.source.add_card(REGROUPED, _split_visits())
        self.world.import_card(REGROUPED)
        # The coordinator acts after the import, so her regrouping places each medium later.
        self.world.shell.later()

    def no_answers(self, count: int) -> None:
        """Check the arranged card: its sequences number as the step says, and no answer holds one.

        Raises:
            AssertionError: When the card's arrangement differs from the step.
        """
        shown = self._sequences(REGROUPED)
        assert len(shown) == count, f"the card holds {len(shown)} sequences, not {count}"
        blocked = self.world.service.list_sequences_blocking_regroup(
            self.world.coordinator, Card.id_of("CAM06_R5")
        )
        assert not blocked, "a sequence of the card carries answers or sits in a batch"

    def run_in_progress(self) -> None:
        """Give the card's models' run an invented detector, as Models and datasets lists it.

        The run's position lives in the task of Models and datasets, which no Media query reads,
        so the restart's step stays pending.
        """
        work = self.world.ports.card_work
        assert isinstance(work, FakeCardWork), "MediaWorld.open gives the fake"
        work.models = (_DETECTOR,)

    def regroup(self, seconds: int) -> None:
        """Regroup the card with another grouping interval (UC-14 V8.1)."""
        self.world.service.regroup_sequences(
            self.world.coordinator, Card.id_of("CAM06_R5"), dt.timedelta(seconds=seconds)
        )

    def regrouped(self, count: int) -> bool:
        """Check through list_card_sequences that the card now holds the count (UC-14 V8.2)."""
        return len(self._sequences(REGROUPED)) == count

    def import_answered(self, answered: int) -> None:
        """Import CAM03_R4's 2,412 photos and hold some of its sequences by answers (UC-14 V14)."""
        self.world.source.add_card(CORRECTED, _bursts())
        self.world.import_card(CORRECTED)
        self.world.shell.later()
        sequences = sorted({row.sequence for row in self.world.card_media()})
        for sequence in sequences[:answered]:
            self.world.hold("Answer", SequenceId(uuid.UUID(sequence)))

    def clock_an_hour_fast(self) -> None:
        """Give the retrieval the field form's answer: the camera's clock ran an hour fast."""
        self.world.reads.visits = {RETRIEVAL: retrieval(_FAST)}

    def open_correction(self) -> None:
        """Open the time correction from the card's clock check (UC-14 V14.1)."""
        self.check = self.world.service.get_clock_check(
            self.world.coordinator, Card.id_of("CAM03_R4")
        )

    def give_real_time(self) -> None:
        """Give the control photo's real time, an hour before its camera time (UC-14 V14.2)."""
        assert self.check is not None, "she opens the correction first"
        control = ControlPhotoTime(control_photo=CONTROL, real_time=_FIRST - _FAST)
        self.world.service.correct_clock(self.world.coordinator, Card.id_of("CAM03_R4"), [control])

    def moved_back(self, count: int) -> bool:
        """Check the re-dated media and the camera's time kept beside each (UC-14 V14.3)."""
        world = self.world
        result = world.service.get_time_correction_result(world.coordinator, Card.id_of("CAM03_R4"))
        rows = world.card_media()
        return result.media_redated == len(rows) == count and all(
            dt.datetime.fromisoformat(row.camera_timestamp)
            - dt.datetime.fromisoformat(row.timestamp)
            == _FAST
            for row in rows
        )

    def _sequences(self, folder: str) -> list[SequenceSummary]:
        """List the card's sequences through the query of UC-14 V8.2."""
        label = folder.rsplit("/", 1)[-1]
        return self.world.service.list_card_sequences(self.world.coordinator, Card.id_of(label))
