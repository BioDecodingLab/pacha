"""The rules that turn a draw into the preview of a version and the fixes for thin categories.

The preview shows what a version would hold before anyone confirms it, so it counts each category
over the answers that the evidence level selects and over the split that the draw made (UC-08
main.2, D-529). Each rule reads the draft and the settings, never a port, so a property-based test
checks it over generated drafts (D-1047) and the service only fetches the facts (C15 of D-1066).
"""

import uuid
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pacha.models.datasets import (
    VALIDATION_GROUP,
    DatasetDraft,
    DatasetSettings,
    ScopeContent,
    SplitCheck,
    StationContent,
)
from pacha.models.evidence import AnswerFact
from pacha.models.ports import StationTexts
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import (
    CategoryAction,
    CategoryWarning,
    FieldState,
    MediaExclusionReason,
    NothingToTrainOnReason,
    UnfairSplitReason,
)
from pacha.shared_kernel.enumerations import SplitCheck as KernelCheck
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ModelId,
    ObservationFieldId,
    StationId,
)

KERNEL_CHECK: Final[Mapping[SplitCheck, KernelCheck]] = {
    SplitCheck.MINIMUM_STATIONS: KernelCheck.MINIMUM_HELD_BACK_STATIONS,
    SplitCheck.HALF_OF_THE_TEST: KernelCheck.NO_STATION_OVER_HALF_OF_TEST_TRACKS,
    SplitCheck.HABITATS: KernelCheck.SPREAD_OVER_LOCALITIES_AND_HABITATS,
    SplitCheck.LOCALITIES: KernelCheck.SPREAD_OVER_LOCALITIES_AND_HABITATS,
    SplitCheck.CATEGORIES: KernelCheck.EVERY_CATEGORY_AT_HELD_BACK_STATION,
}
"""The check of the draw that each check of the preview names; two of the draw's checks make one."""


class _Part(StrEnum):
    """The part of the split that a track falls in (UC-08 rules, D-819)."""

    TEST = "test"
    VALIDATION = "validation"
    TRAINING = "training"


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each figure of a category.
class CategoryFigures:
    """The figures of one category over the answers that the version would take.

    Attributes:
        category: The category: its field and its value.
        value: The category's value, which a merge looks up in the taxonomy.
        tracks: Its tracks, whichever part of the split they fall in.
        sequences: The sequences that hold them.
        deployments: The deployments that hold them.
        stations: The stations that hold them.
        frames: The frames of its tracks.
        crops: The crops that its tracks give at the organisation's settings.
        night_frames: The frames taken at night.
        frames_without_hour: The frames whose hour no one recovered.
        training_tracks: The tracks at the stations of groups 3 to 5.
        validation_tracks: The tracks at the stations of group 2.
        test_tracks: The tracks at the held-back stations.
        test_crops: The crops of the tracks at the held-back stations.
        training_crops: The crops of the tracks at the stations of groups 3 to 5.
        held_back_stations: The held-back stations that record the category.
    """

    category: dtos.CategoryRef
    value: FieldValueId
    tracks: int
    sequences: int
    deployments: int
    stations: int
    frames: int
    crops: int
    night_frames: int
    frames_without_hour: int
    training_tracks: int
    validation_tracks: int
    test_tracks: int
    test_crops: int
    training_crops: int
    held_back_stations: frozenset[StationId]


@dataclass(slots=True)
class _Tally:
    """The running figures of one category while the facts are read."""

    tracks: dict[object, tuple[_Part, AnswerFact]]
    stations: set[StationId]


def _part_of(station: StationId, draft: DatasetDraft, groups: Mapping[StationId, int]) -> _Part:
    """Tell which part of the split a station falls in: a held-back station tests (D-628).

    A version with no five groups, which E3 saves, has no validation group, so every station
    trains (UC-08 E3).
    """
    if station in draft.held_back:
        return _Part.TEST
    if groups.get(station) == VALIDATION_GROUP:
        return _Part.VALIDATION
    return _Part.TRAINING


