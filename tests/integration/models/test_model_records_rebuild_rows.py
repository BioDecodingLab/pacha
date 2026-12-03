"""The rows of Models and datasets follow from its records, on the real SQLite file and record file.

The records of an import, a change of mapping, a deletion of weights and the removal of a file go
into a real signed record file. A second computer reads the file's lines and applies them to a
fresh file of its own; both files must then hold the same rows (QA-4, S2 of D-1061).
"""

# pylint: disable=duplicate-code  # Every module writes its record file in the same steps.

from pathlib import Path

from pacha.shared_kernel.dtos import CategoryMapping
from pacha.shared_kernel.enumerations import ModelState
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.record_files import FirstLine, write_record_file
from pacha.shared_kernel.records import decode_record, encode_record
from pacha.shared_kernel.views import OwnerFile
from tests.support.bus import arrival
from tests.support.models import EXPERT, ORGANISATION, PERSON, PRACTITIONER, ModelsWorld
from tests.support.records import signer_for_test


def _digest(folder: Path) -> str:
    return OwnerFile(own_file_path(folder, Module.MODELS)).digest()


def test_a_second_computer_rebuilds_the_same_models_from_the_record_file(tmp_path: Path) -> None:
    signer = signer_for_test()
    change = {CategoryMapping(model_category="vehicle", mapped_value=PERSON)}
    with ModelsWorld.open(tmp_path / "author") as author:
        detector = author.detector()
        author.classifier(author.detector("MegaDetector large", size="MDV6-mit-yolov9-e"))
        author.service.update_category_mappings(PRACTITIONER, detector, change)
        author.arrive()
        # A model is Superseded only through an act of another task (UC-26), so the test sets
        # the state on both computers alike.
        author.set_state(detector, ModelState.SUPERSEDED)
        author.service.delete_model_weights(EXPERT, detector)
        author.arrive()
        author.service.delete_retired_weight_files(PRACTITIONER)
        author.arrive()
        records = list(author.outbox.waiting.made)
        first = FirstLine(
            format=1,
            organisation=ORGANISATION,
            folder="shared",
            key=signer.key,
            number=1,
            previous=None,
        )
        written = write_record_file(first, [encode_record(r) for r in records], signer)
        lines = written.content.split(b"\n")[1 : 1 + len(records)]
        read_back = [decode_record(line) for line in lines]
        with ModelsWorld.open(tmp_path / "reader") as reader:
            arrivals = [arrival(r, minute) for minute, r in enumerate(read_back)]
            reader.history.land(*arrivals[:3])
            reader.outbox.bus.catch_up()
            reader.set_state(detector, ModelState.SUPERSEDED)
            reader.history.land(*arrivals[3:])
            reader.outbox.bus.catch_up()
            assert _digest(tmp_path / "reader") == _digest(tmp_path / "author")
            gone = reader.rows("SELECT model, space_freed FROM file_deleted_for_good")
    assert read_back == records
    assert [r.type for r in records] == [
        "Model",
        "Model",
        "Model",
        "Model",
        "WeightsDeletion",
        "FileDeletedForGood",
    ]
    assert gone == [(str(detector), 280_000_000)]
