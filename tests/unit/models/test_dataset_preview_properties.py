"""Properties of the preview over generated scopes (UC-08 main.2, D-1047).

Hypothesis generates stations, tracks, frames and a split that it places by hand, and the tests
state what must hold for any of them: each track falls in one part of the split, no frame is
counted twice, and a proposal names only a thin category (Robust Python, Ch. 23). Every station and
value is invented (D-1082).
"""

import dataclasses
import uuid

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.models.datasets import (
    DatasetDraft,
    DatasetSettings,
    Placement,
    draft_of,
    draw_split,
)
from pacha.models.previews import category_figures, propose_fixes
from pacha.models.scope_facts import ValueFacts
from pacha.shared_kernel.enumerations import CategoryAction
from pacha.shared_kernel.identifiers import ObservationId, TrackId
from tests.support.datasets import category, request, scope, station_id
from tests.support.models import SPECIES

_SETTINGS = DatasetSettings()
_VALUES = [category(1), category(2), category(3)]
_GENUS = category(9)


@st.composite
def _drafts(draw: st.DrawFn) -> DatasetDraft:
    """Draw a scope of up to eight stations with up to four tracks each, and place the stations."""
    stations = draw(st.integers(min_value=1, max_value=8))
    plain = scope(stations)
    changed = []
    for number, found in enumerate(plain.stations, start=1):
        base = found.facts[0]
        facts = tuple(
            dataclasses.replace(
                base,
                answer=ObservationId(uuid.UUID(int=50_000_000 + number * 100 + track)),
                value=draw(st.sampled_from(_VALUES)),
                track=TrackId(uuid.UUID(int=40_000_000 + number * 100 + track)),
                frames=draw(st.integers(min_value=0, max_value=200)),
            )
            for track in range(draw(st.integers(min_value=0, max_value=4)))
        )
        changed.append(dataclasses.replace(found, facts=facts))
    content = dataclasses.replace(
        plain,
        stations=tuple(changed),
        values={value: ValueFacts(SPECIES, coarser=_GENUS) for value in _VALUES},
    )
    drawn = draft_of(request(), content, draw_split(content.stations, _SETTINGS, 1))
    groups = [draw(st.integers(min_value=1, max_value=5)) for _ in range(stations)]
    return dataclasses.replace(
        drawn,
        held_back=frozenset(station_id(n) for n, g in enumerate(groups, start=1) if g == 1),
        placements=tuple(
            Placement(station_id(n), group, n) for n, group in enumerate(groups, start=1)
        ),
    )


@settings(max_examples=100, deadline=None)
@given(_drafts())
def test_each_track_of_a_category_falls_in_one_part_of_the_split(draft: DatasetDraft) -> None:
    for figures in category_figures(draft, _SETTINGS):
        assert figures.tracks == (
            figures.training_tracks + figures.validation_tracks + figures.test_tracks
        )


@settings(max_examples=100, deadline=None)
@given(_drafts())
def test_the_tracks_of_all_categories_add_up_to_the_selected_tracks_of_the_target_field(
    draft: DatasetDraft,
) -> None:
    selected = {
        fact.track
        for found in draft.content.stations
        for fact in found.facts
        if fact.answer in draft.answers
    }

    assert sum(figures.tracks for figures in category_figures(draft, _SETTINGS)) == len(selected)


@settings(max_examples=100, deadline=None)
@given(_drafts())
def test_no_category_counts_a_crop_that_its_frames_do_not_hold(draft: DatasetDraft) -> None:
    for figures in category_figures(draft, _SETTINGS):
        assert figures.crops <= figures.frames
        assert figures.crops <= figures.tracks * _SETTINGS.crops_per_track
        assert figures.training_crops + figures.test_crops <= figures.crops


@settings(max_examples=100, deadline=None)
@given(_drafts())
def test_a_category_names_only_held_back_stations_that_record_it(draft: DatasetDraft) -> None:
    for figures in category_figures(draft, _SETTINGS):
        assert figures.held_back_stations <= draft.held_back
        assert (len(figures.held_back_stations) > 0) == (figures.test_tracks > 0)


@settings(max_examples=100, deadline=None)
@given(_drafts(), st.integers(min_value=0, max_value=800))
def test_a_proposal_names_only_a_thin_category_and_never_lists_it_among_its_own_merge(
    draft: DatasetDraft, minimum: int
) -> None:
    figures = category_figures(draft, _SETTINGS)
    thin = {found.category: found for found in figures if found.training_crops < minimum}

    proposals = propose_fixes(figures, draft.content, minimum)

    assert {proposal.category for proposal in proposals} == set(thin)
    for proposal in proposals:
        assert proposal.proposed_action is CategoryAction.MERGE_INTO_COARSER_RANK
        assert proposal.category not in proposal.merged_with
        assert proposal.training_crops == thin[proposal.category].training_crops
