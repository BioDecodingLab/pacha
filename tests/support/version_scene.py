"""The scene that the tests of the dataset versions' lists and summary share (UC-08, UC-38).

The scene saves two versions of one line through ModelsWorld: a first one drawn afresh, which a
training run and an evaluation rest on, and a second one that extends it. It then gives the report
and the summary that the contract asks for, written out from the rows and fakes that the scene
arranged and never read back through the code under test. Every person, station and name is
invented (D-1082).
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

from pacha.models.datasets import DetectorDrawn
from pacha.models.ports import VersionAuthor
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import (
    DeletionBlocker,
    EvidenceLevel,
    ModelState,
    Role,
    SplitNoteKind,
    SplitPart,
)
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    DeploymentId,
    DetectorId,
    EvaluationId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    StationId,
    TrainingRunId,
)
from tests.support.datasets import SURVEY, category, generate, scope, station_id
from tests.support.models import COORDINATOR, PRACTITIONER, SPECIES, ModelsWorld
from tests.support.version_views import category_count

LINE: Final = "highland-2026"
BEHAVIOUR: Final = ObservationFieldId(uuid.UUID(int=44))
STATIONS: Final = 12
FIRST_CATEGORY: Final = category(1)
SECOND_CATEGORY: Final = category(2)


def station_name(number: int) -> str:
    """Give the code that the fake views show for the station with a number."""
    return f"ST{number:02d}"


def observation(number: int) -> ObservationId:
    """Give the answer that ``tests.support.datasets.station`` makes for a station's sequence."""
    return ObservationId(uuid.UUID(int=30_000_000 + number * 10_000))


@dataclasses.dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each thing a test reads.
class VersionScene:
    """Two versions of one line, and the work that rests on the first.

    Attributes:
        first: The version drawn afresh by an ML practitioner, which a run and an evaluation rest
            on, and which the second version extends.
        second: The version that a coordinator saved by extending the first.
        model: The model that the run made and the evaluation judged.
        run: The training run on the first version.
        evaluation: The evaluation on the first version.
        detector: The detector that drew the boxes.
    """

    first: DatasetVersionId
    second: DatasetVersionId
    model: ModelId
    run: TrainingRunId
    evaluation: EvaluationId
    detector: ModelId


def version_scene(world: ModelsWorld) -> VersionScene:
    """Save the two versions and the work on the first, and set what the views say.

    Args:
        world: The world whose Models file and views receive the scene.

    Returns:
        The identifiers of what the scene arranged.
    """
    detector = world.detector("MegaDetector")
    content = dataclasses.replace(
        scope(STATIONS, categories=(1, 2)),
        detectors=(DetectorDrawn(DetectorId(detector), 0.2, 4120),),
    )
    views = world.versions
    views.authors[PRACTITIONER] = VersionAuthor("Kofi", Role.ML_PRACTITIONER)
    views.authors[COORDINATOR] = VersionAuthor("Alma", Role.COORDINATOR)
    views.names[SPECIES] = "Especie"
    views.names[BEHAVIOUR] = "Comportamiento"
    for number in range(1, STATIONS + 1):
        views.values[observation(number)] = (
            SPECIES,
            FIRST_CATEGORY if number % 2 else SECOND_CATEGORY,
        )
    first = generate(world, member=PRACTITIONER, line_name=LINE, content=content)
    second = generate(world, member=COORDINATOR, line_name=None, parent_version=first)
    model = world.detector("Trained detector", size="MDV6-mit-yolov9-e")
    run = TrainingRunId(uuid.uuid4())
    evaluation = EvaluationId(uuid.uuid4())
    world.write(
        "training_run",
        id=str(run),
        model=str(model),
        dataset_version=str(first),
        state="Finished",
        configured_at="2026-01-01T00:00:00+00:00",
    )
    world.write(
        "evaluation",
        id=str(evaluation),
        model=str(model),
        dataset_version=str(first),
        state="Finished",
        ran_at="2026-01-02T00:00:00+00:00",
    )
    return VersionScene(first, second, model, run, evaluation, detector)


def saved_on(world: ModelsWorld, version: DatasetVersionId) -> dt.datetime:
    """Read the instant that a version was saved at, from its row."""
    ((saved_at,),) = world.rows("SELECT saved_at FROM dataset_version WHERE id = ?", str(version))
    return dt.datetime.fromisoformat(str(saved_at))


def hash_of(world: ModelsWorld, version: DatasetVersionId) -> str:
    """Read a version's hash from its row."""
    ((found,),) = world.rows("SELECT hash FROM dataset_version WHERE id = ?", str(version))
    return str(found)


def groups_of(world: ModelsWorld, version: DatasetVersionId) -> dict[int, int]:
    """Read the group of each station of a version, by the station's number."""
    rows = world.rows(
        'SELECT station, "group" FROM station_placement WHERE dataset_version = ?', str(version)
    )
    return {uuid.UUID(str(station)).int - 1000: int(str(group)) for station, group in rows}


