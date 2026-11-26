"""Models and datasets in a folder of its own, with fakes for everything outside its file.

The world wires the real service, the real subscriber and the kernel's bus over the module's real
SQLite file. Its outbox fake keeps each record and hands it to the bus at once, as PACHA's start
wires the real outbox, so a command's rows appear only when the subscriber applies its records
(D-1050, D-1056). A test makes the records arrive with ``arrive``, as the exchange does once the
cloud store accepts them (D-370). The contract bindings and the tests of the module arrange their
states here.
"""

# pylint: disable=duplicate-code  # Every module's world wires its bus and outbox alike.

import contextlib
import dataclasses
import datetime as dt
import hashlib
import uuid
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Final

from pacha.models.ports import ModelsPorts
from pacha.models.service import Models
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import (
    CategoryMapping,
    DeclaredTraining,
    DownloadOutcome,
    ModelImportDeclaration,
    ModelToImport,
)
from pacha.shared_kernel.enumerations import ModelKind, ModelState, TrainingAnswer
from pacha.shared_kernel.files import Module, OwnFile, own_file_path
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    DetectorId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
)
from pacha.shared_kernel.records import Record, Verdict, encode_record
from pacha.shared_kernel.views import OwnerFile
from tests.support.bus import History, Waiting, arrival
from tests.support.clock import FakeClock

KEY: Final = ComputerKeyId("b" * 64)
PRACTITIONER: Final = PersonId(uuid.UUID(int=31))
EXPERT: Final = PersonId(uuid.UUID(int=32))
ORGANISATION: Final = OrganisationId(uuid.UUID(int=37))
OBSERVATION_TYPE: Final = ObservationFieldId(uuid.UUID(int=41))
SPECIES: Final = ObservationFieldId(uuid.UUID(int=42))
ANIMAL: Final = FieldValueId(uuid.UUID(int=51))
PERSON: Final = FieldValueId(uuid.UUID(int=52))
VEHICLE: Final = FieldValueId(uuid.UUID(int=53))
NO_SPECIES: Final = FieldValueId(uuid.UUID(int=54))
DETECTOR_CATEGORIES: Final = ("animal", "person", "vehicle")
DETECTOR_MAPPING: Final = frozenset(
    {
        CategoryMapping(model_category="animal", mapped_value=ANIMAL),
        CategoryMapping(model_category="person", mapped_value=PERSON),
        CategoryMapping(model_category="vehicle", mapped_value=VEHICLE),
    }
)
NOT_LEARNED: Final = DeclaredTraining(
    training_answer=TrainingAnswer.DID_NOT_LEARN, dataset_version=None, stations=frozenset()
)
MB: Final = 1.0
"""The unit of the fake sizes and rooms: one megabyte."""


@dataclasses.dataclass
class FakeOutbox:
    """Keeps each act's records, hands them to the bus, and moves the trusted clock on.

    Attributes:
        waiting: The records made on this computer, which the bus reads as waiting.
        bus: The bus that hands the records to the subscriber.
        clock: The trusted clock, which moves a second after each act, so two acts of a test
            never share a millisecond (D-371).
        accepting: Whether the cloud store accepts each act at once, so its records arrive and
            count before the command returns.
    """

    waiting: Waiting
    bus: RecordBus
    clock: FakeClock
    accepting: bool = False

    def append(self, *records: Record) -> None:
        """Keep the records and hand them to the subscriber, and land them when accepting.

        Args:
            *records: The records of one act.
        """
        self.waiting.made.extend(records)
        self.bus.hand_on_waiting(records)
        if self.accepting:
            history = self.waiting.history
            start = len(history.arrivals)
            history.land(*(arrival(r, start + n) for n, r in enumerate(records)))
            self.bus.catch_up()
        self.clock.advance(dt.timedelta(seconds=1))


@dataclasses.dataclass(frozen=True)
class FakeOrganisations:
    """The one organisation of the folder."""

    def current(self) -> OrganisationId:
        """Give the organisation.

        Returns:
            Its identifier.
        """
        return ORGANISATION


