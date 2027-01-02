"""A world for the tests of the run after an import: the models' file, the bus and their fakes.

The repository holds no model weights (C23 of D-1066), so a test arranges a current detector
with ``add_current_detector`` and serves its files from ``FakeModelFiles``. The commands that
register and choose models belong to later tasks, so the rows go straight into the file.
"""

import contextlib
import dataclasses
import uuid
from collections.abc import Iterator, Sequence
from pathlib import Path, PurePosixPath
from typing import Final, Protocol

from pydantic import JsonValue

from pacha.desktop_shell.domain import BackgroundTask
from pacha.desktop_shell.store import all_tasks
from pacha.models.classification import CardClassifications, ClassificationPorts
from pacha.models.ports import RunnableModel, WorkerPort
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file
from pacha.models.worker_messages import RunSettings
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    CardId,
    ComputerKeyId,
    FieldValueId,
    MediaId,
    ModelId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, make_record
from tests.support.bus import History, Waiting, arrival
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.media_world import FakeOutbox
from tests.support.run_fields import FakeRunFields
from tests.support.worker import FakeWorker

KEY: Final = ComputerKeyId("c" * 64)
"""This computer's key in the tests."""

OTHER_KEY: Final = ComputerKeyId("d" * 64)
"""Another computer's key, whose records arrive here."""

DETECTOR: Final = ModelId(uuid.UUID("3d1c9a40-5b7e-4f21-8c63-0a9e4b2d7f15"))
"""The invented current detector."""

OBSERVATION_TYPE: Final = ObservationFieldId(uuid.UUID("7a2f4c81-9e3b-4d65-a017-c5b8e2d4f930"))
"""The invented field that the detector serves, the type of observation."""

ANIMAL: Final = FieldValueId(uuid.UUID("b4e81f27-6c3a-4a9d-8e52-1f07d9c3a6b4"))
"""The invented value «animal» of the type of observation."""

CATEGORIES: Final = ("animal", "person")
"""The invented detector's categories, in its output's order; only «animal» has a value."""


@dataclasses.dataclass
class FakeModelFiles:
    """Serves ModelFilesPort with one weights file per model, as a test arranges it.

    Attributes:
        weights: The weights file of each model.
        categories: The categories that every model gives.
        input_size: The input size of every model.
        damaged: The models whose description on this computer cannot be read.
    """

    weights: dict[ModelId, Path] = dataclasses.field(default_factory=dict)
    categories: tuple[str, ...] = CATEGORIES
    input_size: int = 32
    damaged: set[ModelId] = dataclasses.field(default_factory=set)

    def runnable(self, model: ModelId) -> RunnableModel:
        """Give the model's weights, with the fake's settings and categories.

        Raises:
            FileNotFoundError: When the test arranged no weights, as before they arrive.
            ValueError: When the test damaged the model's description.
        """
        if model in self.damaged:
            message = f"the description of model {model} is damaged"
            raise ValueError(message)
        if model not in self.weights:
            message = f"this computer holds no weights file of model {model}"
            raise FileNotFoundError(message)
        return RunnableModel(
            weights=(self.weights[model],),
            settings=RunSettings(input_size=self.input_size),
            categories=self.categories,
        )


def add_current_detector(
    own: OwnFile,
    *,
    threshold: float | None = 0.2,
    untested: bool = False,
    model: ModelId = DETECTOR,
    person: FieldValueId | None = None,
) -> None:
    """Make a model the current detector of the type of observation, as UC-26 would.

    Args:
        own: The models' own file.
        threshold: The detector's detection threshold (D-965).
        untested: Whether the model is still marked «sin probar» (D-851).
        model: The model.
        person: The value that the detector's category of a person maps to, or None for none.
    """
    organisation = OrganisationId(uuid.UUID("5c0e8a3b-2f71-4d96-b4a8-e13f6d9c0b27"))
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO model (id, name, version, local_use_only, imported_public,"
            " weights_retired, untested, state, jobs, mapped_value, stations_may_have_seen,"
            " organisation) VALUES (?, 'Detector de prueba', '1', 0, 1, 0, ?, 'Accepted', ?,"
            " ?, '[]', ?)",
            (
                str(model),
                int(untested),
                to_column(frozenset({OBSERVATION_TYPE})),
                to_column({"animal": ANIMAL} | ({} if person is None else {"person": person})),
                str(organisation),
            ),
        )
        connection.execute(
            "INSERT INTO detector (id, detection_threshold) VALUES (?, ?)", (str(model), threshold)
        )
        connection.execute(
            "INSERT INTO job_setting (id, job, current_model) VALUES (?, ?, ?)",
            (str(uuid.uuid4()), str(OBSERVATION_TYPE), str(model)),
        )


