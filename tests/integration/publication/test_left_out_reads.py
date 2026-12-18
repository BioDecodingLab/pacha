"""What the reads kept out of a package: binned media, restricted fields and open sequences.

The season of ``PublicationWorld`` holds one medium in «Papelera», one field that coordinators
alone read, and two sequences that hold a readable field that is not yet Final. The preview counts
them from the ``left_out`` of each package that ``read_packages`` gives (UC-11 main.2; D-956,
D-360).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.publication.levels import NO_AUTOMATION
from pacha.publication.rows import LeftOutFacts
from pacha.publication.sources import read_packages
from pacha.shared_kernel.dtos import ExportScope, Period
from pacha.shared_kernel.enumerations import (
    EvidenceLevel,
    FieldState,
    FileState,
    SamplingDesign,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ObservationFieldId, SurveyId
from pacha.shared_kernel.periods import period_window
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import AnalysisFiles
from tests.support.export_scope import PERSON_MEDIUM, SURVEY, WEST
from tests.support.publication import PublicationWorld
from tests.support.publication_season import OFFSET, ORGANISATION, SEASON

NOTES = ObservationFieldId(SEASON.fields["Notes"])
"""The season's field that coordinators alone read."""


@pytest.fixture
def world(tmp_path: Path) -> Iterator[PublicationWorld]:
    """The season, in the test's own folder."""
    with PublicationWorld.open(tmp_path / "data") as opened:
        opened.season()
        yield opened


def _packages(
    world: PublicationWorld,
    extensions: Path,
    scope: ExportScope,
    level: EvidenceLevel = EvidenceLevel.FINAL_FIELDS,
) -> dict[SamplingDesign, LeftOutFacts]:
    modules = [Module.FIELD_REGISTER, Module.MEDIA, Module.ANNOTATION]
    if level is EvidenceLevel.MODELS_ONLY:
        world.files.create(Module.MODELS)
        modules.append(Module.MODELS)
    files = AnalysisFiles(world.files.folder, modules, extensions)
    designs = world.deployments().sampling_designs_of(scope)
    read = read_packages(files, scope, designs, level=level, automated=NO_AUTOMATION)
    return {design: package.left_out for design, package in read.items()}


def _left_out(
    world: PublicationWorld,
    extensions: Path,
    level: EvidenceLevel = EvidenceLevel.FINAL_FIELDS,
    period: Period | None = None,
) -> LeftOutFacts:
    scope = ExportScope(surveys=frozenset({SURVEY}), deployments=frozenset(), period=period)
    ((_, left_out),) = _packages(world, extensions, scope, level).items()
    return left_out


def _field_row(
    world: PublicationWorld, number: int, sequence: uuid.UUID, track: int, field: str
) -> None:
    """Add a field of a sequence that nobody made Final, as a later field of the list would be."""
    world.files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {
            "id": uuid.UUID(int=number),
            "track": uuid.UUID(int=track),
            "sequence": sequence,
            "field": SEASON.fields[field],
            "state": FieldState.OPEN,
        },
    )


def test_the_final_level_counts_the_binned_media_the_restricted_fields_and_the_open_ones(
    world: PublicationWorld, duckdb_extensions: Path
) -> None:
    left_out = _left_out(world, duckdb_extensions)

    assert left_out == LeftOutFacts(
        trashed_media=1, restricted_fields=frozenset({NOTES}), sequences_below_level=2
    )


def test_a_sequence_with_two_open_fields_counts_once_among_the_sequences_below_the_level(
    world: PublicationWorld, duckdb_extensions: Path
) -> None:
    # The genus sequence already holds an open count, and now an open behaviour too: three open
    # fields in two sequences, the genus sequence and the silent one.
    _field_row(world, 6010, SEASON.genus, 4002, "Behaviour")

    assert _left_out(world, duckdb_extensions).sequences_below_level == 2


def test_an_open_field_that_coordinators_alone_read_puts_no_sequence_below_the_level(
    world: PublicationWorld, duckdb_extensions: Path
) -> None:
    # The person sequence holds nothing but a Final field, so only a restricted field is open.
    _field_row(world, 6011, SEASON.person, 4003, "Notes")

    left_out = _left_out(world, duckdb_extensions)

    assert left_out.sequences_below_level == 2
    assert left_out.restricted_fields == {NOTES}


