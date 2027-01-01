"""The reads that Annotation and Models make of each other's real SQLite files (D-1057).

The acts that write an acceptance and its withdrawal are not built yet, so the tests arrange the
rows of the file. The view opens the file read-only and needs no worker (D-1058).
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path

from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.models.run_fields import AnnotationRunFields
from pacha.models.tables import open_own_file
from pacha.shared_kernel.enumerations import FieldKind, InferenceRunState
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    PersonId,
)
from pacha.shared_kernel.model_results import RunSettings
from pacha.shared_kernel.views import ModelsView, OwnerFile
from tests.support.classification import add_current_detector

_TAPIR = FieldValueId(uuid.UUID(int=1))
_GUAN = FieldValueId(uuid.UUID(int=2))
_PUMA = FieldValueId(uuid.UUID(int=3))
_OCELOT = FieldValueId(uuid.UUID(int=4))


def _accept(
    own: OwnFile, model: ModelId, categories: dict[FieldValueId, tuple[float | None, bool]]
) -> dict[FieldValueId, str]:
    """Write an acceptance whose categories carry a threshold and the automated mark."""
    decision = str(uuid.uuid4())
    rows = {value: str(uuid.uuid4()) for value in categories}
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO model_decision (id, decided_at, decided_by, model)"
            " VALUES (?, '2030-03-14T10:00:00+00:00', ?, ?)",
            (decision, str(uuid.uuid4()), str(model)),
        )
        for value, (threshold, automated) in categories.items():
            connection.execute(
                "INSERT INTO accepted_category (id, acceptance, category, threshold,"
                " threshold_unchecked, test_tracks, automated) VALUES (?, ?, ?, ?, 0, 40, ?)",
                (rows[value], decision, str(value), threshold, int(automated)),
            )
    return rows


def _withdraw(own: OwnFile, category_row: str) -> None:
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO automation_withdrawal (id, withdrawn_at, reasons, withdrawn_by,"
            " accepted_category) VALUES (?, '2030-03-14T11:00:00+00:00', 'una foto corregida',"
            " ?, ?)",
            (str(uuid.uuid4()), str(uuid.uuid4()), category_row),
        )


def test_a_current_model_automates_the_categories_that_no_expert_withdrew(tmp_path: Path) -> None:
    current, superseded = ModelId(uuid.uuid4()), ModelId(uuid.uuid4())
    with open_own_file(tmp_path) as own:
        add_current_detector(own, model=current)
        # The ocelot has no threshold, as after «Sin proponer», so no probability can reach one.
        rows = _accept(
            own,
            current,
            {
                _TAPIR: (0.55, True),
                _GUAN: (0.7, True),
                _PUMA: (0.6, False),
                _OCELOT: (None, True),
            },
        )
        _accept(own, superseded, {_TAPIR: (0.4, True)})
        view = ModelsView(OwnerFile.of(tmp_path, Module.MODELS))
        before = view.automated_categories()

        _withdraw(own, rows[_TAPIR])
        after = view.automated_categories()

    assert before == {current: {_TAPIR: 0.55, _GUAN: 0.7}}
    assert after == {current: {_GUAN: 0.7}}


def test_a_model_reads_as_untested_while_it_carries_the_mark(tmp_path: Path) -> None:
    marked, unmarked = ModelId(uuid.uuid4()), ModelId(uuid.uuid4())
    with open_own_file(tmp_path) as own:
        add_current_detector(own, model=marked, untested=True)
        add_current_detector(own, model=unmarked)
        view = ModelsView(OwnerFile.of(tmp_path, Module.MODELS))

        read = [view.is_untested(model) for model in (marked, unmarked, ModelId(uuid.uuid4()))]

    assert read == [True, False, False]


def _set_comparison(own: OwnFile, current: ModelId, comparison: ModelId) -> None:
    with own.transaction() as connection:
        connection.execute(
            "UPDATE job_setting SET comparison_model = ? WHERE current_model = ?",
            (str(comparison), str(current)),
        )


def _remove(own: OwnFile, model: ModelId, *, counted: bool = True) -> None:
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO model_removal (record, model, removed_by, removed_at, counted)"
            " VALUES (?, ?, ?, '2030-03-15T10:00:00+00:00', ?)",
            (str(uuid.uuid4()), str(model), str(uuid.uuid4()), counted),
        )


def test_the_comparison_model_automates_its_categories_apart_until_it_is_removed(
    tmp_path: Path,
) -> None:
    current, comparison = ModelId(uuid.uuid4()), ModelId(uuid.uuid4())
    with open_own_file(tmp_path) as own:
        add_current_detector(own, model=current)
        _set_comparison(own, current, comparison)
        _accept(own, current, {_TAPIR: (0.55, True)})
        _accept(own, comparison, {_GUAN: (0.7, True)})
        view = ModelsView(OwnerFile.of(tmp_path, Module.MODELS))
        before = view.automated_categories(), view.comparison_automated_categories()

        # A removal that the arrival check refused takes no category away (D-370).
        _remove(own, current, counted=False)
        refused = view.automated_categories(), view.comparison_automated_categories()
        _remove(own, comparison)
        _remove(own, current)
        after = view.automated_categories(), view.comparison_automated_categories()

    assert before == ({current: {_TAPIR: 0.55}}, {comparison: {_GUAN: 0.7}})
    assert refused == before
    assert after == ({}, {})


def _run(own: OwnFile, detector: ModelId, settings: RunSettings) -> InferenceRunId:
    """Write a run with the use of its detector and of a second model that has no threshold."""
    run = InferenceRunId(uuid.uuid4())
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO inference_run (id, state, uses_usual_settings, uses_brighter_copy,"
            " media_not_read, deployments, cards, covered_sequences, started_by, recorded_at,"
            " record) VALUES (?, ?, ?, 0, 0, '[]', '[]', '[]', ?, '2030-03-14T09:00:00+00:00', ?)",
            (
                str(run),
                (
                    InferenceRunState.FINISHED if settings.finished else InferenceRunState.FAILED
                ).value,
                settings.usual_settings,
                None if settings.started_by is None else str(settings.started_by),
                str(uuid.uuid4()),
            ),
        )
        uses = ((uuid.uuid4(), None), (detector, settings.detection_threshold))
        for model, used_threshold in uses:
            connection.execute(
                "INSERT INTO model_use (id, role, untested_when_run, detection_threshold,"
                " names_boxes, inference_run, model) VALUES (?, 'Current', 0, ?, 0, ?, ?)",
                (str(uuid.uuid4()), used_threshold, str(run), str(model)),
            )
    return run


def _settings(**changed: object) -> RunSettings:
    usual = RunSettings(
        finished=True, usual_settings=True, started_by=None, detection_threshold=None
    )
    return dataclasses.replace(usual, **changed)  # type: ignore[arg-type]  # The test names fields.


def test_a_run_tells_whether_it_counts_for_everyone_and_the_threshold_it_started_with(
    tmp_path: Path,
) -> None:
    detector, asker = ModelId(uuid.uuid4()), PersonId(uuid.uuid4())
    with open_own_file(tmp_path) as own:
        add_current_detector(own, model=detector)
        expected = (
            _settings(),
            _settings(usual_settings=False, started_by=asker, detection_threshold=0.1),
            _settings(finished=False, detection_threshold=0.3),
        )
        runs = [_run(own, detector, settings) for settings in expected]
        view = ModelsView(OwnerFile.of(tmp_path, Module.MODELS))

        read = view.run_settings([*runs, InferenceRunId(uuid.uuid4())])

    assert read == dict(zip(runs, expected, strict=True))


def _set_threshold(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per column.
    own: OwnFile,
    detector: ModelId,
    threshold: float,
    *,
    made: int,
    arrived: int | None,
    after: str | None = None,
    refused: bool = False,
) -> str:
    """Write a change of a detector's threshold, made and arrived at hours of one day."""
    record = str(uuid.uuid4())
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO setting_record (record, author, setting, subject, threshold, superseded,"
            " refused, made_at, arrived_at)"
            " VALUES (?, 'an expert', 'DetectionThreshold', ?, ?, ?, ?, ?, ?)",
            (
                record,
                str(detector),
                threshold,
                after,
                refused,
                _hour(made).isoformat(),
                None if arrived is None else _hour(arrived).isoformat(),
            ),
        )
    return record


