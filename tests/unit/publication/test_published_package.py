"""A published package keeps a version number of two whole numbers, and its record reads back.

PACHA offers the next number by adding one to the minor number, so a package refuses any other
text (UC-11 V2.2, C9 of D-1066). The record's body is what every computer reads, so the sets in it
are sorted and the body reads back into the same package (D-265).
"""

import dataclasses
import json
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.domain import PublishedPackage, ReleaseRecord
from pacha.publication.records import (
    PublishedPackageBody,
    ReleaseBody,
    package_body,
    read_body,
    release_body,
)
from pacha.publication.rows import ObservationTag
from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    PublishedPackageId,
    RuleVersionNumber,
    SurveyId,
)
from tests.support.package_sources import observation, sources
from tests.support.records import sample_record

SURVEYS = frozenset(SurveyId(uuid.UUID(int=n)) for n in (9, 3, 7))
TAGS = frozenset(ObservationFieldId(uuid.UUID(int=n)) for n in (5, 2))


def _package(version: str, earlier: PublishedPackageId | None = None) -> PublishedPackage:
    return PublishedPackage.create(
        SamplingDesign.SIMPLE_RANDOM, "A title", version, SURVEYS, earlier, TAGS
    )


@given(major=st.integers(min_value=0, max_value=999), minor=st.integers(min_value=0, max_value=999))
def test_any_two_whole_numbers_joined_by_a_point_make_a_version(major: int, minor: int) -> None:
    assert _package(f"{major}.{minor}").version_number == f"{major}.{minor}"


@pytest.mark.parametrize(
    "text", ["", "1", "1.", ".1", "1.0.1", "v1.0", "1.0 ", "1,0", "-1.0", "1.x"]
)
def test_any_other_text_is_refused_with_the_input_it_names(text: str) -> None:
    with pytest.raises(InvalidInputError) as refused:
        _package(text)

    assert refused.value.location == "version"


def test_a_package_keeps_its_number_once_made_so_no_code_sets_a_text_that_is_no_number() -> None:
    package = _package("1.0")

    with pytest.raises(dataclasses.FrozenInstanceError):
        package.version_number = "second"  # type: ignore[misc]  # The test sets it to prove the class refuses.

    assert package.version_number == "1.0"


def test_a_new_package_takes_an_identifier_of_its_own_and_names_the_package_it_replaces() -> None:
    earlier = PublishedPackageId(uuid.UUID(int=1))

    first, second = _package("1.0"), _package("1.1", earlier)

    assert first.id != second.id
    assert (first.new_version_of, second.new_version_of) == (None, earlier)


@given(
    tags=st.frozensets(st.uuids(), max_size=6).map(
        lambda ids: frozenset(ObservationFieldId(item) for item in ids)
    )
)
def test_the_body_of_a_package_record_sorts_its_sets_and_reads_back(
    tags: frozenset[ObservationFieldId],
) -> None:
    package = PublishedPackage.create(
        SamplingDesign.SIMPLE_RANDOM, "A title", "1.0", SURVEYS, None, tags
    )

    body = package_body(package)

    assert body["surveys"] == sorted(str(survey) for survey in SURVEYS)
    assert body["observation_tags"] == sorted(str(tag) for tag in tags)
    read = PublishedPackageBody.model_validate_json(json.dumps(body))
    assert (read.id, read.version_number, read.surveys, read.observation_tags) == (
        package.id,
        "1.0",
        SURVEYS,
        tags,
    )


def test_the_body_of_a_release_record_reads_back_with_the_files_in_their_order() -> None:
    release = ReleaseRecord.create(RuleVersionNumber(7), ["bb", "aa"])

    read = ReleaseBody.model_validate_json(json.dumps(release_body(release)))

    assert (read.id, read.consensus_rule_version, read.record_files_read) == (
        release.id,
        7,
        ["bb", "aa"],
    )


def test_a_record_of_another_version_than_the_first_is_refused_whatever_its_body() -> None:
    package = _package("1.0")
    first = sample_record(record_type="PublishedPackage").model_copy(
        update={"body": package_body(package)}
    )
    later = first.model_copy(update={"version": 2})

    assert read_body(PublishedPackageBody, first).id == package.id
    with pytest.raises(ValueError, match="version 1 of PublishedPackage, not 2"):
        read_body(PublishedPackageBody, later)


def test_the_tags_that_a_package_carries_are_the_fields_of_all_its_observations() -> None:
    first, second = (ObservationFieldId(uuid.UUID(int=n)) for n in (1, 2))
    rows = (
        observation(1),
        dataclasses.replace(observation(2), tags=(ObservationTag("Coat", "dark", first),)),
        dataclasses.replace(
            observation(3),
            tags=(ObservationTag("Age", "adult", second), ObservationTag("Coat", "pale", first)),
        ),
    )

    assert sources(observations=rows).tag_fields == {first, second}
