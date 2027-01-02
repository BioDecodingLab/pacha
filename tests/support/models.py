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
from typing import Final, cast

from pydantic import JsonValue

from pacha.desktop_shell.domain import BackgroundTask
from pacha.desktop_shell.store import all_tasks
from pacha.models.classification import CardClassifications, ClassificationPorts
from pacha.models.datasets import DatasetSettings, ScopeContent
from pacha.models.ports import ModelSourceError, ModelSourcePort, ModelsPorts, RunnableModel
from pacha.models.rules import BYTES_PER_MEGABYTE
from pacha.models.run_ports import ScopedSequences
from pacha.models.service import Models
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file
from pacha.models.timings import ModelTimings, TimingPorts
from pacha.models.worker_messages import RunSettings
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import (
    CategoryMapping,
    DatasetRequest,
    DeclaredTraining,
    DownloadOutcome,
    HardwareNeed,
    InferenceScope,
    ModelImportDeclaration,
    ModelToImport,
)
from pacha.shared_kernel.enumerations import (
    Hardware,
    ModelKind,
    ModelState,
    Role,
    TrainingAnswer,
)
from pacha.shared_kernel.files import ColumnValue, Module, OwnFile, own_file_path, to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    DetectorId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.records import Record, Verdict, encode_record, make_record
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.views import OwnerFile
from tests.support.bus import History, Waiting, arrival
from tests.support.by_hand import RowsByHand
from tests.support.classification import ImportedCard, card_records
from tests.support.clock import FakeClock
from tests.support.comparison import FakeDetectorResults, FakeTimingLog
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.media_upload import InlineApart
from tests.support.run_fields import FakeRunFields
from tests.support.run_options import FakeOptionViews
from tests.support.run_views import FakeRunViews
from tests.support.version_views import FakeSequenceViews, FakeVersionViews
from tests.support.worker import FakeWorker

KEY: Final = ComputerKeyId("b" * 64)
PRACTITIONER: Final = PersonId(uuid.UUID(int=31))
EXPERT: Final = PersonId(uuid.UUID(int=32))
COLLEAGUE: Final = PersonId(uuid.UUID(int=33))
COORDINATOR: Final = PersonId(uuid.UUID(int=34))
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

type _Row = tuple[ColumnValue, ...]
"""The values of one row, in the order of the statement's columns."""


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
# pylint: disable-next=too-many-instance-attributes  # One attribute for each answer a test sets.
class FakeSource:
    """A model source that knows the categories and the size of each model by its name.

    Attributes:
        categories: The categories of each model's file, by model name.
        sizes: The size of each model's weights in megabytes, by model name.
        broken: The names of the models whose file PACHA cannot run.
        stored: The models whose weights the source stored, in order.
        downloads: How the last download of each model ended, by model name.
        failing: The names of the models whose download stops before it ends.
        folders: The model that each stored model's folder holds, by the model's identifier.
        public: The rows of the table of public models, in the order that the test set.
    """

    categories: dict[str, tuple[str, ...]] = dataclasses.field(default_factory=dict)
    sizes: dict[str, float] = dataclasses.field(default_factory=dict)
    broken: set[str] = dataclasses.field(default_factory=set)
    stored: list[ModelToImport] = dataclasses.field(default_factory=list)
    downloads: dict[str, DownloadOutcome] = dataclasses.field(default_factory=dict)
    failing: set[str] = dataclasses.field(default_factory=set)
    folders: dict[ModelId, ModelToImport] = dataclasses.field(default_factory=dict)
    public: list[ModelToImport] = dataclasses.field(default_factory=list)

    def check_runnable(self, model_to_import: ModelToImport) -> bool:
        """Tell whether the test marked the model's file broken."""
        return model_to_import.model_name not in self.broken

    def weights_size(self, model_to_import: ModelToImport) -> float:
        """Give the size that the test set, 280 MB by default."""
        return self.sizes.get(model_to_import.model_name, 280 * MB)

    def store_weights(self, model_to_import: ModelToImport, model: ModelId) -> None:
        """Note that the weights were stored, or stop as a failed download does (UC-28 E7)."""
        if model_to_import.model_name in self.failing:
            message = f"the download of {model_to_import.model_name} stopped"
            raise ModelSourceError(message)
        self.stored.append(model_to_import)
        self.folders[model] = model_to_import

    def last_download(self, model_to_import: ModelToImport) -> DownloadOutcome:
        """Give the outcome that the test set for the model's name."""
        return self.downloads[model_to_import.model_name]

    def categories_of(self, model_to_import: ModelToImport) -> list[str]:
        """Give the categories that the test set, those of a detector by default."""
        return list(self.categories.get(model_to_import.model_name, DETECTOR_CATEGORIES))

    def public_models(self) -> list[ModelToImport]:
        """Give the rows that the test set, which the table of a release would hold."""
        return list(self.public)


