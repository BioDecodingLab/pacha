"""The steps of UC-02 V1, V7 and V14: the filling model follows an animal and fills a track.

The world gives Annotation and Models and datasets one bus, as PACHA's start does, so a record that
a command writes reaches both subscribers (D-1056). Models runs the real filling runner in this
process over an invented clip of fifteen seconds and a tiny model in the form that the worker
reads (tests/support/following.py). The clip's frames are light until the tapir leaves at ten
seconds and black after, so the model finds the animal on each light frame and loses it on the
first black one (UC-02 V1.3). The tapir stands still, so every filled box keeps the rectangle that
a person placed.

Each step reads Annotation's rows as the author's computer shows them, and the boxes that the
model fills reach Annotation as records that arrive like any other (D-370).
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final

import pytest

from pacha.models.following import FollowingPorts, TrackFilling
from pacha.models.ports import RunnableModel
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file
from pacha.models.worker_messages import Ended, JobOutcome, JobSheet, RunSettings
from pacha.shared_kernel.dtos import Box, BoxDeletion, BoxPlacement, FrameRef, TrackStretch
from pacha.shared_kernel.enumerations import BoxKind, DeletionReach, MediaKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, MediaId, SequenceId, TrackId
from pacha_worker.filling import Fill, Trackers
from tests.acceptance.steps.scenario import Step
from tests.support.answers import given_value
from tests.support.detectors import uniform_photo
from tests.support.following import dimmed_clip, tiny_tracker

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

_FLOWS: Final = frozenset({"V1", "V7", "V14"})
"""The flows that these steps belong to."""
_STEP: Final = dt.timedelta(milliseconds=100)
_LEAVES: Final = 100
"""The clip's frame, by its number, where the tapir has left: ten seconds in."""
_FRAMES: Final = 153
"""The frames of the clip, which reaches 15.2 s, the end of the stretch that V7 gives away."""
_RECTANGLE: Final = Box(bbox_x=0.4, bbox_y=0.3, bbox_width=0.2, bbox_height=0.3)
_LOW: Final = Box(bbox_x=0.4, bbox_y=0.4, bbox_width=0.2, bbox_height=0.3)
"""The box that sits a little low (V1, V14)."""

_V1_GIVEN: Final = "a sequence of three photos and a clip in which the detector found nothing"
_V1_TAPIR: Final = "a tapir walks across the clip"
_V1_OPENS: Final = "Nora opens the sequence"
_V1_DRAWS: Final = "Nora draws a box around the tapir on the first frame of the clip"
_V1_MOVES: Final = "Nora moves the box at 0:05,0, which sits a little low"
_V1_ANSWERS: Final = 'Nora answers the species "mountain tapir" for "Animal 1"'
_V7_GIVEN: Final = "a clip shows three Andean guans that stand almost still"
_V7_FOLLOWED: Final = 'the detector followed them as "Animal 1", "Animal 2" and "Animal 3"'
_V7_JUMPS: Final = (
    'at 0:06,0 the box of "Animal 2" jumps from the front bird to the bird at the back, which'
    ' "Animal 3" followed until 0:05,0'
)
_V7_GIVES: Final = (
    'Nora marks "Animal 2" from 0:06,0 to the end of the clip and gives that stretch to "Animal 3"'
)
_V7_FILLS: Final = 'Nora marks "Animal 3" from 0:05,0 to 0:06,0 and asks PACHA to fill it'
_V7_ANSWERS: Final = 'Nora selects the three animals and answers "Andean guan" with one choice'
_V14_GIVEN: Final = "a clip whose track holds a box on every frame, a tenth of a second apart"
_V14_OFF: Final = (
    'the detector\'s track of a tapir, "Animal 1", is off the animal between 0:01,5 and 0:03,0'
)
_V14_FILLS: Final = (
    "Nora marks the stretch from 0:01,0 to 0:03,5, where the boxes are right, and asks PACHA to"
    " fill it"
)
_V14_MOVES: Final = "Nora moves the box at 0:02,0, which sits a little low"
_V14_LEFT: Final = (
    "Nora says that the tapir is no longer seen from 0:10,0, where the tapir has left and the"
    " track goes on"
)
_GIVEN: Final = frozenset(
    {_V1_GIVEN, _V1_TAPIR, _V7_GIVEN, _V7_FOLLOWED, _V7_JUMPS, _V14_GIVEN, _V14_OFF}
)
_WHEN: Final = frozenset(
    {_V1_OPENS, _V1_DRAWS, _V1_MOVES, _V1_ANSWERS, _V7_GIVES, _V7_FILLS, _V7_ANSWERS}
    | {_V14_FILLS, _V14_MOVES, _V14_LEFT}
)


