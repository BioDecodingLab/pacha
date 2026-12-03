"""The pure rules behind the reads on a model to import: what they promise over any input.

Each rule reads only its arguments, so a property test checks it over generated inputs (D-1047).
"""

import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.models.rules import (
    declared_facts,
    declared_training,
    default_detection_threshold,
    distinct_categories,
    mapping_lines,
    unmapped_categories,
    validation_failures,
)
from pacha.shared_kernel.dtos import CategoryMapping, DeclaredTraining
from pacha.shared_kernel.enumerations import TrainingAnswer, ValidationFailureReason
from pacha.shared_kernel.identifiers import DatasetVersionId, FieldValueId, StationId

_NAMES = st.text(alphabet="abcdefg ", min_size=1, max_size=6)
_VALUES = st.builds(lambda n: FieldValueId(uuid.UUID(int=n)), st.integers(0, 2**32))
_STATIONS = st.frozensets(st.builds(lambda n: StationId(uuid.UUID(int=n)), st.integers(0, 99)))


@given(st.lists(_NAMES, max_size=12))
def test_each_category_stays_once_in_the_order_that_it_first_appeared(names: list[str]) -> None:
    kept = distinct_categories(names)
    assert len(kept) == len(set(kept))
    assert set(kept) == set(names)
    assert kept == sorted(set(names), key=names.index)


@given(st.dictionaries(_NAMES, _VALUES, max_size=8))
def test_a_stored_mapping_gives_one_line_per_category_in_name_order(
    mapping: dict[str, FieldValueId],
) -> None:
    lines = mapping_lines(mapping)
    assert [line.model_category for line in lines] == sorted(mapping)
    assert {line.model_category: line.mapped_value for line in lines} == mapping


@given(st.lists(_NAMES, max_size=8), st.dictionaries(_NAMES, _VALUES, max_size=8))
def test_a_runnable_model_fails_once_for_each_unmapped_category(
    categories: list[str], mapped: dict[str, FieldValueId]
) -> None:
    lines = [CategoryMapping(model_category=c, mapped_value=v) for c, v in mapped.items()]
    failures = validation_failures(runnable=True, categories=categories, mapping=lines)
    assert [f.model_category for f in failures] == unmapped_categories(categories, lines)
    assert {f.reason for f in failures} <= {ValidationFailureReason.CATEGORY_UNMAPPED}


@given(st.lists(_NAMES, max_size=8))
def test_a_file_that_does_not_run_fails_with_that_reason_alone(categories: list[str]) -> None:
    failures = validation_failures(runnable=False, categories=categories, mapping=[])
    assert [(f.reason, f.model_category) for f in failures] == [
        (ValidationFailureReason.NOT_RUNNABLE_MODEL, None)
    ]


@given(
    st.sampled_from([TrainingAnswer.DID_NOT_LEARN, TrainingAnswer.NOBODY_KNOWS]),
    st.one_of(
        st.none(), st.builds(lambda n: DatasetVersionId(uuid.UUID(int=n)), st.integers(0, 99))
    ),
    _STATIONS,
)
def test_an_answer_that_names_no_learning_keeps_no_version_and_no_station(
    answer: TrainingAnswer, version: DatasetVersionId | None, stations: frozenset[StationId]
) -> None:
    declared = DeclaredTraining(training_answer=answer, dataset_version=version, stations=stations)
    kept = declared_training(declared_facts(declared))
    assert (kept.training_answer, kept.dataset_version, kept.stations) == (
        answer,
        None,
        frozenset(),
    )


@given(st.builds(lambda n: DatasetVersionId(uuid.UUID(int=n)), st.integers(0, 99)), _STATIONS)
def test_an_answer_that_names_learning_keeps_its_version_and_its_stations(
    version: DatasetVersionId, stations: frozenset[StationId]
) -> None:
    declared = DeclaredTraining(
        training_answer=TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS,
        dataset_version=version,
        stations=stations,
    )
    assert declared_training(declared_facts(declared)) == declared


@pytest.mark.parametrize(
    ("name", "version", "size", "threshold"),
    [
        ("MegaDetector", "v6", "MDV6-mit-yolov9-c", 0.2),
        ("megadetector", "V6", "mdv6-mit-yolov9-C", 0.2),
        ("MegaDetector", "v6", "MDV6-mit-yolov9-e", None),
        ("MegaDetector", "v5", "MDV6-mit-yolov9-c", None),
        ("Lab-Valle", "v6", "MDV6-mit-yolov9-c", None),
    ],
)
def test_only_the_compact_size_of_megadetector_v6_has_a_default_threshold(
    name: str, version: str, size: str, threshold: float | None
) -> None:
    assert default_detection_threshold(name, version, size) == threshold
