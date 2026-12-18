"""The preview of a dataset version and the fixes for thin categories (UC-08 main.2, V2, E1 to E7).

Each test arranges a draft whose stations a test places by hand, so the part of the split that a
track falls in is the test's own choice and never the draw's. Every station and species is invented
(D-1082). The split's own draw has its tests in test_dataset_draw.py.
"""

import dataclasses
import uuid
from collections.abc import Iterable

import pytest

from pacha.models.datasets import (
    DatasetDraft,
    DatasetSettings,
    Placement,
    ScopeContent,
    SplitCheck,
    StationContent,
    UnitKey,
    draft_of,
    draw_split,
)
from pacha.models.evidence import AnswerFact
from pacha.models.previews import category_figures, preview_of, propose_fixes
from pacha.models.scope_facts import ScopeFigures, ValueFacts
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import (
    CategoryAction,
    CategoryWarning,
    EvidenceLevel,
    FieldState,
    MediaExclusionReason,
    NothingToTrainOnReason,
    TaxonRank,
    UnfairSplitReason,
)
from pacha.shared_kernel.enumerations import SplitCheck as KernelCheck
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.support.datasets import category, medium_id, request, scope, station, station_id
from tests.support.models import OBSERVATION_TYPE, SPECIES
from tests.support.version_views import FakeVersionViews

_GENUS = category(9)
_TAPIR = category(1)
_PUMA = category(2)
_OTHER_GENUS = category(8)
_JAGUAR = category(3)
_SETTINGS = DatasetSettings()
_READER = PersonId(uuid.UUID(int=1))
_MANY = 1_000
"""Frames enough to stay clear of the warning about few frames."""


def _fact(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test shapes any part of it.
    number: int,
    value: FieldValueId | None,
    *,
    track: int | None = None,
    frames: int = 10,
    state: FieldState = FieldState.FINAL,
    by_expert: bool = False,
    night: int = 0,
    no_hour: int = 0,
    answer: int = 0,
    field: ObservationFieldId = SPECIES,
    deployment: DeploymentId | None = None,
) -> AnswerFact:
    """Build the fact of one answer about a station's track, with the value it carries."""
    return AnswerFact(
        answer=ObservationId(uuid.UUID(int=50_000_000 + number * 1_000 + answer)),
        sequence=SequenceId(uuid.UUID(int=20_000_000 + number * 10_000)),
        field=field,
        state=state,
        by_expert=by_expert,
        leads=True,
        depends_on_species=False,
        value=value,
        track=TrackId(uuid.UUID(int=40_000_000 + number * 1_000 + (track or 0))),
        deployment=deployment,
        frames=frames,
        night_frames=night,
        frames_without_hour=no_hour,
    )


def _content(
    stations: Iterable[StationContent], *, values: dict[FieldValueId, ValueFacts] | None = None
) -> ScopeContent:
    """Put stations into a scope with the taxonomy that a merge needs."""
    taxonomy = (
        values
        if values is not None
        else {
            _TAPIR: ValueFacts(SPECIES, TaxonRank.SPECIES, _GENUS),
            _PUMA: ValueFacts(SPECIES, TaxonRank.SPECIES, _GENUS),
            _JAGUAR: ValueFacts(SPECIES, TaxonRank.SPECIES, _OTHER_GENUS),
        }
    )
    return dataclasses.replace(scope(2), stations=tuple(stations), values=dict(taxonomy))


def _at(
    number: int, *facts: AnswerFact, tracks: int = 10, unit: UnitKey | None = None
) -> StationContent:
    """Build a station that holds the given facts and records their categories."""
    plain = station(number, tracks=tracks, unit=unit)
    return dataclasses.replace(
        plain,
        categories=frozenset(fact.value for fact in facts if fact.value is not None),
        facts=tuple(facts),
    )