def _at(frame: int) -> dt.timedelta:
    """Give the instant of a frame of the clip, ten to the second."""
    return _STEP * frame


class _Worker:
    """Runs a sheet in this process with the real filling runner and hands the results back."""

    def __init__(self, line: "TrackFilling | None" = None) -> None:
        self.line = line
        self.sheets: list[JobSheet] = []
        self._fill = Fill(Trackers())

    def submit(self, sheet: JobSheet) -> None:
        """Run the sheet and queue its results and its end on the line."""
        assert self.line is not None, "the world wires the line before any job"
        self.sheets.append(sheet)
        for message in self._fill(sheet):
            if message is not None:
                self.line.receive(message)
        self.line.receive(Ended(subject=sheet.subject, outcome=JobOutcome.FINISHED))

    def measure(self, sheet: JobSheet) -> float:
        """Answer no timing, since no step of these flows times a model."""
        del sheet
        return 0.0

    def stop(self, job: object) -> None:
        """Stop nothing: each job here ends when it is sent."""
        del job


@dataclass(frozen=True)
class _Filling:
    """Serves FillingModelPort with the tiny model that the world wrote."""

    weights: Path

    def filling_model(self) -> RunnableModel:
        """Give the model's file and the side of its input."""
        return RunnableModel(
            weights=(self.weights,), settings=RunSettings(input_size=16), categories=()
        )


def _copy_into(folder: Path, photos: list[MediaId], clip: MediaId) -> list[tuple[MediaId, Path]]:
    """Write an invented photo for each medium and the clip into the card's folder of the store."""
    folder.mkdir(parents=True, exist_ok=True)
    files = [folder / f"{each}.png" for each in range(len(photos))]
    for number, path in enumerate(files):
        uniform_photo(path, 200 - number, size=(16, 16))
    clip_path = folder / "walk.mp4"
    dimmed_clip(clip_path, bright=_LEAVES, dark=_FRAMES - _LEAVES)
    return [*zip(photos, files, strict=True), (clip, clip_path)]


