"""The catalogue of UC-49's scenarios, and the steps that read and change it.

A step that names an individual by its code finds the identifier that an earlier step gave it.
See tests/scenario_bindings/annotation/uc_49.py for what the world arranges and what waits.
"""

import dataclasses
import io
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Self

from PIL import Image

from pacha.annotation.errors import (
    IndividualsCannotMerge,
)
from pacha.annotation.service import Annotation
from pacha.media.adapters import LocalMediaStore
from pacha.media.local_copy import LocalCopy, brought_photo_path, stored_paths
from pacha.media.reactions import BroughtPhotoHandler
from pacha.models.reference_photos import PhotoPorts, ReferencePhotoChecks
from pacha.models.worker_messages import Detected, DetectedBox, Ended, JobKind, JobOutcome
from pacha.shared_kernel.dtos import (
    Box,
    CodeProposal,
    IndividualDetail,
    IndividualMerge,
    IndividualView,
    MergeRefusal,
    PhotoView,
)
from pacha.shared_kernel.enumerations import (
    FieldState,
    Flank,
    Role,
)
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    FieldOfASequenceId,
    IndividualId,
    MediaId,
    PersonId,
)
from pacha.shared_kernel.records import Record
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.annotation import KEY, PartitionWorld
from tests.support.catalogue import both_flanks
from tests.support.catalogue_scene import (
    sighting,
)
from tests.support.classification import DETECTOR, FakeModelFiles, add_current_detector
from tests.support.identification_queries import IdentifyingScene
from tests.support.media_world import MediaWorld, jpeg, local
from tests.support.models import KEY as MODELS_KEY
from tests.support.models import ModelsWorld
from tests.support.scenario_worlds import unknown_step

_ROLES: Final = {
    "Beatriz Lozano": Role.EXPERT,
    "Irene Vásquez": Role.EXPERT,
    "Valeria Montes": Role.COORDINATOR,
    "Lorena Castillo": Role.ANNOTATOR,
    "Samuel": Role.ANNOTATOR,
}
SIX: Final = (
    "pale spectacle marks",
    "torn left ear",
    "scar on the muzzle",
    "white chest band",
    "notched right ear",
    "bent tail",
)
_THRESHOLD: Final = 0.2
ERASURE_REASON: Final = "the park ranger asked for the photo to be erased"
_Handler = Callable[["CatalogueFlows", Step, re.Match[str]], bool | None]
_STEPS: Final[dict[Keyword, list[tuple[re.Pattern[str], _Handler]]]] = {
    keyword: [] for keyword in Keyword
}
CODE: Final = r"«(?P<code>Oso andino \d)»"


def _step(keyword: Keyword, pattern: str) -> Callable[[_Handler], _Handler]:
    def register(handler: _Handler) -> _Handler:
        _STEPS[keyword].append((re.compile(pattern), handler))
        return handler

    return register


def given_step(pattern: str) -> Callable[[_Handler], _Handler]:
    """Register the handler of a Given step.

    Args:
        pattern: A regular expression searched in the step's text. The first registered pattern
            that matches runs its handler.

    Returns:
        The decorator that registers the handler and gives it back.
    """
    return _step(Keyword.GIVEN, pattern)


def when_step(pattern: str) -> Callable[[_Handler], _Handler]:
    """Register the handler of a When step.

    Args:
        pattern: A regular expression searched in the step's text. The first registered pattern
            that matches runs its handler.

    Returns:
        The decorator that registers the handler and gives it back.
    """
    return _step(Keyword.WHEN, pattern)


def then_step(pattern: str) -> Callable[[_Handler], _Handler]:
    """Register the handler of a Then step, which says whether the outcome holds.

    Args:
        pattern: A regular expression searched in the step's text. The first registered pattern
            that matches runs its handler.

    Returns:
        The decorator that registers the handler and gives it back.
    """
    return _step(Keyword.THEN, pattern)