@dataclasses.dataclass
class FakeCloud:
    """A cloud store that removes files for good and remembers which.

    Attributes:
        files: The models whose weights file the store holds.
        deleters: The people whose account may delete a weights file.
        removed: The models whose file the store removed, in order.
        sizes: The size in bytes that the listing of each model's files reports, which goes
            with the file as the real view's does once a record says the file left (D-895).
    """

    files: set[ModelId] = dataclasses.field(default_factory=set)
    deleters: set[PersonId] = dataclasses.field(default_factory=lambda: {PRACTITIONER})
    removed: list[ModelId] = dataclasses.field(default_factory=list)
    sizes: dict[ModelId, int] = dataclasses.field(default_factory=dict)

    def remove_file(self, model: ModelId) -> None:
        """Remove the model's file for good, and the size that the listing held with it."""
        self.files.discard(model)
        self.sizes.pop(model, None)
        self.removed.append(model)

    def file_exists(self, m: ModelId) -> bool:
        """Tell whether the store holds the model's file."""
        return m in self.files

    def may_delete(self, member: PersonId) -> bool:
        """Tell whether the test let the person's account delete files."""
        return member in self.deleters

    def file_size(self, model: ModelId) -> int:
        """Give the bytes that the test set, 0 for a model whose listing shows no file."""
        return self.sizes.get(model, 0)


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
class FakeFields:
    """The fields of the organisation and the names of their values, which Annotation holds.

    A category matches the value whose name is the same text, whatever its case, as the
    name-matching rule of UC-28 main.1 asks of the view.

    Attributes:
        values: The value of each field by its lower-case name.
        retired: The values that the organisation retired (UC-43).
    """

    values: dict[ObservationFieldId, dict[str, FieldValueId]] = dataclasses.field(
        default_factory=lambda: {
            OBSERVATION_TYPE: {"animal": ANIMAL, "person": PERSON, "vehicle": VEHICLE},
            SPECIES: {"animal, sin especie": NO_SPECIES},
        }
    )

    retired: set[FieldValueId] = dataclasses.field(default_factory=set)

    def retired_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Keep the values that the test retired."""
        return values & self.retired

    def has_job(self, job: ObservationFieldId) -> bool:
        """Tell whether the test arranged the field."""
        return job in self.values

    def species_field(self) -> ObservationFieldId:
        """Give the species field of the fake organisation."""
        return SPECIES

    def closest_to(self, category: str, job: ObservationFieldId) -> FieldValueId | None:
        """Give the value of the job whose name equals the category, case aside."""
        return self.values[job].get(category.casefold())


@dataclasses.dataclass
class FakeHardware:
    """What each model size needs of the hardware, as the test set it.

    Attributes:
        needs: The need of each model size; a size that the test did not set needs a processor.
    """

    needs: dict[str, HardwareNeed] = dataclasses.field(default_factory=dict)

    def need_of(self, model_to_import: ModelToImport) -> HardwareNeed:
        """Give the need that the test set for the model's size."""
        default = HardwareNeed(hardware=Hardware.PROCESSOR, slowdown=1.0)
        return self.needs.get(model_to_import.model_size, default)