@dataclasses.dataclass
class ImportedCard:
    """The records of an invented card's import: its sequences and their media.

    Attributes:
        card: The card.
        sequences: The card's sequences, in the order the camera took them.
        media: The media of each sequence, by sequence.
        records: The Sequence and CardMedium records, in the order of the import.
    """

    card: CardId
    sequences: list[SequenceId]
    media: dict[SequenceId, list[MediaId]]
    records: list[Record]


class CardMaker(Protocol):
    """A world that makes records and keeps a store of media copies, as the cards' import needs.

    Attributes:
        store: Media's local store, which holds the copies.
    """

    store: Path

    def record(
        self, record_type: str, body: dict[str, JsonValue], *, key: ComputerKeyId = KEY
    ) -> Record:
        """Make a record of the world's coordinator, dated by the world's clock."""


def card_records(
    world: CardMaker,
    sizes: list[int],
    *,
    key: ComputerKeyId = KEY,
    sequences: Sequence[SequenceId] = (),
) -> ImportedCard:
    """Make the records of a card's import and write each medium's copy into the store.

    Args:
        world: The world whose clock dates the records and whose store holds the copies.
        sizes: The number of media of each sequence.
        key: The key of the computer that made the records.
        sequences: The identifiers of the sequences, one for each size, for a test whose other
            module already knows them; new ones when empty.

    Returns:
        The card with its records, made but handed to no bus.
    """
    card = CardId(uuid.uuid4())
    imported = ImportedCard(card, [], {}, [])
    for position, size in enumerate(sizes):
        sequence = sequences[position] if sequences else SequenceId(uuid.uuid4())
        imported.sequences.append(sequence)
        imported.records.append(world.record("Sequence", {"id": str(sequence)}, key=key))
        imported.media[sequence] = []
        for _ in range(size):
            medium = MediaId(uuid.uuid4())
            path = PurePosixPath(str(card), f"IMG_{len(imported.records):04d}.JPG")
            (world.store / path).parent.mkdir(parents=True, exist_ok=True)
            (world.store / path).write_bytes(b"invented photo")
            imported.media[sequence].append(medium)
            body: dict[str, JsonValue] = {
                "id": str(medium),
                "card": str(card),
                "sequence": str(sequence),
                "store_path": path.as_posix(),
                "file_name": path.name,
                "fingerprint": str(medium).replace("-", "") * 2,
            }
            imported.records.append(world.record("CardMedium", body, key=key))
    return imported


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per part that a test reaches.
class ModelsWorld:
    """The models' file with its subscriber on a bus, the shell, the worker and the store.

    Attributes:
        folder: The test's data folder.
        own: The models' own file.
        history: The records that arrived on this computer.
        outbox: The outbox, whose append hands the records to the bus.
        shell: The Desktop shell, whose list shows the runs.
        worker: The worker, the fake unless the test gives the real one.
        fake_worker: The fake worker, which keeps every job sheet and stop it receives.
        files: The fake files of each stored model.
        store: Media's local store, which holds the copies.
        classifications: The run after an import, under test.
        author: The coordinator who imports the cards.
        run_fields: What a run reads of the observation fields and their values.
        camera: The media in the order that their camera took them; empty for that of the paths.
    """

    folder: Path
    own: OwnFile
    history: History
    outbox: FakeOutbox
    shell: ShellSetup
    worker: WorkerPort
    fake_worker: FakeWorker
    files: FakeModelFiles
    store: Path
    classifications: CardClassifications
    author: PersonId
    run_fields: FakeRunFields
    camera: list[MediaId]

    @classmethod
    @contextlib.contextmanager
    def open(  # pylint: disable=too-many-locals  # One local for each part of the world.
        cls, folder: Path, worker: WorkerPort | None = None
    ) -> Iterator["ModelsWorld"]:
        """Open a fresh world in a folder, and close its files at the end.

        Args:
            folder: A folder of the test's own.
            worker: The worker; a FakeWorker by default.

        Yields:
            The world.
        """
        for name in ("models", "shell", "store"):
            (folder / name).mkdir(parents=True, exist_ok=True)
        with open_own_file(folder / "models") as own, shell_in(folder / "shell") as shell:
            history = History()
            waiting = Waiting(history)
            bus = RecordBus(history, waiting)
            bus.subscribe(ModelsSubscriber(own).subscriber)
            outbox = FakeOutbox(waiting, bus)
            files = FakeModelFiles({DETECTOR: folder / "detector.onnx"})
            fake = FakeWorker()
            used = fake if worker is None else worker
            run_fields = FakeRunFields(animals={ANIMAL})
            camera: list[MediaId] = []
            ports = ClassificationPorts(
                outbox=outbox,
                clock=shell.clock,
                key=lambda: KEY,
                person_of={KEY: shell.member}.get,
                work=shell.work,
                worker=used,
                model_files=files,
                media_store=folder / "store",
                left_out=lambda _sequences: frozenset(),
                camera_order=lambda _sequences: tuple(camera),
                journals=folder / "journals",
                fields=run_fields,
            )
            yield cls(
                folder,
                own,
                history,
                outbox,
                shell,
                used,
                fake,
                files,
                folder / "store",
                CardClassifications(own, ports),
                shell.member,
                run_fields,
                camera,
            )

    @contextlib.contextmanager
    def replaced_file(self) -> Iterator[tuple[OwnFile, CardClassifications, FakeWorker]]:
        """Open a fresh models' file over the same records, as an update that replaces it does.

        An update that changes the module's tables replaces its file, and the subscriber
        replays every record into the new one (S2 of D-1061).

        Yields:
            The fresh file after the subscriber caught up, a run after an import over it, and
            the fake worker of that run.
        """
        folder = self.folder / "replaced"
        folder.mkdir()
        with open_own_file(folder) as own:
            bus = RecordBus(self.history, self.outbox.waiting)
            bus.subscribe(ModelsSubscriber(own).subscriber)
            bus.catch_up()
            fake = FakeWorker()
            ports = ClassificationPorts(
                outbox=FakeOutbox(self.outbox.waiting, bus),
                clock=self.shell.clock,
                key=lambda: KEY,
                person_of={KEY: self.author}.get,
                work=self.shell.work,
                worker=fake,
                model_files=self.files,
                media_store=self.store,
                left_out=lambda _sequences: frozenset(),
                camera_order=lambda _sequences: tuple(self.camera),
                journals=self.folder / "journals",
                fields=self.run_fields,
            )
            yield own, CardClassifications(own, ports), fake

    def record(
        self, record_type: str, body: dict[str, JsonValue], *, key: ComputerKeyId = KEY
    ) -> Record:
        """Make a record of the world's coordinator, dated by the world's clock.

        Args:
            record_type: The record's type.
            body: Its body, in JSON form.
            key: The key of the computer that made it.

        Returns:
            The record, handed to no bus.
        """
        self.shell.elapse(0.001)
        return make_record(
            self.shell.clock,
            record_type=record_type,
            version=1,
            author=self.author,
            key=key,
            body=body,
        )

    def import_here(self, sizes: list[int]) -> ImportedCard:
        """Hand the records of a card that this computer imports to the bus, as one act.

        Args:
            sizes: The number of media of each sequence.

        Returns:
            The card.
        """
        imported = card_records(self, sizes)
        self.outbox.append(*imported.records)
        return imported

    def land(self, records: list[Record], minute: int) -> None:
        """Make records arrive, as a synchronise does, and let the subscriber catch up.

        Args:
            records: The records, which no longer wait.
            minute: The minute of their notary stamp.
        """
        self.history.land(*(arrival(record, minute) for record in records))
        self.outbox.bus.catch_up()

    def made(self, record_type: str) -> list[Record]:
        """Give the records of a type that this computer made, in order."""
        return [record for record in self.outbox.waiting.made if record.type == record_type]

    def tasks(self) -> list[BackgroundTask]:
        """Give the shell's list of background work."""
        return all_tasks(self.shell.own.connection)

    def runs(self) -> list[tuple[object, ...]]:
        """Give the rows of the models' runs, by identifier."""
        return self.own.connection.execute(
            "SELECT id, state, stop_reason, media_not_read, cards, covered_sequences, started_by"
            " FROM inference_run ORDER BY id"
        ).fetchall()