def _decided(draft: DatasetDraft) -> dict[FieldValueId, FieldValueId | None]:
    """Map each value that the person merged or dropped to the value its tracks count under.

    A merge turns a category into its coarser rank, which counts the tracks of every category that
    merges into it. A drop removes only that field's label, so its tracks give no example of the
    category and keep their other fields. A merge of a value with no coarser rank changes nothing,
    and the cap on the larger categories leaves the counts as they are (UC-08 V2, D-526, D-560).
    """
    mapped: dict[FieldValueId, FieldValueId | None] = {}
    for decision in draft.decisions:
        value = FieldValueId(uuid.UUID(decision.category.value))
        if decision.action is CategoryAction.DROP:
            mapped[value] = None
        elif decision.action is CategoryAction.MERGE_INTO_COARSER_RANK:
            known = draft.content.values.get(value)
            if known is not None and known.coarser is not None:
                mapped[value] = known.coarser
    return mapped


def category_figures(draft: DatasetDraft, settings: DatasetSettings) -> tuple[CategoryFigures, ...]:
    """Count each category of the target fields over the answers that the version would take.

    A track counts once for a category however many people answered it. A track gives at most the
    crops per track of the organisation, spread along it (D-554). The categories come in the order
    of their field and value, so the same draft gives the same list on every computer.

    Args:
        draft: The draw: its selected answers, its held-back stations and its groups.
        settings: The organisation's settings.

    Returns:
        The figures of each category that at least one selected answer names.
    """
    groups = {placement.station: placement.group for placement in draft.placements}
    decided = _decided(draft)
    tallies: dict[tuple[ObservationFieldId, FieldValueId], _Tally] = {}
    for station in draft.content.stations:
        part = _part_of(station.station, draft, groups)
        for fact in station.facts:
            value = decided.get(fact.value, fact.value) if fact.value is not None else None
            if value is not None and _is_example(fact, draft):
                tally = tallies.setdefault((fact.field, value), _Tally({}, set()))
                tally.tracks.setdefault(fact.track or fact.answer, (part, fact))
                tally.stations.add(station.station)
    return tuple(
        _figures_of(key, tally, settings, draft.held_back)
        for key, tally in sorted(
            tallies.items(), key=lambda item: (str(item[0][0]), str(item[0][1]))
        )
    )


def _is_example(fact: AnswerFact, draft: DatasetDraft) -> bool:
    """Tell whether a selected answer on a target field gives its track as an example."""
    return fact.answer in draft.answers and fact.field in draft.target_fields


def _figures_of(
    key: tuple[ObservationFieldId, FieldValueId],
    tally: _Tally,
    settings: DatasetSettings,
    held_back: frozenset[StationId],
) -> CategoryFigures:
    """Add up the tracks of one category into its figures."""
    field, value = key
    tracks = list(tally.tracks.values())
    crops = [min(fact.frames, settings.crops_per_track) for _, fact in tracks]
    crops_of = {
        part: sum(crop for (found, _), crop in zip(tracks, crops, strict=True) if found is part)
        for part in _Part
    }
    return CategoryFigures(
        category=dtos.CategoryRef(field=field, value=str(value)),
        value=value,
        frames=sum(fact.frames for _, fact in tracks),
        crops=sum(crops),
        tracks=len(tracks),
        sequences=len({fact.sequence for _, fact in tracks}),
        deployments=len({fact.deployment for _, fact in tracks if fact.deployment is not None}),
        stations=len(tally.stations),
        night_frames=sum(fact.night_frames for _, fact in tracks),
        frames_without_hour=sum(fact.frames_without_hour for _, fact in tracks),
        training_tracks=sum(1 for part, _ in tracks if part is _Part.TRAINING),
        validation_tracks=sum(1 for part, _ in tracks if part is _Part.VALIDATION),
        test_tracks=sum(1 for part, _ in tracks if part is _Part.TEST),
        test_crops=crops_of[_Part.TEST],
        training_crops=crops_of[_Part.TRAINING],
        held_back_stations=frozenset(tally.stations & held_back),
    )


