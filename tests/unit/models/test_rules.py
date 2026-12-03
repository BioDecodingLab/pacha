"""The pure rules of Models and datasets: licences, categories, declared training and sizes."""

import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.models.rules import (
    BYTES_PER_MEGABYTE,
    OPEN_LICENCES,
    declared_facts,
    is_local_use_only,
    licence_restrictions,
    megabytes,
    unmapped_categories,
)
from pacha.shared_kernel.dtos import CategoryMapping, DeclaredTraining
from pacha.shared_kernel.enumerations import DeclaredPart, LicenceRestriction, TrainingAnswer
from pacha.shared_kernel.identifiers import DatasetVersionId, FieldValueId, StationId

VERSION = DatasetVersionId(uuid.UUID(int=61))
STATION = StationId(uuid.UUID(int=71))
VALUE = FieldValueId(uuid.UUID(int=51))


@pytest.mark.parametrize(
    ("licence", "expected"),
    [
        ("MIT", frozenset()),
        ("  apache-2.0 ", frozenset()),
        ("GPL-3.0-or-later", frozenset()),
        ("LGPL-2.1-only", frozenset()),
        ("CC-BY-NC-4.0", frozenset({LicenceRestriction.FORBIDS_COMMERCIAL_USE})),
        ("Non-commercial research licence", frozenset({LicenceRestriction.FORBIDS_COMMERCIAL_USE})),
        ("Proprietary", frozenset({LicenceRestriction.FORBIDS_REDISTRIBUTION})),
        (
            "Proprietary, non-commercial",
            frozenset(
                {
                    LicenceRestriction.FORBIDS_REDISTRIBUTION,
                    LicenceRestriction.FORBIDS_COMMERCIAL_USE,
                }
            ),
        ),
        ("custom lab licence", frozenset({LicenceRestriction.UNKNOWN})),
        ("", frozenset({LicenceRestriction.UNKNOWN})),
    ],
)
def test_a_licence_text_forbids_what_it_names(
    licence: str, expected: frozenset[LicenceRestriction]
) -> None:
    assert licence_restrictions(licence) == expected


@given(st.sampled_from(sorted(OPEN_LICENCES)), st.sampled_from([str.upper, str.lower, str.title]))
def test_an_open_licence_forbids_nothing_in_any_case(licence: str, case: object) -> None:
    assert callable(case)  # Hypothesis draws one of the three methods of str.
    assert not licence_restrictions(case(licence))
    assert not is_local_use_only(f" {case(licence)} ")


@given(st.text(max_size=40))
def test_unknown_never_comes_with_a_named_restriction(licence: str) -> None:
    found = licence_restrictions(licence)
    assert LicenceRestriction.UNKNOWN not in found or found == {LicenceRestriction.UNKNOWN}
    assert is_local_use_only(licence) == bool(found)


@given(
    st.sets(st.sampled_from(["animal", "person", "vehicle", "bird", "pudu"])),
    st.sets(st.sampled_from(["animal", "person", "vehicle", "bird", "pudu"])),
)
def test_the_unmapped_categories_are_those_no_line_names(
    categories: set[str], mapped: set[str]
) -> None:
    mapping = [CategoryMapping(model_category=name, mapped_value=VALUE) for name in mapped]
    found = unmapped_categories(categories, mapping)
    assert found == sorted(categories - mapped)


def test_a_model_that_learned_from_named_stations_keeps_the_training_part() -> None:
    training = DeclaredTraining(
        training_answer=TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS,
        dataset_version=VERSION,
        stations=frozenset({STATION}),
    )
    facts = declared_facts(training)
    assert facts.learned_from_own_photos is True
    assert facts.declared_part is DeclaredPart.TRAINING_STATIONS
    assert facts.declared_version == VERSION
    assert facts.stations_may_have_seen == {STATION}


def test_a_model_that_learned_from_no_named_station_learned_from_all_of_them() -> None:
    training = DeclaredTraining(
        training_answer=TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS,
        dataset_version=VERSION,
        stations=frozenset(),
    )
    assert declared_facts(training).declared_part is DeclaredPart.ALL_STATIONS


@pytest.mark.parametrize(
    ("answer", "learned"),
    [(TrainingAnswer.DID_NOT_LEARN, False), (TrainingAnswer.NOBODY_KNOWS, None)],
)
def test_a_model_that_did_not_learn_or_nobody_knows_keeps_no_version(
    answer: TrainingAnswer,
    learned: bool | None,  # noqa: FBT001  # pytest passes each case's values by position.
) -> None:
    training = DeclaredTraining(training_answer=answer, dataset_version=None, stations=frozenset())
    facts = declared_facts(training)
    assert facts.learned_from_own_photos is learned
    assert facts.declared_part is None
    assert facts.declared_version is None
    assert not facts.stations_may_have_seen


@pytest.mark.parametrize(
    ("size", "expected"),
    [(0, 0.0), (610_000_000, 610.0), (610_500_000, 610.5), (999_999, 0.999999)],
)
def test_a_size_in_bytes_shows_in_megabytes_of_a_million_bytes(size: int, expected: float) -> None:
    assert megabytes(size) == pytest.approx(expected)


@given(st.integers(min_value=0, max_value=10**6))
def test_whole_megabytes_keep_their_count_through_the_bytes(count: int) -> None:
    assert megabytes(count * BYTES_PER_MEGABYTE) == count
