"""Scopes, requests and versions for the tests of the dataset versions of Models and datasets.

The scope of a request is what the other modules' views would give: stations with their tracks,
media and answers. Every identifier derives from a station's number, so a test names a station by
its number and reads it back the same way (D-1082: the stations and the people are invented).
"""

import datetime as dt
import uuid
from collections.abc import Iterable, Mapping

from pacha.models.datasets import (
    DatasetSettings,
    DetectorDrawn,
    HabitatNumber,
    LocalityNumber,
    ScopeContent,
    StationContent,
    UnitKey,
)
from pacha.models.evidence import AnswerFact
from pacha.shared_kernel.dtos import (
    CategoryDecision,
    CategoryRef,
    DatasetRequest,
    DatasetScope,
    Period,
)
from pacha.shared_kernel.enumerations import (
    CategoryAction,
    EvidenceLevel,
    FieldState,
    MediaExclusionReason,
    PeopleMediaChoice,
)
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    DeploymentId,
    DetectorId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    StationId,
    SurveyId,
)
from tests.support.models import PRACTITIONER, SPECIES, ModelsWorld

SURVEY = SurveyId(uuid.UUID(int=900))
DETECTOR = DetectorId(uuid.UUID(int=901))
MONITORING = Period(start=dt.date(2025, 1, 1), end=dt.date(2026, 6, 30))


def station_id(number: int) -> StationId:
    """Give the identifier of the station that a test names by its number."""
    return StationId(uuid.UUID(int=1000 + number))


def medium_id(number: int, copy: int) -> MediaId:
    """Give the identifier of a station's medium by the station's number and the medium's."""
    return MediaId(uuid.UUID(int=10_000_000 + number * 10_000 + copy))


def category(number: int) -> FieldValueId:
    """Give the identifier of a value of the target field, such as a species."""
    return FieldValueId(uuid.UUID(int=6000 + number))


def station(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test shapes any part of it.
    number: int,
    *,
    tracks: int = 10,
    unit: UnitKey | None = None,
    habitat: HabitatNumber | None = None,
    locality: LocalityNumber | None = None,
    categories: Iterable[int] = (),
    media: int = 2,
) -> StationContent:
    """Build the content of one station: its tracks, media, sequences and answers.

    Args:
        number: The station's number, which names every identifier it holds.
        tracks: The tracks of the scope at the station.
        unit: The unit that the station is drawn in; the station alone when None.
        habitat: The habitat's unnamed number.
        locality: The locality's unnamed number.
        categories: The numbers of the categories that the station records.
        media: How many media the station holds, two for each sequence.

    Returns:
        The station's content, with one Final answer to the species for each sequence.
    """
    sequences = range(max(media // 2, 1))
    return StationContent(
        station=station_id(number),
        tracks=tracks,
        unit=unit or UnitKey(f"unit {number:04d}"),
        habitat=habitat,
        locality=locality,
        categories=frozenset(category(n) for n in categories),
        deployments=frozenset({DeploymentId(uuid.UUID(int=2000 + number))}),
        sequences=frozenset(
            SequenceId(uuid.UUID(int=20_000_000 + number * 10_000 + k)) for k in sequences
        ),
        media={medium_id(number, k): SURVEY for k in range(media)},
        facts=tuple(
            AnswerFact(
                answer=ObservationId(uuid.UUID(int=30_000_000 + number * 10_000 + k)),
                sequence=SequenceId(uuid.UUID(int=20_000_000 + number * 10_000 + k)),
                field=SPECIES,
                state=FieldState.FINAL,
                by_expert=False,
                leads=True,
                depends_on_species=False,
            )
            for k in sequences
        ),
    )


def scope(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test shapes any part of it.
    stations: int = 12,
    *,
    tracks: int = 10,
    habitat: HabitatNumber | None = None,
    locality: LocalityNumber | None = None,
    categories: Iterable[int] = (),
    media: int = 2,
) -> ScopeContent:
    """Build a scope of equal stations, which gives a fair split with the default settings.

    Args:
        stations: How many stations the scope holds.
        tracks: The tracks at each station.
        habitat: The habitat that every station stands in.
        locality: The locality that every station stands in.
        categories: The numbers of the categories that every station records.
        media: How many media each station holds.

    Returns:
        The scope, with one detector that drew its boxes and one carried field.
    """
    return ScopeContent(
        stations=tuple(
            station(
                n,
                tracks=tracks,
                habitat=habitat,
                locality=locality,
                categories=categories,
                media=media,
            )
            for n in range(1, stations + 1)
        ),
        species=SPECIES,
        carried_fields=frozenset({ObservationFieldId(uuid.UUID(int=44))}),
        detectors=(DetectorDrawn(DETECTOR, 0.2, 4120),),
        exclusions={},
    )


def request(**changes: object) -> DatasetRequest:
    """Build the request of a version drawn afresh at the default evidence level.

    Args:
        **changes: The fields of the request to change.

    Returns:
        The request: the species as the target field, Final fields only, the people kept in.
    """
    plain = DatasetRequest(
        scope=DatasetScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=None),
        target_fields=frozenset({SPECIES}),
        evidence_level=EvidenceLevel.FINAL_FIELDS,
        people_media=PeopleMediaChoice.INCLUDE,
        parent_version=None,
        retraining_request=None,
        decisions=frozenset(),
        left_out_media=frozenset(),
        confirmed_without_fair_split=False,
    )
    return plain.model_copy(update=changes)


def cap(crops: int, species: int = 1) -> CategoryDecision:
    """Build the decision that caps the training crops of the larger categories."""
    return CategoryDecision(
        category=CategoryRef(field=SPECIES, value=str(category(species))),
        action=CategoryAction.CAP_TRAINING_CROPS,
        training_crop_cap=crops,
    )


def generate(
    world: ModelsWorld,
    *,
    member: PersonId = PRACTITIONER,
    line_name: str | None = "highland-2026",
    content: ScopeContent | None = None,
    **changes: object,
) -> DatasetVersionId:
    """Generate a version through the service and give its identifier.

    Args:
        world: The world of the test.
        member: The person who generates it.
        line_name: The name of the new line, for a version drawn afresh.
        content: The scope's content, which stays as it was when None.
        **changes: The fields of the request to change.

    Returns:
        The new version.
    """
    if content is not None:
        world.sources.content = content
    before = {row[0] for row in world.rows("SELECT id FROM dataset_version")}
    world.service.generate_dataset_version(member, request(**changes), line_name)
    (new,) = [r[0] for r in world.rows("SELECT id FROM dataset_version") if r[0] not in before]
    return DatasetVersionId(uuid.UUID(str(new)))


LEFT_OUT = MediaExclusionReason.NEAR_IDENTICAL_COPY
DEFAULTS = DatasetSettings()


def is_practitioner(world: ModelsWorld, arguments: Mapping[str, object]) -> bool:
    """Read P1 of a command on a version: the member exists and is a practitioner."""
    return world.holds_role(arguments["member"], "MLPractitioner")


def version_exists(world: ModelsWorld, arguments: Mapping[str, object], name: str) -> bool:
    """Read P2 of a command on a version: the version that the argument names has a row."""
    return bool(world.rows("SELECT 1 FROM dataset_version WHERE id = ?", str(arguments[name])))


def asks_for_no_request(_world: ModelsWorld, arguments: Mapping[str, object]) -> bool:
    """Read P3 of the commands on a begun version: the call names no retraining request."""
    return arguments["retraining_request"] is None