def _warnings_of(figures: CategoryFigures, settings: DatasetSettings) -> frozenset[CategoryWarning]:
    """List the warnings of a category: the limits of the organisation and the test's size.

    A category with no test track carries the mark that it was not tested at a new place, and so
    does every category of a version with no held-back station, whose tracks all train (UC-08 E3).
    The test's two floors apply only to a category that has test tracks.
    """
    warnings: set[CategoryWarning] = set()
    if figures.frames < settings.few_frames:
        warnings.add(CategoryWarning.FEW_FRAMES)
    if figures.tracks < settings.few_tracks:
        warnings.add(CategoryWarning.FEW_TRACKS)
    if figures.stations < settings.few_stations:
        warnings.add(CategoryWarning.FEW_STATIONS)
    if figures.training_crops < settings.minimum_training_crops:
        warnings.add(CategoryWarning.FEW_TRAINING_CROPS)
    if figures.test_tracks == 0:
        warnings.add(CategoryWarning.NOT_TESTED_AT_NEW_PLACE)
    elif figures.test_tracks < settings.scoring_floor:
        warnings.add(CategoryWarning.TOO_FEW_TEST_TRACKS_TO_SCORE)
    if 0 < figures.test_tracks < settings.f1_floor:
        warnings.add(CategoryWarning.BELOW_F1_TEST_MINIMUM)
    return frozenset(warnings)


def _share(part: int, whole: int) -> float:
    """Divide a part by its whole, and give 0 for an empty whole."""
    return part / whole if whole else 0.0


def _category_preview(
    figures: CategoryFigures, draft: DatasetDraft, settings: DatasetSettings
) -> dtos.CategoryPreview:
    """Build the preview of one category from its figures."""
    known = draft.content.values.get(figures.value)
    return dtos.CategoryPreview(
        category=figures.category,
        rank=None if known is None else known.rank,
        frames=figures.frames,
        crops=figures.crops,
        tracks=figures.tracks,
        sequences=figures.sequences,
        deployments=figures.deployments,
        stations=figures.stations,
        night_share=_share(figures.night_frames, figures.frames - figures.frames_without_hour),
        night_media_left_out=figures.frames_without_hour,
        warnings=_warnings_of(figures, settings),
        training_tracks=figures.training_tracks,
        validation_tracks=figures.validation_tracks,
        test_tracks=figures.test_tracks,
        test_crops=figures.test_crops,
        held_back_stations=figures.held_back_stations,
    )


def propose_fixes(
    figures: Iterable[CategoryFigures], content: ScopeContent, minimum: int
) -> list[dtos.DatasetCategoryProposal]:
    """Propose a fix for each category with fewer training crops than the minimum (UC-08 V2).

    A category whose value has a coarser rank, such as a species with a genus, proposes a merge
    into that rank together with the other categories of the scope that share it. A category with
    no coarser rank proposes a drop. The cap is for the larger categories, so no thin category
    proposes it (D-526, D-640).

    Args:
        figures: The figures of every category of the preview.
        content: What the scope holds, with the taxonomy.
        minimum: The fewest training crops that a category needs.

    Returns:
        One proposal for each thin category, in the order of the categories.
    """
    everything = list(figures)
    proposals: list[dtos.DatasetCategoryProposal] = []
    for thin in everything:
        if thin.training_crops >= minimum:
            continue
        known = content.values.get(thin.value)
        coarser = None if known is None else known.coarser
        if known is None or coarser is None:
            proposals.append(
                dtos.DatasetCategoryProposal(
                    category=thin.category,
                    training_crops=thin.training_crops,
                    proposed_action=CategoryAction.DROP,
                    coarser_category=None,
                    merged_with=frozenset(),
                )
            )
            continue
        proposals.append(
            dtos.DatasetCategoryProposal(
                category=thin.category,
                training_crops=thin.training_crops,
                proposed_action=CategoryAction.MERGE_INTO_COARSER_RANK,
                coarser_category=dtos.CategoryRef(field=known.field, value=str(coarser)),
                merged_with=frozenset(
                    other.category
                    for other in everything
                    if other.value != thin.value and _coarser_of(other, content) == coarser
                ),
            )
        )
    return proposals


def _coarser_of(figures: CategoryFigures, content: ScopeContent) -> FieldValueId | None:
    """Give the value one rank up of a category, or None where it has none."""
    known = content.values.get(figures.value)
    return None if known is None else known.coarser


def _split_preview(
    draft: DatasetDraft, places: Mapping[StationId, StationTexts]
) -> dtos.SplitPreview:
    """Build the split as the preview shows it: the groups, the places and the checks passed."""
    by_group: dict[int, set[StationId]] = {}
    for placement in draft.placements:
        by_group.setdefault(placement.group, set()).add(placement.station)
    failed = {KERNEL_CHECK[check] for check in draft.failed_checks}
    passed = frozenset(set(KernelCheck) - failed) if draft.fair_split else frozenset()
    return dtos.SplitPreview(
        held_back_stations=draft.held_back,
        groups=tuple(
            dtos.StationGroup(group=group, stations=frozenset(stations))
            for group, stations in sorted(by_group.items())
        ),
        station_places=tuple(
            dtos.DatasetStationPlace(
                station=station,
                locality=places[station].locality,
                habitat=places[station].habitat,
            )
            for station in sorted(draft.stations, key=str)
        ),
        checks_passed=passed,
        draws_made=draft.draws_made,
        random_order=tuple(
            placement.station
            for placement in sorted(draft.placements, key=lambda found: found.draw_order)
        ),
    )


