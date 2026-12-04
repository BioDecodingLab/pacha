"""The rows of the dataset versions follow from their records, on the real SQLite and record files.

A coordinator draws a line's first version, a practitioner begins and abandons an extension, then
saves it and deletes it. The records go into a real signed record file, and a second computer reads
the file's lines and applies them to a fresh file of its own; both files must then hold the same
rows, and the second computer must hold the same split (QA-4, S2 of D-1061, D-556).
"""

# pylint: disable=duplicate-code  # Every module writes its record file in the same steps.

from pathlib import Path

from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import DatasetVersionId
from pacha.shared_kernel.record_files import FirstLine, write_record_file
from pacha.shared_kernel.records import decode_record, encode_record
from pacha.shared_kernel.views import OwnerFile
from tests.support.bus import arrival
from tests.support.datasets import generate, scope
from tests.support.models import ORGANISATION, PRACTITIONER, ModelsWorld
from tests.support.records import signer_for_test


def _digest(folder: Path) -> str:
    return OwnerFile(own_file_path(folder, Module.MODELS)).digest()


def _held_back(world: ModelsWorld, version: DatasetVersionId) -> set[tuple[object, ...]]:
    """Read the stations that a version holds back."""
    return set(
        world.rows(
            'SELECT station FROM station_placement WHERE "group" = 1 AND dataset_version = ?',
            str(version),
        )
    )


def test_a_second_computer_rebuilds_the_same_versions_from_the_record_file(tmp_path: Path) -> None:
    signer = signer_for_test()
    with ModelsWorld.open(tmp_path / "author", accepting=True) as author:
        parent = generate(author, content=scope(16, categories=(1, 2)))
        author.service.begin_dataset_version(PRACTITIONER, parent, None)
        author.service.abandon_dataset_version(PRACTITIONER, parent, None)
        child = generate(author, line_name=None, parent_version=parent)
        author.service.delete_dataset_version(PRACTITIONER, child)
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
        held = _held_back(author, parent), _held_back(author, child)
        with ModelsWorld.open(tmp_path / "reader") as reader:
            reader.history.land(*(arrival(r, minute) for minute, r in enumerate(read_back)))
            reader.outbox.bus.catch_up()
            assert _digest(tmp_path / "reader") == _digest(tmp_path / "author")
            seen = _held_back(reader, parent), _held_back(reader, child)
            gone = reader.rows("SELECT version FROM version_removal WHERE counted")
    assert read_back == records
    assert [r.type for r in records] == [
        "LineOfVersions",
        "DatasetVersion",
        "BegunVersion",
        "BegunVersionRemoval",
        "DatasetVersion",
        "DatasetVersionRemoval",
    ]
    assert seen == held
    assert len(held[0]) == 4  # A fifth of 160 tracks, in whole stations of ten.
    assert held[1] == held[0]  # The child keeps the older version's test stations (D-630).
    assert gone == [(str(child),)]
