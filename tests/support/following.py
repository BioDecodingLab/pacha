"""The records of boxes and photos that the filling model's tests arrange, and a fake model.

A test makes the records that Annotation writes, as a place_box or a fill_stretch of a person on
this computer would: they wait in the outbox, which the world's bus hands to the subscriber
(D-1056). The line under test reads the module's own rows and a store of invented media.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

import av
import numpy as np
import onnx
from av.video.stream import VideoStream
from onnx import TensorProto, helper, numpy_helper

from pacha.models.following import FollowingPorts, TrackFilling
from pacha.models.ports import RunnableModel
from pacha.models.worker_messages import RunSettings
from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.identifiers import MediaId, PersonId, SequenceId, TrackId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.bus import arrival
from tests.support.classification import KEY
from tests.support.models import ModelsWorld

if TYPE_CHECKING:
    from pydantic import JsonValue


class RecordMaker(Protocol):
    """A world that makes the records of a person, dated by its own clock."""

    def record(
        self, record_type: str, body: "dict[str, JsonValue]", *, author: PersonId = ...
    ) -> Record:
        """Make a record of the author's, or of the world's own person."""


ANNOTATOR: Final = PersonId(uuid.UUID("8c2d4f10-3b6a-4e87-9d15-a07b3c8e2f64"))
"""The annotator whose boxes the tests place."""

OTHER_ANNOTATOR: Final = PersonId(uuid.UUID("5e71a3c9-0d24-4b68-a1f7-96c2e8b04d13"))
"""Another annotator who answers on the same track."""

OTHER_ANSWER: Final = uuid.UUID("b83c5e07-4a19-4d62-9f10-c7d2a6e48b35")
"""The answer of the other annotator, which holds her boxes."""

ANSWER: Final = uuid.UUID("2f9a6d83-1c40-4b75-8e2d-7a5c0b9f3e18")
"""The answer of the annotator, which holds her boxes."""

ASSIGNMENT: Final = uuid.UUID("d41b7e92-5a3c-4f08-b6d9-0e82c1a47f35")
"""The assignment that judges her boxes."""

TRACK: Final = TrackId(uuid.UUID("a6e03c57-9d12-4b84-8f7a-35d1b0c92e46"))
"""The track of the animal that she follows."""

A_BOX: Final = (0.2, 0.3, 0.25, 0.2)
"""The rectangle of every box that a test places, as x, y, width and height."""


@dataclass
class FakeFilling:
    """Serves FillingModelPort with one invented file, with none, or with a folder that fails.

    Attributes:
        present: Whether this computer holds the filling model.
        error: What reading the folder raises, such as a damaged description, or None.
    """

    present: bool = True
    error: Exception | None = None

    def filling_model(self) -> RunnableModel | None:
        """Give the invented model, or None when the test leaves it out."""
        if self.error is not None:
            raise self.error
        if not self.present:
            return None
        return RunnableModel(
            weights=(Path("filling.onnx"),), settings=RunSettings(input_size=32), categories=()
        )


def line(world: ModelsWorld, *, filling: FakeFilling | None = None) -> TrackFilling:
    """Give the line of the filling model over a world's file, worker and store of media.

    Args:
        world: The world of the test.
        filling: The filling model's files; the invented model by default.

    Returns:
        The line.
    """
    return TrackFilling(
        world.own,
        FollowingPorts(
            outbox=world.outbox,
            clock=world.clock,
            key=lambda: KEY,
            worker=world.worker,
            filling=FakeFilling() if filling is None else filling,
            media_store=world.store,
        ),
    )


def land(world: ModelsWorld, *records: Record) -> None:
    """Land records that another computer made, as arrived and counted, one after another.

    Args:
        world: The world whose bus hands them on.
        *records: The records, in their order of arrival.
    """
    start = len(world.history.arrivals)
    world.history.land(*(arrival(r, start + n, Verdict.COUNTS) for n, r in enumerate(records)))
    world.outbox.bus.catch_up()


def box_record(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A box has these parts.
    world: RecordMaker,
    sequence: SequenceId,
    medium: MediaId,
    *,
    kind: BoxKind = BoxKind.PLACED,
    instant: dt.timedelta | None = None,
    box: tuple[float, float, float, float] = A_BOX,
    track: TrackId = TRACK,
    supersedes: Record | None = None,
    other_annotator: bool = False,
) -> Record:
    """Make the BoundingBox record that place_box, a move or the filling model writes.

    Args:
        world: The world whose clock dates the record.
        sequence: The sequence of the track.
        medium: The medium of the box's frame.
        kind: Who made the box.
        instant: How far into a clip the frame lies, or None for a photo.
        box: The rectangle.
        track: The track.
        supersedes: The version that a move to another animal replaces, if any.
        other_annotator: Whether the box belongs to the other annotator's answer on the track.

    Returns:
        The record, made but handed to no bus.
    """
    author, answer = (OTHER_ANNOTATOR, OTHER_ANSWER) if other_annotator else (ANNOTATOR, ANSWER)
    body: dict[str, JsonValue] = {
        "sequence": str(sequence),
        "track": str(track),
        "observation": str(answer),
        "author": str(author),
        "assignment": str(ASSIGNMENT),
        "medium": str(medium),
        "box": list(box),
        "kind": kind.value,
        "score": None if kind is BoxKind.PLACED else 0.9,
        "instant": None if instant is None else instant // dt.timedelta(microseconds=1),
        "moved_from": None,
    }
    record = world.record("BoundingBox", body, author=author)
    if supersedes is None:
        return record
    return record.model_copy(update={"superseded_record": supersedes.identifier})


def removal_record(world: ModelsWorld, removed: Record, *, removes: str = "BoundingBox") -> Record:
    """Make the RemovalRecord that delete_boxes or fill_stretch writes for one box.

    Args:
        world: The world whose clock dates the record.
        removed: The box's record.
        removes: The type of the removed record.

    Returns:
        The record, made but handed to no bus.
    """
    return world.record("RemovalRecord", {"removed": str(removed.identifier), "removes": removes})


def refill_record(
    world: ModelsWorld,
    sequence: SequenceId,
    ends: tuple[tuple[MediaId, int | None], tuple[MediaId, int | None]],
    *,
    track: TrackId = TRACK,
    author: PersonId = ANNOTATOR,
) -> Record:
    """Make the StretchRefill record that fill_stretch writes beside its removals.

    Args:
        world: The world whose clock dates the record.
        sequence: The sequence of the stretch's track.
        ends: The medium and the microseconds of the two frames that end the stretch.
        track: The track.
        author: The annotator who marks the stretch and signs the record.

    Returns:
        The record, made but handed to no bus.
    """
    first, last = ends
    body: dict[str, JsonValue] = {
        "sequence": str(sequence),
        "track": str(track),
        "first": {"medium": str(first[0]), "instant": first[1]},
        "last": {"medium": str(last[0]), "instant": last[1]},
    }
    return world.record("StretchRefill", body, author=author)


def photo_record(world: RecordMaker, *, file: str | None) -> Record:
    """Make the ReferencePhoto record of a photo that an expert gave, or of a later version.

    Args:
        world: The world whose clock dates the record.
        file: The file she gave, or None for a version after the first, which names no file.

    Returns:
        The record, made but handed to no bus.
    """
    body: dict[str, JsonValue] = {
        "photo": str(uuid.uuid4()),
        "individual": str(uuid.uuid4()),
        "act": str(uuid.uuid4()),
        "flank": "left",
        "best": False,
        "added_at": "2030-01-01T00:00:00+00:00",
        "medium": str(uuid.uuid4()),
        "file": file,
    }
    return world.record("ReferencePhoto", body)


def tiny_tracker(path: Path, input_size: int = 16) -> Path:
    """Write a tiny filling model in the form that the worker reads (W16 of the design page).

    The model ignores what a frame shows except its brightness. Its score is the frame's mean
    brightness, so a black frame is a frame where the animal left, and it moves the reference box
    sideways by the difference between the two frames' brightness, so a test predicts every box.

    Args:
        path: The file to write, inside the test's folder.
        input_size: The side of the model's square input.

    Returns:
        The path of the written file.
    """
    shape = [1, 3, input_size, input_size]
    nodes = [
        helper.make_node("ReduceMean", ["frame"], ["frame_mean"], axes=[1, 2, 3], keepdims=0),
        helper.make_node(
            "ReduceMean", ["reference"], ["reference_mean"], axes=[1, 2, 3], keepdims=0
        ),
        helper.make_node("Sub", ["frame_mean", "reference_mean"], ["delta"]),
        helper.make_node("Reshape", ["delta", "column"], ["delta_column"]),
        helper.make_node("Mul", ["delta_column", "sideways"], ["shift"]),
        helper.make_node("Add", ["box", "shift"], ["found"]),
        helper.make_node("Identity", ["frame_mean"], ["score"]),
    ]
    graph = helper.make_graph(
        nodes,
        "tiny_tracker",
        inputs=[
            helper.make_tensor_value_info("reference", TensorProto.FLOAT, shape),
            helper.make_tensor_value_info("box", TensorProto.FLOAT, [1, 4]),
            helper.make_tensor_value_info("frame", TensorProto.FLOAT, shape),
        ],
        outputs=[
            helper.make_tensor_value_info("found", TensorProto.FLOAT, [1, 4]),
            helper.make_tensor_value_info("score", TensorProto.FLOAT, [1]),
        ],
        initializer=[
            numpy_helper.from_array(np.array([1, 1], dtype=np.int64), "column"),
            numpy_helper.from_array(np.array([[1, 0, 0, 0]], dtype=np.float32), "sideways"),
        ],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 10
    onnx.checker.check_model(model)
    onnx.save(model, path)
    return path


def dimmed_clip(path: Path, bright: int, dark: int) -> Path:
    """Write an invented clip at ten frames a second: bright frames, then black ones.

    Args:
        path: The file to write, inside the test's folder.
        bright: How many frames of flat light grey come first.
        dark: How many black frames follow, where the animal has left.

    Returns:
        The path of the written file.
    """
    with av.open(str(path), "w", format="mp4") as output:
        stream = output.add_stream("mpeg4", rate=10)
        assert isinstance(stream, VideoStream)
        stream.width, stream.height, stream.pix_fmt = 64, 48, "yuv420p"
        for index in range(bright + dark):
            frame = av.VideoFrame(64, 48, "yuv420p")
            shade = 200 if index < bright else 16
            for plane, value in zip(frame.planes, (shade, 128, 128), strict=True):
                plane.update(bytes([value]) * plane.buffer_size)
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)
    return path
