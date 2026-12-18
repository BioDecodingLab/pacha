"""The small questions of an export: its refusal, its metadata and the end of a running camera.

The coordinator fixes what a refusal names and exports again, so the text stays short even when a
package breaks the standard in many places (UC-11 E3). Camtrap DP requires every deployment to
end, so a camera that still runs ends at the moment of the export (UC-11 main.1). The metadata
come from the request, the rule in force and the moment, which every descriptor names.
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path

from pacha.publication.checks import Problem
from pacha.publication.domain import PublishedPackage
from pacha.publication.exporting import (
    ended_at,
    metadata_of,
    published_version,
    refusal_text,
)
from pacha.publication.metadata import (
    Contributor,
    Licences,
    PackageMetadata,
    Places,
    PublishedVersion,
)
from pacha.publication.places import PUBLISHED_UNCERTAINTY_METRES
from pacha.shared_kernel.enumerations import EvidenceLevel, SamplingDesign
from pacha.shared_kernel.identifiers import (
    PublishedPackageId,
    RuleVersionNumber,
)
from pacha.shared_kernel.values import Interval
from tests.support.export_fakes import plain_request
from tests.support.package_sources import deployment, sources

STARTED = dt.datetime(2025, 3, 1, tzinfo=dt.UTC)
MOMENT = dt.datetime(2025, 6, 1, tzinfo=dt.UTC)


def _problems(count: int) -> list[Problem]:
    return [
        Problem("deployments.csv", row, "cameraTilt", None, "too steep") for row in range(count)
    ]


def test_up_to_five_problems_are_named_and_none_is_counted_as_left() -> None:
    text = refusal_text(_problems(5))

    assert text.count("deployments.csv") == 5
    assert "more" not in text


def test_a_sixth_problem_is_counted_and_not_named() -> None:
    text = refusal_text(_problems(6))

    assert text.count("deployments.csv") == 5
    assert text.endswith("and 1 more")


def test_one_problem_is_named_alone() -> None:
    assert refusal_text(_problems(1)) == "deployments.csv, row 0, cameraTilt: too steep"


def _with_period(period: Interval[dt.datetime]) -> tuple[Interval[dt.datetime], ...]:
    """End the deployments of one package at the moment, after giving the first this period."""
    running = dataclasses.replace(deployment(), period=period)
    ended = ended_at(sources(deployments=(running,)), MOMENT)
    return tuple(item.period for item in ended.deployments)


def test_a_deployment_that_ended_keeps_its_own_end() -> None:
    own = Interval(STARTED, STARTED + dt.timedelta(days=20))

    assert _with_period(own) == (own,)


def test_a_deployment_that_still_runs_ends_at_the_moment_of_the_export() -> None:
    assert _with_period(Interval(STARTED, None)) == (Interval(STARTED, MOMENT),)


def test_a_deployment_that_starts_after_the_moment_ends_where_it_starts() -> None:
    later = MOMENT + dt.timedelta(days=3)

    assert _with_period(Interval(later, None)) == (Interval(later, later),)


def test_the_metadata_of_a_package_come_from_the_request_the_rule_and_the_moment() -> None:
    request = plain_request(Path("out")).model_copy(
        update={
            "title": "Canopy 2025",
            "data_licence": "CC0",
            "media_licence": "CC BY-NC 4.0",
            "evidence_level": EvidenceLevel.MODELS_ONLY,
        }
    )
    contributors = (Contributor("Dana Whitfield", "contact"),)
    version = PublishedVersion(
        package=PublishedPackageId(uuid.UUID(int=5)),
        number="1.2",
        earlier=PublishedPackageId(uuid.UUID(int=4)),
    )

    metadata = metadata_of(
        request,
        contributors=contributors,
        rule=RuleVersionNumber(7),
        created=MOMENT,
        published=version,
    )

    assert metadata == PackageMetadata(
        title="Canopy 2025",
        contributors=contributors,
        licences=Licences(data="CC0", media="CC BY-NC 4.0"),
        evidence_level=EvidenceLevel.MODELS_ONLY,
        classified_by="PACHA, regla de consenso v7",
        created=MOMENT,
        published=version,
        places=Places(exact=False, uncertainty=PUBLISHED_UNCERTAINTY_METRES),
    )


def test_an_internal_package_that_asks_for_exact_places_names_them_in_its_metadata() -> None:
    request = plain_request(Path("out")).model_copy(update={"exact_places": True})

    metadata = metadata_of(
        request, contributors=(), rule=RuleVersionNumber(1), created=MOMENT, published=None
    )

    assert (metadata.places, metadata.published) == (Places(exact=True), None)


def test_the_version_of_a_package_names_its_own_number_and_the_package_it_follows() -> None:
    earlier = PublishedPackageId(uuid.UUID(int=4))
    package = PublishedPackage.create(
        SamplingDesign.SIMPLE_RANDOM, "Canopy 2025", "1.1", frozenset(), earlier, frozenset()
    )

    assert published_version(package) == PublishedVersion(
        package=package.id, number="1.1", earlier=earlier
    )