def _draft(
    content: ScopeContent,
    *,
    held: Iterable[int] = (),
    validation: Iterable[int] = (),
    **changes: object,
) -> DatasetDraft:
    """Draw a draft, then place the stations by hand: held back, validating, or training."""
    asked = request(**changes)
    drawn = draft_of(asked, content, draw_split(content.stations, _SETTINGS, 1))
    held_back = frozenset(station_id(n) for n in held)
    groups = {station_id(n): 1 for n in held} | {station_id(n): 2 for n in validation}
    return dataclasses.replace(
        drawn,
        held_back=held_back,
        placements=tuple(
            Placement(found.station, groups.get(found.station, 3), order)
            for order, found in enumerate(content.stations, start=1)
        ),
        fair_split=True,
        failed_checks=(),
        target_fields=asked.target_fields,
    )


def _preview(
    draft: DatasetDraft, settings: DatasetSettings = _SETTINGS, *, extends: bool = False
) -> dtos.DatasetPreview:
    places = FakeVersionViews().places_of(draft.stations, _READER)
    return preview_of(draft, settings, places, extends=extends)


def _one(preview: dtos.DatasetPreview, value: FieldValueId) -> dtos.CategoryPreview:
    """Find the preview of the category with a value."""
    (found,) = [item for item in preview.categories if item.category.value == str(value)]
    return found


def test_a_track_counts_once_for_a_category_however_many_people_answered_it() -> None:
    two_answers = (_fact(1, _TAPIR, track=1, answer=0), _fact(1, _TAPIR, track=1, answer=1))
    draft = _draft(_content([_at(1, *two_answers)]))

    assert _one(_preview(draft), _TAPIR).tracks == 1


@pytest.mark.parametrize(
    ("level", "counted"),
    [
        (EvidenceLevel.FINAL_FIELDS, 0),
        (EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS, 1),
        (EvidenceLevel.EVERY_HUMAN_ANSWER, 1),
    ],
    ids=["final only", "expert answer", "every answer"],
)
def test_the_preview_counts_a_field_that_an_expert_answered_only_at_the_levels_that_take_it(
    level: EvidenceLevel, counted: int
) -> None:
    open_by_expert = _fact(1, _TAPIR, state=FieldState.OPEN, by_expert=True)
    draft = _draft(_content([_at(1, open_by_expert)]), evidence_level=level)

    tracks = [item.tracks for item in _preview(draft).categories]

    assert sum(tracks) == counted


def test_a_category_counts_its_sequences_and_its_deployments_apart_from_its_tracks() -> None:
    deployment = DeploymentId(uuid.UUID(int=77))
    facts = (
        _fact(1, _TAPIR, track=1, answer=0, deployment=deployment),
        _fact(1, _TAPIR, track=2, answer=1, deployment=deployment),
        _fact(2, _TAPIR, track=3, answer=0, deployment=deployment),
    )
    draft = _draft(_content([_at(1, *facts)]))

    tapir = _one(_preview(draft), _TAPIR)

    # Two tracks lie in the first sequence, and all three tracks lie in one deployment.
    assert (tapir.tracks, tapir.sequences, tapir.deployments) == (3, 2, 1)


def test_an_answer_on_a_carried_field_gives_no_category_and_no_proposal() -> None:
    carried = _fact(1, _PUMA, answer=1, field=OBSERVATION_TYPE, frames=5)
    draft = _draft(_content([_at(1, _fact(1, _TAPIR, frames=5), carried)]))

    figures = category_figures(draft, _SETTINGS)
    proposals = propose_fixes(figures, draft.content, 150)

    # The carried answer is selected and has a value, and still counts toward no category.
    assert carried.answer in draft.answers
    assert [found.value for found in figures] == [_TAPIR]
    assert [item.category.value for item in proposals] == [str(_TAPIR)]
    assert [item.category.value for item in _preview(draft).categories] == [str(_TAPIR)]


def test_a_track_gives_no_more_crops_than_the_organisation_takes_from_one() -> None:
    draft = _draft(_content([_at(1, _fact(1, _TAPIR, frames=100), _fact(2, _TAPIR, frames=5))]))

    tapir = _one(_preview(draft), _TAPIR)

    assert (tapir.frames, tapir.crops) == (105, 40 + 5)


