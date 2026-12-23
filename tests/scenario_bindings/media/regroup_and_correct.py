"""The steps of UC-14 V8 and V14, which regroup a card and correct its clock after the import.

Card CAM06_R5 of V8 holds 418 lone photos and 45 visits of a deer, each two photos 45 seconds
apart. At 30 seconds each deer visit splits into two sequences, so the card holds 418 + 90 = 508
sequences; at 60 seconds each visit joins, and 418 + 45 = 463 remain. Card CAM03_R4 of V14
holds 2,412 photos in 702 bursts, 306 of four photos and 396 of three, 400 seconds apart.
"""

import contextlib
import dataclasses
import datetime as dt
import json
import uuid
from typing import Final

import pytest

from pacha.media.domain import Card
from pacha.media.errors import SequencesBlockRegroup
from pacha.models.classification import CardClassifications
from pacha.models.run_bodies import InferenceRunBody
from pacha.models.worker_messages import Detected
from pacha.shared_kernel.dtos import (
    ClockCheck,
    ControlPhotoTime,
    MediaMoveWarning,
    ModelInUse,
    SequenceSummary,
)
from pacha.shared_kernel.enumerations import StopReason
from pacha.shared_kernel.identifiers import (
    BatchId,
    MediaId,
    ModelId,
    ObservationFieldId,
    SequenceId,
)
from tests.contract_bindings.media.correct_clock import CONTROL, retrieval
from tests.contract_bindings.media.move_media import TARGET, TARGET_VISIT
from tests.support.media_world import (
    RETRIEVAL,
    FakeCardWork,
    MediaWorld,
    burst,
    jpeg,
    local,
)
from tests.support.models_on_media import hold_copies, models_on
from tests.support.worker import FakeWorker

