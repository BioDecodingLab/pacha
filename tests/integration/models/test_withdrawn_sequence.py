"""A sequence withdrawn from annotation gets no run, through the bus and the real SQLite files.

The office imports a card of three invented photos: IMG_0001 and IMG_0002, ten seconds apart,
form one sequence, and IMG_0003, a minute later, forms another (D-260). A synchronise brings the
records to the laptop of a second coordinator. On the laptop, IMG_0001 turns unreadable, and she
marks it lost and withdraws its sequence (UC-14 E13.2; D-302). On each computer, Models and
datasets listens on the same bus as Media, as PACHA's start wires them (D-1056).
"""

import contextlib
import uuid
from collections.abc import Iterator
from pathlib import Path

from pacha.media import records, restore_rows
from pacha.models.classification import CardClassifications, ClassificationPorts
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file
from pacha.shared_kernel.enumerations import FileState, LostMediumSequenceDecision
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import MediaId
from tests.support.classification import DETECTOR, FakeModelFiles, add_current_detector
from tests.support.media_exchange import TwoComputers
from tests.support.media_world import FIRST_PHOTO, KEY, MediaWorld, burst
from tests.support.worker import FakeWorker

_CARD = "/cards/RIV07_R2"


@contextlib.contextmanager
def _models_on(world: MediaWorld, folder: Path) -> Iterator[tuple[CardClassifications, FakeWorker]]:
    """Subscribe a computer's Models and datasets to its bus, with a current detector."""
    store = folder / "store"
    with open_own_file(folder) as own:
        world.outbox.bus.subscribe(ModelsSubscriber(own).subscriber)
        add_current_detector(own)
        worker = FakeWorker()
        ports = ClassificationPorts(
            outbox=world.outbox,
            clock=world.shell.clock,
            key=KEY,
            work=world.shell.work,
            worker=worker,
            model_files=FakeModelFiles({DETECTOR: folder / "detector.onnx"}),
            media_store=store,
            journals=folder / "journals",
        )
        yield CardClassifications(own, ports), worker


def _hold_copies(folder: Path, office: MediaWorld) -> None:
    """Write the copies of the office's import into the store that a computer's runs read.

    On the laptop, the copies stand for those of a card that both computers imported (UC-14
    E16), so only the withdrawal keeps the run away.
    """
    for path, content in office.store.copies.items():
        (folder / "store" / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / "store" / path).write_bytes(content)


def _medium(world: MediaWorld, file_name: str) -> MediaId:
    rows = {row.file_name: row.id for row in world.card_media()}
    return MediaId(uuid.UUID(rows[file_name]))


def _withdraw_on(laptop: MediaWorld, file_name: str) -> None:
    """Make a photo unreadable as a check on the laptop would, then mark it lost and withdraw."""
    medium = _medium(laptop, file_name)
    with laptop.own.bound():
        found = restore_rows.find_medium(medium)
    assert found is not None, f"{file_name} has no medium"
    changes = {
        "file_state": FileState.UNREADABLE.value,
        "file_state_reason": "no se abre",
        "file_state_since": str(to_column(laptop.shell.clock.now())),
    }
    writer = records.RecordWriter(laptop.outbox, laptop.shell.clock, KEY)
    writer.append_bodies(laptop.coordinator, ("CardMedium", records.medium_body(*found, changes)))
    laptop.shell.later()
    laptop.service.mark_medium_lost(
        laptop.coordinator,
        medium,
        "tarjeta formateada",
        LostMediumSequenceDecision.WITHDRAW_FROM_ANNOTATION,
    )


def _sequence_of(world: MediaWorld, file_name: str) -> str:
    rows = {row.file_name: row.sequence for row in world.card_media()}
    return str(rows[file_name])


def test_a_coordinator_who_withdraws_another_computers_sequence_starts_no_run(
    tmp_path: Path,
) -> None:
    with (
        TwoComputers.open(tmp_path) as computers,
        contextlib.ExitStack() as stack,
    ):
        computers.add_card(_CARD, burst(FIRST_PHOTO, [10, 60]))
        computers.office.import_card(_CARD)
        laptop, worker = stack.enter_context(_models_on(computers.laptop, tmp_path / "laptop"))
        _hold_copies(tmp_path / "laptop", computers.office)
        computers.synchronise(computers.office)

        _withdraw_on(computers.laptop, "IMG_0001.JPG")
        started = laptop.start_owed()

        withdrawn = [row for row in computers.laptop.sequences() if row.withdrawn]
        assert [str(row.id) for row in withdrawn] == [
            _sequence_of(computers.laptop, "IMG_0001.JPG")
        ]
        assert not started
        assert not worker.submitted


def test_an_owed_sequence_that_another_computer_withdraws_leaves_the_run_of_its_card(
    tmp_path: Path,
) -> None:
    with (
        TwoComputers.open(tmp_path) as computers,
        contextlib.ExitStack() as stack,
    ):
        computers.add_card(_CARD, burst(FIRST_PHOTO, [10, 60]))
        office, worker = stack.enter_context(_models_on(computers.office, tmp_path / "office"))
        computers.office.import_card(_CARD)
        _hold_copies(tmp_path / "office", computers.office)
        computers.synchronise(computers.office)
        _withdraw_on(computers.laptop, "IMG_0001.JPG")

        computers.synchronise(computers.laptop)
        started = office.start_owed()

        (sheet,) = worker.submitted
        assert len(started) == 1
        assert [path.name for path in sheet.media_paths] == ["IMG_0003.JPG"]