@dataclasses.dataclass
class FakeSource:
    """A model source that knows the categories and the size of each model by its name.

    Attributes:
        categories: The categories of each model's file, by model name.
        sizes: The size of each model's weights in megabytes, by model name.
        broken: The names of the models whose file PACHA cannot run.
        stored: The models whose weights the source stored, in order.
    """

    categories: dict[str, tuple[str, ...]] = dataclasses.field(default_factory=dict)
    sizes: dict[str, float] = dataclasses.field(default_factory=dict)
    broken: set[str] = dataclasses.field(default_factory=set)
    stored: list[ModelToImport] = dataclasses.field(default_factory=list)

    def check_runnable(self, model_to_import: ModelToImport) -> bool:
        """Tell whether the test marked the model's file broken."""
        return model_to_import.model_name not in self.broken

    def weights_size(self, model_to_import: ModelToImport) -> float:
        """Give the size that the test set, 280 MB by default."""
        return self.sizes.get(model_to_import.model_name, 280 * MB)

    def store_weights(self, model_to_import: ModelToImport) -> None:
        """Note that the weights were stored."""
        self.stored.append(model_to_import)

    def last_download(self, model_to_import: ModelToImport) -> DownloadOutcome:
        """No test of this world reads a download's outcome."""
        raise NotImplementedError(model_to_import)

    def categories_of(self, model_to_import: ModelToImport) -> list[str]:
        """Give the categories that the test set, those of a detector by default."""
        return list(self.categories.get(model_to_import.model_name, DETECTOR_CATEGORIES))


@dataclasses.dataclass
class FakeCloud:
    """A cloud store that removes files for good and remembers which.

    Attributes:
        files: The models whose weights file the store holds.
        deleters: The people whose account may delete a weights file.
        removed: The models whose file the store removed, in order.
    """

    files: set[ModelId] = dataclasses.field(default_factory=set)
    deleters: set[PersonId] = dataclasses.field(default_factory=lambda: {PRACTITIONER})
    removed: list[ModelId] = dataclasses.field(default_factory=list)

    def remove_file(self, model: ModelId) -> None:
        """Remove the model's file for good."""
        self.files.discard(model)
        self.removed.append(model)

    def file_exists(self, m: ModelId) -> bool:
        """Tell whether the store holds the model's file."""
        return m in self.files

    def may_delete(self, member: PersonId) -> bool:
        """Tell whether the test let the person's account delete files."""
        return member in self.deleters


