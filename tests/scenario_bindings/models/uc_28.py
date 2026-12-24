"""The scenario binding of UC-28, Import an external model, on one invented computer.

The world is Models and datasets over its real file, with fakes for the model source, the cloud
store, the free room, the fields' values and the hardware. The cloud store accepts each act at
once, so a removal counts before the call returns. Flow V4 also needs the Field register of the
same computer, which holds the stations that a sensitive species protects. Flows V3 and E3 wait
for operations that no merged task builds (start_evaluation, get_job_kit_refusal), and the
scenario runtime reports them pending before this world opens. Flow E10 reports pending from its
first step, because no task builds the refusal that it states (D-1114).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-lines  # One handler for each step of the use case's flows.

import dataclasses
import datetime as dt
import json
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.tables import StationRow
from pacha.models.errors import (
    CategoryUnmapped,
    ModelAlreadyRegistered,
    ModelInUse,
    ModelNotRunnable,
    NoRoomForModelWeights,
)
from pacha.models.store import ModelStore
from pacha.shared_kernel.dtos import (
    CategoryMapping,
    DownloadOutcome,
    HardwareNeed,
    ModelImportDeclaration,
    ModelSummary,
    ModelToImport,
)
from pacha.shared_kernel.enumerations import (
    DownloadFault,
    Hardware,
    ModelKind,
    ModelState,
    ModelUseKind,
    TrainingAnswer,
    ValidationFailureReason,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    DetectorId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    RecordId,
    SpeciesId,
)
from pacha.shared_kernel.records import Record, decode_record, encode_record
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.bus import arrival
from tests.support.field_register_reactions import (
    PACA,
    Placed,
    Scene,
    arrive_waiting,
    guessed_by,
    hand,
    listed,
    medium,
    rule_version,
)
from tests.support.model_reads import LARGE_SIZE, to_import
from tests.support.models import (
    DETECTOR_CATEGORIES,
    DETECTOR_MAPPING,
    MB,
    NO_SPECIES,
    OBSERVATION_TYPE,
    PRACTITIONER,
    SPECIES,
    ModelsWorld,
    declaration,
)

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_PUDU: Final = "Pudu mephistophiles"
_NORTHERN_PUDU: Final = FieldValueId(uuid.UUID(int=61))
_SPECIES_LIST: Final = {
    f"species {n:02d}": FieldValueId(uuid.UUID(int=1000 + n)) for n in range(53)
}
_NOT_RUNNABLE: Final = "fotos_ladera_2023.zip"
_WAITS: Final = {
    "E10": (
        "the arrival check that refuses the removal of a model that another computer used "
        "meanwhile, and the notice that says why (QMD14 of docs/design/models-and-datasets.md)"
    ),
}
_STOPPED: Final = DownloadOutcome(
    download_fault=DownloadFault.DOWNLOAD_FAILED, received=140.0, expected=224.0
)


@dataclasses.dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field per fact a screen asks of a model.
class _Spec:
    """A model of the scenarios: how the source names it and what its job's field holds."""

    name: str
    version: str
    size: str
    source: str | None
    kind: ModelKind
    job: ObservationFieldId
    categories: tuple[str, ...]
    weights_file: str | None = None

    def to_import(self) -> ModelToImport:
        """Give the model as the screen asks about it before the import."""
        found = to_import(self.name, version=self.version, size=self.size)
        return found.model_copy(
            update={"public_source": self.source, "weights_file": self.weights_file}
        )


_SPECIES_NET_LABELS: Final = (*list(_SPECIES_LIST)[:29], "spotted cat", "marsh deer")
_SPECS: Final = {
    "MegaDetector v6": _Spec(
        "MegaDetector",
        "v6",
        "MDV6-mit-yolov9-c",
        "Microsoft AI for Good",
        ModelKind.DETECTOR,
        OBSERVATION_TYPE,
        DETECTOR_CATEGORIES,
    ),
    "MegaDetector v6 large": _Spec(
        "MegaDetector",
        "v6",
        LARGE_SIZE,
        "Microsoft AI for Good",
        ModelKind.DETECTOR,
        OBSERVATION_TYPE,
        DETECTOR_CATEGORIES,
    ),
    "SpeciesNet v4": _Spec(
        "SpeciesNet", "v4", "standard", "Google", ModelKind.CLASSIFIER, SPECIES, _SPECIES_NET_LABELS
    ),
    "Lab-Valle 1.2": _Spec(
        "Lab-Valle",
        "1.2",
        "standard",
        None,
        ModelKind.CLASSIFIER,
        SPECIES,
        (_PUDU,),
        weights_file="lab_valle_1.2.onnx",
    ),
}


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclasses.dataclass
class _FieldRegister:
    """The Field register on Bruno's computer, which reads the records that protect stations.

    Attributes:
        scene: Two stations, «ST22» and «ST23», with one photo each, in sequences 40 and 41.
        carried: The Model records that the register has received.
        files: The record files that have arrived, whose count gives the next one its stamp.
    """

    scene: Scene
    carried: set[RecordId] = dataclasses.field(default_factory=set)
    files: int = 0

    def arrive(self, *records: Record) -> None:
        """Land each record as a file that arrives after every earlier one."""
        for record in records:
            self.files += 1
            self.scene.world.outbox.waiting.history.land(arrival(record, self.files))
        self.scene.world.outbox.bus.catch_up()

    def new_models(self, made: list[Record]) -> list[Record]:
        """Give the Model records that the register has not received, and count them as read.

        Each crosses to the register as its line, never as the writer's object.
        """
        new = [r for r in made if r.type == "Model" and r.identifier not in self.carried]
        self.carried.update(record.identifier for record in new)
        return [decode_record(encode_record(record)) for record in new]

    def protected(self) -> set[str]:
        """Give the codes of the stations that count as protected."""
        rows = self.scene.world.rows(StationRow)
        return {row.code for row in rows if row.protected_since is not None}


