"""Tests of the preview's counts: what a package would hold and what it would leave out (UC-11)."""

import dataclasses
import uuid

from pacha.publication.package import OrganisationChoices
from pacha.publication.preview import preview_of
from pacha.publication.rows import LeftOutFacts, ObservationTag, ObservationType
from pacha.shared_kernel.dtos import ExportPreview
from pacha.shared_kernel.enumerations import (
    ExportLeftOutReason,
    ExportPurpose,
    MediaContent,
    MediaKind,
    PackageMark,
    SamplingDesign,
)
from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.support.package_sources import deployment, medium, observation, request, sources

PASSWORD = "an invented password"  # noqa: S105  # A test value, never a secret.
_FILES = {"media_content": MediaContent.FILES}
_REASONS = ExportLeftOutReason


def _counts(preview: ExportPreview) -> dict[ExportLeftOutReason, int]:
    return {item.reason: item.count for item in preview.left_out}


def test_a_package_counts_its_rows_and_names_its_species_and_individuals_once() -> None:
    row = observation()
    package = sources(
        observations=(
            row,
            dataclasses.replace(observation(2), individual="T-001"),
            dataclasses.replace(observation(3), individual="T-001", scientific_name="Tapirus"),
        )
    )

    preview = preview_of(
        {SamplingDesign.SIMPLE_RANDOM: package}, request(), OrganisationChoices(), frozenset()
    )

    (line,) = preview.packages
    assert (line.deployments, line.media, line.observations, line.individuals) == (1, 1, 3, 1)
    assert line.species == ("Tapirus", "Tapirus pinchaque")


def test_a_package_without_an_observation_is_no_line_of_the_preview() -> None:
    empty = sources(observations=())

    preview = preview_of(
        {SamplingDesign.SIMPLE_RANDOM: empty}, request(), OrganisationChoices(), frozenset()
    )

    assert preview.packages == ()


def test_every_station_leaves_rounded_unless_an_internal_package_asks_for_the_exact_places() -> (
    None
):
    package = sources(deployments=(deployment(1), deployment(2)))
    read = {SamplingDesign.SIMPLE_RANDOM: package}

    rounded = preview_of(read, request(), OrganisationChoices(), frozenset())
    exact = preview_of(
        read, request(exact_places=True, password=PASSWORD), OrganisationChoices(), frozenset()
    )
    publication = preview_of(
        read,
        request(purpose=ExportPurpose.PUBLICATION, exact_places=True),
        OrganisationChoices(),
        frozenset(),
    )

    assert _counts(rounded)[_REASONS.EXACT_COORDINATES] == 2
    assert _REASONS.EXACT_COORDINATES not in _counts(exact)
    assert _counts(publication)[_REASONS.EXACT_COORDINATES] == 2


def test_a_station_of_two_packages_counts_once_in_the_places_left_out() -> None:
    read = {
        SamplingDesign.SIMPLE_RANDOM: sources(),
        SamplingDesign.TARGETED: sources(design=SamplingDesign.TARGETED),
    }

    preview = preview_of(read, request(), OrganisationChoices(), frozenset())

    assert _counts(preview)[_REASONS.EXACT_COORDINATES] == 1
    assert len(preview.packages) == 2


def test_the_stations_of_every_package_count_in_the_places_left_out() -> None:
    read = {
        SamplingDesign.SIMPLE_RANDOM: sources(),
        SamplingDesign.TARGETED: sources(
            deployments=(deployment(2),), media=(), design=SamplingDesign.TARGETED
        ),
    }

    preview = preview_of(read, request(), OrganisationChoices(), frozenset())

    assert _counts(preview)[_REASONS.EXACT_COORDINATES] == 2


def test_the_files_of_media_showing_people_are_named_by_the_purpose_of_the_package() -> None:
    marked = dataclasses.replace(medium(), marked_not_public=True, answered=True)
    package = sources(media=(marked,))
    read = {SamplingDesign.SIMPLE_RANDOM: package}

    internal = preview_of(read, request(**_FILES), OrganisationChoices(), frozenset())
    publication = preview_of(
        read,
        request(purpose=ExportPurpose.PUBLICATION, **_FILES),
        OrganisationChoices(),
        frozenset(),
    )

    assert _counts(internal) == {_REASONS.MEDIA_SHOWING_PEOPLE: 1, _REASONS.EXACT_COORDINATES: 1}
    assert _counts(publication)[_REASONS.PERSON_OR_VEHICLE_IN_ANSWER_OR_PROPOSAL] == 1
    assert _REASONS.MEDIA_SHOWING_PEOPLE not in _counts(publication)