def test_the_night_share_leaves_out_the_frames_without_a_recoverable_hour_and_counts_them() -> None:
    found = _fact(1, _TAPIR, frames=10, night=3, no_hour=2)
    draft = _draft(_content([_at(1, found)]))

    tapir = _one(_preview(draft), _TAPIR)

    assert (tapir.night_share, tapir.night_media_left_out) == (3 / 8, 2)


def test_a_category_with_no_frame_with_an_hour_has_no_night_share() -> None:
    draft = _draft(_content([_at(1, _fact(1, _TAPIR, frames=2, no_hour=2))]))

    assert _one(_preview(draft), _TAPIR).night_share == 0.0


def test_each_track_falls_in_the_part_of_its_station_and_the_crops_follow() -> None:
    stations = [_at(n, _fact(n, _TAPIR, frames=n)) for n in (1, 2, 3, 4)]
    draft = _draft(_content(stations), held=[1], validation=[2])

    tapir = _one(_preview(draft), _TAPIR)

    assert (tapir.test_tracks, tapir.validation_tracks, tapir.training_tracks) == (1, 1, 2)
    assert (tapir.test_crops, tapir.held_back_stations) == (1, frozenset({station_id(1)}))
    figures = category_figures(draft, _SETTINGS)
    assert figures[0].training_crops == 3 + 4


def test_a_version_with_no_five_groups_trains_on_every_station() -> None:
    stations = [_at(n, _fact(n, _TAPIR)) for n in (1, 2)]
    draft = dataclasses.replace(_draft(_content(stations)), placements=(), held_back=frozenset())

    tapir = _one(_preview(draft), _TAPIR)

    assert (tapir.training_tracks, tapir.validation_tracks, tapir.test_tracks) == (2, 0, 0)
    assert CategoryWarning.NOT_TESTED_AT_NEW_PLACE in tapir.warnings


@pytest.mark.parametrize(
    ("limit", "warning"),
    [
        ("few_frames", CategoryWarning.FEW_FRAMES),
        ("few_tracks", CategoryWarning.FEW_TRACKS),
        ("few_stations", CategoryWarning.FEW_STATIONS),
    ],
)
def test_a_limit_of_the_organisation_warns_only_below_it(
    limit: str, warning: CategoryWarning
) -> None:
    # One station, one track and 5 frames: the category sits at 5 frames, 1 track and 1 station.
    draft = _draft(_content([_at(1, _fact(1, _TAPIR, frames=5))]), held=[1])
    at_the_limit = {"few_frames": 5, "few_tracks": 1, "few_stations": 1}[limit]

    at = dataclasses.replace(_SETTINGS, **{limit: at_the_limit})
    above = dataclasses.replace(_SETTINGS, **{limit: at_the_limit + 1})

    assert warning not in _one(_preview(draft, at), _TAPIR).warnings
    assert warning in _one(_preview(draft, above), _TAPIR).warnings


@pytest.mark.parametrize(
    ("test_tracks", "warnings"),
    [
        (0, {CategoryWarning.NOT_TESTED_AT_NEW_PLACE}),
        (29, {CategoryWarning.TOO_FEW_TEST_TRACKS_TO_SCORE, CategoryWarning.BELOW_F1_TEST_MINIMUM}),
        (30, {CategoryWarning.BELOW_F1_TEST_MINIMUM}),
        (54, {CategoryWarning.BELOW_F1_TEST_MINIMUM}),
        (55, set()),
    ],
    ids=["none", "29", "30", "54", "55"],
)
def test_the_test_tracks_of_a_category_warn_below_the_floors_of_the_score_and_of_the_f1_test(
    test_tracks: int, warnings: set[CategoryWarning]
) -> None:
    tapirs = [_fact(1, _TAPIR, track=t, frames=1) for t in range(max(test_tracks, 1))]
    stations = [_at(1, *tapirs), _at(2, _fact(2, _PUMA, frames=_MANY))]
    # With no test track the tapir stands at the station that trains, and the other station tests.
    draft = _draft(_content(stations), held=[1] if test_tracks else [2])

    shown = _one(_preview(draft), _TAPIR).warnings

    floors = {
        CategoryWarning.TOO_FEW_TEST_TRACKS_TO_SCORE,
        CategoryWarning.BELOW_F1_TEST_MINIMUM,
        CategoryWarning.NOT_TESTED_AT_NEW_PLACE,
    }
    assert shown & floors == warnings