def _failed_checks(draft: DatasetDraft) -> tuple[dtos.FailedSplitCheck, ...]:
    """List the checks that the split fails, each once, with the station that fails the half rule.

    A split that fails the rule of the half of the test names the station that holds more than
    half of the test tracks and its share, so the screen shows which one to look at (UC-08 E7).
    """
    failed: list[dtos.FailedSplitCheck] = []
    for check in dict.fromkeys(KERNEL_CHECK[found] for found in draft.failed_checks):
        station, share = (
            _largest_test_station(draft)
            if check is KernelCheck.NO_STATION_OVER_HALF_OF_TEST_TRACKS
            else (None, None)
        )
        failed.append(dtos.FailedSplitCheck(check=check, station=station, test_share=share))
    return tuple(failed)


def _largest_test_station(draft: DatasetDraft) -> tuple[StationId | None, float | None]:
    """Find the held-back station with the most tracks and its share of the test's tracks."""
    held = [found for found in draft.content.stations if found.station in draft.held_back]
    total = sum(found.tracks for found in held)
    if not held or total == 0:
        return None, None
    largest = max(held, key=lambda found: (found.tracks, str(found.station)))
    return largest.station, largest.tracks / total


def _unplaced_categories(draft: DatasetDraft) -> tuple[dtos.UnplacedCategory, ...]:
    """List the categories recorded at no held-back station, with the stations that record them.

    A version with no held-back station lists none: the whole version has no test at a new place,
    which the fair-split warning says (UC-08 E2, E3).
    """
    if not draft.held_back:
        return ()
    recorded: dict[FieldValueId, set[StationId]] = {}
    for station in draft.content.stations:
        for value in station.categories:
            recorded.setdefault(value, set()).add(station.station)
    return tuple(
        dtos.UnplacedCategory(
            category=dtos.CategoryRef(field=_field_of(value, draft.content), value=str(value)),
            stations=frozenset(stations),
        )
        for value, stations in sorted(recorded.items(), key=lambda item: str(item[0]))
        if not stations & draft.held_back
    )


def _field_of(value: FieldValueId, content: ScopeContent) -> ObservationFieldId:
    """Give the field that a value belongs to; the species field where the taxonomy lacks it."""
    known = content.values.get(value)
    return content.species if known is None else known.field


def _fair_split_warning(
    draft: DatasetDraft, settings: DatasetSettings, *, extends: bool
) -> dtos.UnfairSplitWarning | None:
    """Warn that the scope has no fair split, with the stations that it holds (UC-08 E3).

    A version that extends a parent saved without a fair split inherits that and warns of nothing
    new, since the person cannot change the parent's stations (DV25 of the design page).
    """
    if draft.fair_split or extends:
        return None
    units = {found.unit for found in draft.content.stations}
    with_tracks = {found.unit for found in draft.content.stations if found.tracks > 0}
    reason = (
        UnfairSplitReason.ONE_STATION_HOLDS_EVERY_SEQUENCE
        if len(units) > 1 and len(with_tracks) == 1
        else UnfairSplitReason.TOO_FEW_STATIONS_TO_HOLD_BACK
    )
    return dtos.UnfairSplitWarning(
        reason=reason,
        stations_in_scope=len(units),
        minimum_stations=settings.minimum_held_back_stations,
    )


def _near_identical_groups(draft: DatasetDraft) -> tuple[dtos.NearIdenticalGroup, ...]:
    """List the stations that share a unit, with their media and tracks (UC-08 E5)."""
    units: dict[object, list[StationContent]] = {}
    for found in draft.content.stations:
        units.setdefault(found.unit, []).append(found)
    return tuple(
        dtos.NearIdenticalGroup(
            stations=frozenset(found.station for found in members),
            media=frozenset(medium for found in members for medium in found.media),
            tracks=sum(found.tracks for found in members),
        )
        for _, members in sorted(units.items(), key=lambda item: str(item[0]))
        if len(members) > 1
    )