def test_a_restricted_field_that_two_sequences_hold_counts_once(
    world: PublicationWorld, duckdb_extensions: Path
) -> None:
    # The notes of the tapir sequence are restricted, and so are the notes of the genus sequence.
    _field_row(world, 6012, SEASON.genus, 4002, "Notes")

    assert _left_out(world, duckdb_extensions).restricted_fields == {NOTES}


def test_the_level_models_only_reads_no_field_of_the_answers_so_none_falls_below_it(
    world: PublicationWorld, duckdb_extensions: Path
) -> None:
    left_out = _left_out(world, duckdb_extensions, EvidenceLevel.MODELS_ONLY)

    assert left_out.sequences_below_level == 0
    assert (left_out.trashed_media, left_out.restricted_fields) == (1, frozenset({NOTES}))


def test_a_period_counts_the_binned_media_of_its_days_alone(
    world: PublicationWorld, duckdb_extensions: Path
) -> None:
    binned_day = Period(start=dt.date(2025, 3, 3), end=dt.date(2025, 3, 3))
    later = Period(start=dt.date(2025, 3, 10), end=dt.date(2025, 3, 12))

    assert _left_out(world, duckdb_extensions, period=binned_day).trashed_media == 1
    assert _left_out(world, duckdb_extensions, period=later).trashed_media == 0


def test_an_erased_medium_counts_with_the_binned_one(
    world: PublicationWorld, duckdb_extensions: Path
) -> None:
    world.change(Module.MEDIA, "media", PERSON_MEDIUM, file_state=FileState.ERASED)

    assert _left_out(world, duckdb_extensions).trashed_media == 2


@pytest.mark.parametrize(
    ("edge", "shift", "counted"),
    [(0, 0, 1), (0, -1, 0), (1, 0, 1), (1, 1, 0)],
    ids=[
        "the first instant",
        "one microsecond before",
        "the last instant",
        "one microsecond after",
    ],
)
def test_a_binned_medium_counts_from_the_first_instant_of_the_period_to_its_last(
    world: PublicationWorld, duckdb_extensions: Path, edge: int, shift: int, counted: int
) -> None:
    day = Period(start=dt.date(2025, 3, 3), end=dt.date(2025, 3, 3))
    taken = period_window(day, OFFSET)[edge] + dt.timedelta(microseconds=shift)
    world.change(Module.MEDIA, "card_medium", SEASON.binned, timestamp=taken)

    assert _left_out(world, duckdb_extensions, period=day).trashed_media == counted


def test_a_field_that_everybody_reads_is_never_a_restricted_field(
    world: PublicationWorld, duckdb_extensions: Path
) -> None:
    # The notes field of the season is the only one that coordinators alone read.
    assert _left_out(world, duckdb_extensions).restricted_fields == {NOTES}


def test_a_package_counts_only_what_the_reads_kept_out_of_its_own_deployments(
    world: PublicationWorld, duckdb_extensions: Path
) -> None:
    # A second survey of another design reaches the west deployment alone. The binned medium and
    # the restricted notes lie in the east deployment, which only the first survey's package holds.
    other = SurveyId(uuid.UUID(int=2))
    world.files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {
            "id": other,
            "name": "Monitoreo dirigido",
            "code": "M25D",
            "period": Interval(dt.date(2025, 3, 1), dt.date(2025, 3, 31)),
            "sampling_design": SamplingDesign.TARGETED,
            "organisation": ORGANISATION,
        },
    )
    world.files.arrange(
        Module.FIELD_REGISTER, "survey_deployments", {"survey": other, "deployment": WEST}
    )
    scope = ExportScope(surveys=frozenset({SURVEY, other}), deployments=frozenset(), period=None)

    packages = _packages(world, duckdb_extensions, scope)

    # The west package holds the silent sequence alone, whose species field is still open.
    assert packages == {
        SamplingDesign.SIMPLE_RANDOM: LeftOutFacts(
            trashed_media=1, restricted_fields=frozenset({NOTES}), sequences_below_level=2
        ),
        SamplingDesign.TARGETED: LeftOutFacts(sequences_below_level=1),
    }