@dataclasses.dataclass
class FakeRoom:
    """The free room of the local store, in megabytes.

    Attributes:
        free: The room left.
    """

    free: float = 4_000 * MB

    def free_room(self) -> float:
        """Give the room that the test set."""
        return self.free


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per fake that a test arranges.
class ModelsWorld:
    """Models and datasets in one test: its file, its service and its fakes.

    Attributes:
        folder: The data folder of the test.
        own: The module's own file.
        service: The service under test.
        outbox: The outbox fake, which holds every record made.
        history: The arrived records.
        source: The model source.
        cloud: The cloud store and its views.
        room: The free room of the local store.
        clock: The trusted clock.
        people: The roles of each person, as Synchronisation and membership gives them.
    """

    folder: Path
    own: OwnFile
    service: Models
    outbox: FakeOutbox
    history: History
    source: FakeSource
    cloud: FakeCloud
    room: FakeRoom
    clock: FakeClock
    people: Mapping[PersonId, frozenset[str]]

    @classmethod
    @contextlib.contextmanager
    def open(cls, folder: Path, *, accepting: bool = False) -> Iterator["ModelsWorld"]:
        """Open a fresh world in a folder, and close its file at the end.

        Args:
            folder: A folder of the test's own.
            accepting: Whether the cloud store accepts each act at once.

        Yields:
            The world.
        """
        folder.mkdir(parents=True, exist_ok=True)
        with open_own_file(folder) as own:
            history = History()
            waiting = Waiting(history)
            bus = RecordBus(history, waiting)
            bus.subscribe(ModelsSubscriber(own).subscriber)
            clock = FakeClock()
            outbox = FakeOutbox(waiting, bus, clock, accepting)
            source, cloud, room = FakeSource(), FakeCloud(), FakeRoom()
            ports = ModelsPorts(
                outbox=outbox,
                clock=clock,
                key=KEY,
                organisations=FakeOrganisations(),
                source=source,
                cloud=cloud,
                room=room,
                cloud_files=cloud,
            )
            people = {
                PRACTITIONER: frozenset({"MLPractitioner"}),
                EXPERT: frozenset({"Expert"}),
            }
            service = Models(own, ports)
            yield cls(folder, own, service, outbox, history, source, cloud, room, clock, people)

    def holds_role(self, person: object, *roles: str) -> bool:
        """Tell whether a person exists and holds one of the roles (P1 of each command)."""
        return isinstance(person, uuid.UUID) and bool(
            self.people.get(PersonId(person), frozenset()) & set(roles)
        )

    def arrive(self, verdict: Verdict = Verdict.COUNTS) -> None:
        """Make every waiting record arrive, as the exchange does once the store judges it.

        Args:
            verdict: The verdict of the arrival check for each of them (D-370).
        """
        start = len(self.history.arrivals)
        waiting = self.outbox.waiting.records()
        self.history.land(*(arrival(r, start + n, verdict) for n, r in enumerate(waiting)))
        self.outbox.bus.catch_up()

    def snapshot(self) -> bytes:
        """Give a digest of the module's file, of the records made and of the cloud store."""
        digest = OwnerFile(own_file_path(self.folder, Module.MODELS)).digest()
        lines = b"\n".join(encode_record(record) for record in self.outbox.waiting.made)
        outside = repr((sorted(map(str, self.cloud.files)), self.cloud.removed, self.source.stored))
        return bytes.fromhex(digest) + hashlib.sha256(lines + outside.encode()).digest()

    def rows(self, query: str, *parameters: object) -> list[tuple[object, ...]]:
        """Run one read on the module's file.

        Args:
            query: The query.
            *parameters: Its parameters.

        Returns:
            The rows.
        """
        found: list[tuple[object, ...]] = self.own.connection.execute(query, parameters).fetchall()
        return found

    def column(self, model: ModelId, name: str) -> object:
        """Read one column of a model's row."""
        query = f"SELECT {name} FROM model WHERE id = ?"  # noqa: S608  # Tests name the column.
        (row,) = self.rows(query, str(model))
        return row[0]

    def write(self, table: str, **values: object) -> None:
        """Write a row that no merged operation writes yet, filling each other column.

        A required column takes an empty text, a zero or a false flag, so a test names only the
        columns its rule reads, such as a run's model and state.

        Args:
            table: The table.
            **values: The columns that the test sets.
        """
        filled = dict(values)
        for _, name, kind, required, _, _ in self.rows(f"PRAGMA table_info({table})"):
            if required and name not in filled:
                filled[str(name)] = {"TEXT": "", "INTEGER": 0, "REAL": 0.0}[str(kind)]
        names, marks = ", ".join(filled), ", ".join("?" * len(filled))
        statement = f"INSERT INTO {table} ({names}) VALUES ({marks})"  # noqa: S608  # Tests name it.
        with self.own.transaction() as connection:
            connection.execute(statement, tuple(filled.values()))

    def set_state(self, model: ModelId, state: ModelState) -> None:
        """Give a model a state that no merged operation gives yet, such as Rejected."""
        with self.own.transaction() as connection:
            connection.execute("UPDATE model SET state = ? WHERE id = ?", (state.value, str(model)))

    def import_model(self, declaration: ModelImportDeclaration) -> ModelId:
        """Import a model through the service and give its identifier."""
        before = {row[0] for row in self.rows("SELECT id FROM model")}
        self.service.import_external_model(PRACTITIONER, declaration, warning_confirmed=False)
        (new,) = [row[0] for row in self.rows("SELECT id FROM model") if row[0] not in before]
        model = ModelId(uuid.UUID(str(new)))
        # Synchronisation and membership moves the weights to the cloud store (task S15).
        self.cloud.files.add(model)
        return model

    def detector(self, name: str = "MegaDetector", size: str = "MDV6-mit-yolov9-c") -> ModelId:
        """Import a public detector under the MIT licence and give its identifier."""
        return self.import_model(declaration(name, size=size))

    def classifier(self, detector: ModelId, name: str = "SpeciesNet") -> ModelId:
        """Import a public classifier that reads a detector's boxes and give its identifier."""
        self.source.categories[name] = ("animal",)
        return self.import_model(
            declaration(
                name,
                kind=ModelKind.CLASSIFIER,
                detector=DetectorId(detector),
                job=SPECIES,
                mapping=frozenset(
                    {CategoryMapping(model_category="animal", mapped_value=NO_SPECIES)}
                ),
            )
        )


def declaration(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test changes any part of it.
    name: str,
    *,
    version: str = "v6",
    size: str = "MDV6-mit-yolov9-c",
    kind: ModelKind = ModelKind.DETECTOR,
    detector: DetectorId | None = None,
    job: ObservationFieldId = OBSERVATION_TYPE,
    mapping: frozenset[CategoryMapping] = DETECTOR_MAPPING,
    licence: str = "MIT",
    training: DeclaredTraining = NOT_LEARNED,
    public_source: str | None = "https://models.example.org",
    weights_file: str | None = None,
) -> ModelImportDeclaration:
    """Give the declaration of a public model, a detector by default."""
    return ModelImportDeclaration(
        model_to_import=ModelToImport(
            public_source=public_source,
            weights_file=weights_file,
            model_name=name,
            model_version=version,
            model_size=size,
        ),
        provenance=f"{name} as its makers publish it",
        licence=licence,
        job=job,
        model_kind=kind,
        detector=detector,
        mapping=mapping,
        declared_training=training,
        accepted_warnings=frozenset(),
    )
