"""The world of twenty stations behind a thin category that merges into its genus (UC-08 V2).

Every station records ten categories and holds one track of each. The margay and the tigrillo are
species of one genus, the genus Leopardus, and both are thin: the margay has 94 training crops at
the twelve stations of groups 3 to 5, and the tigrillo has fewer. The other eight categories each
have 480 training crops, so only the two thin categories get a proposal. Each margay track also
carries a behaviour that no other track carries, so a test can read that the track stays in the
version for its other fields after the margay is dropped. Because every station records every
category, the draw of the split does not depend on which tracks the facts give, and a test reads
the groups from the module's own draw. Every station and species is invented (D-1082).
"""

import dataclasses
import uuid
from typing import Final

from pacha.models.datasets import DatasetSettings, ScopeContent, draw_split, scope_key, seed_of
from pacha.models.evidence import AnswerFact
from pacha.models.scope_facts import ValueFacts
from pacha.shared_kernel.enumerations import FieldState, TaxonRank
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    SequenceId,
    TrackId,
)
from tests.support.datasets import category, request, scope
from tests.support.models import SPECIES

STATIONS: Final = 20
MARGAY: Final = category(1)
TIGRILLO: Final = category(2)
LEOPARDUS: Final = category(11)
"""The genus of the margay and the tigrillo."""
OTHERS: Final = tuple(category(n) for n in range(3, 11))
RESTING: Final = category(30)
"""The behaviour that every margay track carries."""
BEHAVIOUR: Final = ObservationFieldId(uuid.UUID(int=46))
MARGAY_TRAINING_CROPS: Final = 94
"""The crops of the margay at the twelve stations that train: ten of 8 and two of 7."""
TRAINING_STATIONS: Final = 12
_SETTINGS: Final = DatasetSettings()
_TIGRILLO_FRAMES: Final = 3
_MARGAY_APART_FRAMES: Final = 5
"""The frames of a margay track at a station that holds back or validates."""


def _groups(plain: ScopeContent) -> dict[int, int]:
    """Read the group of each station's number from the module's own draw of the scope."""
    seed = seed_of(scope_key(request()), _SETTINGS, 1)
    split = draw_split(plain.stations, _SETTINGS, seed)
    return {placement.station.int - 1000: placement.group for placement in split.placements}


def _fact(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One fact names each part.
    number: int,
    index: int,
    field: ObservationFieldId,
    value: FieldValueId,
    *,
    frames: int,
    track: int,
) -> AnswerFact:
    """Build the Final answer of a station about one track, in the station's first sequence."""
    return AnswerFact(
        answer=ObservationId(uuid.UUID(int=60_000_000 + number * 100 + index)),
        sequence=SequenceId(uuid.UUID(int=20_000_000 + number * 10_000)),
        field=field,
        state=FieldState.FINAL,
        by_expert=False,
        leads=True,
        depends_on_species=False,
        value=value,
        track=TrackId(uuid.UUID(int=61_000_000 + number * 100 + track)),
        deployment=DeploymentId(uuid.UUID(int=2000 + number)),
        frames=frames,
    )


def merge_content() -> ScopeContent:
    """Build the twenty stations: ten tracks each, one of every category, and the margay's habit."""
    plain = scope(STATIONS, categories=range(1, 11))
    groups = _groups(plain)
    training = sorted(number for number, group in groups.items() if group >= 3)
    stations = []
    for found in plain.stations:
        number = found.station.int - 1000
        # Ten stations give the margay 8 crops and the other two give 7: 94 crops in all.
        frames = (
            _MARGAY_APART_FRAMES if number not in training else 8 - training.index(number) // 10
        )
        facts = (
            _fact(number, 0, SPECIES, MARGAY, frames=frames, track=0),
            _fact(number, 1, BEHAVIOUR, RESTING, frames=frames, track=0),
            _fact(number, 2, SPECIES, TIGRILLO, frames=_TIGRILLO_FRAMES, track=1),
            *(
                _fact(number, 3 + n, SPECIES, other, frames=_SETTINGS.crops_per_track, track=2 + n)
                for n, other in enumerate(OTHERS)
            ),
        )
        stations.append(dataclasses.replace(found, facts=facts))
    return dataclasses.replace(
        plain,
        stations=tuple(stations),
        carried_fields=frozenset({BEHAVIOUR}),
        values={
            MARGAY: ValueFacts(SPECIES, TaxonRank.SPECIES, LEOPARDUS),
            TIGRILLO: ValueFacts(SPECIES, TaxonRank.SPECIES, LEOPARDUS),
            **{other: ValueFacts(SPECIES, TaxonRank.SPECIES) for other in OTHERS},
        },
    )