def test_the_people_files_that_the_coordinator_chose_and_the_organisation_allowed_leave() -> None:
    marked = dataclasses.replace(medium(), marked_not_public=True)
    read = {SamplingDesign.SIMPLE_RANDOM: sources(media=(marked,))}
    chosen = request(people_files=True, password=PASSWORD, **_FILES)

    allowed = preview_of(read, chosen, OrganisationChoices(people_media=True), frozenset())
    refused = preview_of(read, chosen, OrganisationChoices(people_media=False), frozenset())

    assert _REASONS.MEDIA_SHOWING_PEOPLE not in _counts(allowed)
    assert allowed.package_marks == {PackageMark.INTERNAL_PEOPLE}
    assert _counts(refused)[_REASONS.MEDIA_SHOWING_PEOPLE] == 1


def test_a_publication_counts_the_files_that_no_person_answered_and_the_clips_without_sound() -> (
    None
):
    unanswered = dataclasses.replace(medium(1), answered=False)
    clip = dataclasses.replace(medium(2), answered=True, kind=MediaKind.CLIP)
    read = {SamplingDesign.SIMPLE_RANDOM: sources(media=(unanswered, clip))}

    preview = preview_of(
        read,
        request(purpose=ExportPurpose.PUBLICATION, **_FILES),
        OrganisationChoices(),
        frozenset(),
    )

    counts = _counts(preview)
    assert (counts[_REASONS.NO_PERSON_ANSWER], counts[_REASONS.CLIP_SOUND]) == (1, 1)


def test_a_publication_that_may_carry_the_sound_counts_no_clip_without_it() -> None:
    clip = dataclasses.replace(medium(), answered=True, kind=MediaKind.CLIP)

    preview = preview_of(
        {SamplingDesign.SIMPLE_RANDOM: sources(media=(clip,))},
        request(purpose=ExportPurpose.PUBLICATION, **_FILES),
        OrganisationChoices(clip_sound=True),
        frozenset(),
    )

    assert _REASONS.CLIP_SOUND not in _counts(preview)


def test_the_files_left_out_add_up_over_the_packages() -> None:
    unanswered = dataclasses.replace(medium(1), answered=False)
    clip = dataclasses.replace(medium(2), answered=True, kind=MediaKind.CLIP)
    marked = dataclasses.replace(medium(3), marked_not_public=True, answered=True)
    media = (unanswered, clip, marked)
    read = {
        SamplingDesign.SIMPLE_RANDOM: sources(media=media),
        SamplingDesign.TARGETED: sources(media=media, design=SamplingDesign.TARGETED),
    }

    preview = preview_of(
        read,
        request(purpose=ExportPurpose.PUBLICATION, **_FILES),
        OrganisationChoices(),
        frozenset(),
    )

    counts = _counts(preview)
    assert counts[_REASONS.NO_PERSON_ANSWER] == 2
    assert counts[_REASONS.CLIP_SOUND] == 2
    assert counts[_REASONS.PERSON_OR_VEHICLE_IN_ANSWER_OR_PROPOSAL] == 2


def test_a_request_for_references_only_leaves_no_file_out() -> None:
    marked = dataclasses.replace(medium(), marked_not_public=True)
    read = {SamplingDesign.SIMPLE_RANDOM: sources(media=(marked,))}

    preview = preview_of(
        read,
        request(media_content=MediaContent.REFERENCES_ONLY),
        OrganisationChoices(),
        frozenset(),
    )

    assert _REASONS.MEDIA_SHOWING_PEOPLE not in _counts(preview)


def test_what_the_reads_kept_out_adds_up_over_the_packages_and_zero_counts_stay_unlisted() -> None:
    first, second, third = (ObservationFieldId(uuid.UUID(int=number)) for number in (1, 2, 3))
    read = {
        SamplingDesign.SIMPLE_RANDOM: dataclasses.replace(
            sources(),
            left_out=LeftOutFacts(
                trashed_media=3,
                restricted_fields=frozenset({first, second}),
                sequences_below_level=7,
            ),
        ),
        SamplingDesign.TARGETED: dataclasses.replace(
            sources(design=SamplingDesign.TARGETED),
            left_out=LeftOutFacts(
                trashed_media=3,
                restricted_fields=frozenset({second, third}),
                sequences_below_level=7,
            ),
        ),
    }

    counts = _counts(preview_of(read, request(), OrganisationChoices(), frozenset()))

    assert counts[_REASONS.MEDIUM_IN_PAPELERA_OR_ERASED] == 6
    assert counts[_REASONS.RESTRICTED_FIELD] == 3  # The field of both packages counts once.
    assert counts[_REASONS.FIELD_BELOW_EVIDENCE_LEVEL] == 14
    assert _REASONS.UNCLASSIFIED_SEQUENCE not in counts