@dataclass
class CatalogueFlows:  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # One scene of the use case, which every group of steps shares.
    """The catalogue of the Andean bear, the people who keep it, and what a step did.

    Attributes:
        folder: The data folder of the scenario.
        scene: The expert's review batch with its individual field and the catalogue.
        people: The people that the steps named, by name.
        bears: The individuals that the steps named, by code.
        marks: The characteristics that the steps added, by wording.
        seen: What a step kept for a later one to compare with.
        refused: The refusal that the last act met, if it met one.
    """

    folder: Path
    scene: IdentifyingScene
    people: dict[str, PersonId] = field(default_factory=dict)
    bears: dict[str, IndividualId] = field(default_factory=dict)
    marks: dict[str, CharacteristicId] = field(default_factory=dict)
    seen: dict[str, Any] = field(default_factory=dict)
    refused: Exception | None = None

    @classmethod
    def on(cls, folder: Path, world: PartitionWorld) -> Self:
        """Take the batch in a fresh world.

        Args:
            folder: A folder of the scenario's own.
            world: A fresh world.

        Returns:
            The catalogue of the scenario.
        """
        scene = IdentifyingScene.take(world)
        # The organisation's sensitive list holds the Andean bear, so its individual field asks
        # the sensitive target of the default rule (D-727).
        with world.own.transaction() as connection:
            connection.execute("UPDATE species SET sensitive = 1")
        return cls(folder, scene)

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Run the handler of a step and give what a Then step checked.

        Args:
            keyword: The kind of step.
            step: The step.

        Returns:
            The handler's verdict; True for a step that only arranges or acts.
        """
        for pattern, handler in _STEPS[keyword]:
            found = pattern.search(step.text)
            if found is not None:
                return handler(self, step, found) is not False
        return unknown_step("UC-49", step)

    # --- What the steps share

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.scene.world

    @property
    def service(self) -> Annotation:
        """The service under test."""
        return self.world.service

    def who(self, name: str) -> PersonId:
        """Give the person of this name, made at the first step that names her."""
        if name not in self.people:
            self.people[name] = self.scene.person(name, _ROLES[name])
        return self.people[name]

    @property
    def expert(self) -> PersonId:
        """Irene Vásquez, who makes the acts that no step gives to another person."""
        return self.who("Irene Vásquez")

    def bear(
        self,
        code: str,
        *,
        by: str = "Irene Vásquez",
        **draft: Any,  # noqa: ANN401  # Passed through unchanged.
    ) -> IndividualId:
        """Save an individual of this code and land its records."""
        catalogue = self.scene.scene.catalogue
        self.bears[code] = catalogue.individual(catalogue.draft(code, **draft), expert=self.who(by))
        self.scene.land()
        return self.bears[code]

    def change(
        self,
        code: str,
        by: str,
        **parts: Any,  # noqa: ANN401  # Passed through unchanged.
    ) -> None:
        """Change an individual over its present version and land the records."""
        change = self.scene.scene.catalogue.change(self.bears[code], **parts)
        self.service.update_individual(self.who(by), change)
        self.scene.land()

    def mark(self, wording: str, by: str) -> CharacteristicId:
        """Add a characteristic to the species' list and land it."""
        self.marks[wording] = self.scene.scene.catalogue.characteristic(
            wording, expert=self.who(by)
        )
        self.scene.land()
        return self.marks[wording]

    def marked_bear(self, code: str) -> None:
        """Save an individual with a mark and a photo of each flank, seen at four stations."""
        mark = self.mark("spectacle marks", "Irene Vásquez")
        self.bear(code, characteristics=frozenset({mark}), photos=both_flanks())
        self.sightings(code, "EST07", "EST02", "EST04", "EST09")

    def sightings(self, code: str, *stations: str) -> None:
        """Arrange one sighting of the individual at each station."""
        for station in stations:
            sighting(self.world, self.bears[code], station=station)

    def view(self, code: str) -> IndividualView:
        """Read one individual as the catalogue shows it."""
        return self.service.get_individual(self.expert, self.bears[code])

    def detail(self, code: str) -> IndividualDetail:
        """Read one individual with its sightings."""
        return self.service.get_individual_detail(self.expert, self.bears[code])

    def open(self, code: str) -> None:
        """Open an individual from the catalogue's list, as the screen does."""
        assert code in self.listed()
        self.seen["opened"] = code
        self.detail(code)

    def shown(self) -> IndividualDetail:
        """Read again the individual that the last step opened."""
        return self.detail(self.seen["opened"])

    def marked(self) -> IndividualView:
        """Read the individual that the last step opened."""
        return self.shown().view

    def photo(self, code: str, flank: Flank) -> PhotoView:
        """Give the one reference photo of this flank."""
        (found,) = [each for each in self.view(code).photos if each.flank is flank]
        return found

    def listed(self) -> list[str]:
        """Give the codes of the catalogue's list."""
        species = self.scene.scene.catalogue.species
        return [each.code for each in self.service.list_individuals(self.expert, species, set())]

    def proposal(self, code: str) -> CodeProposal:
        """Ask which code follows a taken one."""
        species = self.scene.scene.catalogue.species
        return self.service.get_code_proposal(self.expert, species, code)

    def wordings(self) -> dict[CharacteristicId, str]:
        """Give the list of characteristics kept for the species."""
        species = self.scene.scene.catalogue.species
        found = self.service.list_characteristics(self.expert, species)
        return {each.characteristic: each.wording for each in found}

    def records(self, record_type: str) -> list[Record]:
        """Give the records of one type that the module wrote."""
        written = [record for act in self.world.outbox.appended for record in act]
        return [record for record in written if record.type == record_type]

    def field_state(self, row: FieldOfASequenceId) -> tuple[FieldState, float]:
        """Read the state and the lead of one field of a sequence."""
        ((state, lead),) = self.world.rows(
            "SELECT state, lead FROM field_of_a_sequence WHERE id = ?", str(row)
        )
        return FieldState(str(state)), float(str(lead))

    def answers(self) -> list[tuple[object, ...]]:
        """Read who answered what, and whether each answer counts."""
        return self.world.rows(
            "SELECT o.id, o.named_individual, a.classified_by, a.counted FROM observation o"
            " JOIN answer a ON a.id = o.id ORDER BY o.id"
        )

    def merge(self, kept: str, absorbed: str, by: str, *, description: str = "") -> None:
        """Merge two individuals and land the records."""
        merge = IndividualMerge(
            kept=self.bears[kept],
            absorbed=self.bears[absorbed],
            characteristics=self.view(kept).characteristics,
            description=description or self.view(absorbed).description,
        )
        self.seen["merge"] = merge
        self.service.merge_individuals(self.who(by), merge)
        self.scene.land()

    def try_merge(self) -> None:
        """Ask to merge the first two bears and keep the refusal."""
        first, second = self.bears["Oso andino 1"], self.bears["Oso andino 2"]
        self.seen["merge"] = IndividualMerge(
            kept=first, absorbed=second, characteristics=frozenset(), description="one bear"
        )
        try:
            self.service.merge_individuals(self.expert, self.seen["merge"])
        except IndividualsCannotMerge as refused:
            self.refused = refused

    def refusal(self) -> MergeRefusal | None:
        """Ask why the merge of the last request is refused."""
        return self.service.get_merge_refusal(self.expert, self.seen["merge"])

    def detects_no_person(self, photos: list[Record]) -> bool:
        """Let Models check the photos of these records, the detector's best person box weak."""
        with ModelsWorld.open(self.folder / f"models-{uuid.uuid4().hex}") as models:
            add_current_detector(models.own, threshold=_THRESHOLD)
            for record in photos:
                models.outbox.append(record)
            checks = ReferencePhotoChecks(
                models.own,
                PhotoPorts(
                    outbox=models.outbox,
                    clock=models.clock,
                    key=lambda: MODELS_KEY,
                    worker=models.worker,
                    model_files=FakeModelFiles(weights={DETECTOR: Path("detector.onnx")}),
                ),
            )
            sent = checks.start_owed()
            for sheet in models.worker.submitted:
                box = Box(bbox_x=0.1, bbox_y=0.1, bbox_width=0.5, bbox_height=0.5)
                # A person box just under the threshold of 0.2 marks nothing.
                weak = DetectedBox(box=box, category=1, score=_THRESHOLD - 0.01)
                checks.receive(
                    Detected(subject=sheet.subject, medium=sheet.media_paths[0], boxes=(weak,))
                )
                checks.receive(
                    Ended(subject=sheet.subject, outcome=JobOutcome.FINISHED, reason=None)
                )
            checks.deliver()
            marked = [r for r in models.outbox.waiting.made if r.type == "NotPublicMark"]
            asked = [Path(str(record.body["file"])) for record in photos]
            return (
                sent == len(photos)
                and not marked
                and [sheet.media_paths for sheet in models.worker.submitted]
                == [(path,) for path in asked]
                and all(sheet.kind is JobKind.CHECK_PHOTO for sheet in models.worker.submitted)
            )

    def kept_without_metadata(self, photos: list[Record]) -> bool:
        """Let Media keep the brought photos of these records, and read what it kept."""
        root = self.folder / f"media-{uuid.uuid4().hex}"
        with MediaWorld.open(root / "pacha", key=KEY) as media:
            store = LocalMediaStore(root / "store", stored_paths(media.own))
            media.ports = dataclasses.replace(media.ports, store=store)
            with media.own.transaction():
                for record in photos:
                    BroughtPhotoHandler(media.own).handle(record, None)
            kept = LocalCopy(media.own, media.ports).keep_brought_photos()
            files = [
                root / "store" / brought_photo_path(MediaId(uuid.UUID(str(record.body["medium"]))))
                for record in photos
            ]
            empty = []
            for file in files:
                with Image.open(io.BytesIO(file.read_bytes())) as photo:
                    empty.append(not dict(photo.getexif()))
            return kept == len(photos) and all(empty)


def camera_file(folder: Path, name: str) -> Path:
    """Write a photo from earlier files, with the camera's time and an invented GPS position.

    Args:
        folder: The folder that receives the file.
        name: The file's name.

    Returns:
        The file's path.
    """
    path = folder / name
    path.write_bytes(jpeg(local(2024, 3, 9, 17, 5), gps=True))
    return path