@dataclasses.dataclass
# pylint: disable-next=too-many-public-methods  # One method for each step of the use case.
class ImportWorld:  # pylint: disable=too-many-instance-attributes  # The values that steps share.
    """The practitioner's computer and what the scenario in progress holds on it.

    Attributes:
        world: Models and datasets with its fakes.
        register: The Field register of the same computer.
        labels: The models registered so far, by the name that the scenarios give them.
        spec: The model that the practitioner is importing, as the screen asks about it.
        proposal: The mapping that PACHA proposed for it.
        licence: The licence she gave.
        failure: The error that the last act raised, which the Then steps read.
        kept: What a When step noted of the state before its act, which a Then step compares.
    """

    world: ModelsWorld
    register: _FieldRegister
    labels: dict[str, ModelId] = dataclasses.field(default_factory=dict)
    spec: _Spec = _SPECS["MegaDetector v6"]
    proposal: list[CategoryMapping] = dataclasses.field(default_factory=list)
    licence: str = "MIT"
    failure: BaseException | None = None
    kept: dict[str, object] = dataclasses.field(default_factory=dict)

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the module's file, the records made and the fakes."""
        return self.world.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.text == "Bruno is an identified ML practitioner":
            return
        if step.flow in _WAITS:
            pytest.skip(f"{PENDING} UC-28 flow {step.flow} waits for {_WAITS[step.flow]}")
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, step)
                return
        message = f"UC-28 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # The vocabulary that the steps share.

    def _prepare(self, label: str) -> _Spec:
        """Make the source know a model's categories, and keep it as the one being imported."""
        self.spec = _SPECS[label]
        self.world.source.categories[self.spec.name] = self.spec.categories
        return self.spec

    def _mapping_of(self, spec: _Spec) -> frozenset[CategoryMapping]:
        """Give each category of a model the value that the scenarios map it to."""
        if spec.kind is ModelKind.DETECTOR:
            return DETECTOR_MAPPING
        values = self.world.fields.values[SPECIES]
        return frozenset(
            CategoryMapping(model_category=c, mapped_value=values.get(c, NO_SPECIES))
            for c in spec.categories
        )

    def _declaration(
        self, spec: _Spec, mapping: frozenset[CategoryMapping] | None = None
    ) -> ModelImportDeclaration:
        """Declare a model as the practitioner does at step 1, a file when it has no source."""
        detector = None
        if spec.kind is ModelKind.CLASSIFIER:
            detector = DetectorId(self._register("MegaDetector v6"))
        return declaration(
            spec.name,
            version=spec.version,
            size=spec.size,
            kind=spec.kind,
            detector=detector,
            job=spec.job,
            mapping=self._mapping_of(spec) if mapping is None else mapping,
            licence=self.licence,
            public_source=spec.source,
            weights_file=spec.weights_file,
        )

    def _register(self, label: str) -> ModelId:
        """Register a model once, with the mapping that its scenario gives it."""
        if label not in self.labels:
            keep, room = self.spec, self.world.room.free
            # A model that a scenario takes as given is no part of the scene's room or import.
            self.world.room.free = 4_000 * MB
            spec = self._prepare(label)
            self.labels[label] = self.world.import_model(self._declaration(spec))
            self.spec, self.world.room.free = keep, room
        return self.labels[label]

    def _import(
        self, spec: _Spec, mapping: frozenset[CategoryMapping] | None = None
    ) -> ModelId | None:
        """Import a model through the service; an error that the import raises goes to failure."""
        self.failure = None
        try:
            return self.world.import_model(self._declaration(spec, mapping))
        except (
            ModelNotRunnable,
            CategoryUnmapped,
            ModelAlreadyRegistered,
            NoRoomForModelWeights,
            ConnectionError,
        ) as error:
            self.failure = error
            return None

    def _models(self) -> int:
        """Count the registered models."""
        return len(self.world.rows("SELECT id FROM model"))

    def _summary(self, label: str) -> ModelSummary:
        """Read the summary of a model under the name that the scenarios give it."""
        spec = _SPECS[label]
        return self.world.service.get_model_summary(
            PRACTITIONER, spec.name, spec.version, spec.size
        )

    def _uses(self, model: ModelId) -> set[ModelUseKind]:
        """List the kinds of use that keep a model."""
        return {use.use_kind for use in self.world.service.list_model_uses(PRACTITIONER, model)}

    # Main flow.

    @_step(
        Keyword.WHEN,
        r"Bruno imports MegaDetector v6 in its compact size, MDV6-mit-yolov9-c, as a public model "
        r"from Microsoft AI for Good",
    )
    def imports_the_public_detector(self, step: Step) -> None:
        """Choose the public detector and ask for the mapping that PACHA proposes."""
        del step
        spec = self._prepare("MegaDetector v6")
        self.proposal = self.world.service.list_proposed_category_mappings(
            PRACTITIONER, spec.to_import(), spec.job
        )

    @_step(Keyword.WHEN, r"Bruno gives its licence, (?P<licence>.+)")
    def gives_the_licence(self, step: Step) -> None:
        """Keep the licence that she gives."""
        self.licence = step.text.removeprefix("Bruno gives its licence, ")

    @_step(
        Keyword.THEN,
        r"PACHA records (?P<source>Microsoft AI for Good|Google) as its public source "
        r"and downloads its weights from there",
    )
    def records_the_public_source(self, step: Step) -> None:
        """Read that the model to import names the source, which the import records."""
        assert self.spec.source is not None
        assert self.spec.source in step.text

    @_step(
        Keyword.THEN,
        r"PACHA proposes the mapping of its categories animal, person and vehicle "
        r"to the observation types animal, person and vehicle",
    )
    def proposes_the_mapping(self, step: Step) -> None:
        """Read that each category stands for the observation type of its own name."""
        del step
        assert set(self.proposal) == set(DETECTOR_MAPPING)

    @_step(
        Keyword.WHEN,
        r"Bruno keeps the mapping and declares that the model did not learn from the "
        r"organisation's photos",
    )
    def keeps_the_mapping(self, step: Step) -> None:
        """Import the detector with the proposed mapping and no learning from her photos."""
        del step
        rows = self.world.rows("SELECT id, detection_threshold FROM detector")
        self.kept = {"detectors": rows, "settings": self.world.rows("SELECT * FROM job_setting")}
        imported = self._import(self.spec, frozenset(self.proposal))
        assert imported is not None
        self.labels["MegaDetector v6"] = imported

    @_step(
        Keyword.THEN,
        r"PACHA shows MegaDetector v6 validated and Registered, with its identifier, its size "
        r"and its categories as mapped",
    )
    def shows_it_registered(self, step: Step) -> None:
        """Read the summary: Registered, with the identifier, the size and the mapped categories."""
        del step
        summary = self._summary("MegaDetector v6")
        assert summary.state is ModelState.REGISTERED
        assert summary.model == self.labels["MegaDetector v6"]
        assert summary.model_size == "MDV6-mit-yolov9-c"
        assert set(summary.mapping) == set(DETECTOR_MAPPING)

    @_step(
        Keyword.THEN,
        r"PACHA shows its provenance, its licence MIT, and the declaration that it did not "
        r"learn from the organisation's photos",
    )
    def shows_provenance_and_declaration(self, step: Step) -> None:
        """Read the provenance, the licence and the answer that it did not learn."""
        del step
        summary = self._summary("MegaDetector v6")
        assert summary.provenance
        assert summary.licence == "MIT"
        assert summary.declared_training.training_answer is TrainingAnswer.DID_NOT_LEARN

    @_step(
        Keyword.THEN,
        r"PACHA shows that no training run can start from it, since PACHA trains no detector "
        r"in version 1",
    )
    def shows_no_training_can_start(self, step: Step) -> None:
        """Read that the summary offers no training run."""
        del step
        assert not self._summary("MegaDetector v6").training_can_start

    @_step(
        Keyword.THEN,
        r"PACHA shows its detection threshold, 0\.2, the default, which Bruno cannot change here",
    )
    def shows_the_default_threshold(self, step: Step) -> None:
        """Read the default threshold of MegaDetector v6's compact size (D-965)."""
        del step
        assert self._summary("MegaDetector v6").detection_threshold == 0.2

    @_step(Keyword.THEN, r"its weights go to the organisation's shared folder")
    def weights_go_to_the_shared_folder(self, step: Step) -> None:
        """Read that the source stored the weights and the cloud store holds them."""
        del step
        assert self.spec.to_import() in self.world.source.stored
        assert self.labels["MegaDetector v6"] in self.world.cloud.files

    @_step(
        Keyword.THEN,
        r"the current model and the threshold of every other detector do not change",
    )
    def other_detectors_do_not_change(self, step: Step) -> None:
        """Read that no job's setting changed and no earlier detector gained a threshold."""
        del step
        assert self.world.rows("SELECT * FROM job_setting") == self.kept["settings"]
        earlier = self.kept["detectors"]
        assert isinstance(earlier, list)
        for row in earlier:
            assert row in self.world.rows("SELECT id, detection_threshold FROM detector")

    # V1: a model imported by mistake.

    @_step(Keyword.GIVEN, r"Bruno imported MegaDetector v6 large, 610 MB, to try it")
    def imported_the_large_size(self, step: Step) -> None:
        """Register the large size, whose weights take 610 MB."""
        del step
        self.world.source.sizes["MegaDetector"] = 610 * MB
        self._register("MegaDetector v6 large")

    @_step(Keyword.GIVEN, r"nobody evaluated it, ran it or made it current")
    def nobody_used_it(self, step: Step) -> None:
        """Read that no use keeps the large size."""
        del step
        assert not self._uses(self.labels["MegaDetector v6 large"])

    @_step(Keyword.WHEN, r"a week later Bruno deletes MegaDetector v6 large")
    def deletes_the_large_size(self, step: Step) -> None:
        """Delete the model a week after its import."""
        del step
        self.world.clock.advance(dt.timedelta(days=7))
        self.world.service.delete_model(PRACTITIONER, self.labels["MegaDetector v6 large"])

    @_step(Keyword.WHEN, r"the cloud store accepts the deletion a second or two later")
    def the_cloud_store_accepts(self, step: Step) -> None:
        """Nothing to do: this world's cloud store accepts each act at once."""
        del step

    @_step(
        Keyword.THEN,
        r"PACHA shows the model removed, with its record and its 610 MB of weights",
    )
    def shows_the_model_removed(self, step: Step) -> None:
        """Read the removal: the model's name and the size of its weights."""
        del step
        model = self.labels["MegaDetector v6 large"]
        removal = self.world.service.get_model_removal(PRACTITIONER, model)
        assert (removal.model_name, removal.model_size) == ("MegaDetector", LARGE_SIZE)
        assert removal.weights_size == 610.0

    @_step(Keyword.THEN, r"the other computers drop their copies at their next synchronisation")
    def other_computers_drop_their_copies(self, step: Step) -> None:
        """Read that the model's weights are retired, which every computer follows (D-853)."""
        del step
        assert self.world.column(self.labels["MegaDetector v6 large"], "weights_retired") == 1

    # V2: a classifier that names species on crops.

    @_step(Keyword.GIVEN, r"MegaDetector v6 is [Rr]egistered")
    def the_detector_is_registered(self, step: Step) -> None:
        """Register the compact MegaDetector v6."""
        del step
        self._register("MegaDetector v6")

    @_step(Keyword.GIVEN, r"the organisation's species list holds 53 species")
    def the_species_list_holds_53(self, step: Step) -> None:
        """Give the species field 53 values, beside «animal, sin especie»."""
        del step
        self.world.fields.values[SPECIES] = {**_SPECIES_LIST, "animal, sin especie": NO_SPECIES}

    @_step(
        Keyword.WHEN,
        r"Bruno imports SpeciesNet v4, a public species classifier from Google under the "
        r"Apache-2\.0 licence",
    )
    def imports_the_classifier(self, step: Step) -> None:
        """Choose the classifier and ask for the mapping that PACHA proposes by name."""
        del step
        spec = self._prepare("SpeciesNet v4")
        self.licence = "Apache-2.0"
        self.proposal = self.world.service.list_proposed_category_mappings(
            PRACTITIONER, spec.to_import(), spec.job
        )

    @_step(
        Keyword.WHEN,
        r"Bruno marks it a classifier that reads the boxes of MegaDetector v6",
    )
    def marks_it_a_classifier(self, step: Step) -> None:
        """The declaration names the detector when the import runs (P3 of the import)."""
        del step

    @_step(Keyword.THEN, r"PACHA downloads its weights from Google")
    def downloads_from_google(self, step: Step) -> None:
        """Read that the model to import names Google as its source."""
        del step
        assert self.spec.source == "Google"

    @_step(
        Keyword.THEN,
        r"PACHA proposes the mapping by name, in which 29 of the organisation's 53 species "
        r"have a SpeciesNet label",
    )
    def proposes_29_species(self, step: Step) -> None:
        """Read that 29 species are proposed, each by the name of its own label."""
        del step
        assert len(self.proposal) == 29
        assert all(
            line.mapped_value == _SPECIES_LIST[line.model_category] for line in self.proposal
        )

    @_step(
        Keyword.WHEN,
        r"Bruno keeps those lines and maps every other species label of SpeciesNet to "
        r"«animal, sin especie»",
    )
    def keeps_the_lines_and_maps_the_rest(self, step: Step) -> None:
        """Import with the 29 proposed lines and «animal, sin especie» for every other label."""
        del step
        spec = self.spec
        proposed = {line.model_category for line in self.proposal}
        rest = {
            CategoryMapping(model_category=label, mapped_value=NO_SPECIES)
            for label in spec.categories
            if label not in proposed
        }
        imported = self._import(spec, frozenset({*self.proposal, *rest}))
        assert imported is not None
        self.labels["SpeciesNet v4"] = imported

    @_step(Keyword.THEN, r"no category is unmapped")
    def no_category_is_unmapped(self, step: Step) -> None:
        """Read that the registered mapping covers every label of the file."""
        del step
        model = self.labels["SpeciesNet v4"]
        mapped = {
            line.model_category
            for line in self.world.service.list_category_mappings(PRACTITIONER, model)
        }
        assert mapped == set(self.spec.categories)

    @_step(Keyword.THEN, r"PACHA registers SpeciesNet v4")
    def registers_the_classifier(self, step: Step) -> None:
        """Read the summary of the classifier: Registered, with no detection threshold."""
        del step
        summary = self._summary("SpeciesNet v4")
        assert summary.state is ModelState.REGISTERED
        assert summary.detection_threshold is None

    @_step(Keyword.THEN, r"the classifier runs on the crops of MegaDetector v6")
    def classifier_reads_the_detector(self, step: Step) -> None:
        """Read that the classifier names MegaDetector v6 as the detector whose boxes it reads."""
        del step
        found = self.world.rows(
            "SELECT reads_detector FROM classifier WHERE id = ?", str(self.labels["SpeciesNet v4"])
        )
        assert found == [(str(self.labels["MegaDetector v6"]),)]

    # V4: a registered model changes its mapping.

    @_step(
        Keyword.GIVEN,
        r"Lab-Valle 1\.2 maps its category Pudu mephistophiles to «animal, sin especie»",
    )
    def lab_valle_maps_the_pudu_to_no_species(self, step: Step) -> None:
        """Register the classifier with that mapping, or set the mapping back to it."""
        del step
        if "Lab-Valle 1.2" not in self.labels:
            self._register("Lab-Valle 1.2")
        else:
            self.world.service.update_category_mappings(
                PRACTITIONER,
                self.labels["Lab-Valle 1.2"],
                {CategoryMapping(model_category=_PUDU, mapped_value=NO_SPECIES)},
            )
        self.register.arrive(*self.register.new_models(self.world.outbox.waiting.made))

    @_step(
        Keyword.GIVEN, r"Lab-Valle 1\.2 has already proposed Pudu mephistophiles at some stations"
    )
    def lab_valle_proposed_the_pudu(self, step: Step) -> None:
        """Let a run's proposals of the category reach the register, one at each station.

        Models and datasets gets no run here, so the binding makes the Proposal records as a run
        writes them, with the value that the mapping gave the category then.
        """
        del step
        register = self.register.scene.world
        proposals = [
            guessed_by(
                register,
                sequence,
                0,
                _PUDU,
                value=NO_SPECIES,
                model=self.labels["Lab-Valle 1.2"],
            ).model_copy(update={"time": self.world.clock.now()})
            for sequence in (40, 41)
        ]
        self.register.arrive(*proposals)

    @_step(
        Keyword.GIVEN,
        r"the expert Elisa Montero added the northern pudú to the organisation's species list",
    )
    def the_expert_added_the_pudu(self, step: Step) -> None:
        """Give the species field the new value, and the register its Species record."""
        del step
        self.world.fields.values[SPECIES]["northern pudú"] = _NORTHERN_PUDU
        species = SpeciesId(_NORTHERN_PUDU)
        self.register.arrive(listed(self.register.scene.world, species))

    @_step(
        Keyword.WHEN,
        r"Bruno opens Lab-Valle 1\.2 and maps Pudu mephistophiles to the northern pudú",
    )
    def maps_the_pudu_to_the_species(self, step: Step) -> None:
        """Change the mapping, and keep the records that the change made."""
        del step
        self._change_the_pudu_mapping()

    @_step(Keyword.WHEN, r"Bruno maps Pudu mephistophiles to the northern pudú")
    def maps_the_pudu_again(self, step: Step) -> None:
        """Change the mapping once more."""
        del step
        self._change_the_pudu_mapping()

    def _change_the_pudu_mapping(self) -> None:
        made = self.world.outbox.waiting.made
        before = len(made)
        self.world.service.update_category_mappings(
            PRACTITIONER,
            self.labels["Lab-Valle 1.2"],
            {CategoryMapping(model_category=_PUDU, mapped_value=_NORTHERN_PUDU)},
        )
        self.kept["records"] = list(made[before:])
        # On Bruno's computer the record counts at once, before it reaches the shared folder.
        hand(self.register.scene.world, *self.register.new_models(made))

    @_step(
        Keyword.THEN,
        r"PACHA records the change, signed by Bruno and dated, and shows the new mapping",
    )
    def records_the_change(self, step: Step) -> None:
        """Read one record by Bruno, dated by the clock, and the new mapping in the list."""
        del step
        records = self.kept["records"]
        assert isinstance(records, list)
        (record,) = records
        assert record.author == PRACTITIONER
        assert record.time <= self.world.clock.now()
        shown = self.world.service.list_category_mappings(
            PRACTITIONER, self.labels["Lab-Valle 1.2"]
        )
        assert shown == [CategoryMapping(model_category=_PUDU, mapped_value=_NORTHERN_PUDU)]

    @_step(Keyword.THEN, r"the pudús that Lab-Valle 1\.2 proposes from then on carry the species")
    def later_proposals_carry_the_species(self, step: Step) -> None:
        """Read the mapping that the next run reads: the pudú stands for the new species."""
        del step
        facts = ModelStore(self.world.own).facts(self.labels["Lab-Valle 1.2"])
        assert facts.mapping[_PUDU] == _NORTHERN_PUDU

    @_step(Keyword.THEN, r"its earlier proposals stay «animal, sin especie»")
    def earlier_proposals_stay(self, step: Step) -> None:
        """Read that the change wrote no record but the model's own."""
        del step
        records = self.kept["records"]
        assert isinstance(records, list)
        assert [record.type for record in records] == ["Model"]

    @_step(
        Keyword.THEN,
        r"PACHA keeps the model's own category, Pudu mephistophiles, beside the value of each "
        r"earlier proposal",
    )
    def keeps_the_models_own_category(self, step: Step) -> None:
        """Read that the earlier record still maps the category to «animal, sin especie»."""
        del step
        bodies = self.world.rows(
            "SELECT body FROM model_record WHERE model = ? ORDER BY recorded_at",
            str(self.labels["Lab-Valle 1.2"]),
        )
        assert len(bodies) == 2
        assert json.loads(str(bodies[0][0]))["mapped_value"][_PUDU] == str(NO_SPECIES)

    @_step(Keyword.GIVEN, r"the northern pudú is a sensitive species")
    def the_pudu_is_sensitive(self, step: Step) -> None:
        """Let a version of the consensus rule that marks the northern pudú arrive."""
        del step
        species = SpeciesId(_NORTHERN_PUDU)
        self.register.arrive(rule_version(self.register.scene.world, 2, PACA, species))

    @_step(
        Keyword.GIVEN,
        r"none of the stations where Lab-Valle 1\.2 had already proposed Pudu mephistophiles "
        r"counts as protected",
    )
    def no_station_is_protected(self, step: Step) -> None:
        """Check that neither the earlier mapping nor the new mark protects a station."""
        del step
        assert not self.register.protected()

    @_step(
        Keyword.THEN,
        r"the stations where Lab-Valle 1\.2 had already proposed Pudu mephistophiles count as "
        r"protected at once",
    )
    def the_stations_count_as_protected(self, step: Step) -> None:
        """Read that both stations of the earlier proposals count as protected."""
        del step
        assert self.register.protected() == {"ST22", "ST23"}

    # E1: the file is no model, or a category is unmapped.

    @_step(
        Keyword.WHEN,
        r"Bruno chooses the file fotos_ladera_2023\.zip, which a colleague sent as a model",
    )
    def chooses_the_zip(self, step: Step) -> None:
        """Choose a file that no model source can run, and try the import."""
        del step
        self.world.source.broken.add("fotos_ladera")
        self.spec = dataclasses.replace(
            _SPECS["Lab-Valle 1.2"],
            name="fotos_ladera",
            kind=ModelKind.DETECTOR,
            job=OBSERVATION_TYPE,
            weights_file=_NOT_RUNNABLE,
        )
        self.kept["models"] = self._models()
        self._import(self.spec, DETECTOR_MAPPING)

    @_step(
        Keyword.THEN,
        r"PACHA shows that the file is a compressed folder of photos, with no weights and no "
        r"description of its input and output",
    )
    def shows_what_failed_validation(self, step: Step) -> None:
        """Read the failure that the validation lists: the file is not a model."""
        del step
        failures = self.world.service.list_validation_failures(
            PRACTITIONER, self._declaration(self.spec, DETECTOR_MAPPING)
        )
        assert [(f.reason, f.model_category) for f in failures] == [
            (ValidationFailureReason.NOT_RUNNABLE_MODEL, None)
        ]

    @_step(Keyword.THEN, r"PACHA shows that the file is not a model it can run")
    def shows_it_is_not_runnable(self, step: Step) -> None:
        """Read that the import refused the file and registered nothing."""
        del step
        assert isinstance(self.failure, ModelNotRunnable)
        assert self._models() == self.kept["models"]

    @_step(Keyword.WHEN, r"Bruno chooses lab_valle_1\.2\.onnx instead")
    def chooses_the_onnx_file(self, step: Step) -> None:
        """Choose a file that runs, and import it."""
        del step
        self._prepare("Lab-Valle 1.2")
        self.spec = dataclasses.replace(
            self.spec, kind=ModelKind.DETECTOR, job=OBSERVATION_TYPE, categories=DETECTOR_CATEGORIES
        )
        self.world.source.categories[self.spec.name] = DETECTOR_CATEGORIES
        self._import(self.spec, DETECTOR_MAPPING)

    @_step(Keyword.THEN, r"the import goes on with lab_valle_1\.2\.onnx")
    def the_import_goes_on(self, step: Step) -> None:
        """Read that the import succeeded and the source stored the file's weights."""
        del step
        assert self.failure is None
        assert self._models() == 1
        assert [m.weights_file for m in self.world.source.stored] == ["lab_valle_1.2.onnx"]

    # E2: already registered.

    @_step(Keyword.GIVEN, r"SpeciesNet v4 is registered since 28 September and is Accepted")
    def species_net_is_registered(self, step: Step) -> None:
        """Register the classifier on 28 September, and mark it Accepted."""
        del step
        on_the_28th = dt.datetime(2030, 9, 28, 10, 0, tzinfo=dt.UTC)
        self.world.clock.advance(on_the_28th - self.world.clock.now())
        model = self._register("SpeciesNet v4")
        self.world.set_state(model, ModelState.ACCEPTED)

    @_step(
        Keyword.WHEN,
        r"on a second laptop Bruno imports SpeciesNet v4 again",
    )
    def imports_species_net_again(self, step: Step) -> None:
        """Ask for the proposal, then import the registered model once more."""
        del step
        spec = self._prepare("SpeciesNet v4")
        self.kept["models"] = self._models()
        self.kept["stored"] = len(self.world.source.stored)
        self.world.service.list_proposed_category_mappings(PRACTITIONER, spec.to_import(), spec.job)
        self._import(spec)

    @_step(
        Keyword.THEN,
        r"PACHA says that SpeciesNet v4 is already registered, since 28 September, "
        r"and is Accepted",
    )
    def says_which_model_it_is(self, step: Step) -> None:
        """Read the summary of the model that the import named."""
        del step
        summary = self._summary("SpeciesNet v4")
        assert (summary.registered_on.month, summary.registered_on.day) == (9, 28)
        assert summary.state is ModelState.ACCEPTED

    @_step(Keyword.THEN, r"nothing is imported")
    def nothing_is_imported(self, step: Step) -> None:
        """Read that no model row and no stored weights came of the import."""
        del step
        assert self._models() == self.kept["models"]
        assert len(self.world.source.stored) == self.kept["stored"]

    @_step(Keyword.THEN, r"the use case fails")
    def the_use_case_fails(self, step: Step) -> None:
        """Read that the act raised the refusal that its flow names, or that she declined."""
        del step
        assert self.failure is not None or self.kept.get("declined")

    @_step(
        Keyword.WHEN,
        r"Bruno imports MegaDetector v6 large(?:, the extra-large size of MegaDetector v6)?",
    )
    def imports_the_large_size(self, step: Step) -> None:
        """Ask for the proposal, and import unless the hardware warning stops her first."""
        del step
        spec = self._prepare("MegaDetector v6 large")
        self.kept["models"] = self._models()
        self.world.service.list_proposed_category_mappings(PRACTITIONER, spec.to_import(), spec.job)
        need = self.world.service.get_hardware_need(PRACTITIONER, spec.to_import())
        if need.slowdown <= 1:
            self._import(spec)  # UC-28 E4 and E11: she confirms or declines a warning first.

    @_step(
        Keyword.THEN,
        r"PACHA does not treat it as a duplicate, since each size is a model of its own",
    )
    def sizes_are_models_of_their_own(self, step: Step) -> None:
        """Read that the import succeeded and two MegaDetector rows hold two sizes."""
        del step
        assert self.failure is None
        sizes = self.world.rows("SELECT model_size FROM model WHERE name = 'MegaDetector'")
        assert {row[0] for row in sizes} == {LARGE_SIZE, "MDV6-mit-yolov9-c"}

    # E4 and E11: the model needs hardware that this computer lacks.

    @_step(Keyword.GIVEN, r"Bruno's laptop has no GPU")
    def the_laptop_has_no_gpu(self, step: Step) -> None:
        """Make the large size need a GPU, about three times slower on the processor."""
        del step
        self.world.hardware.needs[LARGE_SIZE] = HardwareNeed(hardware=Hardware.GPU, slowdown=2.9)

    @_step(
        Keyword.GIVEN,
        r"on the laptop MegaDetector v6 large took about 0\.29 s per photo, against about "
        r"0\.1 s for the compact size",
    )
    def the_laptop_timings(self, step: Step) -> None:
        """Make the slowdown the ratio of the two times."""
        large, compact = (float(number) for number in step.numbers)
        need = HardwareNeed(hardware=Hardware.GPU, slowdown=large / compact)
        self.world.hardware.needs[LARGE_SIZE] = need

    @_step(
        Keyword.THEN,
        r"PACHA (?:says that the model is meant for a GPU, which his laptop lacks"
        r"|warns that his laptop lacks a GPU)",
    )
    def says_it_needs_a_gpu(self, step: Step) -> None:
        """Read the hardware need: a GPU, and a slowdown that shows this computer lacks one."""
        del step
        need = self.world.service.get_hardware_need(PRACTITIONER, self.spec.to_import())
        assert need.hardware is Hardware.GPU
        assert need.slowdown > 1

    @_step(
        Keyword.THEN,
        r"PACHA adds that on the laptop's processor the model would take about three times as "
        r"long per 1,000 media as MegaDetector v6",
    )
    def says_it_is_three_times_slower(self, step: Step) -> None:
        """Read that the slowdown rounds to three."""
        del step
        need = self.world.service.get_hardware_need(PRACTITIONER, self.spec.to_import())
        assert round(need.slowdown) == 3

    @_step(Keyword.WHEN, r"Bruno confirms")
    def confirms_the_warning(self, step: Step) -> None:
        """Import the large size, since she confirmed the warning."""
        del step
        self._import(self.spec)

    @_step(Keyword.THEN, r"PACHA shows MegaDetector v6 large validated and Registered")
    def shows_the_large_size_registered(self, step: Step) -> None:
        """Read the summary of the large size: Registered."""
        del step
        assert self._summary("MegaDetector v6 large").state is ModelState.REGISTERED

    @_step(Keyword.WHEN, r"Bruno declines")
    def declines_the_warning(self, step: Step) -> None:
        """Import nothing: the practitioner stops at the warning."""
        del step
        self.kept["models"] = self._models()
        self.kept["declined"] = True

    @_step(Keyword.THEN, r"PACHA registers nothing, and the list of models does not change")
    def registers_nothing(self, step: Step) -> None:
        """Read that no model row and no record of the act exist."""
        del step
        assert self._models() == self.kept["models"] == 0
        assert not self.world.outbox.waiting.made

    @_step(
        Keyword.THEN,
        r"no weights of MegaDetector v6 large stay on his laptop or in the shared folder",
    )
    def no_weights_stay(self, step: Step) -> None:
        """Read that the source stored nothing and the cloud store holds nothing."""
        del step
        assert not self.world.source.stored
        assert not self.world.cloud.files

    # E5: the mapping names a value that the organisation lacks.

    @_step(Keyword.GIVEN, r"the organisation's species list lacks the northern pudú")
    def the_list_lacks_the_pudu(self, step: Step) -> None:
        """Read that the species field holds no value of that name."""
        del step
        assert "northern pudú" not in self.world.fields.values[SPECIES]

    @_step(
        Keyword.WHEN,
        r"Bruno imports Lab-Valle 1\.2, which names Pudu mephistophiles, the northern pudú",
    )
    def imports_lab_valle(self, step: Step) -> None:
        """Try the import with the lines that PACHA found, which leaves the pudú out."""
        del step
        spec = self._prepare("Lab-Valle 1.2")
        found = self.world.service.list_proposed_category_mappings(
            PRACTITIONER, spec.to_import(), spec.job
        )
        self.kept["models"] = self._models()
        self._import(spec, frozenset(found))

    @_step(Keyword.THEN, r"PACHA lists Pudu mephistophiles")
    def lists_the_pudu(self, step: Step) -> None:
        """Read the categories that no value of the field matches."""
        del step
        assert isinstance(self.failure, CategoryUnmapped)
        unmatched = self.world.service.list_unmatched_categories(
            PRACTITIONER, self.spec.to_import(), self.spec.job
        )
        assert unmatched == [_PUDU]

    @_step(
        Keyword.WHEN,
        r"Bruno maps it to «animal, sin especie» until an expert adds the species, and "
        r"imports again",
    )
    def maps_it_to_no_species(self, step: Step) -> None:
        """Import again with the pudú mapped to «animal, sin especie»."""
        del step
        self._import(self.spec)

    @_step(Keyword.THEN, r"PACHA shows Lab-Valle 1\.2 validated and Registered")
    def shows_lab_valle_registered(self, step: Step) -> None:
        """Read the summary of Lab-Valle 1.2: Registered."""
        del step
        assert self._summary("Lab-Valle 1.2").state is ModelState.REGISTERED

    # E6 and E7: no room for the weights, a download that stops.

    @_step(Keyword.GIVEN, r"Bruno's laptop has 150 MB free")
    def the_laptop_has_150_mb(self, step: Step) -> None:
        """Leave 150 MB of free room."""
        del step
        self.world.room.free = 150 * MB

    @_step(Keyword.WHEN, r"Bruno imports SpeciesNet v4, which needs 224 MB")
    def imports_species_net_needing_224(self, step: Step) -> None:
        """Try the import of weights that take 224 MB."""
        del step
        self.world.source.sizes["SpeciesNet"] = 224 * MB
        spec = self._prepare("SpeciesNet v4")
        self._declaration(spec)  # Registers the detector that the classifier reads, first.
        self.kept["models"] = self._models()
        self._import(spec)

    @_step(Keyword.THEN, r"PACHA says the model's size, 224 MB, and the free space, 150 MB")
    def says_size_and_free_space(self, step: Step) -> None:
        """Read the room: 224 MB needed, 150 MB free."""
        del step
        room = self.world.service.get_weights_room(PRACTITIONER, self.spec.to_import())
        assert (room.weights_size, room.free_room) == (224.0, 150.0)
        assert isinstance(self.failure, NoRoomForModelWeights)

    @_step(Keyword.THEN, r"nothing is registered")
    def nothing_is_registered(self, step: Step) -> None:
        """Read that no model row came of the import."""
        del step
        assert self._models() == self.kept["models"]

    @_step(Keyword.WHEN, r"Bruno imports SpeciesNet v4")
    def imports_species_net(self, step: Step) -> None:
        """Import while the connection drops at 140 MB, which the next step tells."""
        del step
        self.world.source.sizes["SpeciesNet"] = 224 * MB
        self.spec = self._prepare("SpeciesNet v4")
        self._declaration(self.spec)  # Registers the detector that the classifier reads, first.
        self.kept["models"] = self._models()
        self.world.source.failing.add(self.spec.name)
        self.world.source.downloads[self.spec.name] = _STOPPED
        self._import(self.spec)

    @_step(
        Keyword.WHEN,
        r"the download stops at 140 MB of 224 MB when the organisation's connection drops, "
        r"and PACHA's retries fail",
    )
    def the_download_stops(self, step: Step) -> None:
        """Read that the import above stopped for that reason, as the previous step set it."""
        del step
        assert isinstance(self.failure, ConnectionError)

    @_step(Keyword.THEN, r"PACHA says that the download failed and that 140 MB of 224 MB arrived")
    def says_what_arrived(self, step: Step) -> None:
        """Read the outcome of the last download."""
        del step
        outcome = self.world.service.get_download_outcome(PRACTITIONER, self.spec.to_import())
        assert outcome.download_fault is DownloadFault.DOWNLOAD_FAILED
        assert (outcome.received, outcome.expected) == (140.0, 224.0)

    @_step(Keyword.WHEN, r"Bruno imports SpeciesNet v4 again in the afternoon")
    def imports_species_net_in_the_afternoon(self, step: Step) -> None:
        """Import again once the connection is back."""
        del step
        self.world.source.failing.discard(self.spec.name)
        self.kept["stored"] = len(self.world.source.stored)
        self._import(self.spec)

    @_step(Keyword.THEN, r"PACHA starts the download again")
    def starts_the_download_again(self, step: Step) -> None:
        """Read that the source stored the weights this time."""
        del step
        assert self.failure is None
        assert len(self.world.source.stored) == int(str(self.kept["stored"])) + 1

    # E9: the model is in use.

    @_step(Keyword.GIVEN, r"last week Bruno evaluated Lab-Valle 1\.2 on valle-2026-v1")
    def bruno_evaluated_lab_valle(self, step: Step) -> None:
        """Register Lab-Valle 1.2 and write the evaluation that used it."""
        del step
        model = self._register("Lab-Valle 1.2")
        self.world.write(
            "evaluation",
            id=str(uuid.uuid4()),
            model=str(model),
            state="Finished",
            ran_at=to_column(self.world.clock.now() - dt.timedelta(days=7)),
        )

    @_step(
        Keyword.GIVEN,
        r"the expert Elisa Montero made MegaDetector v6 the current detector before any test",
    )
    def elisa_made_the_detector_current(self, step: Step) -> None:
        """Register MegaDetector v6 and make it the current model of its job."""
        del step
        self.world.choose_current(self._register("MegaDetector v6"))

    @_step(Keyword.GIVEN, r"nobody has evaluated, run or accepted MegaDetector v6 yet")
    def nobody_used_the_detector(self, step: Step) -> None:
        """Read that only its place as the current model keeps the detector."""
        del step
        used = self._uses(self.labels["MegaDetector v6"])
        assert not used & {ModelUseKind.EVALUATION, ModelUseKind.RUN, ModelUseKind.ACCEPTANCE}

    @_step(
        Keyword.GIVEN,
        r"SpeciesNet v4 names MegaDetector v6 as the detector whose boxes it reads",
    )
    def species_net_reads_the_detector(self, step: Step) -> None:
        """Register SpeciesNet v4, which reads the boxes of MegaDetector v6."""
        del step
        self._register("SpeciesNet v4")

    @_step(Keyword.WHEN, r"Bruno asks to delete Lab-Valle 1\.2")
    def asks_to_delete_lab_valle(self, step: Step) -> None:
        """Try the deletion."""
        del step
        self._try_to_delete("Lab-Valle 1.2")

    @_step(Keyword.WHEN, r"the same day Bruno asks to delete MegaDetector v6")
    def asks_to_delete_the_detector(self, step: Step) -> None:
        """Try the deletion."""
        del step
        self._try_to_delete("MegaDetector v6")

    def _try_to_delete(self, label: str) -> None:
        self.failure = None
        try:
            self.world.service.delete_model(PRACTITIONER, self.labels[label])
        except ModelInUse as error:
            self.failure = error

    @_step(Keyword.THEN, r"PACHA says that the model was evaluated, so it is kept")
    def says_it_was_evaluated(self, step: Step) -> None:
        """Read the uses of the model: one evaluation."""
        del step
        assert isinstance(self.failure, ModelInUse)
        assert self._uses(self.labels["Lab-Valle 1.2"]) == {ModelUseKind.EVALUATION}

    @_step(Keyword.THEN, r"PACHA says that its weights may go once it is Rejected")
    def says_the_weights_stay(self, step: Step) -> None:
        """Read that the weights are still there and the model is still Registered."""
        del step
        model = self.labels["Lab-Valle 1.2"]
        assert self.world.column(model, "weights_retired") == 0
        assert self.world.column(model, "state") == ModelState.REGISTERED.value

    @_step(
        Keyword.THEN,
        r"PACHA says that MegaDetector v6 is the current detector and that SpeciesNet v4 reads "
        r"its boxes, so it is kept",
    )
    def says_the_detector_is_in_use(self, step: Step) -> None:
        """Read the uses of the detector: its job and the classifier that reads it."""
        del step
        uses = self.world.service.list_model_uses(PRACTITIONER, self.labels["MegaDetector v6"])
        jobs = {use.job for use in uses if use.use_kind is ModelUseKind.CURRENT_MODEL_OF_JOB}
        readers = {
            use.other_model for use in uses if use.use_kind is ModelUseKind.DETECTOR_OF_CLASSIFIER
        }
        assert jobs == {OBSERVATION_TYPE}
        assert self.labels["SpeciesNet v4"] in readers

    @_step(Keyword.THEN, r"both models keep their records and their weights on every computer")
    def both_models_stay(self, step: Step) -> None:
        """Read that neither model has a removal and neither has retired weights."""
        del step
        assert not self.world.rows("SELECT 1 FROM model_removal")
        for label in ("Lab-Valle 1.2", "MegaDetector v6"):
            assert self.world.column(self.labels[label], "weights_retired") == 0


@contextmanager
def open_world(folder: Path) -> Iterator[ImportWorld]:
    """Open the practitioner's computer in the folder; the cloud store accepts each act at once.

    Its Field register holds two stations with one photo each, which arrived long ago.
    """
    with (
        ModelsWorld.open(folder, accepting=True) as world,
        Scene.open(folder / "register") as scene,
    ):
        register = scene.world
        hand(
            register,
            medium(register, 1, Placed(scene.first, sequence=40), 0),
            medium(register, 2, Placed(scene.second, sequence=41), 0),
        )
        arrive_waiting(register, minute=1)
        yield ImportWorld(world, _FieldRegister(scene))
