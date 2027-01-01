"""Unit tests of the view methods that a partition reads from the Field register, Media and Models.

Each test arranges rows in the owners' files of its own data folder, as the owners' commands would
write them, and reads them back through the kernel's read-only views (D-1038, D-1057). A level
covers every sequence of its deployments, whatever the request's period and filters (UC-06
main.2, D-535), and the facts of each sequence decide how the partition cuts it.
"""

import datetime as dt
import uuid
from collections.abc import Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import HeightBand, PartitionRequest, Position
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    ObservationFieldId,
    SequenceId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.values import (
    DeploymentReading,
    GroupingSurvey,
    MediumReading,
    SequenceReading,
    height_band_of_altitude,
)
from pacha.shared_kernel.views import (
    DeploymentView,
    ModelsView,
    NightPlace,
    SequenceView,
    SurveyView,
)
from tests.support.annotation import station_scope
from tests.support.clock import START
from tests.support.module_files import ModuleFiles
from tests.support.partition_data import request_of
from tests.support.partition_views import FIRST_DAY, Medium, PartitionFiles


def _register(files: ModuleFiles) -> tuple[SurveyView, DeploymentView]:
    owner = files.owner_file(Module.FIELD_REGISTER)
    return SurveyView(owner), DeploymentView(owner)


def _sequences(files: ModuleFiles) -> SequenceView:
    return SequenceView(files.owner_file(Module.MEDIA))


def _asking(*fields: ObservationFieldId) -> PartitionRequest:
    return request_of(station_scope(StationId(uuid.uuid4())), frozenset(fields))