def _nothing_to_train_on(draft: DatasetDraft) -> NothingToTrainOnReason | None:
    """Say why a scope gives nothing to train on, or None when something enters (UC-08 E1)."""
    if not any(station.facts for station in draft.content.stations):
        return NothingToTrainOnReason.ONLY_MODELS_ANALYSED_SCOPE
    if not draft.answers:
        return NothingToTrainOnReason.NO_FIELD_MEETS_EVIDENCE_LEVEL
    return None


def _carried_fields(draft: DatasetDraft) -> tuple[dtos.CarriedFieldView, ...]:
    """List each field of the version, the targets and the carried, with the values it holds."""
    values: dict[ObservationFieldId, set[str]] = {
        field: set() for field in draft.target_fields | draft.carried_fields
    }
    for station in draft.content.stations:
        for fact in station.facts:
            if fact.answer in draft.answers and fact.field in values and fact.value is not None:
                values[fact.field].add(str(fact.value))
    return tuple(
        dtos.CarriedFieldView(field=field, values=frozenset(texts))
        for field, texts in sorted(values.items(), key=lambda item: str(item[0]))
    )


def _label_quality(draft: DatasetDraft) -> dtos.LabelQuality:
    """Share the selected answers by how sure they are: Final, an expert's, or any other."""
    selected = [
        fact
        for station in draft.content.stations
        for fact in station.facts
        if fact.answer in draft.answers
    ]
    final = sum(1 for fact in selected if fact.state is FieldState.FINAL)
    expert = sum(1 for fact in selected if fact.state is not FieldState.FINAL and fact.by_expert)
    figures = draft.content.figures
    return dtos.LabelQuality(
        final_share=_share(final, len(selected)),
        expert_share=_share(expert, len(selected)),
        other_share=_share(len(selected) - final - expert, len(selected)),
        agreement=figures.agreement,
        unchanged_acceptance_share=figures.unchanged_acceptance_share,
        accepted_proposals=figures.accepted_proposals,
    )


def _imbalance(figures: Collection[CategoryFigures]) -> float:
    """Divide the tracks of the largest category by the tracks of the smallest, from 1 up."""
    if not figures:
        return 1.0
    sizes = [found.tracks for found in figures]
    return max(sizes) / min(sizes)


def preview_of(
    draft: DatasetDraft,
    settings: DatasetSettings,
    places: Mapping[StationId, StationTexts],
    *,
    extends: bool,
) -> dtos.DatasetPreview:
    """Build the preview of a version from its draw (UC-08 main.2).

    Args:
        draft: The draw of the request.
        settings: The organisation's settings.
        places: The locality and the habitat of each station of the draft, as the reader sees them.
        extends: Whether the request extends an older version.

    Returns:
        The preview: the categories with their counts and warnings, the split and the checks, the
        carried fields, the balance, the box figures, the detectors, the label quality and each
        warning of UC-08 E1, E2, E3, E5 and E7.
    """
    figures = category_figures(draft, settings)
    content = draft.content
    return dtos.DatasetPreview(
        categories=tuple(_category_preview(found, draft, settings) for found in figures),
        split=_split_preview(draft, places),
        carried_fields=_carried_fields(draft),
        balance=dtos.BalanceFigures(
            imbalance=_imbalance(figures),
            empty_share=content.figures.empty_share,
            people_media_count=content.figures.people_media_count,
            people_media_included=MediaExclusionReason.SHOWS_PEOPLE
            not in draft.exclusions.values(),
        ),
        box_figures=dtos.BoxFigures(
            box_sizes=content.figures.box_sizes,
            crops_per_track=content.figures.crops_per_track,
        ),
        detectors=tuple(
            dtos.DetectorUse(
                detector=ModelId(found.detector),
                threshold=found.threshold,
                sequences_drawn=found.sequences_drawn,
            )
            for found in draft.detectors
        ),
        label_quality=_label_quality(draft),
        unplaced_categories=_unplaced_categories(draft),
        failed_checks=_failed_checks(draft),
        fair_split_warning=_fair_split_warning(draft, settings, extends=extends),
        near_identical_groups=_near_identical_groups(draft),
        nothing_to_train_on=_nothing_to_train_on(draft),
    )
