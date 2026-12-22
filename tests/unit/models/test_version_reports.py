"""The rules that shape the report of a dataset version (UC-38 main.2, UC-08 E3, E4, V4).

Each rule reads only its arguments, so each test builds the rows that it needs and names the rule
it checks. Every person, survey and field is invented (D-1082).
"""

import datetime as dt
import uuid

import pytest

from pacha.models.datasets import LineId
from pacha.models.version_reads import CarriedRow, VersionRow
from pacha.models.version_reports import (
    deletion_blockers,
    examples_change,
    matches,
    part_of,
    split_notes,
)
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import (
    DeletionBlocker,
    EvidenceLevel,
    SplitNoteKind,
    SplitPart,
)
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SurveyId,
)
from tests.support.version_views import category_count

_SURVEY = SurveyId(uuid.UUID(int=1))
_OTHER_SURVEY = SurveyId(uuid.UUID(int=2))
_TARGET = ObservationFieldId(uuid.UUID(int=3))
_CARRIED = ObservationFieldId(uuid.UUID(int=4))
_OTHER_TARGET = ObservationFieldId(uuid.UUID(int=5))
_FIRST = FieldValueId(uuid.UUID(int=10))
_SECOND = FieldValueId(uuid.UUID(int=11))
_THIRD = FieldValueId(uuid.UUID(int=12))


def _row(
    *,
    parent: DatasetVersionId | None = None,
    scope_period: dtos.Period | None = None,
    has_test_stations: bool = True,
) -> VersionRow:
    """Build the row of a version, drawn afresh and with a fair split unless a test says not."""
    return VersionRow(
        id=DatasetVersionId(uuid.UUID(int=100)),
        number=1,
        name="highland-2026-v1",
        saved_at=dt.datetime(2026, 3, 1, tzinfo=dt.UTC),
        hash="a" * 64,
        evidence_level=EvidenceLevel.FINAL_FIELDS,
        frames_per_second=1.0,
        crops_per_track=40,
        test_share=0.2,
        people_media_included=True,
        scope_period=scope_period,
        labels_changed_today=0,
        blanked_values=0,
        has_test_stations=has_test_stations,
        observations=frozenset(),
        generated_by=PersonId(uuid.UUID(int=5)),
        stations=frozenset(),
        fields=frozenset({_TARGET, _CARRIED}),
        surveys=frozenset({_SURVEY}),
        scope_deployments=frozenset(),
        excluded_media=frozenset(),
        line=LineId(uuid.UUID(int=6)),
        parent=parent,
        retraining_request=None,
    )


_CARRIED_ROWS = [
    CarriedRow(_TARGET, is_target=True, agreement=None),
    CarriedRow(_CARRIED, is_target=False, agreement=None),
]


def _period(start: str, end: str) -> dtos.Period:
    return dtos.Period(start=dt.date.fromisoformat(start), end=dt.date.fromisoformat(end))


def test_each_kind_of_work_on_a_version_blocks_its_deletion_once_in_a_fixed_order() -> None:
    uses = ["ExtendingVersion", "TrainingRun", "TrainingRun", "Evaluation", "ModelDeclaringIt"]

    assert deletion_blockers(uses) == (
        DeletionBlocker.TRAINING_RUN_NAMES_VERSION,
        DeletionBlocker.EVALUATION_RESTS_ON_VERSION,
        DeletionBlocker.MODEL_DECLARES_VERSION,
        DeletionBlocker.ANOTHER_VERSION_EXTENDS_IT,
    )
    assert not deletion_blockers([])


@pytest.mark.parametrize(
    ("group", "part"),
    [
        (1, SplitPart.UNSEEN),
        (2, SplitPart.VALIDATION),
        (3, SplitPart.TAUGHT),
        (5, SplitPart.TAUGHT),
        (None, SplitPart.TAUGHT),
    ],
)
def test_a_station_falls_in_the_part_of_its_group_and_a_station_with_no_group_trains(
    group: int | None, part: SplitPart
) -> None:
    assert part_of(group) is part


