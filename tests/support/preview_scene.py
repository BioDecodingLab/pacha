"""The scene that the tests of the preview and of the proposals of fixes share (UC-08 main.2, V2).

Twelve equal stations each hold one track that a person answered with one of two categories, odd
stations the first and even stations the second. Both categories are species of one genus, so a
merge turns each into the genus. The scene gives the content that the fake source returns and the
preview that the contract asks for, written out station by station and never read back through the
code under test. Only the split comes from the module's own draw, which its own tests check.
Every station and species is invented (D-1082).
"""

import dataclasses
import uuid
from typing import Final

from pacha.models.datasets import (
    DatasetDraft,
    DatasetSettings,
    ScopeContent,
    StationContent,
    draft_of,
    draw_split,
    scope_key,
    seed_of,
)
from pacha.models.scope_facts import ScopeFigures, ValueFacts
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import (
    CategoryAction,
    CategoryWarning,
    FieldState,
    SplitCheck,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    TrackId,
)
from tests.support.datasets import DETECTOR, category, request, scope, station_id
from tests.support.models import SPECIES

STATIONS: Final = 12
BEHAVIOUR: Final = ObservationFieldId(uuid.UUID(int=44))
GENUS: Final = category(9)
FIRST: Final = category(1)
SECOND: Final = category(2)
FRAMES: Final = 10
"""The frames of each station's track: ten, so a track gives ten crops at the default of 40."""
NIGHT_FRAMES: Final = 2
NO_HOUR_FRAMES: Final = 1
SETTINGS: Final = DatasetSettings()


def track(number: int) -> TrackId:
    """Give the track of a station by the station's number."""
    return TrackId(uuid.UUID(int=40_000_000 + number))


def deployment(number: int) -> DeploymentId:
    """Give the deployment of a station by the station's number, as the datasets scene does."""
    return DeploymentId(uuid.UUID(int=2000 + number))


def value_of(number: int) -> FieldValueId:
    """Give the category that a station's track carries: odd numbers the first."""
    return FIRST if number % 2 else SECOND


def _with_track(found: StationContent, number: int) -> StationContent:
    """Give a station's answer the value, track and frames that the preview counts."""
    (fact,) = found.facts
    return dataclasses.replace(
        found,
        categories=frozenset({value_of(number)}),
        facts=(
            dataclasses.replace(
                fact,
                value=value_of(number),
                track=track(number),
                deployment=deployment(number),
                frames=FRAMES,
                night_frames=NIGHT_FRAMES,
                frames_without_hour=NO_HOUR_FRAMES,
                state=FieldState.FINAL,
            ),
        ),
    )


def preview_content() -> ScopeContent:
    """Build the content of twelve stations, one track each, in the two categories."""
    plain = scope(STATIONS)
    return dataclasses.replace(
        plain,
        stations=tuple(_with_track(found, n) for n, found in enumerate(plain.stations, start=1)),
        values={
            FIRST: ValueFacts(SPECIES, TaxonRank.SPECIES, GENUS),
            SECOND: ValueFacts(SPECIES, TaxonRank.SPECIES, GENUS),
        },
        figures=ScopeFigures(empty_share=0.25, people_media_count=3, box_sizes=(0.1, 0.2)),
    )


def the_draft(content: ScopeContent) -> DatasetDraft:
    """Draw the split of the scene's request as the service draws a version afresh."""
    asked = request()
    seed = seed_of(scope_key(asked), SETTINGS, 1)
    return draft_of(asked, content, draw_split(content.stations, SETTINGS, seed))


def _group_of(draft: DatasetDraft) -> dict[int, int]:
    """Read the group of each station's number from the draft's placements."""
    return {placement.station.int - 1000: placement.group for placement in draft.placements}