def _hour(hour: int) -> dt.datetime:
    return dt.datetime(2030, 3, 14, hour, tzinfo=dt.UTC)


def test_a_detectors_threshold_at_a_moment_is_the_standing_one_of_the_changes_known_then(
    tmp_path: Path,
) -> None:
    detector = ModelId(uuid.uuid4())
    with open_own_file(tmp_path) as own:
        first = _set_threshold(own, detector, 0.15, made=8, arrived=10)
        # A second expert changed it from the same point and arrived later, so hers does not stand.
        _set_threshold(own, detector, 0.3, made=9, arrived=11, after=None)
        _set_threshold(own, detector, 0.9, made=11, arrived=12, after=first, refused=True)
        _set_threshold(own, detector, 0.25, made=13, arrived=None, after=first)
        view = ModelsView(OwnerFile.of(tmp_path, Module.MODELS))

        read = [
            view.detection_threshold_at(detector, None if hour is None else _hour(hour))
            for hour in (9, 10, 12, 13, None)
        ]
        other = view.detection_threshold_at(ModelId(uuid.uuid4()), None)

    # Nothing had arrived at 9; the change that waits counts from the moment it was made, 13.
    assert read == [None, 0.15, 0.15, 0.25, 0.25]
    assert other is None


def test_the_run_reads_the_model_fields_and_the_animal_values_of_annotation(tmp_path: Path) -> None:
    species, turned_on, turned_off, retired = (
        ObservationFieldId(uuid.UUID(int=number)) for number in (11, 12, 13, 14)
    )
    fields = [
        (species, FieldKind.SPECIES, 0, 0),
        (turned_on, FieldKind.LIST_OF_VALUES, 1, 0),
        (turned_off, FieldKind.LIST_OF_VALUES, 0, 0),
        (retired, FieldKind.LIST_OF_VALUES, 1, 1),
    ]
    with open_annotation_file(tmp_path) as own, own.transaction() as connection:
        for field, kind, model_on, is_retired in fields:
            connection.execute(
                "INSERT INTO observation_field (id, name, kind, several_values,"
                " answer_granularity, level_of_measurement, fixed, retired, readers, model_on,"
                " has_standard_column, models, organisation)"
                " VALUES (?, '{}', ?, 0, 'Sequence', 'Nominal', 0, ?, 'All', ?, 0, '[]', 'x')",
                (str(field), kind.value, is_retired, model_on),
            )
        for value, term in ((_TAPIR, "animal"), (_GUAN, "human")):
            connection.execute(
                "INSERT INTO field_value (id, name, shown_first, camtrap_term, added_at, retired,"
                " field, position) VALUES (?, '{}', 0, ?, '2030-03-14T10:00:00+00:00', 0, ?, 0)",
                (str(value), term, str(species)),
            )

    run_fields = AnnotationRunFields.in_folder(tmp_path)

    assert run_fields.model_fields() == {species, turned_on}
    assert run_fields.animal_among({_TAPIR, _GUAN, _PUMA}) == {_TAPIR}