@pytest.mark.parametrize(
    ("frames", "warnings"),
    [(149, {CategoryWarning.FEW_TRAINING_CROPS}), (150, set())],
    ids=["149", "150"],
)
def test_a_category_warns_of_too_few_training_crops_at_149_and_not_at_150(
    frames: int, warnings: set[CategoryWarning]
) -> None:
    settings = dataclasses.replace(_SETTINGS, crops_per_track=1_000)
    draft = _draft(_content([_at(1, _fact(1, _TAPIR, frames=frames))]))

    shown = _one(_preview(draft, settings), _TAPIR).warnings

    assert shown & {CategoryWarning.FEW_TRAINING_CROPS} == warnings


def _thin(*, tapir_frames: int = 94, puma_frames: int = 200) -> DatasetDraft:
    stations = [
        _at(1, _fact(1, _TAPIR, frames=tapir_frames)),
        _at(2, _fact(2, _PUMA, frames=puma_frames)),
    ]
    return _draft(_content(stations))


def test_a_thin_category_proposes_a_merge_into_its_genus_with_the_others_of_that_genus() -> None:
    draft = _thin(puma_frames=40)
    settings = dataclasses.replace(_SETTINGS, crops_per_track=1_000)

    proposals = propose_fixes(
        category_figures(draft, settings), draft.content, settings.minimum_training_crops
    )
    proposal, other = proposals[0], proposals[1]

    assert proposal == dtos.DatasetCategoryProposal(
        category=dtos.CategoryRef(field=SPECIES, value=str(_TAPIR)),
        training_crops=94,
        proposed_action=CategoryAction.MERGE_INTO_COARSER_RANK,
        coarser_category=dtos.CategoryRef(field=SPECIES, value=str(_GENUS)),
        merged_with=frozenset({dtos.CategoryRef(field=SPECIES, value=str(_PUMA))}),
    )
    assert other.category.value == str(_PUMA)


def test_a_category_of_another_genus_does_not_join_the_merge() -> None:
    stations = [_at(1, _fact(1, _TAPIR, frames=5)), _at(2, _fact(2, _JAGUAR, frames=5))]
    draft = _draft(_content(stations))

    proposals = propose_fixes(category_figures(draft, _SETTINGS), draft.content, 150)

    assert [item.merged_with for item in proposals] == [frozenset(), frozenset()]


def test_a_thin_category_with_no_coarser_rank_proposes_a_drop() -> None:
    content = _content([_at(1, _fact(1, _TAPIR, frames=5))], values={_TAPIR: ValueFacts(SPECIES)})
    draft = _draft(content)

    proposals = propose_fixes(category_figures(draft, _SETTINGS), content, 150)

    assert len(proposals) == 1
    proposal = proposals[0]
    assert (proposal.proposed_action, proposal.coarser_category, proposal.merged_with) == (
        CategoryAction.DROP,
        None,
        frozenset(),
    )


def test_a_category_with_the_minimum_of_training_crops_proposes_nothing() -> None:
    draft = _thin(tapir_frames=150, puma_frames=150)
    settings = dataclasses.replace(_SETTINGS, crops_per_track=1_000)

    assert not propose_fixes(category_figures(draft, settings), draft.content, 150)


def test_a_category_that_the_taxonomy_lacks_proposes_a_drop_in_the_field_of_its_answers() -> None:
    content = _content([_at(1, _fact(1, _TAPIR, frames=5))], values={})
    draft = _draft(content)

    proposals = propose_fixes(category_figures(draft, _SETTINGS), content, 150)

    assert [proposal.proposed_action for proposal in proposals] == [CategoryAction.DROP]