def expected_categories(draft: DatasetDraft) -> tuple[dtos.CategoryPreview, ...]:
    """Write out the preview of each of the two categories, from the groups of the stations."""
    groups = _group_of(draft)
    previews = []
    for value in sorted((FIRST, SECOND), key=str):
        numbers = [n for n in range(1, STATIONS + 1) if value_of(n) == value]
        test = [n for n in numbers if groups[n] == 1]
        training = [n for n in numbers if groups[n] >= 3]  # Groups 3 to 5 train.
        validation = [n for n in numbers if groups[n] == 2]  # Group 2 validates.
        warnings = {
            CategoryWarning.FEW_FRAMES,
            CategoryWarning.FEW_TRACKS,
            CategoryWarning.FEW_TRAINING_CROPS,
        }
        if test:
            warnings |= {
                CategoryWarning.TOO_FEW_TEST_TRACKS_TO_SCORE,
                CategoryWarning.BELOW_F1_TEST_MINIMUM,
            }
        else:
            warnings.add(CategoryWarning.NOT_TESTED_AT_NEW_PLACE)
        previews.append(
            dtos.CategoryPreview(
                category=dtos.CategoryRef(field=SPECIES, value=str(value)),
                rank=TaxonRank.SPECIES,
                frames=FRAMES * len(numbers),
                crops=FRAMES * len(numbers),
                tracks=len(numbers),
                sequences=len(numbers),
                deployments=len(numbers),
                stations=len(numbers),
                night_share=NIGHT_FRAMES / (FRAMES - NO_HOUR_FRAMES),
                night_media_left_out=NO_HOUR_FRAMES * len(numbers),
                warnings=frozenset(warnings),
                training_tracks=len(training),
                validation_tracks=len(validation),
                test_tracks=len(test),
                test_crops=FRAMES * len(test),
                held_back_stations=frozenset(station_id(n) for n in test),
            )
        )
    return tuple(previews)


def expected_training_crops(draft: DatasetDraft) -> dict[FieldValueId, int]:
    """Count the crops of each category at the stations of groups 3 to 5."""
    groups = _group_of(draft)
    return {
        value: FRAMES
        * sum(1 for n in range(1, STATIONS + 1) if value_of(n) == value and groups[n] >= 3)
        for value in (FIRST, SECOND)
    }


def expected_proposals(draft: DatasetDraft) -> list[dtos.DatasetCategoryProposal]:
    """Write out the proposal for each category: both are thin and both merge into the genus."""
    crops = expected_training_crops(draft)
    return [
        dtos.DatasetCategoryProposal(
            category=dtos.CategoryRef(field=SPECIES, value=str(value)),
            training_crops=crops[value],
            proposed_action=CategoryAction.MERGE_INTO_COARSER_RANK,
            coarser_category=dtos.CategoryRef(field=SPECIES, value=str(GENUS)),
            merged_with=frozenset({dtos.CategoryRef(field=SPECIES, value=str(other))}),
        )
        for value, other in sorted(
            ((FIRST, SECOND), (SECOND, FIRST)), key=lambda pair: str(pair[0])
        )
    ]


def expected_preview(draft: DatasetDraft) -> dtos.DatasetPreview:
    """Write out the preview that the contract gives for the scene."""
    groups = _group_of(draft)
    by_group: dict[int, set[int]] = {}
    for number, group in groups.items():
        by_group.setdefault(group, set()).add(number)
    categories = expected_categories(draft)
    return dtos.DatasetPreview(
        categories=categories,
        split=dtos.SplitPreview(
            held_back_stations=frozenset(station_id(n) for n in by_group[1]),
            groups=tuple(
                dtos.StationGroup(group=g, stations=frozenset(station_id(n) for n in numbers))
                for g, numbers in sorted(by_group.items())
            ),
            station_places=tuple(
                dtos.DatasetStationPlace(
                    station=station_id(n), locality=f"localidad {n}", habitat="hábitat 1"
                )
                for n in sorted(range(1, STATIONS + 1), key=lambda n: str(station_id(n)))
            ),
            checks_passed=frozenset(SplitCheck),
            draws_made=draft.draws_made,
            random_order=tuple(
                station_id(p.station.int - 1000)
                for p in sorted(draft.placements, key=lambda found: found.draw_order)
            ),
        ),
        carried_fields=(
            dtos.CarriedFieldView(field=SPECIES, values=frozenset({str(FIRST), str(SECOND)})),
            dtos.CarriedFieldView(field=BEHAVIOUR, values=frozenset()),
        ),
        balance=dtos.BalanceFigures(
            imbalance=1.0, empty_share=0.25, people_media_count=3, people_media_included=True
        ),
        box_figures=dtos.BoxFigures(box_sizes=(0.1, 0.2), crops_per_track=()),
        detectors=(
            dtos.DetectorUse(detector=ModelId(DETECTOR), threshold=0.2, sequences_drawn=4120),
        ),
        label_quality=dtos.LabelQuality(
            final_share=1.0,
            expert_share=0.0,
            other_share=0.0,
            agreement=(),
            unchanged_acceptance_share=0.0,
            accepted_proposals=(),
        ),
        unplaced_categories=(),
        failed_checks=(),
        fair_split_warning=None,
        near_identical_groups=(),
        nothing_to_train_on=None,
    )