def counts_of_the_scene() -> tuple[dtos.CategoryCount, ...]:
    """Give the examples per category that the scene's answers carry: six of each."""
    return tuple(
        category_count(SPECIES, str(value), STATIONS // 2)
        for value in sorted((FIRST_CATEGORY, SECOND_CATEGORY), key=str)
    )


def _part(group: int) -> SplitPart:
    """Give the part of the split that a group makes (D-658, D-819)."""
    return {1: SplitPart.UNSEEN, 2: SplitPart.VALIDATION}.get(group, SplitPart.TAUGHT)


def expected_report(
    world: ModelsWorld, scene: VersionScene, version: DatasetVersionId
) -> dtos.DatasetVersionReport:
    """Write out the report that the contract gives for one of the scene's two versions."""
    is_first = version == scene.first
    saved = saved_on(world, version)
    groups = groups_of(world, version)
    kept = sorted(station_name(number) for number, group in groups.items() if group == 1)
    parts = tuple(
        dtos.StationPart(
            station=station_name(number),
            locality=f"localidad {number}",
            part=_part(groups[number]),
        )
        for number in sorted(groups, key=station_name)
    )
    return dtos.DatasetVersionReport(
        version=version,
        name=f"{LINE}-v{1 if is_first else 2}",
        hash=hash_of(world, version),
        line=LINE,
        parent=None if is_first else f"{LINE}-v1",
        replaces_line=None,
        generated_on=saved.date(),
        generated_by="Kofi" if is_first else "Alma",
        generated_by_role=Role.ML_PRACTITIONER if is_first else Role.COORDINATOR,
        request=None,
        scope=dtos.DatasetScope(
            surveys=frozenset({SURVEY}),
            deployments=frozenset(
                DeploymentId(uuid.UUID(int=2000 + number)) for number in range(1, STATIONS + 1)
            ),
            period=None,
        ),
        target_fields=("Especie",),
        other_fields=("Comportamiento",),
        evidence_level=EvidenceLevel.FINAL_FIELDS,
        detector=dtos.DetectorUsed(detector="MegaDetector", threshold=0.2),
        media_showing_people=0,
        categories=counts_of_the_scene(),
        stations=parts,
        runs=(
            (
                dtos.RunOfVersion(
                    run=scene.run, model="Trained detector", model_state=ModelState.REGISTERED
                ),
            )
            if is_first
            else ()
        ),
        evaluations=(
            (dtos.EvaluationOfVersion(evaluation=scene.evaluation, model="Trained detector"),)
            if is_first
            else ()
        ),
        deletable=not is_first,
        deletion_blockers=(
            (
                DeletionBlocker.TRAINING_RUN_NAMES_VERSION,
                DeletionBlocker.EVALUATION_RESTS_ON_VERSION,
                DeletionBlocker.ANOTHER_VERSION_EXTENDS_IT,
            )
            if is_first
            else ()
        ),
        labels_changed=0,
        media_moved=(),
        restricted_fields=(),
        blanked_values=0,
        split_notes=(
            dtos.SplitNote(
                kind=SplitNoteKind.NO_AGREEMENT_FIGURE, category=None, station=None, test_share=None
            ),
        ),
        changes_from_parent=None
        if is_first
        else dtos.ParentChanges(
            categories_added=(),
            categories_removed=(),
            examples=tuple(
                dtos.ExamplesChange(
                    category=value, in_parent=STATIONS // 2, in_version=STATIONS // 2
                )
                for value in sorted((FIRST_CATEGORY, SECOND_CATEGORY), key=str)
            ),
            kept_stations=tuple(kept),
            new_stations=(),
            answers_used=STATIONS,
        ),
        no_longer_in_use=is_first,
        absent_media=None,
    )


def expected_summary(world: ModelsWorld, scene: VersionScene) -> dtos.DatasetVersionSummary:
    """Write out the summary that the contract gives for the line's newest version, the second."""
    rows = world.rows(
        'SELECT station, "group", draw_order FROM station_placement WHERE dataset_version = ?'
        " ORDER BY draw_order",
        str(scene.second),
    )
    placed = [(uuid.UUID(str(station)), int(str(group))) for station, group, _ in rows]
    stations = sorted((StationId(station), group) for station, group in placed)
    by_group: dict[int, set[StationId]] = {}
    for station, group in stations:
        by_group.setdefault(group, set()).add(station)
    return dtos.DatasetVersionSummary(
        version=scene.second,
        line=LINE,
        number=2,
        hash=hash_of(world, scene.second),
        parent_version=scene.first,
        author=COORDINATOR,
        target_fields=frozenset({SPECIES}),
        categories=counts_of_the_scene(),
        split=dtos.SplitPreview(
            held_back_stations=frozenset(by_group[1]),
            groups=tuple(
                dtos.StationGroup(group=group, stations=frozenset(found))
                for group, found in sorted(by_group.items())
            ),
            station_places=tuple(
                dtos.DatasetStationPlace(
                    station=station_id(number),
                    locality=f"localidad {number}",
                    habitat="hábitat 1",
                )
                for number in sorted(range(1, STATIONS + 1), key=lambda n: str(station_id(n)))
            ),
            checks_passed=frozenset(),
            draws_made=0,
            random_order=tuple(StationId(station) for station, _ in placed),
        ),
        agreement=(),
        media_excluded=(),
        frames_per_second=1.0,
        crops_per_track=40,
        detectors=(dtos.DetectorUse(detector=scene.detector, threshold=0.2, sequences_drawn=4120),),
        evidence_level=EvidenceLevel.FINAL_FIELDS,
        no_test_at_new_place=False,
    )