@pytest.mark.parametrize(
    ("facts", "level", "reason"),
    [
        ((), EvidenceLevel.FINAL_FIELDS, NothingToTrainOnReason.ONLY_MODELS_ANALYSED_SCOPE),
        (
            (_fact(1, _TAPIR, state=FieldState.OPEN),),
            EvidenceLevel.FINAL_FIELDS,
            NothingToTrainOnReason.NO_FIELD_MEETS_EVIDENCE_LEVEL,
        ),
        ((_fact(1, _TAPIR),), EvidenceLevel.FINAL_FIELDS, None),
    ],
    ids=["no answer", "none meets the level", "one meets it"],
)
def test_the_preview_says_why_a_scope_gives_nothing_to_train_on(
    facts: tuple[AnswerFact, ...], level: EvidenceLevel, reason: NothingToTrainOnReason | None
) -> None:
    draft = _draft(_content([_at(1, *facts)]), evidence_level=level)

    assert _preview(draft).nothing_to_train_on is reason


@pytest.mark.parametrize(
    ("tracks", "reason"),
    [
        ((10, 10), UnfairSplitReason.TOO_FEW_STATIONS_TO_HOLD_BACK),
        ((10, 0), UnfairSplitReason.ONE_STATION_HOLDS_EVERY_SEQUENCE),
        ((1, 0), UnfairSplitReason.ONE_STATION_HOLDS_EVERY_SEQUENCE),
        ((10,), UnfairSplitReason.TOO_FEW_STATIONS_TO_HOLD_BACK),
    ],
    ids=[
        "too few stations",
        "one station holds every sequence",
        "one station holds the only track",
        "a single station",
    ],
)
def test_a_scope_with_no_fair_split_warns_with_the_stations_and_the_minimum(
    tracks: tuple[int, ...], reason: UnfairSplitReason
) -> None:
    stations = [_at(n, _fact(n, _TAPIR), tracks=t) for n, t in enumerate(tracks, start=1)]
    draft = dataclasses.replace(_draft(_content(stations)), fair_split=False)

    warning = _preview(draft).fair_split_warning

    assert warning == dtos.UnfairSplitWarning(
        reason=reason, stations_in_scope=len(tracks), minimum_stations=3
    )


def test_a_version_that_extends_a_parent_without_a_fair_split_warns_of_nothing_new() -> None:
    draft = dataclasses.replace(_draft(_content([_at(1, _fact(1, _TAPIR))])), fair_split=False)

    assert _preview(draft, extends=True).fair_split_warning is None


def test_a_fair_split_lists_each_check_it_passed_and_a_split_without_one_lists_none() -> None:
    fair = _draft(_content([_at(1, _fact(1, _TAPIR))]), held=[1])
    unfair = dataclasses.replace(fair, fair_split=False)

    assert _preview(fair).split.checks_passed == frozenset(KernelCheck)
    assert _preview(unfair).split.checks_passed == frozenset()


def test_the_half_rule_names_the_station_with_most_of_the_test_and_its_share() -> None:
    stations = [_at(1, tracks=30), _at(2, tracks=10), _at(3, tracks=10)]
    draft = dataclasses.replace(
        _draft(_content(stations), held=[1, 2, 3]),
        failed_checks=(SplitCheck.HALF_OF_THE_TEST, SplitCheck.HABITATS, SplitCheck.LOCALITIES),
    )

    failed = _preview(draft).failed_checks

    assert failed == (
        dtos.FailedSplitCheck(
            check=KernelCheck.NO_STATION_OVER_HALF_OF_TEST_TRACKS,
            station=station_id(1),
            test_share=0.6,
        ),
        dtos.FailedSplitCheck(
            check=KernelCheck.SPREAD_OVER_LOCALITIES_AND_HABITATS, station=None, test_share=None
        ),
    )