@dataclasses.dataclass(frozen=True)
class FakeFiles:
    """The weights, settings and categories of every stored model: one invented file each.

    Attributes:
        folder: The folder that holds the invented weights files.
        absent: The models whose weights this computer lacks.
        damaged: The models whose description on this computer cannot be read.
    """

    folder: Path
    absent: set[ModelId] = dataclasses.field(default_factory=set)
    damaged: set[ModelId] = dataclasses.field(default_factory=set)

    def runnable(self, model: ModelId) -> RunnableModel:
        """Give a model's invented weights with a small input and a detector's categories."""
        if model in self.damaged:
            message = f"the description of model {model} is damaged"
            raise ValueError(message)
        if model in self.absent:
            message = f"this computer holds no weights file of model {model}"
            raise FileNotFoundError(message)
        return RunnableModel(
            weights=(self.folder / f"{model}.onnx",),
            settings=RunSettings(input_size=32),
            categories=DETECTOR_CATEGORIES,
        )


@dataclasses.dataclass
class FakeScopes:
    """The sequences of the cards, deployments, surveys and batches that a test arranges.

    Attributes:
        cards: The sequences of each card.
        deployments: The cards of each deployment.
        surveys: The deployments of each survey.
        batches: The sequences of each batch.
    """

    cards: dict[CardId, tuple[SequenceId, ...]] = dataclasses.field(default_factory=dict)
    deployments: dict[DeploymentId, tuple[CardId, ...]] = dataclasses.field(default_factory=dict)
    surveys: dict[SurveyId, tuple[DeploymentId, ...]] = dataclasses.field(default_factory=dict)
    batches: dict[BatchId, tuple[SequenceId, ...]] = dataclasses.field(default_factory=dict)

    def knows(self, scope: InferenceScope) -> bool:
        """Tell whether every card, deployment, survey and batch of the scope exists (P2)."""
        return (
            scope.cards <= self.cards.keys()
            and scope.deployments <= self.deployments.keys()
            and (scope.survey is None or scope.survey in self.surveys)
            and scope.batches <= self.batches.keys()
        )

    def sequences_in(self, scope: InferenceScope) -> list[ScopedSequences]:
        """List one part for each batch, then one for the cards, deployments and survey."""
        parts = [
            ScopedSequences(batch, self.batches[batch]) for batch in sorted(scope.batches, key=str)
        ]
        cards = set(scope.cards)
        deployments = set(scope.deployments)
        if scope.survey is not None:
            deployments.update(self.surveys[scope.survey])
        for deployment in deployments:
            cards.update(self.deployments[deployment])
        chosen = tuple(
            sequence for card in sorted(cards, key=str) for sequence in self.cards.get(card, ())
        )
        return [*parts, ScopedSequences(None, chosen)] if chosen else parts


@dataclasses.dataclass
class FakePeople:
    """The roles in force of the people that a test names, as Synchronisation gives them.

    Attributes:
        roles: The roles of each person, in the words of ModelsWorld.holds_role.
    """

    roles: Mapping[PersonId, frozenset[str]]

    def roles_in_force(self, person: PersonId) -> set[Role]:
        """Give the roles that a person holds; none for a person the test did not name."""
        names = {
            "Coordinator": Role.COORDINATOR,
            "Expert": Role.EXPERT,
            "MLPractitioner": Role.ML_PRACTITIONER,
        }
        return {names[name] for name in self.roles.get(person, frozenset())}


@dataclasses.dataclass
class FakeSources:
    """The settings and the scope content that a test arranges for the dataset versions.

    Attributes:
        dataset_settings: The organisation's settings.
        content: What each request's scope holds; one value serves every request unless a test
            names the request's surveys.
        asked: Every request that the service read, in order.
    """

    dataset_settings: DatasetSettings = dataclasses.field(default_factory=DatasetSettings)
    content: ScopeContent = dataclasses.field(
        default_factory=lambda: ScopeContent((), SPECIES, frozenset(), (), {})
    )
    asked: list[DatasetRequest] = dataclasses.field(default_factory=list)

    def settings(self) -> DatasetSettings:
        """Give the organisation's settings."""
        return self.dataset_settings

    def content_of(self, request: DatasetRequest) -> ScopeContent:
        """Give the content that the test arranged, and note the request."""
        self.asked.append(request)
        return self.content


