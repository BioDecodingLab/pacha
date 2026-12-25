"""Unit tests of PartitionViews, the adapter that serves Annotation's PartitionReads in PACHA.

The adapter reads each fact of a partition from the module that owns it, through that module's
view, and reads batches and tracks from Annotation's own file (D-1038, D-1057). Each test arranges
the owners' rows in its own data folder and opens Annotation's file as the core does.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from dataclasses import replace

import pytest

from pacha.annotation.adapters import OwnerViews, PartitionViews
from pacha.annotation.domain import MediumFacts, SequenceFacts
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.dtos import HeightBand
from pacha.shared_kernel.enumerations import FileState, ScopeLevel
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    BatchId,
    DeploymentId,
    ObservationFieldId,
    PrioritisedSetId,
    SequenceId,
    StationId,
)
from tests.support.clock import START
from tests.support.module_files import ModuleFiles
from tests.support.partition_data import request_of
from tests.support.partition_views import FIRST_DAY, Medium, PartitionFiles, level_scope
from tests.support.rows import seeded_row


@pytest.fixture
def reads(module_files: ModuleFiles) -> Iterator[PartitionViews]:
    with open_own_file(module_files.folder) as own:
        yield PartitionViews(own, OwnerViews.in_folder(module_files.folder))


def _utc(year: int, month: int, day: int) -> dt.datetime:
    return dt.datetime(year, month, day, 12, tzinfo=dt.UTC)


def test_a_survey_level_covers_the_sequences_of_every_deployment_it_groups(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey, other = arrange.survey(), arrange.survey("S27")
    station = arrange.station()
    first, second = arrange.deployment(station, survey), arrange.deployment(station, survey)
    covered = arrange.sequences_at(first.deployment, 2) | arrange.sequences_at(second.deployment, 1)
    arrange.sequences_at(arrange.deployment(station, other).deployment, 2)

    sequences = reads.sequences_of(level_scope(ScopeLevel.SURVEY, survey=survey))

    assert sequences == covered


def test_a_level_of_two_stations_keeps_to_the_survey_that_the_scope_names(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey, earlier = arrange.survey(), arrange.survey("S25")
    north, south = arrange.station("KUY03"), arrange.station("KUY04")
    now = arrange.sequences_at(arrange.deployment(north, survey).deployment, 2)
    now |= arrange.sequences_at(arrange.deployment(south, survey).deployment, 1)
    before = arrange.sequences_at(arrange.deployment(north, earlier).deployment, 3)
    stations = frozenset({north, south})

    in_survey = reads.sequences_of(
        level_scope(ScopeLevel.STATIONS, survey=survey, stations=stations)
    )
    anywhere = reads.sequences_of(level_scope(ScopeLevel.STATIONS, stations=stations))

    assert in_survey == now
    assert anywhere == now | before


def test_a_level_of_deployments_covers_their_own_sequences(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    asked = [arrange.deployment(station).deployment for _ in range(2)]
    covered = arrange.sequences_at(asked[0], 1) | arrange.sequences_at(asked[1], 2)
    arrange.sequences_at(arrange.deployment(station).deployment, 1)

    sequences = reads.sequences_of(
        level_scope(ScopeLevel.DEPLOYMENTS, deployments=frozenset(asked))
    )

    assert sequences == covered


def test_a_level_of_batches_covers_the_sequences_they_hold_now(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    batch, other = BatchId(uuid.uuid4()), BatchId(uuid.uuid4())
    held, left = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
    rows = (
        {"batch": batch, "sequence": held, "held": True},
        {"batch": batch, "sequence": left, "held": False},
        {"batch": other, "sequence": SequenceId(uuid.uuid4()), "held": True},
    )
    module_files.arrange(Module.ANNOTATION, "batch_membership", *rows)

    sequences = reads.sequences_of(level_scope(ScopeLevel.BATCHES, batches=frozenset({batch})))

    assert sequences == {held}


def test_a_level_of_a_released_set_leaves_out_the_sequences_of_a_deleted_deployment(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    live, deleted = arrange.deployment(station), arrange.deployment(station, deleted=True)
    kept = arrange.sequences_at(live.deployment, 2)
    lost = arrange.sequences_at(deleted.deployment, 1)
    released = PrioritisedSetId(uuid.uuid4())
    with open_own_file(module_files.folder) as own, own.transaction() as connection:
        seeded_row(
            connection,
            "prioritised_set",
            id=str(released),
            sequences=json.dumps(sorted(str(each) for each in kept | lost)),
            released_at="2026-10-05T09:00:00+00:00",
            ranked_by=str(uuid.uuid4()),
            released_by=str(uuid.uuid4()),
        )

    sequences = reads.sequences_of(
        level_scope(ScopeLevel.PRIORITISED_SET, prioritised_set=released)
    )

    assert sequences == kept


def test_a_level_of_a_released_set_that_a_batch_was_cut_from_is_refused(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    released = PrioritisedSetId(uuid.uuid4())
    with open_own_file(module_files.folder) as own, own.transaction() as connection:
        seeded_row(
            connection,
            "prioritised_set",
            id=str(released),
            sequences="[]",
            released_at="2026-10-05T09:00:00+00:00",
            ranked_by=str(uuid.uuid4()),
            released_by=str(uuid.uuid4()),
        )
        seeded_row(connection, "annotation_batch", id=str(uuid.uuid4()), cut_from=str(released))

    with pytest.raises(UnknownIdentifierError, match="no prioritised set"):
        reads.sequences_of(level_scope(ScopeLevel.PRIORITISED_SET, prioritised_set=released))


def test_a_level_of_a_released_set_without_its_set_is_refused_as_invalid_input(
    reads: PartitionViews,
) -> None:
    with pytest.raises(InvalidInputError, match="names the set"):
        reads.sequences_of(level_scope(ScopeLevel.PRIORITISED_SET))


def test_a_level_of_deployments_leaves_out_a_deleted_one(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    live, deleted = arrange.deployment(station), arrange.deployment(station, deleted=True)
    covered = arrange.sequences_at(live.deployment, 2)
    arrange.sequences_at(deleted.deployment, 1)
    asked = frozenset({live.deployment, deleted.deployment})

    sequences = reads.sequences_of(level_scope(ScopeLevel.DEPLOYMENTS, deployments=asked))

    assert sequences == covered


def test_a_survey_level_without_its_survey_is_refused_as_invalid_input(
    reads: PartitionViews,
) -> None:
    with pytest.raises(InvalidInputError) as refused:
        reads.sequences_of(level_scope(ScopeLevel.SURVEY))

    assert refused.value.location == "scope"


def test_the_facts_of_a_sequence_join_media_the_register_and_annotation_s_tracks(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey = arrange.survey()
    placed = arrange.deployment(arrange.station("KUY03"), survey)
    card = arrange.card(placed.deployment, "KUY03_R1")
    seen = arrange.sequence(placed.deployment, card, Medium(is_night=True), confidence=0.9)
    plain = arrange.sequence(placed.deployment, card, Medium(state=FileState.LOST))
    track = {"sequence": seen, "individual": uuid.uuid4()}
    module_files.arrange(Module.ANNOTATION, "track", track, {"sequence": plain})

    facts = reads.facts_of([seen, plain])

    expected = SequenceFacts(
        sequence=seen,
        survey=survey,
        station=placed.station,
        station_code="KUY03",
        deployment=placed.deployment,
        camera=placed.camera,
        card="KUY03_R1",
        card_id=card,
        captured_at=START,
        media=(MediumFacts(FileState.AVAILABLE, is_night=True),),
        withdrawn=False,
        confidence=0.9,
        individually_identified=True,
    )
    assert facts == {
        seen: expected,
        plain: replace(
            expected,
            sequence=plain,
            media=(MediumFacts(FileState.LOST, is_night=False),),
            confidence=None,
            individually_identified=False,
        ),
    }


def test_two_surveys_that_split_a_deployment_give_each_sequence_the_survey_of_its_day(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    # S26 counts the first half of 2030 and S27 the days from 1 July 2030 (D-609).
    first_half = arrange.survey("S26", starts=FIRST_DAY, ends=dt.date(2030, 6, 30))
    second_half = arrange.survey("S27", starts=dt.date(2030, 7, 1))
    placed = arrange.deployment(arrange.station(), first_half, second_half)
    card = arrange.card(placed.deployment)
    january = arrange.sequence(placed.deployment, card, captured_at=_utc(2030, 1, 7))
    august = arrange.sequence(placed.deployment, card, captured_at=_utc(2030, 8, 7))

    facts = reads.facts_of([january, august])

    assert (facts[january].survey, facts[august].survey) == (first_half, second_half)


def test_a_sequence_after_the_earlier_survey_ends_takes_the_later_one(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    earlier = arrange.survey("S26", starts=dt.date(2029, 1, 1), ends=dt.date(2029, 12, 31))
    later = arrange.survey("S27", starts=FIRST_DAY)
    placed = arrange.deployment(arrange.station(), earlier, later)
    sequence = arrange.sequence(
        placed.deployment, arrange.card(placed.deployment), captured_at=_utc(2030, 1, 7)
    )

    facts = reads.facts_of([sequence])

    assert facts[sequence].survey == later


def test_a_level_of_deployments_that_no_survey_groups_waits_for_the_survey_its_batches_name(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    alone = arrange.deployment(arrange.station())
    arrange.sequences_at(alone.deployment, 2)
    level = level_scope(ScopeLevel.DEPLOYMENTS, deployments=frozenset({alone.deployment}))
    sequences = reads.sequences_of(level)

    with pytest.raises(NotImplementedError, match="no survey groups the deployment"):
        reads.facts_of(sequences)


def test_no_sequence_gives_no_fact(module_files: ModuleFiles, reads: PartitionViews) -> None:
    module_files.create(Module.MEDIA)
    module_files.create(Module.FIELD_REGISTER)

    facts = reads.facts_of([])

    assert facts == {}


def test_the_survey_code_and_the_untested_mark_come_from_their_owners(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    survey = arrange.survey("S26")
    species = ObservationFieldId(uuid.uuid4())
    arrange.model(species, untested=True)
    request = request_of(level_scope(ScopeLevel.SURVEY, survey=survey), frozenset({species}))

    code, untested = reads.survey_code(survey), reads.model_untested(request)

    assert (code, untested) == ("S26", True)


def test_the_code_of_a_deployment_comes_from_the_register(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    (row,) = module_files.arrange(
        Module.FIELD_REGISTER, "deployment", {"code": "ST22 CAM 207 2030-01-01"}
    )

    code = reads.deployment_code(DeploymentId(uuid.UUID(row)))

    assert code == "ST22 CAM 207 2030-01-01"


def test_the_place_of_a_sighting_is_the_code_of_the_deployments_station(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    (row,) = module_files.arrange(Module.FIELD_REGISTER, "station", {"code": "KUY03"})
    placed = arrange.deployment(StationId(uuid.UUID(row)))

    assert reads.station_code_of(placed.deployment) == "KUY03"


def test_the_band_of_a_sequence_comes_from_its_stations_altitude_in_the_register(
    module_files: ModuleFiles, reads: PartitionViews
) -> None:
    arrange = PartitionFiles(module_files)
    (row,) = module_files.arrange(
        Module.FIELD_REGISTER, "station", {"code": "KUY03", "altitude_metres": 2740.0}
    )
    placed = arrange.deployment(StationId(uuid.UUID(row)))

    band = reads.height_band_of(placed.deployment)

    assert band == HeightBand(from_metres=2500, to_metres=3000)