def test_a_category_recorded_at_no_held_back_station_is_listed_with_its_stations() -> None:
    stations = [_at(1, _fact(1, _TAPIR)), _at(2, _fact(2, _PUMA)), _at(3, _fact(3, _PUMA))]
    draft = _draft(_content(stations), held=[1])

    (unplaced,) = _preview(draft).unplaced_categories

    assert unplaced == dtos.UnplacedCategory(
        category=dtos.CategoryRef(field=SPECIES, value=str(_PUMA)),
        stations=frozenset({station_id(2), station_id(3)}),
    )


def test_a_version_with_no_held_back_station_lists_no_unplaced_category() -> None:
    draft = _draft(_content([_at(1, _fact(1, _TAPIR))]))

    assert _preview(draft).unplaced_categories == ()


def test_stations_of_one_unit_are_listed_together_as_near_identical_media() -> None:
    near = UnitKey("stream")
    stations = [_at(1, unit=near, tracks=4), _at(2, unit=near, tracks=6), _at(3)]
    draft = _draft(_content(stations))

    (group,) = _preview(draft).near_identical_groups

    assert (group.stations, group.tracks) == (frozenset({station_id(1), station_id(2)}), 10)
    assert group.media == frozenset(medium for found in stations[:2] for medium in found.media)


def test_the_label_quality_shares_the_selected_answers_by_how_sure_they_are() -> None:
    facts = [
        *(_fact(1, _TAPIR, track=n, answer=n) for n in (1, 2, 3)),
        _fact(1, _TAPIR, track=4, answer=4, by_expert=True),
        *(
            _fact(1, _TAPIR, track=n, answer=n, state=FieldState.OPEN, by_expert=True)
            for n in (5, 6)
        ),
        *(_fact(1, _TAPIR, track=n, answer=n, state=FieldState.OPEN) for n in (7, 8, 9, 10)),
    ]
    draft = _draft(_content([_at(1, *facts)]), evidence_level=EvidenceLevel.EVERY_HUMAN_ANSWER)

    quality = _preview(draft).label_quality

    # An expert's answer that is Final counts as Final only, so the three shares add up to one.
    assert (quality.final_share, quality.expert_share, quality.other_share) == (0.4, 0.2, 0.4)


def test_the_balance_is_the_tracks_of_the_largest_category_over_those_of_the_smallest() -> None:
    stations = [
        _at(1, _fact(1, _TAPIR, track=1), _fact(1, _TAPIR, track=2), _fact(1, _TAPIR, track=3)),
        _at(2, _fact(2, _PUMA)),
    ]
    draft = _draft(_content(stations))

    assert _preview(draft).balance.imbalance == 3.0


@pytest.mark.parametrize(
    ("exclusions", "included"),
    [
        ({}, True),
        ({medium_id(1, 0): MediaExclusionReason.NEAR_IDENTICAL_COPY}, True),
        ({medium_id(1, 0): MediaExclusionReason.SHOWS_PEOPLE}, False),
    ],
    ids=["no media left out", "a copy left out", "the media that show people left out"],
)
def test_the_preview_says_that_the_people_media_are_left_out_when_the_scope_leaves_them_out(
    exclusions: dict[MediaId, MediaExclusionReason], *, included: bool
) -> None:
    content = dataclasses.replace(_content([_at(1, _fact(1, _TAPIR))]), exclusions=exclusions)

    assert _preview(_draft(content)).balance.people_media_included is included


def test_the_figures_that_only_the_views_count_pass_through_to_the_preview() -> None:
    figures = ScopeFigures(
        empty_share=0.4, people_media_count=7, box_sizes=(0.5,), crops_per_track=(3.0,)
    )
    content = dataclasses.replace(_content([_at(1, _fact(1, _TAPIR))]), figures=figures)
    draft = _draft(content)

    preview = _preview(draft)

    assert (preview.balance.empty_share, preview.balance.people_media_count) == (0.4, 7)
    assert preview.box_figures == dtos.BoxFigures(box_sizes=(0.5,), crops_per_track=(3.0,))


def test_the_preview_lists_the_target_and_the_carried_fields_with_the_values_that_enter() -> None:
    draft = _draft(_content([_at(1, _fact(1, _TAPIR))]))

    carried = {view.field: view.values for view in _preview(draft).carried_fields}

    assert carried[SPECIES] == frozenset({str(_TAPIR)})
    assert set(carried) == {SPECIES, *draft.carried_fields}


