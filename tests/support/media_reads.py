"""The scene that the contract bindings of Media's queries on media share (UC-02 to UC-52).

A coordinator imports one invented card of three photos, the last with GPS. The first two share a
sequence and the third has its own. Each query then reads this one state, with the few changes that
its preconditions ask for, so every result has a figure to check: one photo damaged, one removed
from this computer, one unverified, and so on. The other modules' answers come from the world's
fake views (D-1038).
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.tables import CardMediumRow, CardRow, MediaShortfallRow
from pacha.shared_kernel.dtos import (
    FreeSpacePreview,
    FreeSpaceResult,
    ImportedCard,
    InferenceRequest,
    InferenceScope,
    MediaReference,
    MediaShortfall,
    MediaSummary,
    MediaTimeBounds,
    PartitionRequest,
    PartitionScope,
    PreparationProgress,
    PreparationStage,
    UnreadableMedium,
    UnverifiedSequence,
)
from pacha.shared_kernel.enumerations import (
    BatchKind,
    FileState,
    InferenceRunState,
    MediaFileStatus,
    MediaKind,
    MediaProblem,
    ScopeLevel,
    StageName,
)
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    ComputerKeyId,
    DatasetVersionId,
    FieldOfASequenceId,
    PersonId,
    SequenceId,
    SurveyId,
)
from tests.contract_bindings.media.free_space import FreeingWorld
from tests.contracts.operations.contract import Call, Clause
from tests.support.media import FakeAssignments
from tests.support.media_world import KEY
from tests.support.partition_data import request_of
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_scene_in

FIRST: Final = "IMG_0001.JPG"
"""The first photo of the card, which shares a sequence with the second."""

SECOND: Final = "IMG_0002.JPG"
"""The second photo, two seconds after the first."""

BATCH_CODE: Final = BatchCode("CAM03-0625-a71f")
"""The code of the open batch that the preview names."""

VERSION_NAME: Final = "sierra-2026-v1"
"""The dataset version that references the files."""

RUN_NAME: Final = "MegaDetector v6 large"
"""The run on this computer that reads the files."""

_BATCH: Final = BatchId(uuid.UUID(int=700))
_OTHER_BATCH: Final = BatchId(uuid.UUID(int=701))
_FIELD: Final = FieldOfASequenceId(uuid.UUID(int=702))
_SURVEY: Final = SurveyId(uuid.UUID(int=703))
_VERSION: Final = DatasetVersionId(uuid.UUID(int=704))


_ACTOR: Final = {
    "get_preparation_progress": "annotator",
    "list_field_missing_media": "expert",
    "list_sequence_media": "member",
    "get_media_reference": "member",
    "list_inference_missing_media": "member",
    "list_unreadable_media": "ml_practitioner",
}
"""The name of the argument that carries the person, for the operations that do not name a
coordinator."""


@dataclasses.dataclass
class MediaReadWorld:
    """The shared state of Media's queries on media, read by one operation's binding.

    Attributes:
        scene: The imported card.
        operation: The operation whose binding opened the world.
    """

    scene: RestoreScene
    operation: str

    def arrange(self, clause: Clause) -> Call:
        """Arrange the shared state, with the changes that the operation's reading needs.

        Args:
            clause: The clause under test; every clause of a query reads the same state.

        Returns:
            The call of the operation.
        """
        del clause
        if self.operation in {"list_free_space_previews", "get_free_space_result"}:
            return self._freeing()
        arrange, arguments = self._cases()[self.operation]
        arrange()
        actor = _ACTOR.get(self.operation, "coordinator")
        return Call(self.scene.world.service, {actor: self._person(), **arguments()})

    def _person(self) -> PersonId:
        return self.scene.world.coordinator

    def _sequence(self, name: str = FIRST) -> SequenceId:
        return SequenceId(uuid.UUID(self.scene.sequence_of(name).id))

    def _freeing(self) -> Call:
        """Back the card up, put it whole in the cloud store, and free it for the result."""
        call = FreeingWorld(self.scene).arrange(Clause.result("", ocl=""))
        queries = self.scene.world.queries
        queries.batches_here = (BATCH_CODE,)
        queries.versions = (VERSION_NAME,)
        queries.runs = (RUN_NAME,)
        if self.operation == "get_free_space_result":
            world = self.scene.world
            world.service.free_space(
                world.coordinator, ComputerKeyId(KEY), {self.scene.deployment()}
            )
            return Call(
                self.scene.world.service,
                {key: call.arguments[key] for key in ("coordinator", "this_computer")},
            )
        return call

    def _cases(self) -> dict[str, tuple[Callable[[], None], Callable[[], dict[str, object]]]]:
        """Give, for each operation, how it changes the card and what it is called with."""
        return {
            "get_media_time_bounds": (_nothing, lambda: {"deployment": self.scene.deployment()}),
            "get_preparation_progress": (
                self._stages,
                lambda: {"sequence": self._sequence()},
            ),
            "list_field_missing_media": (
                self._remove_second,
                lambda: {"field_of_a_sequence": _FIELD},
            ),
            "list_sequence_media": (self._damage_second, lambda: {"sequence": self._sequence()}),
            "get_media_reference": (
                _nothing,
                lambda: {
                    "sequence": self._sequence(),
                    "medium": self.scene.medium(SECOND),
                    "instant": None,
                },
            ),
            "list_imports": (self._unverify_gps, lambda: {"survey": _SURVEY}),
            "list_inference_missing_media": (
                self._remove_second,
                lambda: {"request": self._inference_request()},
            ),
            "list_media_shortfalls": (self._shortfalls, dict),
            "list_unreadable_media": (
                self._unreadable,
                lambda: {"dataset_version": _VERSION, "level": None},
            ),
            "list_unverified_sequences": (
                self._unverified,
                lambda: {"request": self._partition_request()},
            ),
        }

    def _stages(self) -> None:
        self.scene.world.queries.stages[self._sequence()] = (
            PreparationStage(
                stage=StageName.DETECTOR, usual_duration=dt.timedelta(seconds=4), done=True
            ),
            PreparationStage(
                stage=StageName.TRACKER, usual_duration=dt.timedelta(seconds=6), done=False
            ),
        )

    def _remove_second(self) -> None:
        world = self.scene.world
        world.queries.field_sequences[_FIELD] = self._sequence()
        world.store.remove_file(self.scene.medium(SECOND))

    def _damage_second(self) -> None:
        self.scene.set_state(SECOND, FileState.IN_THE_RECYCLE_BIN, "importada por error")

    def _unverify_gps(self) -> None:
        world = self.scene.world
        card = self.scene.backups.card()
        world.queries.surveys[_SURVEY] = {self.scene.deployment()}
        world.queries.run_states[card] = InferenceRunState.FINISHED
        self.scene.set_state(GPS_PHOTO, FileState.UNVERIFIED)

    def _inference_request(self) -> InferenceRequest:
        scope = InferenceScope(
            cards=frozenset({self.scene.backups.card()}),
            deployments=frozenset(),
            survey=None,
            batches=frozenset(),
        )
        return InferenceRequest(scope=scope, named_model=None)

    def _shortfalls(self) -> None:
        world = self.scene.world
        with world.own.transaction():
            for batch, waiting in ((_BATCH, 24), (_OTHER_BATCH, 3)):
                # pylint: disable-next=no-value-for-parameter  # Peewee fills the database in.
                MediaShortfallRow.insert(
                    person=str(self._person()),
                    batch=str(batch),
                    assignment=str(uuid.uuid4()),
                    computer=str(uuid.uuid4()),
                    sequences_waiting=waiting,
                    room_needed=1_800_000_000,
                    room_free_above_floor=0,
                ).execute()
        # Only the first batch's assignment is still open, so the second report no longer counts.
        assignments = world.ports.assignments
        assert isinstance(assignments, FakeAssignments), "the world serves Annotation's takes"
        # pylint: disable-next=no-member  # The assert above narrows the port to the fake.
        assignments.open.add((self._person(), _BATCH))

    def _unreadable(self) -> None:
        world = self.scene.world
        self.scene.set_state(FIRST, FileState.UNREADABLE, "no se abre")
        world.store.remove_file(self.scene.medium(GPS_PHOTO))
        world.queries.version_media[_VERSION, None] = {
            self.scene.medium(name) for name in (FIRST, SECOND, GPS_PHOTO)
        }

    def _unverified(self) -> None:
        self.scene.world.queries.partition = {self._sequence(), self._sequence(GPS_PHOTO)}
        self.scene.set_state(SECOND, FileState.UNVERIFIED)
        self.scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")

    def _partition_request(self) -> PartitionRequest:
        scope = PartitionScope(
            kind=BatchKind.ANNOTATION,
            level=ScopeLevel.DEPLOYMENTS,
            survey=None,
            stations=frozenset(),
            deployments=frozenset({self.scene.deployment()}),
            prioritised_set=None,
            batches=frozenset(),
        )
        return request_of(scope, frozenset())

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read each precondition in the arranged state.

        Args:
            precondition: The precondition.
            call: The arranged call.

        Returns:
            Whether the precondition holds.
        """
        world = self.scene.world
        arguments = call.arguments
        if precondition.identifier == "P1":
            return arguments[_ACTOR.get(self.operation, "coordinator")] == world.coordinator
        known: dict[str, Callable[[], bool]] = {
            "get_media_time_bounds": lambda: arguments["deployment"] == self.scene.deployment(),
            "get_preparation_progress": lambda: arguments["sequence"] in self._sequences(),
            "list_field_missing_media": lambda: (
                arguments["field_of_a_sequence"] in world.queries.field_sequences
            ),
            "list_sequence_media": lambda: arguments["sequence"] in self._sequences(),
            "get_media_reference": lambda: self._reference_precondition(precondition, arguments),
            "list_imports": lambda: arguments["survey"] in world.queries.surveys,
            "list_inference_missing_media": lambda: self._asks_for_the_card(arguments),
            "list_unreadable_media": lambda: (
                (arguments["dataset_version"], None) in world.queries.version_media
            ),
            "list_unverified_sequences": lambda: True,
            "list_free_space_previews": lambda: self._freeing_precondition(precondition, arguments),
            "get_free_space_result": lambda: arguments["this_computer"] == KEY,
        }
        return known[self.operation]()

    def _asks_for_the_card(self, arguments: object) -> bool:
        assert isinstance(arguments, Mapping)
        request = arguments["request"]
        assert isinstance(request, InferenceRequest)
        return request.scope.cards == frozenset({self.scene.backups.card()})

    def _sequences(self) -> set[SequenceId]:
        return {self._sequence(), self._sequence(GPS_PHOTO)}

    def _reference_precondition(self, precondition: Clause, arguments: object) -> bool:
        assert isinstance(arguments, Mapping)
        if precondition.identifier == "P2":
            return bool(arguments["sequence"] in self._sequences())
        if precondition.identifier == "P3":
            return bool(arguments["medium"] == self.scene.medium(SECOND))
        return arguments["instant"] is None

    def _freeing_precondition(self, precondition: Clause, arguments: object) -> bool:
        assert isinstance(arguments, Mapping)
        if precondition.identifier == "P2":
            return bool(arguments["this_computer"] == KEY)
        return bool(arguments["deployments"] == {self.scene.deployment()})

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result against the figures of the arranged state.

        Args:
            clause: The result clause.
            call: The arranged call.
            result: The query's result.

        Returns:
            Whether the result follows the contract's definition in this state.
        """
        del clause, call
        expected: dict[str, Callable[[], object]] = {
            "get_media_time_bounds": self._bounds,
            "get_preparation_progress": self._progress,
            "list_field_missing_media": lambda: [
                self._summary(SECOND, MediaFileStatus.NOT_ON_THIS_COMPUTER)
            ],
            "list_sequence_media": lambda: [
                self._summary(FIRST, None),
                self._summary(SECOND, MediaFileStatus.IN_RECYCLE_BIN),
            ],
            "get_media_reference": lambda: MediaReference(
                medium=self.scene.medium(SECOND), instant=None
            ),
            "list_imports": self._imports,
            "list_inference_missing_media": lambda: [self.scene.medium(SECOND)],
            "list_media_shortfalls": lambda: [
                MediaShortfall(
                    person=self._person(),
                    batch=_BATCH,
                    sequences_waiting=24,
                    room_needed=1_800_000_000,
                    room_free_above_floor=0,
                )
            ],
            "list_unreadable_media": lambda: [
                UnreadableMedium(medium=self.scene.medium(FIRST), problem=MediaProblem.UNREADABLE),
                UnreadableMedium(
                    medium=self.scene.medium(GPS_PHOTO), problem=MediaProblem.NOT_ON_THIS_COMPUTER
                ),
            ],
            "list_unverified_sequences": self._unverified_sequences,
            "list_free_space_previews": self._previews,
            "get_free_space_result": self._freed,
        }
        return result == expected[self.operation]()

    def _row(self, name: str) -> CardMediumRow:
        with self.scene.world.own.bound():
            return CardMediumRow.get(CardMediumRow.id == str(self.scene.medium(name)))

    def _taken(self, name: str) -> dt.datetime:
        return dt.datetime.fromisoformat(self._row(name).timestamp)

    def _summary(self, name: str, status: MediaFileStatus | None) -> MediaSummary:
        return MediaSummary(
            medium=self.scene.medium(name),
            kind=MediaKind.STILL,
            taken_at=self._taken(name),
            status=status,
            duration=None,
        )

    def _bounds(self) -> MediaTimeBounds:
        confirmed = [
            self._taken(name)
            for name in (FIRST, SECOND, GPS_PHOTO)
            if self._row(name).time_confirmed
        ]
        return MediaTimeBounds(
            first_medium_time=self._taken(FIRST),
            last_confirmed_medium_time=max(confirmed, default=None),
            card=self.scene.world.cards()[0].label if confirmed else None,
        )

    @staticmethod
    def _progress() -> PreparationProgress:
        return PreparationProgress(
            stages=(
                PreparationStage(
                    stage=StageName.DETECTOR, usual_duration=dt.timedelta(seconds=4), done=True
                ),
                PreparationStage(
                    stage=StageName.TRACKER, usual_duration=dt.timedelta(seconds=6), done=False
                ),
            ),
            stages_left=1,
        )

    def _imports(self) -> list[ImportedCard]:
        world = self.scene.world
        with world.own.bound():
            card = CardRow.get(CardRow.id == str(self.scene.backups.card()))
            media = [world.media_by_name()[name] for name in (FIRST, SECOND, GPS_PHOTO)]
        period = json.loads(card.period)
        last = max(media, key=lambda row: (row.imported_at, row.id))
        return [
            ImportedCard(
                card=self.scene.backups.card(),
                deployment=self.scene.deployment(),
                period_start=dt.datetime.fromisoformat(period["start"]).date(),
                period_end=dt.datetime.fromisoformat(period["end"]).date(),
                imported_by=PersonId(uuid.UUID(last.imported_by)),
                imported_at=dt.datetime.fromisoformat(last.imported_at),
                computer=str(KEY),
                sequences=2,
                media_unverified=1,
                model_run=InferenceRunState.FINISHED,
            )
        ]

    def _unverified_sequences(self) -> list[UnverifiedSequence]:
        found = [
            UnverifiedSequence(
                sequence=self._sequence(SECOND),
                medium=self.scene.medium(SECOND),
                problem=MediaProblem.UNVERIFIED,
            ),
            UnverifiedSequence(
                sequence=self._sequence(GPS_PHOTO),
                medium=self.scene.medium(GPS_PHOTO),
                problem=MediaProblem.UNREADABLE,
            ),
        ]
        return sorted(found, key=lambda item: str(item.sequence))

    def _previews(self) -> list[FreeSpacePreview]:
        world = self.scene.world
        sizes = [int(world.media_by_name()[name].size_bytes) for name in (FIRST, SECOND, GPS_PHOTO)]
        return [
            FreeSpacePreview(
                deployment=self.scene.deployment(),
                files_here=3,
                size_here=sum(sizes),
                files_without_verified_backup=(),
                files_without_whole_cloud_copy=(),
                open_batches_here=(BATCH_CODE,),
                dataset_versions=(VERSION_NAME,),
                runs_reading=(RUN_NAME,),
            )
        ]

    def _freed(self) -> FreeSpaceResult:
        world = self.scene.world
        sizes = [int(world.media_by_name()[name].size_bytes) for name in (FIRST, SECOND, GPS_PHOTO)]
        return FreeSpaceResult(
            removed_files=3,
            files_still_here=0,
            space_freed=sum(sizes),
            kept_files=(),
            interrupted_by=None,
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list, the places and the cloud."""
        return self.scene.snapshot()


def _nothing() -> None:
    """Leave the imported card as it is."""


@contextmanager
def media_read_world(folder: Path, operation: str) -> Iterator[MediaReadWorld]:
    """Open the shared world of Media's queries on media for one operation.

    Args:
        folder: A folder of the test's own.
        operation: The operation whose binding opens it.

    Yields:
        The world.
    """
    with restore_scene_in(folder) as scene:
        yield MediaReadWorld(scene, operation)
