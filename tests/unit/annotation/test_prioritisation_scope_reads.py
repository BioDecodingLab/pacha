"""Unit tests of PartitionViews.sequences_prioritised, the read of an expert's scope (UC-20 main.1).

The scope names a survey, stations and deployments, which join as alternatives, and a period that
bounds the day each sequence was taken. Each test arranges the owners' rows in its own data folder
and opens Annotation's file as the core does, as the tests of the agreement scope do.
"""

import datetime as dt
from collections.abc import Iterator

import pytest

from pacha.annotation.adapters import OwnerViews, PartitionViews
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.dtos import Period, PrioritisationScope
from tests.support.clock import START
from tests.support.module_files import ModuleFiles
from tests.support.partition_views import PartitionFiles


@pytest.fixture
def reads(module_files: ModuleFiles) -> Iterator[PartitionViews]:
    with open_own_file(module_files.folder) as own:
        yield PartitionViews(own, OwnerViews.in_folder(module_files.folder))


def test_a_station_covers_the_sequences_of_its_deployments_and_a_survey_those_of_its_own(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey, other = arrange.survey(), arrange.survey("S27")
    station, elsewhere = arrange.station(), arrange.station("TAR03")
    at_station = arrange.sequences_at(arrange.deployment(station, other).deployment, 2)
    in_survey = arrange.sequences_at(arrange.deployment(elsewhere, survey).deployment, 1)
    arrange.sequences_at(arrange.deployment(arrange.station("OUT09"), other).deployment, 1)

    by_station = PrioritisationScope(
        survey=None, stations=frozenset({station}), deployments=frozenset(), period=None
    )
    by_survey = PrioritisationScope(
        survey=survey, stations=frozenset(), deployments=frozenset(), period=None
    )

    assert reads.sequences_prioritised(by_station) == at_station
    assert reads.sequences_prioritised(by_survey) == in_survey
    both = by_survey.model_copy(update={"stations": frozenset({station})})
    assert reads.sequences_prioritised(both) == at_station | in_survey


def test_the_period_of_the_scope_bounds_the_day_each_sequence_was_taken(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    """A sequence taken before the period starts or after it ends stays out of the scope."""
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    deployment = arrange.deployment(station, arrange.survey()).deployment
    card = arrange.card(deployment)
    day = dt.timedelta(days=1)
    inside = arrange.sequence(deployment, card, captured_at=START + 2 * day)
    arrange.sequence(deployment, card, captured_at=START)
    arrange.sequence(deployment, card, captured_at=START + 9 * day)
    scope = PrioritisationScope(
        survey=None,
        stations=frozenset({station}),
        deployments=frozenset(),
        period=Period(start=(START + day).date(), end=(START + 5 * day).date()),
    )
    assert reads.sequences_prioritised(scope) == {inside}