def _decision(value: FieldValueId, action: CategoryAction) -> dtos.CategoryDecision:
    return dtos.CategoryDecision(
        category=dtos.CategoryRef(field=SPECIES, value=str(value)),
        action=action,
        training_crop_cap=None,
    )


def _two_species_of_one_genus() -> ScopeContent:
    return _content([_at(1, _fact(1, _TAPIR)), _at(2, _fact(2, _PUMA))])


def test_a_merge_counts_the_tracks_of_the_merged_categories_under_their_coarser_rank() -> None:
    merges = frozenset({_decision(_TAPIR, CategoryAction.MERGE_INTO_COARSER_RANK)})
    draft = _draft(_two_species_of_one_genus(), decisions=merges)

    preview = _preview(draft)

    assert {(item.category.value, item.tracks) for item in preview.categories} == {
        (str(_GENUS), 1),
        (str(_PUMA), 1),
    }


def test_two_merges_into_one_genus_make_one_category_of_both() -> None:
    both = frozenset(
        {
            _decision(_TAPIR, CategoryAction.MERGE_INTO_COARSER_RANK),
            _decision(_PUMA, CategoryAction.MERGE_INTO_COARSER_RANK),
        }
    )
    draft = _draft(_two_species_of_one_genus(), decisions=both)

    (merged,) = _preview(draft).categories

    assert (merged.category.value, merged.tracks, merged.stations) == (str(_GENUS), 2, 2)


def test_a_drop_removes_the_category_and_leaves_the_others() -> None:
    drop = frozenset({_decision(_TAPIR, CategoryAction.DROP)})
    draft = _draft(_two_species_of_one_genus(), decisions=drop)

    assert [item.category.value for item in _preview(draft).categories] == [str(_PUMA)]


@pytest.mark.parametrize(
    "action", [CategoryAction.MERGE_INTO_COARSER_RANK, CategoryAction.CAP_TRAINING_CROPS]
)
def test_a_merge_with_no_coarser_rank_and_a_cap_leave_the_categories_as_they_are(
    action: CategoryAction,
) -> None:
    content = _content([_at(1, _fact(1, _TAPIR))], values={_TAPIR: ValueFacts(SPECIES)})
    draft = _draft(content, decisions=frozenset({_decision(_TAPIR, action)}))

    assert [item.category.value for item in _preview(draft).categories] == [str(_TAPIR)]


def test_a_carried_field_lists_only_the_values_of_the_answers_that_the_level_selects() -> None:
    open_answer = _fact(2, _PUMA, state=FieldState.OPEN)
    draft = _draft(_content([_at(1, _fact(1, _TAPIR)), _at(2, open_answer)]))

    carried = {view.field: view.values for view in _preview(draft).carried_fields}

    assert carried[SPECIES] == frozenset({str(_TAPIR)})


def test_a_cap_leaves_a_category_with_a_coarser_rank_as_it_is() -> None:
    cap = frozenset({_decision(_TAPIR, CategoryAction.CAP_TRAINING_CROPS)})
    draft = _draft(_two_species_of_one_genus(), decisions=cap)

    values = {item.category.value for item in _preview(draft).categories}

    assert values == {str(_TAPIR), str(_PUMA)}


def test_the_categories_come_in_the_order_of_their_field_and_then_their_value() -> None:
    last_field = _fact(1, category(5), field=OBSERVATION_TYPE)
    first_value = _fact(1, _TAPIR, answer=1)
    draft = _draft(
        _content([_at(1, last_field, first_value)]),
        target_fields=frozenset({SPECIES, OBSERVATION_TYPE}),
    )

    shown = [(item.category.field, item.category.value) for item in _preview(draft).categories]

    # The field decides first: the type of observation sorts before the species.
    assert shown == [(OBSERVATION_TYPE, str(category(5))), (SPECIES, str(_TAPIR))]