@pytest.mark.parametrize(
    ("survey", "period", "target", "expected"),
    [
        (None, None, None, True),
        (_SURVEY, None, None, True),
        (_OTHER_SURVEY, None, None, False),
        (None, None, _TARGET, True),
        (None, None, _CARRIED, False),
        (None, None, ObservationFieldId(uuid.UUID(int=99)), False),
    ],
    ids=["all", "its survey", "another survey", "a target", "a carried field", "an unknown field"],
)
def test_a_version_matches_the_survey_and_the_target_field_that_a_list_names(
    survey: SurveyId | None,
    period: dtos.Period | None,
    target: ObservationFieldId | None,
    expected: bool,  # noqa: FBT001  # The table's last column is the verdict.
) -> None:
    assert matches(_row(), _CARRIED_ROWS, survey, period, target) is expected


@pytest.mark.parametrize(
    ("asked", "expected"),
    [
        (_period("2025-12-01", "2025-12-31"), False),
        (_period("2025-12-01", "2026-01-01"), True),
        (_period("2026-01-15", "2026-01-20"), True),
        (_period("2026-02-01", "2026-02-15"), True),
        (_period("2026-02-02", "2026-02-15"), False),
    ],
    ids=["before", "touches the start", "inside", "touches the end", "after"],
)
def test_a_version_matches_a_period_that_overlaps_its_scope_period_edges_included(
    asked: dtos.Period,
    expected: bool,  # noqa: FBT001  # The table's last column is the verdict.
) -> None:
    version = _row(scope_period=_period("2026-01-01", "2026-02-01"))

    assert matches(version, _CARRIED_ROWS, None, asked, None) is expected


def test_a_version_with_no_scope_period_matches_no_period() -> None:
    assert not matches(_row(), _CARRIED_ROWS, None, _period("2026-01-01", "2026-02-01"), None)


def test_a_version_with_no_fair_split_says_so_and_a_fresh_draw_says_it_does_not_compare() -> None:
    version = _row(has_test_stations=False)
    agreed = [CarriedRow(_TARGET, is_target=True, agreement=0.84)]

    notes = split_notes(version, agreed, replaces_line=True)

    assert [note.kind for note in notes] == [
        SplitNoteKind.NO_FAIR_SPLIT,
        SplitNoteKind.FRESH_DRAW_NOT_COMPARABLE,
    ]


def test_a_version_with_no_agreement_on_a_target_says_so_whatever_a_carried_field_measured() -> (
    None
):
    rows = [
        CarriedRow(_TARGET, is_target=True, agreement=None),
        CarriedRow(_CARRIED, is_target=False, agreement=0.9),
    ]

    notes = split_notes(_row(), rows, replaces_line=False)

    assert [note.kind for note in notes] == [SplitNoteKind.NO_AGREEMENT_FIGURE]


def test_a_version_with_an_agreement_on_one_target_does_not_warn_of_the_other() -> None:
    rows = [
        CarriedRow(_TARGET, is_target=True, agreement=0.84),
        CarriedRow(_OTHER_TARGET, is_target=True, agreement=None),
    ]

    assert not split_notes(_row(), rows, replaces_line=False)


def test_an_extension_never_says_that_it_does_not_compare() -> None:
    version = _row(parent=DatasetVersionId(uuid.UUID(int=7)))
    agreed = [CarriedRow(_TARGET, is_target=True, agreement=0.84)]

    assert not split_notes(version, agreed, replaces_line=True)


def _count(value: FieldValueId, examples: int | None) -> dtos.CategoryCount:
    return category_count(_TARGET, str(value), examples)


def test_the_changes_from_a_parent_name_the_categories_added_and_dropped_and_the_examples() -> None:
    parent = [_count(_FIRST, 10), _count(_SECOND, 4)]
    version = [_count(_SECOND, 6), _count(_THIRD, None)]

    added, removed, examples = examples_change(parent, version)

    assert (added, removed) == ((_THIRD,), (_FIRST,))
    assert examples == (
        dtos.ExamplesChange(category=_FIRST, in_parent=10, in_version=0),
        dtos.ExamplesChange(category=_SECOND, in_parent=4, in_version=6),
        dtos.ExamplesChange(category=_THIRD, in_parent=0, in_version=0),
    )


def test_a_category_that_the_parent_counted_without_examples_has_none_in_the_parent() -> None:
    parent = [_count(_FIRST, None)]
    version = [_count(_FIRST, 3)]

    _, _, examples = examples_change(parent, version)

    assert examples == (dtos.ExamplesChange(category=_FIRST, in_parent=0, in_version=3),)
