"""The parts of UC-14's main flow that other modules serve: the upload and the models' run.

The Given that leaves only the species model turned on opens Models and datasets beside Media,
with a current detector and a current species model. The When that confirms the import then
starts the run that the import owes, and sends the card's files to a fake cloud store, so each
Then only reads.
"""

import uuid
from contextlib import ExitStack
from typing import Any, Final, NamedTuple

from pacha.media.shared_copies import shared_copy_of
from pacha.models.classification import CardClassifications
from pacha.shared_kernel.dtos import HeightBand, Position
from pacha.shared_kernel.enumerations import (
    SynchronisationScope,
    SynchronisationTrigger,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.files import Module, OwnFile, to_column
from pacha.shared_kernel.identifiers import CardId, ModelId, OrganisationId
from pacha.shared_kernel.views import MediaView, NightPlace, OwnerFile
from tests.support.classification import DETECTOR
from tests.support.founded_upload import founded_uploader
from tests.support.media_upload import FakeMediaFiles, InlineApart
from tests.support.media_world import MediaWorld
from tests.support.models import SPECIES
from tests.support.models_on_media import hold_copies, models_on
from tests.support.run_fields import FakeRunFields
from tests.support.synchronisation import FakeCloudStore
from tests.support.worker import FakeWorker

_SPECIES_MODEL: Final = ModelId(uuid.UUID("8b2f4c11-90ad-4a6e-9d11-52c0e0a7b7f3"))
_ORGANISATION: Final = OrganisationId(uuid.UUID("5c0e8a3b-2f71-4d96-b4a8-e13f6d9c0b27"))
CAM03_PLACE: Final = NightPlace(
    position=Position(latitude=-0.2, longitude=-78.3),
    band=HeightBand(from_metres=3000, to_metres=3500),
)
"""CAM03's generalised position and height band, invented, on the equator."""
_COORDINATORS: Final = "coordinators/"
_SHARED: Final = "shared/"


class _Models(NamedTuple):
    """Models and datasets as one computer runs it."""

    classifications: CardClassifications
    worker: FakeWorker
    own: OwnFile


class MainImport:
    """Models and datasets and the cloud store beside one import of Media."""

    def __init__(self, world: MediaWorld, stack: ExitStack) -> None:
        """Keep the computer's world and the stack that closes what a step opens.

        Args:
            world: The computer that imports.
            stack: Closes Models' file and the uploader at the scenario's end.
        """
        self._world = world
        self._stack = stack
        self._models: _Models | None = None
        self.originals: dict[str, bytes] = {}
        self.store = FakeCloudStore()

    def turn_on_the_species_model(self) -> None:
        """Make MegaDetector v6 and PACHA-Species v3 the current models; no other field runs."""
        models = _Models(
            *self._stack.enter_context(
                models_on(
                    self._world,
                    self._world.folder / "models",
                    fields=FakeRunFields(turned_on={SPECIES}),
                    extra_models=(_SPECIES_MODEL,),
                )
            )
        )
        self._models = models
        with models.own.transaction() as connection:
            connection.execute(
                "UPDATE model SET name = 'MegaDetector', version = 'v6' WHERE id = ?",
                (str(DETECTOR),),
            )
            connection.execute(
                "INSERT INTO model (id, name, version, local_use_only, imported_public,"
                " weights_retired, untested, state, jobs, mapped_value, stations_may_have_seen,"
                " organisation) VALUES (?, 'PACHA-Species', 'v3', 0, 1, 0, 0, 'Accepted', ?, ?,"
                " '[]', ?)",
                (str(_SPECIES_MODEL), to_column(frozenset({SPECIES})), "{}", str(_ORGANISATION)),
            )
            connection.execute(
                "INSERT INTO classifier (id, reads_detector) VALUES (?, ?)",
                (str(_SPECIES_MODEL), str(DETECTOR)),
            )
            connection.execute(
                "INSERT INTO job_setting (id, job, current_model) VALUES (?, ?, ?)",
                (str(uuid.uuid4()), str(SPECIES), str(_SPECIES_MODEL)),
            )

    def after_the_import(self) -> None:
        """Start the run that the import owes, and upload the card's files."""
        hold_copies(self._world.folder / "models", self._world)
        self._opened_models().classifications.start_owed()
        media = self._view()
        cards = [CardId(uuid.UUID(card.id)) for card in self._world.cards()]
        uploads = FakeMediaFiles()
        held = {str(path): content for path, content in self._world.store.copies.items()}
        for card in media.finished_cards(self._world.coordinator, cards):
            for medium in card.files:
                content = held[medium.store_path]
                uploads.add(medium, content)
                self.originals[medium.store_path] = content
        founder_folder = self._world.folder / "upload"
        founder_folder.mkdir()
        with founded_uploader(
            founder_folder, uploads, InlineApart(), self.store, shared_copy_of=shared_copy_of
        ) as founder:
            founder.service.synchronise(
                founder.person(),
                SynchronisationTrigger.REQUEST,
                SynchronisationScope.RECORDS_AND_MEDIA,
            )

    def _opened_models(self) -> "_Models":
        """Give Models and datasets, which the Given of the species model opened."""
        assert self._models is not None, "a Given turns on the species model first"
        return self._models

    def _view(self) -> MediaView:
        owner = OwnerFile.of(self._world.folder / "media", Module.MEDIA)
        # finished_cards reads Media's file alone, so the views of other modules stay unset.
        unset: Any = None
        return MediaView(owner, unset, unset, local_store=self._world.folder)

    def originals_only_to_the_coordinators(self) -> bool:
        """Tell whether each original lies in the coordinators' folder and in no shared file."""
        written = self.store.files
        shared = [content for path, content in written.items() if path.startswith(_SHARED)]
        private = [content for path, content in written.items() if path.startswith(_COORDINATORS)]
        originals = set(self.originals.values())
        return len(originals) > 0 and originals <= set(private) and originals.isdisjoint(shared)

    def shared_copies_without_tags(self) -> bool:
        """Tell whether the shared folder holds each original's copy without its GPS tags."""
        shared = {c for path, c in self.store.files.items() if path.startswith(_SHARED)}
        copies = {shared_copy_of(original) for original in self.originals.values()}
        return None not in copies and copies <= shared

    def classifying(self, sequences: int) -> bool:
        """Tell whether one task, which she can cancel, classifies the card with both models."""
        models = self._opened_models()
        rows = models.own.connection.execute(
            "SELECT m.name || ' ' || m.version FROM model_use u JOIN model m ON m.id = u.model"
        ).fetchall()
        media = self._world.card_media()
        tasks = [task for task in self._world.tasks() if task.kind is TaskKind.INFERENCE]
        return (
            sorted(name for (name,) in rows) == ["MegaDetector v6", "PACHA-Species v3"]
            and len({medium.sequence for medium in media}) == sequences
            and [len(sheet.media_paths) for sheet in models.worker.submitted] == [len(media)]
            and [task.state for task in tasks] == [TaskState.RUNNING]
        )

    def only_the_species_model(self) -> bool:
        """Tell whether the run holds the detector and the species model, and no other."""
        connection = self._opened_models().own.connection
        rows = connection.execute("SELECT model FROM model_use").fetchall()
        return {model for (model,) in rows} == {str(DETECTOR), str(_SPECIES_MODEL)}