def test_a_thin_category_leaves_out_a_category_that_the_taxonomy_lacks_from_its_merge() -> None:
    genus = {_TAPIR: ValueFacts(SPECIES, TaxonRank.SPECIES, _GENUS)}
    content = _content(
        [_at(1, _fact(1, _TAPIR, frames=5)), _at(2, _fact(2, _PUMA, frames=5))], values=genus
    )
    draft = _draft(content)

    proposals = propose_fixes(category_figures(draft, _SETTINGS), content, 150)

    (tapir,) = [item for item in proposals if item.category.value == str(_TAPIR)]
    assert tapir.merged_with == frozenset()


@pytest.mark.parametrize("held", [[1], []], ids=["held back with no track", "none held back"])
def test_the_half_rule_names_no_station_when_the_test_holds_no_track(held: list[int]) -> None:
    draft = dataclasses.replace(
        _draft(_content([_at(1, tracks=0), _at(2, tracks=10)]), held=held),
        failed_checks=(SplitCheck.HALF_OF_THE_TEST,),
    )

    (failed,) = _preview(draft).failed_checks

    assert (failed.station, failed.test_share) == (None, None)


def test_the_unplaced_categories_come_in_the_order_of_their_values() -> None:
    stations = [
        _at(1, _fact(1, _JAGUAR)),
        _at(2, _fact(2, _PUMA)),
        _at(5, _fact(5, _TAPIR)),
    ]
    draft = _draft(_content(stations), held=[1])

    listed = [(item.category.value, item.stations) for item in _preview(draft).unplaced_categories]

    # The tapir's value sorts first, though its station sorts after the puma's.
    assert listed == [
        (str(_TAPIR), frozenset({station_id(5)})),
        (str(_PUMA), frozenset({station_id(2)})),
    ]


def test_an_unplaced_category_names_the_field_of_its_value_and_the_species_for_an_unknown_one() -> (
    None
):
    known = {_TAPIR: ValueFacts(OBSERVATION_TYPE, TaxonRank.SPECIES)}
    stations = [
        _at(1, _fact(1, _JAGUAR)),
        _at(2, _fact(2, _TAPIR, field=OBSERVATION_TYPE)),
        _at(3, _fact(3, _PUMA)),
    ]
    draft = _draft(_content(stations, values=known), held=[1])

    fields = {
        item.category.value: item.category.field for item in _preview(draft).unplaced_categories
    }

    assert fields == {str(_TAPIR): OBSERVATION_TYPE, str(_PUMA): SPECIES}


def test_the_groups_of_near_identical_media_come_in_the_order_of_their_units() -> None:
    first, second = UnitKey("a unit"), UnitKey("b unit")
    stations = [
        _at(5, unit=first),
        _at(6, unit=first),
        _at(1, unit=second),
        _at(2, unit=second),
    ]
    draft = _draft(_content(stations))

    groups = [group.stations for group in _preview(draft).near_identical_groups]

    assert groups == [
        frozenset({station_id(5), station_id(6)}),
        frozenset({station_id(1), station_id(2)}),
    ]


def test_a_scope_where_only_some_stations_hold_answers_still_has_something_to_train_on() -> None:
    draft = _draft(_content([_at(1, _fact(1, _TAPIR)), _at(2)]))

    assert _preview(draft).nothing_to_train_on is None


def test_a_preview_with_no_category_has_an_imbalance_of_one() -> None:
    open_answer = _fact(1, _TAPIR, state=FieldState.OPEN)
    draft = _draft(_content([_at(1, open_answer)]))

    preview = _preview(draft)

    assert (preview.categories, preview.balance.imbalance) == ((), 1.0)


def test_a_scope_whose_views_give_no_figure_shows_zero_for_each_figure() -> None:
    preview = _preview(_draft(_content([_at(1, _fact(1, _TAPIR))])))

    assert preview.balance == dtos.BalanceFigures(
        imbalance=1.0, empty_share=0.0, people_media_count=0, people_media_included=True
    )
    assert preview.label_quality.unchanged_acceptance_share == 0.0