@dataclasses.dataclass
class FakeStride:
    """The organisation's stride for clips, which a test sets as a coordinator would (D-252).

    Attributes:
        frames: The frames from one read frame to the next, or None while none is set.
    """

    frames: int | None = None

    def __call__(self) -> int | None:
        """Give the stride in force."""
        return self.frames


@dataclasses.dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each fake that a test reads.
class _Fakes:
    """The fakes of one world that a test reads or arranges, each one new for the world."""

    line_files: FakeFiles
    timing_log: FakeTimingLog
    source: FakeSource = dataclasses.field(default_factory=FakeSource)
    cloud: FakeCloud = dataclasses.field(default_factory=FakeCloud)
    room: FakeRoom = dataclasses.field(default_factory=FakeRoom)
    scopes: FakeScopes = dataclasses.field(default_factory=FakeScopes)
    worker: FakeWorker = dataclasses.field(default_factory=FakeWorker)
    fields: FakeFields = dataclasses.field(default_factory=FakeFields)
    run_fields: FakeRunFields = dataclasses.field(
        default_factory=lambda: FakeRunFields(turned_on={SPECIES}, animals={ANIMAL})
    )
    hardware: FakeHardware = dataclasses.field(default_factory=FakeHardware)
    sources: FakeSources = dataclasses.field(default_factory=FakeSources)
    detector_results: FakeDetectorResults = dataclasses.field(default_factory=FakeDetectorResults)
    versions: FakeVersionViews = dataclasses.field(default_factory=FakeVersionViews)
    sequence_views: FakeSequenceViews = dataclasses.field(default_factory=FakeSequenceViews)
    run_views: FakeRunViews = dataclasses.field(default_factory=FakeRunViews)
    option_views: FakeOptionViews = dataclasses.field(default_factory=FakeOptionViews)
    signers: dict[ComputerKeyId, PersonId] = dataclasses.field(
        default_factory=lambda: {KEY: COORDINATOR}
    )
    stride: FakeStride = dataclasses.field(default_factory=FakeStride)


def _recording(own: OwnFile, *, accepting: bool) -> tuple[History, FakeOutbox, FakeClock]:
    """Wire the bus that hands the module its records, and the outbox that lands acts on it."""
    history = History()
    waiting = Waiting(history)
    bus = RecordBus(history, waiting)
    bus.subscribe(ModelsSubscriber(own).subscriber)
    clock = FakeClock()
    return history, FakeOutbox(waiting, bus, clock, accepting), clock


def _line_ports(
    folder: Path, shell: ShellSetup, fakes: _Fakes, outbox: FakeOutbox, clock: FakeClock
) -> ClassificationPorts:
    """Give the line of runs the real shell, the fake worker and folders of the test's own."""
    return ClassificationPorts(
        outbox=outbox,
        clock=clock,
        key=lambda: KEY,
        person_of=fakes.signers.get,
        work=shell.work,
        worker=fakes.worker,
        model_files=fakes.line_files,
        media_store=folder / "store",
        left_out=lambda _sequences: frozenset(),
        journals=folder / "journals",
        fields=fakes.run_fields,
        frame_stride=fakes.stride,
    )


