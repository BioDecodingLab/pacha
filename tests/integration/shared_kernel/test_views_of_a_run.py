"""What a run reads of Media's and Annotation's real files before it joins boxes into animals."""

import datetime as dt
import uuid
from pathlib import Path

from pacha.shared_kernel.enumerations import TrackKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import FieldValueId, MediaId, SequenceId
from pacha.shared_kernel.views import BatchView, DeploymentView, FieldValueView, MediaView
from tests.support.module_files import ModuleFiles


def test_the_media_of_two_sequences_come_in_the_order_that_the_camera_took_them(
    module_files: ModuleFiles, tmp_path: Path
) -> None:
    first, second, other = (SequenceId(uuid.uuid4()) for _ in range(3))
    start = dt.datetime(2026, 5, 16, 14, 11, tzinfo=dt.UTC)
    taken: list[MediaId] = []
    # The file names run against the clock, as after a counter that began again.
    for sequence, minute, name in (
        (first, 0, "IMG_0009.JPG"),
        (first, 1, "IMG_0001.JPG"),
        (second, 2, "IMG_0002.JPG"),
        (second, 2, "IMG_0003.JPG"),
        (other, 3, "IMG_0004.JPG"),
    ):
        taken.append(MediaId(uuid.uuid4()))
        row = {
            "id": taken[-1],
            "sequence": sequence,
            "timestamp": start + dt.timedelta(minutes=minute),
            "file_name": name,
        }
        module_files.arrange(Module.MEDIA, "card_medium", row)
    media = module_files.owner_file(Module.MEDIA)
    unread = module_files.owner_file(Module.ANNOTATION)
    view = MediaView(media, BatchView(unread), DeploymentView(unread), local_store=tmp_path)

    assert view.camera_order([second, first]) == tuple(taken[:4])


def test_a_value_gives_the_kind_of_the_track_that_it_stands_for(module_files: ModuleFiles) -> None:
    terms = {FieldValueId(uuid.uuid4()): term for term in ("animal", "human", "vehicle", "blank")}
    for value, term in terms.items():
        module_files.arrange(Module.ANNOTATION, "field_value", {"id": value, "camtrap_term": term})

    kinds = FieldValueView(module_files.owner_file(Module.ANNOTATION)).kinds_among(set(terms))

    assert {terms[value]: kind for value, kind in kinds.items()} == {
        "animal": TrackKind.ANIMAL,
        "human": TrackKind.PERSON,
        "vehicle": TrackKind.VEHICLE,
    }