def test_a_restricted_field_that_two_packages_hold_counts_once() -> None:
    notes = ObservationFieldId(uuid.UUID(int=3))
    kept = LeftOutFacts(restricted_fields=frozenset({notes}))
    read = {
        SamplingDesign.SIMPLE_RANDOM: dataclasses.replace(sources(), left_out=kept),
        SamplingDesign.TARGETED: dataclasses.replace(
            sources(design=SamplingDesign.TARGETED), left_out=kept
        ),
    }

    counts = _counts(preview_of(read, request(), OrganisationChoices(), frozenset()))

    assert counts[_REASONS.RESTRICTED_FIELD] == 1


def test_the_files_of_a_protected_station_stay_out_of_a_package_for_publication() -> None:
    bare = deployment()
    station = dataclasses.replace(bare.station, protected=True, random_code="X7Q2")
    protected = dataclasses.replace(bare, station=station)
    answered = dataclasses.replace(medium(), answered=True)
    read = {SamplingDesign.SIMPLE_RANDOM: sources(deployments=(protected,), media=(answered,))}

    publication = preview_of(
        read,
        request(purpose=ExportPurpose.PUBLICATION, **_FILES),
        OrganisationChoices(),
        frozenset(),
    )
    internal = preview_of(read, request(**_FILES), OrganisationChoices(), frozenset())

    assert _counts(publication)[_REASONS.PROTECTED_STATION] == 1
    assert _REASONS.PROTECTED_STATION not in _counts(internal)


def test_the_sequences_that_go_out_unclassified_are_counted_over_the_packages() -> None:
    unclassified = dataclasses.replace(
        observation(2), observation_type=ObservationType.UNCLASSIFIED
    )
    package = sources(observations=(observation(), unclassified))
    read = {
        SamplingDesign.SIMPLE_RANDOM: package,
        SamplingDesign.TARGETED: dataclasses.replace(package, design=SamplingDesign.TARGETED),
    }

    counts = _counts(preview_of(read, request(), OrganisationChoices(), frozenset()))

    assert counts[_REASONS.UNCLASSIFIED_SEQUENCE] == 2


def test_a_sequence_with_two_unclassified_rows_counts_once_as_left_out() -> None:
    # Two spans of a behaviour give two rows of one sequence that no field classified.
    rows = tuple(
        dataclasses.replace(observation(number), observation_type=ObservationType.UNCLASSIFIED)
        for number in (1, 2)
    )
    read = {SamplingDesign.SIMPLE_RANDOM: sources(observations=rows)}

    preview = preview_of(read, request(), OrganisationChoices(), frozenset())

    assert _counts(preview)[_REASONS.UNCLASSIFIED_SEQUENCE] == 1
    assert preview.packages[0].observations == 2


def test_the_preview_lists_the_offered_tags_that_the_packages_carry_in_order() -> None:
    coat, notes, unused, hidden = (
        ObservationFieldId(uuid.UUID(int=number)) for number in (9, 3, 5, 7)
    )
    tagged = dataclasses.replace(
        observation(),
        tags=(
            ObservationTag("Coat", "Wet", coat),
            ObservationTag("Notes", "None", notes),
            ObservationTag("Habitat", "Dense", hidden),
        ),
    )
    other = dataclasses.replace(observation(), tags=(ObservationTag("Age", "Old", unused),))
    read = {
        SamplingDesign.SIMPLE_RANDOM: sources(observations=(tagged,)),
        SamplingDesign.TARGETED: sources(observations=(other,), design=SamplingDesign.TARGETED),
    }

    preview = preview_of(read, request(), OrganisationChoices(), frozenset({coat, notes, unused}))

    # The habitat is carried but not offered. The other three come in the order of their
    # identifiers, which is the order of the sorted texts, whichever package carries them.
    assert preview.observation_tags == (notes, unused, coat)


def test_a_station_without_an_exact_place_has_none_to_leave_out() -> None:
    bare = deployment()
    placeless = dataclasses.replace(bare, station=dataclasses.replace(bare.station, position=None))
    read = {SamplingDesign.SIMPLE_RANDOM: sources(deployments=(placeless,))}

    counts = _counts(preview_of(read, request(), OrganisationChoices(), frozenset()))

    assert _REASONS.EXACT_COORDINATES not in counts