def _timing_ports(line_ports: ClassificationPorts, files: FakeFiles) -> TimingPorts:
    """Give the timings the parts of the line of runs, with the timing's thread run at once."""
    return TimingPorts(
        outbox=line_ports.outbox,
        clock=line_ports.clock,
        key=KEY,
        worker=line_ports.worker,
        model_files=files,
        media_store=line_ports.media_store,
        work=line_ports.work,
        is_going=lambda _task: False,
        apart=InlineApart(),
    )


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
        scopes: The sequences of what a person chooses to run the models on.
        worker: The fake worker, which keeps every job sheet and stop it receives.
        shell: The Desktop shell, whose list shows the runs.
        runs: The line of this computer's inference runs, the real one over the fakes.
        store: Media's local store, which holds the copies of the imported cards' media.
        ports: The ports of the service.
        rows_by_hand: The rows that a test writes by hand, which a replay writes again.
        line_ports: The ports of the line of runs.
        fields: The fields of the organisation and the names of their values.
        hardware: What each model size needs of the hardware.
        sources: The settings and the scope content of the dataset versions.
        versions: The views that a version's reads take: authors, fields, stations and media.
        sequence_views: The sequences, cards, batches and proposals behind the results.
        run_views: The tasks, names, media and kits behind the queries on inference runs.
        option_views: The cards, deployments, batches and fields that a person picks from.
        timing_files: The weights files that the timings of models read.
        line_files: The weights files that the line of runs reads.
        signers: The person of each computer's key, who signs the runs that a restart takes up.
        timing_log: The measurement log of the shell, which the comparison reads.
        detector_results: The stored results of the detectors and the unanswered sequences.
        stride: The organisation's stride for clips, None until a test sets one.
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
    scopes: FakeScopes
    worker: FakeWorker
    shell: ShellSetup
    runs: CardClassifications
    store: Path
    ports: ModelsPorts
    line_ports: ClassificationPorts
    fields: FakeFields
    run_fields: FakeRunFields
    hardware: FakeHardware
    sources: FakeSources
    versions: FakeVersionViews
    sequence_views: FakeSequenceViews
    run_views: FakeRunViews
    option_views: FakeOptionViews
    timing_files: FakeFiles
    line_files: FakeFiles
    signers: dict[ComputerKeyId, PersonId]
    timing_log: FakeTimingLog
    detector_results: FakeDetectorResults
    stride: FakeStride
    rows_by_hand: RowsByHand = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Keep the rows that a test writes by hand, which a replay writes again."""
        self.rows_by_hand = RowsByHand(self.own)
        self.history.at_replay = self.rows_by_hand.write_again

    @classmethod
    @contextlib.contextmanager
    def open(
        cls, folder: Path, *, accepting: bool = False, source: ModelSourcePort | None = None
    ) -> Iterator["ModelsWorld"]:
        """Open a fresh world in a folder, and close its file at the end.

        Args:
            folder: A folder of the test's own.
            accepting: Whether the cloud store accepts each act at once.
            source: The model source in place of the fake, for a test of the real adapter. The
                world's ``source`` stays the unused fake.

        Yields:
            The world.
        """
        (folder / "shell").mkdir(parents=True, exist_ok=True)
        with open_own_file(folder) as own, shell_in(folder / "shell") as shell:
            history, outbox, clock = _recording(own, accepting=accepting)
            fakes = _Fakes(FakeFiles(folder / "weights"), FakeTimingLog(outbox.waiting.made, KEY))
            line_ports = _line_ports(folder, shell, fakes, outbox, clock)
            runs = CardClassifications(own, line_ports)
            people = {
                PRACTITIONER: frozenset({"MLPractitioner"}),
                COLLEAGUE: frozenset({"MLPractitioner"}),
                EXPERT: frozenset({"Expert"}),
                COORDINATOR: frozenset({"Coordinator"}),
            }
            timing_files = FakeFiles(folder / "weights")
            ports = ModelsPorts(
                outbox=outbox,
                clock=clock,
                key=KEY,
                organisations=FakeOrganisations(),
                source=fakes.source if source is None else source,
                cloud=fakes.cloud,
                room=fakes.room,
                cloud_files=fakes.cloud,
                scopes=fakes.scopes,
                runs=runs,
                values=fakes.fields,
                fields=fakes.run_fields,
                hardware=fakes.hardware,
                people=FakePeople(people),
                datasets=fakes.sources,
                versions=fakes.versions,
                sequences=fakes.sequence_views,
                run_views=fakes.run_views,
                plan_views=fakes.run_views,
                option_views=fakes.option_views,
                job_kits=fakes.run_views,
                timings=ModelTimings(own, _timing_ports(line_ports, timing_files)),
                timing_log=fakes.timing_log,
                retired_values=fakes.fields,
                detector_results=fakes.detector_results,
                shown=SeenVersions.following(outbox.bus),
            )
            yield cls(
                folder,
                own,
                Models(own, ports),
                outbox,
                history,
                fakes.source,
                fakes.cloud,
                fakes.room,
                clock,
                people,
                fakes.scopes,
                fakes.worker,
                shell,
                runs,
                folder / "store",
                ports,
                line_ports,
                fakes.fields,
                fakes.run_fields,
                fakes.hardware,
                fakes.sources,
                fakes.versions,
                fakes.sequence_views,
                fakes.run_views,
                fakes.option_views,
                timing_files,
                fakes.line_files,
                fakes.signers,
                fakes.timing_log,
                fakes.detector_results,
                fakes.stride,
            )

    def restart(self) -> None:
        """Lose what the core held in memory, as a power cut does, and keep every file.

        The service, the line of runs and the shell start again over the same files, so a run
        that was working has no place in the line, and only its records, its journal and its task
        remain (QA-4). The first look of the new line takes them up (``start_owed``).
        """
        self.shell.launch_again()
        self.line_ports = dataclasses.replace(self.line_ports, work=self.shell.work)
        self.runs = CardClassifications(self.own, self.line_ports)
        self.ports = dataclasses.replace(
            self.ports, runs=self.runs, shown=SeenVersions.following(self.outbox.bus)
        )
        self.service = Models(self.own, self.ports)

    def record(
        self,
        record_type: str,
        body: dict[str, JsonValue],
        *,
        key: ComputerKeyId = KEY,
        author: PersonId = PRACTITIONER,
    ) -> Record:
        """Make a record dated by the world clock, by the practitioner unless a test names one."""
        self.clock.advance(dt.timedelta(milliseconds=1))
        return make_record(
            self.clock,
            record_type=record_type,
            version=1,
            author=author,
            key=key,
            body=body,
        )

    def import_card(self, sizes: list[int]) -> ImportedCard:
        """Import an invented card whose sequences hold the given numbers of media.

        The card's copies lie in the local store, and its sequences join the scopes that a person
        may choose, as the cards, so a test starts a run over them.

        Args:
            sizes: The number of media of each sequence.

        Returns:
            The card.
        """
        imported = card_records(self, sizes)
        self.outbox.append(*imported.records)
        self.scopes.cards[imported.card] = tuple(imported.sequences)
        return imported

    def choose_current(
        self,
        model: ModelId,
        job: ObservationFieldId = OBSERVATION_TYPE,
        comparison: ModelId | None = None,
    ) -> None:
        """Make a model the current one of a job, and a comparison model the one beside it (UC-26).

        Args:
            model: The model, which becomes Current.
            job: The job.
            comparison: The comparison model, or None.
        """
        self.set_state(model, ModelState.CURRENT)
        self.write(
            "job_setting",
            id=str(uuid.uuid4()),
            job=str(job),
            current_model=str(model),
            comparison_model=None if comparison is None else str(comparison),
            current_since=to_column(self.clock.now()),
        )

    def tasks(self) -> list[BackgroundTask]:
        """Give the shell's list of background work, where each run shows as a task."""
        return all_tasks(self.shell.own.connection)

    def retire_weights(self, model: ModelId) -> None:
        """Retire a model's weights, as the arrival of their deletion would (D-853)."""
        with self.own.transaction() as connection:
            connection.execute("UPDATE model SET weights_retired = 1 WHERE id = ?", (str(model),))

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
        with self.rows_by_hand.writing() as rows:
            # Each test gives values that SQLite stores, and SQLite refuses any other.
            rows.execute(statement, cast("_Row", tuple(filled.values())))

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
        size = self.source.weights_size(declaration.model_to_import)
        self.cloud.sizes[model] = round(size * BYTES_PER_MEGABYTE)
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
