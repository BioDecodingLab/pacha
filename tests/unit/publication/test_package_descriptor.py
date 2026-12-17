"""Unit tests of the descriptor of a Camtrap DP package, ``datapackage.json`` (UC-11 main.4, V2).

Each test builds the sources of a small package, changes one fact and reads the one key of the
descriptor that the fact decides. The checks that the whole descriptor satisfies the profile live
with the integration tests, which run the validator (QA-7).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Mapping
from typing import Any

import pytest

from pacha.publication.descriptor import package_descriptor, package_name
from pacha.publication.metadata import (
    Contributor,
    Licences,
    PackageMetadata,
    Places,
    PublishedVersion,
)
from pacha.publication.rows import ObservationTag, PackageSources
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.enumerations import CaptureMethod, EvidenceLevel, SamplingDesign
from pacha.shared_kernel.identifiers import ObservationFieldId, PublishedPackageId
from pacha.shared_kernel.values import Interval
from tests.support.package_sources import (
    END,
    METADATA,
    OFFSET,
    START,
    deployment,
    medium,
    observation,
    sources,
)

FIRST = PublishedPackageId(uuid.UUID(int=900))
SECOND = PublishedPackageId(uuid.UUID(int=901))


def _described(held: PackageSources, made: PackageMetadata = METADATA) -> Mapping[str, Any]:
    """Give the descriptor with its values untyped, since a test reads each by its key."""
    return package_descriptor(held, made)


def test_a_package_is_named_from_its_title_and_its_sampling_design() -> None:
    name = package_name("Monitoreo 2025", SamplingDesign.SIMPLE_RANDOM)

    assert name == "monitoreo-2025-simple-random"


def test_a_title_with_accents_and_marks_gives_a_name_of_ascii_words() -> None:
    assert package_name("¡Páramo, ñandú!", SamplingDesign.TARGETED) == "paramo-nandu-targeted"


def test_a_title_without_a_letter_or_a_digit_gives_the_default_name() -> None:
    assert package_name("¿?", SamplingDesign.TARGETED) == "camera-trap-data-targeted"


def test_the_descriptor_names_the_profile_the_title_and_the_creation_in_utc() -> None:
    zone = dt.timezone(dt.timedelta(hours=-5))
    made = dataclasses.replace(METADATA, created=dt.datetime(2026, 12, 17, 5, 30, tzinfo=zone))

    descriptor = _described(sources(), made)

    assert descriptor["profile"].endswith("/1.0.2/camtrap-dp-profile.json")
    assert descriptor["title"] == "Highland survey 2025"
    assert descriptor["name"] == "highland-survey-2025-simple-random"
    assert descriptor["created"] == "2026-12-17T10:30:00Z"


def test_each_resource_declares_its_file_its_format_its_encoding_and_its_schema() -> None:
    resources = _described(sources(), METADATA)["resources"]

    base = "https://raw.githubusercontent.com/tdwg/camtrap-dp/1.0.2"
    assert resources == [
        {
            "name": name,
            "path": f"{name}.csv",
            "profile": "tabular-data-resource",
            "format": "csv",
            "mediatype": "text/csv",
            "encoding": "utf-8",
            "schema": f"{base}/{name}-table-schema.json",
        }
        for name in ("deployments", "media", "observations")
    ]


@pytest.mark.parametrize(
    ("given", "written"),
    [
        ("principalInvestigator", "principalInvestigator"),
        ("Principal investigator", "principalInvestigator"),
        ("rights_holder", "rightsHolder"),
        ("CONTACT", "contact"),
        ("publisher", "publisher"),
        ("Field technician", "contributor"),
        ("", "contributor"),
    ],
)
def test_a_contributor_role_is_written_as_the_term_it_names_or_as_contributor(
    given: str, written: str
) -> None:
    made = dataclasses.replace(METADATA, contributors=(Contributor("Dana Whitfield", given),))

    descriptor = _described(sources(), made)

    assert descriptor["contributors"] == [{"title": "Dana Whitfield", "role": written}]


def test_a_contributor_carries_a_name_and_a_role_and_no_other_key() -> None:
    contributors = _described(sources(), METADATA)["contributors"]

    assert [sorted(item) for item in contributors] == [["role", "title"]] * 2


@pytest.mark.parametrize(
    ("given", "written"),
    [("CC0", "CC0-1.0"), ("CC BY 4.0", "CC-BY-4.0"), ("CC BY-NC 4.0", "CC-BY-NC-4.0")],
)
def test_a_licence_of_a_package_for_publication_is_written_by_its_registry_name(
    given: str, written: str
) -> None:
    made = dataclasses.replace(METADATA, licences=Licences(data=given, media=given))

    licences = _described(sources(), made)["licenses"]

    assert licences == [{"name": written, "scope": "data"}, {"name": written, "scope": "media"}]


def test_a_licence_outside_the_three_keeps_its_words_in_the_title_and_takes_a_name_of_letters() -> (
    None
):
    made = dataclasses.replace(
        METADATA, licences=Licences(data="Internal use only", media="Licencia académica")
    )

    licences = _described(sources(), made)["licenses"]

    assert licences == [
        {"name": "Internal-use-only", "title": "Internal use only", "scope": "data"},
        {"name": "Licencia-academica", "title": "Licencia académica", "scope": "media"},
    ]


@pytest.mark.parametrize(
    ("given", "written"),
    [
        ("Org-licence_v2.1", "Org-licence_v2.1"),
        ("(Uso interno)", "Uso-interno"),
        ("Uso interno, 2025", "Uso-interno-2025"),
        ("Uso interno - 2025", "Uso-interno-2025"),
    ],
)
def test_a_licence_name_keeps_the_marks_of_the_standard_and_joins_other_runs_by_one_hyphen(
    given: str, written: str
) -> None:
    made = dataclasses.replace(METADATA, licences=Licences(data=given, media="CC0"))

    (data, _) = _described(sources(), made)["licenses"]

    assert (data["name"], data["title"]) == (written, given)


def test_the_project_names_the_design_the_capture_methods_and_the_level_of_its_observations() -> (
    None
):
    lapse = dataclasses.replace(medium(2), capture_method=CaptureMethod.TIME_LAPSE)
    held = sources(media=(medium(1), lapse), design=SamplingDesign.TARGETED)

    project = _described(held, METADATA)["project"]

    assert project == {
        "title": "Highland survey 2025",
        "samplingDesign": "targeted",
        "captureMethod": ["activityDetection", "timeLapse"],
        "individualAnimals": False,
        "observationLevel": ["event"],
    }


def test_the_project_names_only_the_capture_methods_that_its_media_use() -> None:
    lapse = dataclasses.replace(medium(1), capture_method=CaptureMethod.TIME_LAPSE)

    project = _described(sources(media=(lapse,)), METADATA)["project"]

    assert project["captureMethod"] == ["timeLapse"]


def test_the_project_says_the_individuals_are_recognised_when_one_observation_names_one() -> None:
    named = dataclasses.replace(observation(1), individual="T-001")

    project = _described(sources(observations=(observation(2), named)), METADATA)["project"]

    assert project["individualAnimals"] is True


def test_the_taxa_are_the_scientific_names_of_the_observations_once_in_order() -> None:
    names = (
        "Tapirus pinchaque",
        "Odocoileus",
        "Puma concolor",
        "Pudu mephistophiles",
        "Mazama rufina",
        "Nasuella olivacea",
    )
    held = sources(
        observations=(
            *(
                dataclasses.replace(observation(number), scientific_name=name)
                for number, name in enumerate(names, start=1)
            ),
            observation(7),
            dataclasses.replace(observation(8), scientific_name=None),
        )
    )

    taxa = _described(held, METADATA)["taxonomic"]

    assert taxa == [
        {"scientificName": name}
        for name in (
            "Mazama rufina",
            "Nasuella olivacea",
            "Odocoileus",
            "Pudu mephistophiles",
            "Puma concolor",
            "Tapirus pinchaque",
        )
    ]


def test_the_places_are_bounded_by_the_box_of_the_generalised_places_of_the_deployments() -> None:
    west = dataclasses.replace(
        deployment(2),
        station=dataclasses.replace(
            deployment(2).station, generalised_position=Position(latitude=-0.8, longitude=-78.3)
        ),
    )

    spatial = _described(sources(deployments=(deployment(1), west)), METADATA)["spatial"]

    assert spatial == {
        "type": "Polygon",
        "coordinates": [
            [[-78.3, -0.8], [-78.1, -0.8], [-78.1, -0.5], [-78.3, -0.5], [-78.3, -0.8]]
        ],
    }


def test_a_package_with_exact_places_bounds_the_exact_places() -> None:
    made = dataclasses.replace(METADATA, places=Places(exact=True))

    spatial = _described(sources(), made)["spatial"]

    assert spatial["coordinates"][0][0] == [-78.1406, -0.4512]


def test_a_package_whose_deployments_have_no_place_names_no_spatial_key() -> None:
    station = dataclasses.replace(deployment().station, generalised_position=None)
    placeless = dataclasses.replace(deployment(), station=station)

    descriptor = _described(sources(deployments=(placeless,)), METADATA)

    assert "spatial" not in descriptor


def test_the_dates_run_from_the_first_start_to_the_last_end_at_the_deployments_offsets() -> None:
    early = dataclasses.replace(
        deployment(1), period=Interval(dt.datetime(2025, 3, 1, 2, 0, tzinfo=dt.UTC), END)
    )
    late = dataclasses.replace(
        deployment(2),
        period=Interval(START, dt.datetime(2025, 4, 2, 3, 0, tzinfo=dt.UTC)),
        utc_offset=OFFSET,
    )

    temporal = _described(sources(deployments=(early, late)), METADATA)["temporal"]

    # 02:00 UTC on 1 March is the evening of 28 February at the offset; 03:00 UTC on 2 April is
    # the evening of 1 April.
    assert temporal == {"start": "2025-02-28", "end": "2025-04-01"}


def test_a_deployment_that_still_runs_adds_no_end_date() -> None:
    running = dataclasses.replace(deployment(1), period=Interval(START, None))

    temporal = _described(sources(deployments=(running,)), METADATA)["temporal"]

    assert temporal == {"start": "2025-03-01"}


def test_a_package_without_deployments_names_no_dates() -> None:
    descriptor = _described(sources(deployments=(), media=(), observations=()), METADATA)

    assert "temporal" not in descriptor


def test_a_creation_moment_without_a_time_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="time zone"):
        dataclasses.replace(METADATA, created=dt.datetime.fromisoformat("2026-12-17T10:30:00"))


def test_an_internal_package_takes_no_identifier_no_version_and_no_earlier_package() -> None:
    descriptor = _described(sources(), METADATA)

    assert {"id", "version", "relatedIdentifiers"}.isdisjoint(descriptor)


def test_the_first_version_of_a_package_for_publication_names_its_identifier_and_number() -> None:
    made = dataclasses.replace(METADATA, published=PublishedVersion(SECOND, "1.0"))

    descriptor = _described(sources(), made)

    assert (descriptor["id"], descriptor["version"]) == (f"urn:uuid:{SECOND}", "1.0")
    assert "relatedIdentifiers" not in descriptor


def test_a_new_version_names_the_package_that_it_replaces_as_is_new_version_of() -> None:
    made = dataclasses.replace(METADATA, published=PublishedVersion(SECOND, "1.1", FIRST))

    descriptor = _described(sources(), made)

    assert descriptor["version"] == "1.1"
    assert descriptor["relatedIdentifiers"] == [
        {
            "relationType": "IsNewVersionOf",
            "relatedIdentifier": f"urn:uuid:{FIRST}",
            "relatedIdentifierType": "URN",
        }
    ]


def test_the_description_names_the_level_of_evidence_and_the_tags_of_the_observations() -> None:
    field = ObservationFieldId(uuid.UUID(int=7))
    tagged = dataclasses.replace(
        observation(),
        tags=tuple(
            ObservationTag(name, value, field)
            for name, value in (
                ("Coat", "Wet"),
                ("Slope", "Steep"),
                ("Altitude band", "High"),
                ("Cover", "Dense"),
                ("Coat", "Dry"),
            )
        ),
    )
    made = dataclasses.replace(METADATA, evidence_level=EvidenceLevel.EVERY_HUMAN_ANSWER)

    description = _described(sources(observations=(tagged,)), made)["description"]

    assert description == (
        "Camera-trap data exported from PACHA. Evidence level: every human answer. "
        "Observation tags: Altitude band, Coat, Cover, Slope."
    )


def test_the_description_names_the_models_level_as_model_only() -> None:
    made = dataclasses.replace(METADATA, evidence_level=EvidenceLevel.MODELS_ONLY)

    description = _described(sources(), made)["description"]

    assert description == "Camera-trap data exported from PACHA. Evidence level: model-only."


def test_the_description_names_no_tags_when_the_observations_carry_none() -> None:
    description = _described(sources(), METADATA)["description"]

    assert description == ("Camera-trap data exported from PACHA. Evidence level: Final fields.")
