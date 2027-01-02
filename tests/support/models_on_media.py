"""Models and datasets listening on a Media computer's bus, as PACHA's start wires them (D-1056)."""

import contextlib
from collections.abc import Iterator
from pathlib import Path

from pacha.models.classification import CardClassifications, ClassificationPorts
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ModelId
from tests.support.classification import DETECTOR, FakeModelFiles, add_current_detector
from tests.support.media_world import KEY, MediaWorld
from tests.support.run_fields import FakeRunFields
from tests.support.worker import FakeWorker


@contextlib.contextmanager
def models_on(
    world: MediaWorld,
    folder: Path,
    *,
    fields: FakeRunFields | None = None,
    extra_models: tuple[ModelId, ...] = (),
) -> Iterator[tuple[CardClassifications, FakeWorker, OwnFile]]:
    """Subscribe a computer's Models and datasets to its bus, with a current detector.

    Args:
        world: The computer whose Media writes the records.
        folder: The folder of the Models file, of the media store and of the runs' journals.
        fields: The fields whose models run; none but the detector's by default.
        extra_models: The other models whose files this computer holds.

    Yields:
        The line of runs, the worker that takes its job sheets and the module's own file.
    """
    store = folder / "store"
    folder.mkdir(parents=True, exist_ok=True)
    with open_own_file(folder) as own:
        world.outbox.bus.subscribe(ModelsSubscriber(own).subscriber)
        add_current_detector(own)
        worker = FakeWorker()
        ports = ClassificationPorts(
            outbox=world.outbox,
            clock=world.shell.clock,
            key=lambda: KEY,
            person_of=lambda _: None,
            work=world.shell.work,
            worker=worker,
            model_files=FakeModelFiles(
                dict.fromkeys((DETECTOR, *extra_models), folder / "model.onnx")
            ),
            media_store=store,
            left_out=lambda _sequences: frozenset(),
            camera_order=lambda _sequences: (),
            journals=folder / "journals",
            fields=fields or FakeRunFields(),
        )
        yield CardClassifications(own, ports), worker, own


def hold_copies(folder: Path, office: MediaWorld) -> None:
    """Write the copies of the office's import into the store that a computer's runs read.

    Args:
        folder: The folder of that computer's store.
        office: The computer that imported the card.
    """
    for path, content in office.store.copies.items():
        (folder / "store" / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / "store" / path).write_bytes(content)