REGROUPED: Final = "/cards/CAM06_R5"
CORRECTED: Final = "/cards/CAM03_R4"
_LONE: Final = 418
_DEER_VISITS: Final = 45
_DEER_GAP: Final = 45
_VISIT_GAP: Final = 400
_FAST: Final = dt.timedelta(hours=1)
_FIRST: Final = local(2025, 10, 20, 8, 0)
_BATCH: Final = BatchId(uuid.UUID(int=603))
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
    """The cards of UC-14 V8, V12, V14 and E12 and what their steps keep between them.

    Attributes:
        world: The office computer's world.
        check: The clock check that she opens before the correction (UC-14 V14.1).
        selected: The media that she selects to move (UC-14 V12).
        stack: Closes Models and datasets at the scenario's end.
        models: The line of runs and its worker, once a run works on the card (UC-14 V8).
    """

    world: MediaWorld
    check: ClockCheck | None = None
    selected: set[MediaId] = dataclasses.field(default_factory=set)
    stack: contextlib.ExitStack = dataclasses.field(default_factory=contextlib.ExitStack)
    models: tuple[CardClassifications, FakeWorker] | None = None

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

    def import_held(self, card: str, sequences: int, *, answered: int) -> None:
        """Import a card of lone photos and hold its first sequences by answers.

        Args:
            card: The card's label.
            sequences: The sequences of the card, one photo each.
            answered: The sequences that an answer holds, as Annotation's records say.
        """
        self.world.source.add_card(f"/cards/{card}", burst(_FIRST, [_VISIT_GAP] * (sequences - 1)))
        self.world.import_card(f"/cards/{card}")
        self.world.shell.later()
        held = self._card_sequences()
        assert len(held) == sequences, f"the card made {len(held)} sequences, not {sequences}"
        for sequence in held[:answered]:
            self.world.hold("Answer", sequence)

    def hold_in_batch(self, count: int) -> None:
        """Put the last sequences of the card, which no answer holds, in one open batch.

        Args:
            count: The sequences of the open batch (UC-14 V12).
        """
        for sequence in self._card_sequences()[-count:]:
            self.world.hold("BatchMembership", sequence, batch=str(_BATCH))

    def _card_sequences(self) -> list[SequenceId]:
        """Give the sequences of the only card imported, in one order at every read."""
        return [
            SequenceId(uuid.UUID(sequence))
            for sequence in sorted({row.sequence for row in self.world.card_media()})
        ]

    def refuse_regroup(self, card: str, seconds: int) -> None:
        """Try to regroup a card whose sequences carry answers, which PACHA refuses (UC-14 E12).

        Args:
            card: The card's label.
            seconds: The new grouping interval.
        """
        with pytest.raises(SequencesBlockRegroup):
            self.world.service.regroup_sequences(
                self.world.coordinator, Card.id_of(card), dt.timedelta(seconds=seconds)
            )

    def answered_listed(self, card: str, count: int) -> bool:
        """Check the sequences that block the regrouping, each held by its answers (UC-14 E12.1).

        Args:
            card: The card's label.
            count: The sequences that the step names.

        Returns:
            Whether the list holds exactly that many, all answered and in no batch.
        """
        blocked = self.world.service.list_sequences_blocking_regroup(
            self.world.coordinator, Card.id_of(card)
        )
        return len(blocked) == count and all(
            each.carries_answers and each.open_batch is None for each in blocked
        )

    def select_to_move(self) -> None:
        """Select the media of card CAM06_R5 and the other deployment (UC-14 V12.1)."""
        self.world.reads.taking[TARGET, Card.id_of("CAM06_R5")] = TARGET_VISIT
        self.selected = {MediaId(uuid.UUID(row.id)) for row in self.world.card_media()}

    def warned(self, answered: int, in_batch: int) -> bool:
        """Read what PACHA tells her before the move, and compare both counts (UC-14 V12.1).

        Args:
            answered: The sequences with answers that the step names.
            in_batch: The sequences in an open batch that the step names.

        Returns:
            Whether the warning holds both.
        """
        warning = self.world.service.get_media_move_warning(
            self.world.coordinator, self.selected, TARGET
        )
        return warning == MediaMoveWarning(
            sequences_with_answers=answered, sequences_in_open_batches=in_batch
        )

    def confirm_move(self) -> None:
        """Move the selected media to the other deployment (UC-14 V12.2)."""
        self.world.service.move_media(self.world.coordinator, self.selected, TARGET)

    def run_in_progress(self, scored: int) -> None:
        """Start the models' run over the card and let the worker score some of its media.

        Models and datasets listens on this computer's bus, as PACHA's start wires it (D-1056).
        Media's warning of the move reads the run's detector from a fake of the card's work.

        Args:
            scored: The media that the worker finished, one for each sequence of the card.
        """
        work = self.world.ports.card_work
        assert isinstance(work, FakeCardWork), "MediaWorld.open gives the fake"
        work.models = (_DETECTOR,)
        folder = self.world.folder / "models"
        line, worker, _ = self.stack.enter_context(models_on(self.world, folder))
        self.world.outbox.bus.catch_up()
        hold_copies(folder, self.world)
        line.start_owed()
        (sheet,) = worker.submitted
        for medium in sheet.media_paths[:scored]:
            line.receive(Detected(subject=sheet.subject, medium=medium, boxes=()))
        line.deliver()
        self.models = (line, worker)

    def run_restarted(self, count: int) -> bool:
        """Check that the run stopped and that a new one covers the card's sequences (UC-14 V8.2).

        Args:
            count: The sequences of the new grouping that the step names.

        Returns:
            Whether the old run ended as continued and the new one was sent exactly those.
        """
        assert self.models is not None, "a Given starts the run first"
        _, worker = self.models
        bodies = [
            InferenceRunBody.model_validate_json(json.dumps(record.body))
            for record in self.world.outbox.waiting.made
            if record.type == "InferenceRun"
        ]
        old, new = {body.id: body for body in bodies}.values()
        held = {uuid.UUID(row.id) for row in self.world.sequences()}
        return (
            old.stop_reason is StopReason.CONTINUED_BY_NEW_RUN
            and worker.stopped == [old.id]
            and len(new.sent_sequences) == count
            and set(new.sent_sequences) == held
        )

    def regroup(self, seconds: int) -> None:
        """Regroup the card with another grouping interval (UC-14 V8.1).

        PACHA's start calls ``start_owed`` once the act returns, so this step does too.
        """
        self.world.service.regroup_sequences(
            self.world.coordinator, Card.id_of("CAM06_R5"), dt.timedelta(seconds=seconds)
        )
        if self.models is not None:
            self.models[0].start_owed()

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
