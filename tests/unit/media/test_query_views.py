"""Media's adapter hands each read to the view that owns the data and shapes the answer (QR1).

Each view here gives a fixed answer and keeps what it was asked, as the owner's view will once its
task writes its body. The tests check what reaches the view and what comes back, so a view that is
built later reaches Media's queries with no change in the adapter (C13 of D-1066).
"""

import datetime as dt
import types
import uuid
from pathlib import Path
from typing import cast

from pacha.media.query_views import MediaQueryViews, run_name
from pacha.shared_kernel.dtos import PartitionScope, PreparationStage
from pacha.shared_kernel.enumerations import (
    EvaluationLevel,
    InferenceRunState,
    StageName,
)
from pacha.shared_kernel.identifiers import (
    BatchCode,
    CardId,
    ComputerKeyId,
    DatasetVersionId,
    MediaId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.views import (
    BatchView,
    DatasetVersion,
    DatasetVersionView,
    FieldOfASequenceView,
    InferenceRun,
    InferenceRunView,
    OwnerFile,
    SurveyView,
)
from tests.support.annotation import station_scope
from tests.support.partition_data import request_of

_UNUSED = OwnerFile(Path("unused.sqlite3"))
_COORDINATOR = PersonId(uuid.uuid4())
_COMPUTER = ComputerKeyId("computer-key")
_MEDIA = frozenset(MediaId(uuid.uuid4()) for _ in range(3))


class _Batches(BatchView):  # pylint: disable=abstract-method  # It answers the two reads that Media makes.
    """Annotation's view, which gives the sequences and batches that the test chose."""

    def __init__(self) -> None:
        super().__init__(_UNUSED)
        self.scopes: list[PartitionScope] = []
        self.needing: list[tuple[set[MediaId], PersonId]] = []
        self.sequences: set[SequenceId] = set()
        self.codes: list[BatchCode] = []

    def scope_sequences(self, scope: PartitionScope) -> set[SequenceId]:
        self.scopes.append(scope)
        return self.sequences

    def open_batches_needing_here(
        self, media: set[MediaId], coordinator: PersonId
    ) -> list[BatchCode]:
        self.needing.append((media, coordinator))
        return self.codes


class _Versions(DatasetVersionView):  # pylint: disable=abstract-method  # It answers the two reads that Media makes.
    """The view of the dataset versions, which gives the versions that the test chose."""

    def __init__(self) -> None:
        super().__init__(_UNUSED)
        self.levels: list[tuple[DatasetVersionId, EvaluationLevel | None]] = []
        self.referencing_media: list[set[MediaId]] = []
        self.media: set[MediaId] = set()
        self.versions: list[DatasetVersion] = []

    def media_for_level(
        self, dataset_version: DatasetVersionId, level: EvaluationLevel | None
    ) -> set[MediaId]:
        self.levels.append((dataset_version, level))
        return self.media

    def referencing(self, media: set[MediaId]) -> list[DatasetVersion]:
        self.referencing_media.append(media)
        return self.versions


class _Runs(InferenceRunView):  # pylint: disable=abstract-method  # It answers the three reads that Media makes.
    """The view of the runs, which gives the stages, states and runs that the test chose."""

    def __init__(self) -> None:
        super().__init__(_UNUSED)
        self.stages: list[PreparationStage] = []
        self.state: InferenceRunState | None = None
        self.reading: list[InferenceRun] = []
        self.reading_asked: list[tuple[set[MediaId], ComputerKeyId]] = []

    def stages_of(self, sequence: SequenceId) -> list[PreparationStage]:
        del sequence
        return self.stages

    def state_after(self, card: CardId) -> InferenceRunState:
        del card
        if self.state is None:
            message = "no run covered the card"
            raise LookupError(message)
        return self.state

    def reading_on_this_computer(
        self, media: set[MediaId], this_computer: ComputerKeyId
    ) -> list[InferenceRun]:
        self.reading_asked.append((media, this_computer))
        return self.reading


def _adapter(
    batches: _Batches | None = None,
    versions: _Versions | None = None,
    runs: _Runs | None = None,
) -> MediaQueryViews:
    return MediaQueryViews(
        FieldOfASequenceView(_UNUSED),
        SurveyView(_UNUSED),
        batches or _Batches(),
        versions or _Versions(),
        runs or _Runs(),
    )


def _run(state: InferenceRunState, sequences: int) -> InferenceRun:
    # The adapter reads only a run's state and its sequences, so a stand-in with those two serves.
    return cast(
        "InferenceRun",
        types.SimpleNamespace(
            state=state,
            covered_sequences=frozenset(SequenceId(uuid.uuid4()) for _ in range(sequences)),
        ),
    )


def _version(name: str) -> DatasetVersion:
    # The adapter reads only a version's name, so a stand-in with that one serves.
    return cast("DatasetVersion", types.SimpleNamespace(name=name))


def test_a_partition_request_reaches_the_view_as_its_scope_and_gives_its_sequences() -> None:
    batches = _Batches()
    batches.sequences = {SequenceId(uuid.uuid4())}
    request = request_of(station_scope(), frozenset())

    found = _adapter(batches).sequences_in(request)

    assert found == batches.sequences
    assert batches.scopes == [request.scope]


def test_the_media_of_a_version_come_for_the_level_that_the_read_asks() -> None:
    versions = _Versions()
    versions.media = set(_MEDIA)
    version = DatasetVersionId(uuid.uuid4())

    found = _adapter(versions=versions).media_of_version(version, EvaluationLevel.DESIGNS_A_AND_B)

    assert found == set(_MEDIA)
    assert versions.levels == [(version, EvaluationLevel.DESIGNS_A_AND_B)]


def test_the_stages_of_a_sequence_keep_the_order_that_the_view_gives() -> None:
    runs = _Runs()
    runs.stages = [
        PreparationStage(stage=stage, usual_duration=dt.timedelta(seconds=seconds), done=done)
        for stage, seconds, done in (
            (StageName.DETECTOR, 4, True),
            (StageName.TRACKER, 2, False),
        )
    ]

    stages = _adapter(runs=runs).stages_of(SequenceId(uuid.uuid4()))

    assert stages == tuple(runs.stages)


def test_a_card_gives_the_state_of_its_run_and_none_when_no_run_covered_it() -> None:
    runs = _Runs()
    adapter = _adapter(runs=runs)
    card = CardId(uuid.uuid4())

    without = adapter.run_state_after(card)
    runs.state = InferenceRunState.RUNNING
    with_run = adapter.run_state_after(card)

    assert (without, with_run) == (None, InferenceRunState.RUNNING)


def test_the_batches_that_need_some_files_come_as_codes_of_the_coordinators_own() -> None:
    batches = _Batches()
    batches.codes = [BatchCode("RIO03-0625-a71f"), BatchCode("RIO03-0625-b82e")]

    codes = _adapter(batches).batches_needing_here(_MEDIA, _COORDINATOR)

    assert codes == tuple(batches.codes)
    assert batches.needing == [(set(_MEDIA), _COORDINATOR)]


def test_the_versions_that_hold_some_files_come_by_their_names() -> None:
    versions = _Versions()
    versions.versions = [_version("sierra-2026-v1"), _version("sierra-2026-v2")]

    names = _adapter(versions=versions).versions_referencing(_MEDIA)

    assert names == ("sierra-2026-v1", "sierra-2026-v2")
    assert versions.referencing_media == [set(_MEDIA)]


def test_the_runs_that_read_some_files_come_by_their_names_on_this_computer() -> None:
    runs = _Runs()
    runs.reading = [_run(InferenceRunState.RUNNING, 3), _run(InferenceRunState.QUEUED, 1)]

    names = _adapter(runs=runs).runs_reading_here(_MEDIA, _COMPUTER)

    assert names == ("Running over 3 sequences", "Queued over 1 sequences")
    assert runs.reading_asked == [(set(_MEDIA), _COMPUTER)]


def test_a_run_is_named_by_its_state_and_the_number_of_sequences_it_covers() -> None:
    assert run_name(_run(InferenceRunState.RUNNING, 5870)) == "Running over 5870 sequences"