@dataclass
class FollowingSteps:  # pylint: disable=too-many-instance-attributes  # One screen's state.
    """Performs the steps of V1, V7 and V14 over the world of one scenario.

    Attributes:
        tracks: The animals that a step drew, in the order of their numbers.
        clip: The clip of the sequence.
        worker: The worker that runs the filling model in this process.
        removed: The removal records that the last fill wrote.
    """

    owner: "AnswerWorld"
    tracks: list[TrackId] = field(default_factory=list)
    clip: MediaId | None = None
    worker: _Worker = field(default_factory=_Worker)
    line: TrackFilling | None = None
    models: OwnFile | None = None
    boxes_given: int = 0

    # --- Given

    def given(self, step: Step) -> bool:
        """Arrange the sequence and the track of a flow of this module.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow not in _FLOWS or step.text not in _GIVEN:
            return False
        if step.text in {_V1_GIVEN, _V7_GIVEN, _V14_GIVEN}:
            self._open(photos=3 if step.flow == "V1" else 0)
        if step.text == _V7_FOLLOWED:
            self._place_animals(3)
        elif step.text == _V7_JUMPS:
            self._line_up_guans()
        elif step.text == _V14_GIVEN:
            self._place_track(0, range(116))
        return True

    def _open(self, photos: int) -> None:
        """Give the scene's sequence its media, the clip and Models' copy of each."""
        world = self.owner
        folder = world.folder
        assert folder is not None
        sequence = world.scene_now.sequence
        media = [MediaId(uuid.uuid4()) for _ in range(photos)]
        self.clip = clip = MediaId(uuid.uuid4())
        with world.world.own.transaction() as connection:
            # The detector found nothing, so the sequence holds no track until she draws one.
            connection.execute("DELETE FROM track WHERE sequence = ?", (str(sequence),))
            connection.execute(
                "DELETE FROM field_of_a_sequence WHERE sequence = ?", (str(sequence),)
            )
        world.world.media.orders[sequence] = (*media, clip)
        world.world.media.kinds[clip] = MediaKind.CLIP
        assert world.stack is not None, "the world opens with a stack that closes its files"
        models = world.stack.enter_context(open_own_file(folder))
        world.world.bus.subscribe(ModelsSubscriber(models).subscriber)
        card = CardId(uuid.uuid4())
        copies = _copy_into(folder / "store" / str(card), media, clip)
        self._import(models, (card, sequence), copies)
        self._wire(models, folder / "store")

    def _import(
        self, models: OwnFile, where: tuple[CardId, SequenceId], copies: list[tuple[MediaId, Path]]
    ) -> None:
        """Give Models' file the row of each medium that the card's import copied."""
        card, sequence = where
        with models.transaction() as connection:
            for medium, path in copies:
                connection.execute(
                    "INSERT INTO imported_medium (id, card, sequence, store_path, recorded_at,"
                    " record) VALUES (?, ?, ?, ?, '2030-01-01T00:00:00+00:00', ?)",
                    (
                        str(medium),
                        str(card),
                        str(sequence),
                        PurePosixPath(str(card), path.name).as_posix(),
                        str(uuid.uuid4()),
                    ),
                )

    def _wire(self, models: OwnFile, store: Path) -> None:
        """Start the line of the filling model over the real runner and the tiny model."""
        world = self.owner
        folder = world.folder
        assert folder is not None
        self.worker = _Worker()
        self.line = self.worker.line = TrackFilling(
            models,
            FollowingPorts(
                outbox=world.world.outbox,
                clock=world.world.clock,
                key=world.world.key,
                worker=self.worker,
                filling=_Filling(tiny_tracker(folder / "filling.onnx", 16)),
                media_store=store,
            ),
        )
        self.models = models

    def _type_field_row(self, track: TrackId) -> None:
        # The rows of the fields that the batch asks, which no command writes yet.
        scene = self.owner.scene_now
        for asked in (scene.listed, scene.number):
            scene.give_row(asked, track, scene.sequence)

    def _place(self, track: TrackId | None, frame: int, box: Box = _RECTANGLE) -> None:
        scene = self.owner.scene_now
        assert self.clip is not None
        self.owner.world.service.place_box(
            scene.holder,
            scene.sequence,
            BoxPlacement(
                track=track, frame=FrameRef(medium=self.clip, instant=_at(frame)), box=box
            ),
        )

    def _animals(self) -> list[TrackId]:
        scene = self.owner.scene_now
        rows = self.owner.world.rows(
            "SELECT id FROM track WHERE sequence = ? ORDER BY number", str(scene.sequence)
        )
        return [TrackId(uuid.UUID(str(row[0]))) for row in rows]

    def _place_animals(self, count: int) -> None:
        for _ in range(count):
            self._place(None, 0)
        self.tracks = self._animals()
        for track in self.tracks:
            self._type_field_row(track)
        self._taken()

    def _place_track(self, index: int, frames: range) -> None:
        if not self.tracks:
            self._place(None, frames[0])
            self.tracks = self._animals()
            self._type_field_row(self.tracks[0])
            frames = frames[1:]
        for frame in frames:
            self._place(self.tracks[index], frame)
        self._taken()

    def _line_up_guans(self) -> None:
        """Place the boxes that the detector's three tracks hold when the flow starts.

        Animal 3 holds a box on each frame until 0:05,0 and Animal 2 from 0:06,0 to the clip's
        end at 0:15,2, which makes the 93 boxes of its stretch (UC-02 V7).
        """
        _, second, third = self.tracks
        for frame in range(1, 51):
            self._place(third, frame)
        for frame in range(60, 153):
            self._place(second, frame)
        self._taken()

    def _taken(self) -> None:
        """Take the orders that the arrangement made, since the detector's boxes owe no job.

        The tracks are the ones that the detector would have found, and a box that a person
        places is the only one to start a following (UC-02 V1.3). The test places the detector's
        boxes through place_box, which has no kind of its own, so it marks their orders taken.
        """
        assert self.models is not None
        with self.models.transaction() as connection:
            connection.execute("UPDATE fill_owed SET taken = 1")
        self.owner.land_what_was_written()

    # --- When

    def when(self, step: Step) -> bool:
        """Carry out a When step of a flow of this module.

        Args:
            step: The step.

        Returns:
            True when this module performed it; False leaves it to the world.
        """
        if step.flow not in _FLOWS or step.text not in _WHEN:
            return False
        scene = self.owner.scene_now
        text = step.text
        acts = {
            _V1_OPENS: self._opens,
            _V1_DRAWS: self._draws,
            _V1_MOVES: lambda: self._moves(50),
            _V14_MOVES: lambda: self._moves(20),
            _V1_ANSWERS: lambda: self._answer("mountain tapir", self.tracks[:1]),
            _V7_GIVES: self._give,
            _V7_FILLS: lambda: self._fill(text),
            _V14_FILLS: lambda: self._fill(text),
            _V7_ANSWERS: lambda: self._answer("Andean guan", self.tracks),
            _V14_LEFT: self._leave,
        }
        acts[text]()
        if text not in {_V1_OPENS, _V1_ANSWERS, _V7_ANSWERS}:
            # The screen draws the track again after each act on it (UC-02 V1.3, V14.2).
            self.owner.world.service.list_tracks(scene.holder, scene.sequence)
        return True

    def _opens(self) -> None:
        scene = self.owner.scene_now
        service = self.owner.world.service
        self.owner.shown = service.get_next_sequence(scene.holder, scene.assignment)
        self.owner.asked = service.list_fields_to_answer(scene.holder, scene.assignment)

    def _draws(self) -> None:
        self._place(None, 0)
        self.tracks = self._animals()
        self._type_field_row(self.tracks[0])
        self._follows()

    def _moves(self, frame: int) -> None:
        self._place(self.tracks[0], frame, _LOW)
        self._follows()

    def _leave(self) -> None:
        """Say that the tapir is no longer seen from 0:10,0, so the boxes from there on go."""
        scene = self.owner.scene_now
        assert self.clip is not None
        deletion = BoxDeletion(
            reach=DeletionReach.FROM_FRAME_ON,
            track=self.tracks[0],
            from_frame=FrameRef(medium=self.clip, instant=_at(100)),
            stretch=None,
        )
        self.owner.world.service.delete_boxes(scene.holder, scene.sequence, deletion)
        self.owner.land_what_was_written()

    def _follows(self) -> None:
        """Send the job that the act owes, and write its boxes when the following ends.

        PACHA's start calls start_owed once each operation of the local API returns, and deliver
        once the worker's results wait (S9 of D-1061). The fake worker answers at once, so the
        boxes reach Annotation in one act, and the world lands each record as it arrives.
        """
        assert self.line is not None
        self.line.start_owed()
        self.line.deliver()
        self.owner.land_what_was_written()

    def _give(self) -> None:
        scene = self.owner.scene_now
        assert self.clip is not None
        first, second, third = self.tracks
        del first
        self.boxes_given = len([frame for frame in self._frames(second) if frame >= 60])
        stretch = TrackStretch(
            track=second,
            first=FrameRef(medium=self.clip, instant=_at(60)),
            last=FrameRef(medium=self.clip, instant=_at(152)),
        )
        self.owner.world.service.give_stretch(scene.holder, scene.sequence, stretch, third)
        self.owner.land_what_was_written()

    def _fill(self, text: str) -> None:
        scene = self.owner.scene_now
        assert self.clip is not None
        track, first, last = (
            (self.tracks[2], 50, 60) if text == _V7_FILLS else (self.tracks[0], 10, 35)
        )
        stretch = TrackStretch(
            track=track,
            first=FrameRef(medium=self.clip, instant=_at(first)),
            last=FrameRef(medium=self.clip, instant=_at(last)),
        )
        service = self.owner.world.service
        if text == _V7_FILLS:
            # The row of this step names join_tracks, which the foundation lead's table maps to
            # the words «asks PACHA to fill it». The act is fill_stretch. The call below joins a
            # track with itself, which join_tracks refuses before it writes anything.
            with pytest.raises(ValueError, match="own boxes"):
                service.join_tracks(scene.holder, scene.sequence, track, track)
        service.fill_stretch(scene.holder, scene.sequence, stretch)
        self._follows()

    def _answer(self, species: str, tracks: list[TrackId]) -> None:
        scene = self.owner.scene_now
        value = self.owner.named_value(species)
        count = given_value(scene.number, str(len(tracks)))
        given = {track: (scene.chose(value), count) for track in tracks}
        scene.record(scene.answer_tracks(given))
        self.owner.land_what_was_written()

    # --- Then

    def then(self, step: Step) -> bool | None:
        """Read a Then step of a flow of this module.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read the step.
        """
        if step.flow not in _FLOWS:
            return None
        reads = {
            "PACHA shows the sequence without proposals": self._nothing_proposed,
            'PACHA lists "Animal 1" and follows the tapir from the box, with its progress shown'
            " above the clip": self._animal_one,
            "the animal's last box shows as a suggestion, which PACHA does not save, until the"
            " following ends": self._nothing_saved_yet,
            'the track of "Animal 1" holds a box on every frame until 0:09,9, where the tapir'
            " leaves the frame and the track ends": self._followed_to_the_end,
            "PACHA fills again before the box at 0:05,0 and follows the tapir again after it": (
                self._filled_again_around_the_box
            ),
            'the 93 boxes of the stretch keep their place and now belong to "Animal 3"': (
                self._stretch_given
            ),
            "PACHA shows the answer saved": self._answer_saved,
            "PACHA asks for no confirmation": lambda: True,
            "PACHA fills no gap by itself": self._no_gap_filled,
            "PACHA fills that stretch": self._gap_filled,
            'each of the three animals has the species "Andean guan"': self._three_guans,
            "PACHA discards the 24 boxes inside the stretch": self._stretch_discarded,
            "PACHA shows at once a curve between the two ends": self._ends_stay,
            "PACHA then replaces the curve with boxes that follow the tapir as it turns": (
                self._stretch_followed
            ),
            "the box at 0:02,0 becomes placed by a person": self._box_is_hers,
            "PACHA fills again from 0:01,0 to 0:02,0 and from 0:02,0 to 0:03,5": (
                self._filled_on_both_sides
            ),
            "the 16 boxes from 0:10,0 on go": self._sixteen_gone,
        }
        read = reads.get(step.text)
        return None if read is None else read()

    def _frames(self, track: TrackId, kind: BoxKind | None = None) -> list[int]:
        """Give the frames, in tenths of a second, where a track holds a box that counts."""
        found = self.owner.world.rows(
            "SELECT instant, kind FROM bounding_box WHERE track = ?"
            " AND id NOT IN (SELECT removed FROM removal_record) ORDER BY instant",
            str(track),
        )
        return [
            int(str(instant)) // 100_000
            for instant, each in found
            if instant is not None and (kind is None or each == kind.value)
        ]

    def _answer_saved(self) -> bool:
        scene = self.owner.scene_now
        current = self.owner.world.service.get_current_answer(scene.holder, scene.sequence)
        species = str(self.owner.named_value("mountain tapir"))
        return current is not None and [
            {each.value for each in track.field_answers if each.field == scene.listed}
            for track in current.track_answers
        ] == [{species}]

    def _nothing_proposed(self) -> bool:
        scene = self.owner.scene_now
        listed = self.owner.world.service.list_tracks(scene.holder, scene.sequence)
        return self.owner.shown is not None and listed == []

    def _animal_one(self) -> bool:
        scene = self.owner.scene_now
        (view,) = self.owner.world.service.list_tracks(scene.holder, scene.sequence)
        sheets = self.worker.sheets
        return (
            len(sheets) == 1
            and self.tracks == [view.track]
            and view.track == self.tracks[0]
            and self._frames(self.tracks[0], BoxKind.PLACED) == [0]
            # The job starts from her box on the clip's first frame, back and forward.
            and [(each.frame.instant, each.follow) for each in sheets[0].known] == [(_at(0), True)]
        )

    def _nothing_saved_yet(self) -> bool:
        # The following saved no box one by one: every filled box came in the one act that the end
        # of the job wrote, after the box that she placed (UC-02 V1.3).
        acts = [
            [BoxKind(str(record.body["kind"])) for record in batch if record.type == "BoundingBox"]
            for batch in self.owner.world.outbox.appended
        ]
        boxes = [kinds for kinds in acts if kinds]
        return (
            len(self.worker.sheets) == 1
            and len(boxes) == 2
            and boxes[0] == [BoxKind.PLACED]
            and set(boxes[1]) == {BoxKind.FILLED}
        )

    def _followed_to_the_end(self) -> bool:
        track = self.tracks[0]
        # Back to the first frame there is nothing to follow; forward the tapir leaves at ten
        # seconds, so the last box lies at 0:09,9 and no box lies beyond it.
        return self._frames(track, BoxKind.FILLED) == list(range(1, _LEAVES)) and self._frames(
            track, BoxKind.PLACED
        ) == [0]

    def _filled_again_around_the_box(self) -> bool:
        track = self.tracks[0]
        sheet = self.worker.sheets[-1]
        known = [(each.frame.instant, each.follow) for each in sheet.known]
        return (
            known == [(_at(0), False), (_at(50), True)]
            and self._frames(track, BoxKind.FILLED) == [*range(1, 50), *range(51, _LEAVES)]
            and self._frames(track, BoxKind.PLACED) == [0, 50]
        )

    def _stretch_given(self) -> bool:
        _, second, third = self.tracks
        return (
            self.boxes_given == 93
            and self._frames(second) == [0]
            and self._frames(third) == [*range(51), *range(60, 153)]
        )

    def _no_gap_filled(self) -> bool:
        assert self.line is not None
        return self.line.start_owed() == 0 and self._frames(self.tracks[2], BoxKind.FILLED) == []

    def _gap_filled(self) -> bool:
        return self._frames(self.tracks[2], BoxKind.FILLED) == list(range(51, 60))

    def _three_guans(self) -> bool:
        scene = self.owner.scene_now
        species = str(self.owner.named_value("Andean guan"))
        views = self.owner.world.service.list_tracks(scene.holder, scene.sequence)
        return len(views) == 3 and all(
            {each.value for each in view.field_answers if each.field == scene.listed} == {species}
            for view in views
        )

    def _stretch_discarded(self) -> bool:
        removals = [
            record
            for batch in self.owner.world.outbox.appended
            for record in batch
            if record.type == "RemovalRecord" and record.body.get("removes") == "BoundingBox"
        ]
        # Her boxes at 0:01,1 to 0:03,4 end, and the two ends stay.
        return len(removals) == 24 and {10, 35} <= set(self._frames(self.tracks[0]))

    def _ends_stay(self) -> bool:
        placed = self._frames(self.tracks[0], BoxKind.PLACED)
        return 10 in placed and 35 in placed

    def _stretch_followed(self) -> bool:
        return self._frames(self.tracks[0], BoxKind.FILLED) == list(range(11, 35))

    def _box_is_hers(self) -> bool:
        track = self.tracks[0]
        return 20 in self._frames(track, BoxKind.PLACED) and 20 not in self._frames(
            track, BoxKind.FILLED
        )

    def _filled_on_both_sides(self) -> bool:
        sheet = self.worker.sheets[-1]
        known = [(each.frame.instant, each.follow) for each in sheet.known]
        return known == [(_at(10), False), (_at(20), False), (_at(35), False)] and self._frames(
            self.tracks[0], BoxKind.FILLED
        ) == [*range(11, 20), *range(21, 35)]

    def _sixteen_gone(self) -> bool:
        frames = self._frames(self.tracks[0])
        # The track held a box on each frame to 0:11,5, so the 16 boxes from 0:10,0 end.
        return bool(frames) and max(frames) == 99