def test_a_survey_of_two_deployments_lists_both_and_leaves_out_a_deleted_one(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    survey, other = arrange.survey(), arrange.survey("S27")
    station = arrange.station()
    first = arrange.deployment(station, survey)
    second = arrange.deployment(arrange.station("KUY04"), survey, other)
    arrange.deployment(station, survey, deleted=True)
    arrange.deployment(station, other)

    deployments = _register(module_files)[0].get_deployments(survey)

    assert deployments == {first.deployment, second.deployment}


def test_a_survey_that_the_register_lacks_groups_no_deployment(module_files: ModuleFiles) -> None:
    PartitionFiles(module_files).survey()

    deployments = _register(module_files)[0].get_deployments(SurveyId(uuid.uuid4()))

    assert deployments == set()


def test_a_survey_gives_its_code_and_an_unknown_survey_is_an_unknown_identifier(
    module_files: ModuleFiles,
) -> None:
    survey = PartitionFiles(module_files).survey("S26")
    surveys = _register(module_files)[0]

    code = surveys.code_of(survey)

    assert code == "S26"
    with pytest.raises(UnknownIdentifierError):
        surveys.code_of(SurveyId(uuid.uuid4()))


def test_a_level_of_two_stations_lists_their_live_deployments_alone(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    survey = arrange.survey()
    north, south, east = arrange.station("KUY03"), arrange.station("KUY04"), arrange.station()
    kept = {
        arrange.deployment(north, survey).deployment,
        arrange.deployment(north).deployment,
        arrange.deployment(south, survey).deployment,
    }
    arrange.deployment(south, survey, deleted=True)
    arrange.deployment(east, survey)

    deployments = _register(module_files)[1].deployments_at({north, south})

    assert deployments == kept


def test_a_deployment_reads_its_survey_period_station_code_camera_and_offset(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    last_day = FIRST_DAY + dt.timedelta(days=180)
    survey = arrange.survey(ends=last_day)
    offset = -dt.timedelta(hours=5)
    placed = arrange.deployment(arrange.station("KUY03"), survey, utc_offset=offset)

    readings = _register(module_files)[1].readings_of({placed.deployment})

    expected = DeploymentReading(
        surveys=(GroupingSurvey(survey=survey, starts=FIRST_DAY, ends=last_day, deleted=False),),
        station=placed.station,
        station_code="KUY03",
        camera=placed.camera,
        utc_offset=offset,
    )
    assert readings == {placed.deployment: expected}


def test_a_deployment_of_three_surveys_lists_the_live_ones_by_first_day_then_the_deleted_one(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    # The identifiers run against the starts, so an order by identifier alone gives another list.
    deleted = arrange.survey(
        "S25",
        starts=FIRST_DAY - dt.timedelta(days=400),
        deleted=True,
        identifier=SurveyId(uuid.UUID(int=1)),
    )
    first = arrange.survey("S26", starts=FIRST_DAY, identifier=SurveyId(uuid.UUID(int=3)))
    later = arrange.survey(
        "S27", starts=FIRST_DAY + dt.timedelta(days=1), identifier=SurveyId(uuid.UUID(int=2))
    )
    placed = arrange.deployment(station, later, deleted, first)

    readings = _register(module_files)[1].readings_of({placed.deployment})

    order = [grouping.survey for grouping in readings[placed.deployment].surveys]
    assert order == [first, later, deleted]


def test_a_deployment_that_no_survey_groups_lists_no_survey(module_files: ModuleFiles) -> None:
    arrange = PartitionFiles(module_files)
    alone = arrange.deployment(arrange.station())

    readings = _register(module_files)[1].readings_of({alone.deployment})

    assert readings[alone.deployment].surveys == ()


def test_a_deployment_that_the_register_lacks_is_an_unknown_identifier(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    known = arrange.deployment(arrange.station(), arrange.survey())

    with pytest.raises(UnknownIdentifierError):
        _register(module_files)[1].readings_of({known.deployment, DeploymentId(uuid.uuid4())})


def test_a_deployment_shows_the_500_m_band_of_its_stations_altitude(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    (row,) = module_files.arrange(
        Module.FIELD_REGISTER, "station", {"code": "KUY03", "altitude_metres": 3620.0}
    )
    placed = arrange.deployment(StationId(uuid.UUID(row)))

    band = _register(module_files)[1].height_band_of(placed.deployment)

    assert band == HeightBand(from_metres=3500, to_metres=4000)


def test_a_station_without_an_altitude_shows_no_band(module_files: ModuleFiles) -> None:
    arrange = PartitionFiles(module_files)
    placed = arrange.deployment(arrange.station())

    assert _register(module_files)[1].height_band_of(placed.deployment) is None


def test_the_band_of_a_deployment_that_the_register_lacks_is_an_unknown_identifier(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    arrange.deployment(arrange.station())

    with pytest.raises(UnknownIdentifierError):
        _register(module_files)[1].height_band_of(DeploymentId(uuid.uuid4()))


def test_the_sun_is_read_at_the_generalised_position_and_the_band(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    position = Position(latitude=-0.2, longitude=-78.3)
    (row,) = module_files.arrange(
        Module.FIELD_REGISTER,
        "station",
        {
            "code": "KUY03",
            "altitude_metres": 3620.0,
            "generalised_position": position.model_dump_json(),
        },
    )
    placed = arrange.deployment(StationId(uuid.UUID(row)))

    place = _register(module_files)[1].night_place_of(placed.deployment)

    assert place == NightPlace(position=position, band=HeightBand(from_metres=3500, to_metres=4000))


def test_a_station_without_an_altitude_still_tells_where_the_sun_is_read(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    position = Position(latitude=-0.2, longitude=-78.3)
    (row,) = module_files.arrange(
        Module.FIELD_REGISTER,
        "station",
        {"code": "KUY04", "generalised_position": position.model_dump_json()},
    )
    placed = arrange.deployment(StationId(uuid.UUID(row)))

    place = _register(module_files)[1].night_place_of(placed.deployment)

    assert place == NightPlace(position=position, band=None)


def test_no_place_is_read_for_a_station_without_a_position_or_an_unknown_deployment(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    placed = arrange.deployment(arrange.station())
    view = _register(module_files)[1]

    assert view.night_place_of(placed.deployment) is None
    assert view.night_place_of(DeploymentId(uuid.uuid4())) is None


@pytest.mark.parametrize(
    ("altitude", "lower"), [(3500.0, 3500), (3499.9, 3000), (0.0, 0), (499.0, 0)]
)
def test_a_band_holds_its_lower_edge_and_leaves_out_its_upper_one(
    altitude: float, lower: int
) -> None:
    band = height_band_of_altitude(altitude)

    assert band == HeightBand(from_metres=lower, to_metres=lower + 500)


def test_a_level_of_deployments_keeps_the_live_ones_that_the_register_holds(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    live = arrange.deployment(station).deployment
    deleted = arrange.deployment(station, deleted=True).deployment

    kept = _register(module_files)[1].live_among({live, deleted, DeploymentId(uuid.uuid4())})

    assert kept == {live}


def test_a_set_of_deployments_lists_the_sequences_of_their_media(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    first, second, third = (arrange.deployment(station).deployment for _ in range(3))
    expected = arrange.sequences_at(first, 2) | arrange.sequences_at(second, 1)
    arrange.sequences_at(third, 2)

    sequences = _sequences(module_files).of_deployments({first, second})

    assert sequences == expected


def test_a_moved_medium_brings_its_sequence_to_the_deployment_that_holds_it_now(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    station = arrange.station()
    old, new = arrange.deployment(station).deployment, arrange.deployment(station).deployment
    moved = arrange.sequence(old, arrange.card(old), Medium(deployment=new))

    sequences = _sequences(module_files).of_deployments({new})

    assert sequences == {moved}


def test_a_sequence_reads_its_card_time_marks_and_media_in_time_order(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    deployment = arrange.deployment(arrange.station()).deployment
    card = arrange.card(deployment, "KUY03_R2")
    sequence = arrange.sequence(
        deployment,
        card,
        Medium(after=dt.timedelta(seconds=4), is_night=None),
        Medium(state=FileState.UNVERIFIED, is_night=True),
        Medium(after=dt.timedelta(seconds=9), is_night=True, unrecoverable=True),
        withdrawn=True,
        confidence=0.42,
    )

    readings = _sequences(module_files).readings_of({sequence})

    assert readings == {
        sequence: SequenceReading(
            sequence=sequence,
            deployment=deployment,
            card=card,
            card_label="KUY03_R2",
            captured_at=START,
            media=(
                MediumReading(state=FileState.UNVERIFIED, is_night=True),
                MediumReading(state=FileState.AVAILABLE, is_night=None),
                MediumReading(state=FileState.AVAILABLE, is_night=None),
            ),
            withdrawn=True,
            confidence=0.42,
        )
    }


def test_a_sequence_that_the_model_has_not_run_on_has_no_confidence(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    deployment = arrange.deployment(arrange.station()).deployment
    [sequence] = arrange.sequences_at(deployment, 1)

    reading = _sequences(module_files).readings_of({sequence})[sequence]

    assert (reading.confidence, reading.withdrawn) == (None, False)


def test_a_sequence_that_media_lacks_is_an_unknown_identifier(module_files: ModuleFiles) -> None:
    arrange = PartitionFiles(module_files)
    deployment = arrange.deployment(arrange.station()).deployment
    known = arrange.sequences_at(deployment, 1)

    with pytest.raises(UnknownIdentifierError):
        _sequences(module_files).readings_of(known | {SequenceId(uuid.uuid4())})


def test_the_untested_mark_follows_the_current_model_of_an_asked_field(
    module_files: ModuleFiles,
) -> None:
    arrange = PartitionFiles(module_files)
    species, count, sex = (ObservationFieldId(uuid.uuid4()) for _ in range(3))
    arrange.model(species, untested=False)
    arrange.model(count, untested=True)
    arrange.model(sex, untested=True, current=False)
    models = ModelsView(module_files.owner_file(Module.MODELS))

    marks = [models.get_model_untested(_asking(*fields)) for fields in ((species,), (count,))]

    assert marks == [False, True]
    assert models.get_model_untested(_asking(sex, species)) is False
    assert models.get_model_untested(_asking()) is False


@pytest.fixture(scope="module")
def shared_files(tmp_path_factory: pytest.TempPathFactory) -> ModuleFiles:
    # The examples of one property share this folder: each draws new deployments and
    # sequences, so an earlier example's rows lie in deployments that no later example asks.
    files = ModuleFiles(tmp_path_factory.mktemp("partition-views"))
    files.create(Module.MEDIA)
    return files


@given(counts=st.lists(st.integers(min_value=0, max_value=3), max_size=5), data=st.data())
def test_a_set_of_deployments_covers_exactly_the_sequences_that_its_media_lie_in(
    shared_files: ModuleFiles, counts: Sequence[int], data: st.DataObject
) -> None:
    arrange = PartitionFiles(shared_files)
    station = arrange.station()
    deployments = [arrange.deployment(station).deployment for _ in counts]
    sequences = {
        deployment: arrange.sequences_at(deployment, count)
        for deployment, count in zip(deployments, counts, strict=True)
    }
    asked = data.draw(st.sets(st.sampled_from(deployments)) if deployments else st.just(set()))

    covered = _sequences(shared_files).of_deployments(asked)

    assert covered == {s for deployment in asked for s in sequences[deployment]}
