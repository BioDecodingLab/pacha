"""The rules that draw the split of a dataset version and give it its identity.

Each rule reads only its arguments, so a property-based test checks it over generated scopes
(D-1047). The service reads the ports and the store, then asks these rules (C15 of D-1066). Two
decisions shape the draw. PACHA draws the held-back stations by itself and nobody moves them, so
the draw works on the stations' track counts and checks only counts, never a model's results
(D-556). A whole station goes to one side of the split, and a sequence sits at one station, so no
station, sequence or track crosses the split (IFR-8, D-628).

Randomness here is a hash, never the standard library's generator, so two computers on two
versions of Python draw the same split from the same inputs (D-556, D-1092).
"""

import hashlib
import itertools
import json
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final, NamedTuple, NewType
from uuid import UUID

from pacha.models.evidence import AnswerFact, select_answers
from pacha.models.scope_facts import ScopeFigures, ValueFacts
from pacha.shared_kernel.dtos import CategoryDecision, DatasetRequest
from pacha.shared_kernel.enumerations import MediaExclusionReason
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    DetectorId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    ObservationId,
    SequenceId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.values import Fingerprint

LineId = NewType("LineId", UUID)
"""The identifier of a line of dataset versions (C75)."""

BegunVersionId = NewType("BegunVersionId", UUID)
"""The identifier of the record of a begun version (UC-08 V4.1, D-906)."""

UnitKey = NewType("UnitKey", str)
"""The name of a unit, the stations that go to one side of the split together.

A type of its own keeps a unit's name apart from any other text (UC-08 E5, C7 of D-1066).
"""

HabitatNumber = NewType("HabitatNumber", int)
"""The unnamed number of a habitat, which every member sees (D-999, C7 of D-1066).

The adapter of the scope reads a habitat's number and a locality's number from two views of the
Field register. A type for each keeps the two apart where both sit in one call, so mypy refuses
a swap that would make the habitat check compare localities.
"""

LocalityNumber = NewType("LocalityNumber", int)
"""The unnamed number of a locality, which every member sees (D-999, C7 of D-1066)."""

GROUPS: Final = 5
"""The groups of stations for cross-validation: group 1 holds the held-back stations (D-658)."""

VALIDATION_GROUP: Final = 2
"""The group that validates every training run on the version (D-819)."""

_TWO: Final = 2
"""The units, and the groups, that D-645 asks of each category recorded at several places."""

_DEALS: Final = 1_000
"""How many deals of the other stations into groups 2 to 5 PACHA tries before it keeps the first.

The deal repeats until each category recorded at two units or more has them in two groups or more
(D-645). The same cap as the first draws of the held-back stations keeps the work bounded (D-556).
"""


class SplitCheck(StrEnum):
    """The checks that a draw of held-back stations must pass (D-556, UC-08 main.2)."""

    MINIMUM_STATIONS = "minimum stations"
    HALF_OF_THE_TEST = "half of the test tracks"
    HABITATS = "habitats"
    LOCALITIES = "localities"
    CATEGORIES = "categories"


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each setting of the organisation.
class DatasetSettings:
    """The organisation's settings that a dataset version takes and that its draw reads.

    Attributes:
        frames_per_second: The frames that PACHA takes from a video each second (D-554).
        crops_per_track: The most crops that PACHA takes from a track, spread along it (D-554).
        test_share: The share of the tracks that the held-back stations hold, about a fifth
            (D-556).
        minimum_held_back_stations: The fewest stations that a fair split holds back (D-556).
        draw_cap: The most draws of held-back stations before PACHA keeps the best one (D-642).
        minimum_training_crops: The fewest training crops that a category needs before PACHA
            proposes a fix for it (D-526).
        few_frames: The frames below which the preview warns about a category (UC-08 rules).
        few_tracks: The tracks below which the preview warns about a category.
        few_stations: The stations below which the preview warns about a category.
        scoring_floor: The test tracks below which a category is too few to score (D-641).
        f1_floor: The test tracks below which the F1 test lists a category apart (D-962, D-964).
    """

    frames_per_second: float = 1.0
    crops_per_track: int = 40
    test_share: float = 0.2
    minimum_held_back_stations: int = 3
    draw_cap: int = 100_000
    minimum_training_crops: int = 150
    few_frames: int = 1_000
    few_tracks: int = 50
    few_stations: int = 3
    scoring_floor: int = 30
    f1_floor: int = 55


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each fact that a station holds.
class StationContent:
    """What the scope of a request holds at one station.

    Attributes:
        station: The station.
        tracks: The tracks of the scope at the station, the count that the share of the test uses.
        unit: The stations with the same unit go to one side together, such as two stations a few
            metres apart whose cameras photograph the same animals (UC-08 E5, D-556).
        habitat: The habitat's number, or None where the scope knows none (UC-08 main.2).
        locality: The locality's number, or None where the scope knows none (D-627).
        categories: The values of the target fields that the station records.
        deployments: The deployments of the scope at the station.
        sequences: The sequences of the scope at the station.
        media: Each medium of the scope at the station, with the survey it belonged to (D-628).
        facts: The facts of each answer that a person gave at the station, which the rule of the
            evidence level reads (D-529).
    """

    station: StationId
    tracks: int
    unit: UnitKey
    habitat: HabitatNumber | None
    locality: LocalityNumber | None
    categories: frozenset[FieldValueId]
    deployments: frozenset[DeploymentId]
    sequences: frozenset[SequenceId]
    media: Mapping[MediaId, SurveyId | None]
    facts: tuple[AnswerFact, ...]


@dataclass(frozen=True, slots=True)
class DetectorDrawn:
    """One detector at one threshold, as it drew the boxes of the scope (D-965).

    Attributes:
        detector: The detector.
        threshold: The detection threshold it drew at.
        sequences_drawn: The sequences it drew boxes in.
    """

    detector: DetectorId
    threshold: float
    sequences_drawn: int


@dataclass(frozen=True, slots=True)
class ScopeContent:
    """Everything that the draw and the version take from the request's scope.

    Attributes:
        stations: The stations of the scope with what each holds.
        species: The observation field of the species, which the fields that depend on it wait
            for (D-529).
        carried_fields: The fields that ride along with the target fields (D-640).
        detectors: Each detector that drew boxes in the scope.
        exclusions: The media that the scope leaves out by itself, with the reason, such as the
            media that show people where the organisation did not choose to include them
            (UC-08 main.1).
        values: What the preview knows of each value that a category stands for, which a merge
            needs; a value that the mapping lacks has no coarser rank (UC-08 V2).
        figures: The figures that only the views can count and that no split changes.
    """

    stations: tuple[StationContent, ...]
    species: ObservationFieldId
    carried_fields: frozenset[ObservationFieldId]
    detectors: tuple[DetectorDrawn, ...]
    exclusions: Mapping[MediaId, MediaExclusionReason]
    values: Mapping[FieldValueId, ValueFacts] = field(default_factory=dict)
    figures: ScopeFigures = field(default_factory=ScopeFigures)


@dataclass(frozen=True, slots=True)
class Placement:
    """Where a version puts one station: its group of the five and its place in the order.

    Attributes:
        station: The station.
        group: The group, from 1 for the held-back stations to 5.
        draw_order: The station's place in the random order, from 1.
        draw: The random draw of a station that is new to an extending version (D-630); None for
            a station that the version's own order placed.
        follows: The station that a new station follows to its side of the split, because both
            share near-identical media; None for any other station (UC-08 V4.2, A227).
    """

    station: StationId
    group: int
    draw_order: int
    draw: float | None = None
    follows: StationId | None = None


@dataclass(frozen=True, slots=True)
class KeptSplit:
    """The split of the version that a new version extends (D-630).

    Attributes:
        seed: The seed of the order that passed.
        placements: The parent's placements, one for each station that it placed; empty for a
            parent saved without a fair split (D-659).
    """

    seed: int
    placements: tuple[Placement, ...]


@dataclass(frozen=True, slots=True)
class Split:
    """The outcome of the draw: where each station goes.

    Attributes:
        seed: The seed that fixed the random order that passed.
        placements: The placement of each station; empty when the version has no fair split.
        held_back: The held-back stations.
        draws_made: The draws that the search took; 0 for an extension, which draws none, and for
            a scope found to have no fair split before drawing (UC-08 E3.1).
        failed_checks: The checks that the kept split fails or that no draw passed (D-631, E7).
        fair_split: False when no draw could hold back enough stations (E3, D-659), and for the
            extension of a parent that was saved without a fair split.
    """

    seed: int
    placements: tuple[Placement, ...]
    held_back: frozenset[StationId]
    draws_made: int
    failed_checks: tuple[SplitCheck, ...]
    fair_split: bool


@dataclass(frozen=True, slots=True)
class MediumAt:
    """A medium of the version and where it stood when the version was saved (A172).

    Attributes:
        medium: The medium.
        station: The station it stood at.
        survey: The survey of its deployment, or None for a deployment with no survey (D-986).
    """

    medium: MediaId
    station: StationId
    survey: SurveyId | None


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each part of the draw.
class DatasetDraft:
    """The draw that the preview of a new dataset version showed (UC-08 main.4).

    The draft holds the seed and the answers, stations, media and carried fields that the draw
    chose, with the split.

    Attributes:
        seed: The seed of the order that passed.
        answers: The answers of people that the scope and the evidence level select.
        stations: The stations of the scope.
        media: The media that the version holds.
        carried_fields: The fields that ride along with the targets.
        placements: The placement of each station.
        held_back: The held-back stations.
        held_media: Each held medium with its station and survey.
        exclusions: Each medium that the version leaves out, with the reason.
        detectors: The detectors that drew boxes of the scope.
        deployments: The deployments of the scope.
        held_back_deployments: The deployments at the held-back stations.
        draws_made: The draws that the search took.
        failed_checks: The checks that the split fails.
        fair_split: Whether the split holds back enough stations.
        content: What the scope held when the draw read it, so the preview and the proposals of
            fixes count from the facts that the version would take (UC-08 main.4).
        target_fields: The fields whose values are the categories of the version.
        decisions: What the person decided for each category: merge it into its coarser rank, drop
            it, or cap the larger ones (UC-08 V2).
    """

    seed: int
    answers: frozenset[ObservationId]
    stations: frozenset[StationId]
    media: frozenset[MediaId]
    carried_fields: frozenset[ObservationFieldId]
    placements: tuple[Placement, ...]
    held_back: frozenset[StationId]
    held_media: tuple[MediumAt, ...]
    exclusions: Mapping[MediaId, MediaExclusionReason]
    detectors: tuple[DetectorDrawn, ...]
    deployments: frozenset[DeploymentId]
    held_back_deployments: frozenset[DeploymentId]
    draws_made: int
    failed_checks: tuple[SplitCheck, ...]
    fair_split: bool
    content: ScopeContent
    target_fields: frozenset[ObservationFieldId]
    decisions: frozenset[CategoryDecision]


@dataclass(frozen=True, slots=True)
class _Unit:
    """Stations that go to one side of the split together; most units hold one station."""

    key: UnitKey
    stations: tuple[StationId, ...]
    tracks: int
    habitats: frozenset[HabitatNumber]
    localities: frozenset[LocalityNumber]
    categories: frozenset[FieldValueId]


def _digest(*parts: object) -> bytes:
    """Hash the parts joined by «|», in UTF-8, the form that D-1092 gives to every draw."""
    return hashlib.sha256("|".join(str(part) for part in parts).encode()).digest()


def scope_key(request: DatasetRequest) -> str:
    """Name the scope of a request in a text that is the same on every computer.

    The scope, the settings and the line's number among the lines drawn on that scope fix the
    random order (D-906), so two requests over the same surveys, deployments and period share the
    key. The target fields, the evidence level and the choices of the person leave the scope as it
    is, since they change what the version holds and not which stations it draws from.

    Args:
        request: The request.

    Returns:
        The text, with the identifiers sorted.
    """
    scope = request.scope
    period = "" if scope.period is None else f"{scope.period.start}/{scope.period.end}"
    surveys = ",".join(sorted(str(survey) for survey in scope.surveys))
    deployments = ",".join(sorted(str(deployment) for deployment in scope.deployments))
    return f"{surveys};{deployments};{period}"


def seed_of(scope: str, settings: DatasetSettings, line_number: int) -> int:
    """Fix the seed of the random order from the scope, the settings and the line's number.

    Args:
        scope: The scope's key.
        settings: The organisation's settings.
        line_number: The line's number among the lines drawn on that scope, from 1 (D-906).

    Returns:
        A 63-bit number, which names the order that every computer draws and which SQLite keeps
        as a signed integer.
    """
    digest = _digest(
        scope,
        settings.test_share,
        settings.minimum_held_back_stations,
        settings.draw_cap,
        line_number,
    )
    return int.from_bytes(digest[:8], "big") >> 1


def draw_of(seed: int, station: StationId) -> float:
    """Give a station the random draw that decides whether it goes to the test (D-630).

    Args:
        seed: The seed of the line's order.
        station: The station.

    Returns:
        A number from 0 up to, and not including, 1.
    """
    return int.from_bytes(_digest(seed, "draw", station)[:8], "big") / 2**64


def group_draw_of(seed: int, station: StationId) -> int:
    """Give a new station that trains the group, from 2 to 5, that its own draw picks (D-658).

    The hash of the seed and the station picks the group, as ``draw_of`` picks the side, so every
    computer that extends the version gives the station the same group (UC-08 V4.2).

    Args:
        seed: The seed of the line's order.
        station: The station.

    Returns:
        A group number from 2 up to ``GROUPS``.
    """
    return 2 + int.from_bytes(_digest(seed, "group", station)[:8], "big") % (GROUPS - 1)


def next_number(numbers: Iterable[int]) -> int:
    """Give the number of the next version of a line, counting up from v1 (D-643).

    Args:
        numbers: The numbers that the line's versions hold, a removed version's included, so
            that a number never names two versions.

    Returns:
        One more than the highest number, or 1 for a new line.
    """
    return max(numbers, default=0) + 1


def _units(stations: Iterable[StationContent]) -> tuple[_Unit, ...]:
    """Group the stations into units, in an order that no input order changes."""
    grouped: dict[UnitKey, list[StationContent]] = {}
    for content in sorted(stations, key=lambda found: str(found.station)):
        grouped.setdefault(content.unit, []).append(content)
    return tuple(
        _Unit(
            key,
            tuple(member.station for member in members),
            sum(member.tracks for member in members),
            frozenset(member.habitat for member in members if member.habitat is not None),
            frozenset(member.locality for member in members if member.locality is not None),
            frozenset().union(*(member.categories for member in members)),
        )
        for key, members in sorted(grouped.items())
    )


def _hold_back(order: Sequence[_Unit], target: float) -> list[_Unit]:
    """Hold back whole units in the order until their tracks reach the target (D-556)."""
    held: list[_Unit] = []
    tracks = 0
    for unit in order:
        if tracks >= target:
            break
        held.append(unit)
        tracks += unit.tracks
    return held


def _placeable(units: Collection[_Unit], target: float) -> list[_Unit]:
    """Keep the units that a draw may hold back without holding more than half of the test.

    A category recorded only at larger units can never be placed, and neither can a habitat that
    only they stand in. Such a category leaves the check and goes to E2 (D-556, UC-08 main.2).
    """
    return [unit for unit in units if 2 * unit.tracks <= target]


def _reaches[Place: (HabitatNumber, LocalityNumber)](
    held: Sequence[_Unit],
    placeable: Sequence[_Unit],
    values_of: Callable[[_Unit], frozenset[Place]],
) -> bool:
    """Tell whether the held-back units stand in as many values as they can, such as habitats.

    The use case asks for each habitat and locality of the scope «where they can be» (D-627). A
    draw holds back a few units, and each unit adds at most one value that the others lack, so a
    draw cannot reach more values than it holds units. The draw therefore must reach as many
    values as it has units, up to the values that the scope's placeable units stand in.

    Example: five habitats and four held-back units. The draw passes when its four units stand in
    four different habitats, and fails when two of them share one.
    """
    wanted: frozenset[Place] = frozenset().union(*(values_of(unit) for unit in placeable))
    reached: frozenset[Place] = frozenset().union(*(values_of(unit) for unit in held)) & wanted
    return len(reached) >= min(len(held), len(wanted))


def _no_draw_can_pass(units: Sequence[_Unit], target: float, minimum: int) -> bool:
    """Tell whether the scope's smallest units already hold the share of the test together.

    A draw holds back units in its order until their tracks reach the target. The draw holds back
    the minimum of units only when its first ``minimum - 1`` units hold fewer tracks than the
    target. The units with the fewest tracks give the smallest such sum, so when even they reach
    the target, every order stops short of the minimum and no draw can pass (UC-08 E3.1).

    Example: four units of 31, 26, 22 and 18 tracks, a target of about 19 and a minimum of 3. The
    two smallest units hold 40 tracks, so every draw stops after one or two units.
    """
    fewest = sorted(unit.tracks for unit in units)[: max(minimum - 1, 0)]
    return sum(fewest) >= target


def _failed_checks(
    held: Sequence[_Unit], placeable: Sequence[_Unit], settings: DatasetSettings
) -> tuple[SplitCheck, ...]:
    """List the checks that a draw of held-back units fails (D-556).

    A unit counts as one station in every check, with the tracks of all its stations (UC-08 E5.1).
    """
    failed: list[SplitCheck] = []
    if len(held) < settings.minimum_held_back_stations:
        failed.append(SplitCheck.MINIMUM_STATIONS)
    held_tracks = sum(unit.tracks for unit in held)
    if any(2 * unit.tracks > held_tracks for unit in held):
        failed.append(SplitCheck.HALF_OF_THE_TEST)
    if not _reaches(held, placeable, lambda unit: unit.habitats):
        failed.append(SplitCheck.HABITATS)
    if not _reaches(held, placeable, lambda unit: unit.localities):
        failed.append(SplitCheck.LOCALITIES)
    held_categories = frozenset().union(*(unit.categories for unit in held))
    if not frozenset().union(*(unit.categories for unit in placeable)) <= held_categories:
        failed.append(SplitCheck.CATEGORIES)
    return tuple(failed)


def _group_of_units(rest: Sequence[_Unit], seed: int, attempt: int) -> dict[UnitKey, int]:
    """Deal the units that are not held back into groups 2 to 5, the lightest group first."""
    ordered = sorted(rest, key=lambda unit: _digest(seed, "deal", attempt, unit.key))
    sizes = dict.fromkeys(range(2, GROUPS + 1), 0)
    group_of: dict[UnitKey, int] = {}
    for unit in ordered:
        group = min(sizes, key=lambda number: (sizes[number], number))
        group_of[unit.key] = group
        sizes[group] += len(unit.stations)
    return group_of


def _spread(units: Sequence[_Unit], group_of: Mapping[UnitKey, int]) -> bool:
    """Tell whether each category recorded at two units or more stands in two groups or more.

    A category whose units are all held back stands in group 1 alone, and no deal of the other
    units can change that, so it leaves the check (D-645, D-658).
    """
    for category in frozenset().union(*(unit.categories for unit in units)):
        groups = {group_of[unit.key] for unit in units if category in unit.categories}
        recorded = sum(category in unit.categories for unit in units)
        if len(groups) < _TWO <= recorded and groups != {1}:
            return False
    return True


def _deal(units: Sequence[_Unit], held: Sequence[_Unit], seed: int) -> dict[UnitKey, int]:
    """Give each unit its group: 1 for a held-back unit, the others dealt until they spread.

    The deal repeats until each category recorded at two units or more stands in two groups or
    more, and keeps the first deal when no repeat spreads them (D-645, D-658).
    """
    held_keys = {unit.key for unit in held}
    rest = [unit for unit in units if unit.key not in held_keys]
    deals = (
        {**dict.fromkeys(held_keys, 1), **_group_of_units(rest, seed, attempt)}
        for attempt in range(_DEALS)
    )
    first = next(deals)
    return next(
        (dealt for dealt in itertools.chain([first], deals) if _spread(units, dealt)), first
    )


def _placements(
    order: Sequence[_Unit], group_of: Mapping[UnitKey, int], first_place: int = 1
) -> tuple[Placement, ...]:
    """Place each station of the units in the order, in the group of its unit."""
    place = first_place
    placements: list[Placement] = []
    for unit in order:
        for station in sorted(unit.stations, key=str):
            placements.append(Placement(station, group_of[unit.key], place))
            place += 1
    return tuple(placements)


def draw_split(stations: Iterable[StationContent], settings: DatasetSettings, seed: int) -> Split:
    """Draw the held-back stations of a version drawn afresh (D-556, D-642, D-658).

    PACHA puts the units of the scope in a random order and holds back whole units until about a
    fifth of the tracks are held back. A unit counts as one station in every check (UC-08 E5.1).
    A draw that fails a check is drawn again from the next order, up to the cap. When no draw
    passes every check, the first draw whose only failed check is the categories wins, and the
    split lists that check (UC-08 E7.3). Failing that, the first draw that holds back enough
    units, and no more than half of the test tracks at one unit, wins with the checks it fails.
    A scope with fewer units than the minimum, or whose smallest units already hold the share of
    the test together, has no fair split and makes no draw, since PACHA finds that before drawing
    (UC-08 E3.1). When no draw passes even those two checks, the scope has no fair split either,
    after all the draws (UC-08 E3), and the version holds back no station.

    Args:
        stations: The stations of the scope.
        settings: The organisation's settings.
        seed: The seed of the order, from ``seed_of``.

    Returns:
        The split.
    """
    units = _units(stations)
    target = settings.test_share * sum(unit.tracks for unit in units)
    if len(units) < settings.minimum_held_back_stations or _no_draw_can_pass(
        units, target, settings.minimum_held_back_stations
    ):
        # PACHA finds before drawing that no draw can hold back the minimum of units, so the
        # search would only repeat draws that all fail (UC-08 E3.1, D-556, D-642).
        return Split(seed, (), frozenset(), 0, (), fair_split=False)
    placeable = _placeable(units, target)
    only_categories: _Found | None = None
    enough: _Found | None = None
    for draw in range(1, settings.draw_cap + 1):
        order = _in_order(units, seed, draw)
        held = _hold_back(order, target)
        found = _Found(order, held, _failed_checks(held, placeable, settings))
        if not found.failed:
            return _split_of(units, found, seed, draw)
        if only_categories is None and found.failed == (SplitCheck.CATEGORIES,):
            only_categories = found
        if enough is None and not set(found.failed) & _BLOCKING:
            enough = found
    # Every draw was made, so a split that fails a check reports the whole cap (UC-08 E7.1, D-642).
    winner = only_categories or enough
    if winner is None:
        return Split(seed, (), frozenset(), settings.draw_cap, (), fair_split=False)
    return _split_of(units, winner, seed, settings.draw_cap)


def _in_order(units: Sequence[_Unit], seed: int, draw: int) -> list[_Unit]:
    """Put the units in the order of one draw: by the hash of the seed, the draw and the unit."""
    return sorted(units, key=lambda unit: _digest(seed, draw, unit.key))


class _Found(NamedTuple):
    """One draw of the search: its order, the units it holds back and what it fails."""

    order: Sequence[_Unit]
    held: Sequence[_Unit]
    failed: tuple[SplitCheck, ...]


_BLOCKING: Final = frozenset({SplitCheck.MINIMUM_STATIONS, SplitCheck.HALF_OF_THE_TEST})
"""The checks that no split may fail: without them the version has no fair split (UC-08 E3)."""


def _split_of(units: Sequence[_Unit], found: _Found, seed: int, draws_made: int) -> Split:
    """Build the split of a draw that holds back enough: the groups, the places and the checks."""
    group_of = _deal(units, found.held, seed)
    placements = _placements(found.order, group_of)
    held_back = frozenset(station for unit in found.held for station in unit.stations)
    return Split(seed, placements, held_back, draws_made, found.failed, fair_split=True)


def _earliest(placements: Collection[Placement]) -> Placement | None:
    """Give the placement that the older draw made first, or None when there is none."""
    return min(placements, key=lambda placement: placement.draw_order, default=None)


def _place_new(
    units: Sequence[_Unit],
    placed: Mapping[StationId, Placement],
    seed: int,
    settings: DatasetSettings,
) -> list[Placement]:
    """Give each station that the older draw never saw its draw and its place (D-630, D-660).

    A station whose draw falls below the share goes to the test and joins group 1. Any other draws
    one of groups 2 to 5 from the hash of the seed and the station, so every computer gives it the
    same group, and the draw stays beside its placement (UC-08 V4.2, D-658). The one exception is
    leakage: a new station of a unit follows the unit's station that the older draw placed first,
    to the same group, and its placement names that station (UC-08 V4.2, E5). A unit of new
    stations only draws once: its first station takes its own draw and the others follow it.
    """
    placements: list[Placement] = []
    place = max((placement.draw_order for placement in placed.values()), default=0) + 1
    for unit in units:
        members = sorted(unit.stations, key=str)
        leader = _earliest([placed[station] for station in members if station in placed])
        for station in [station for station in members if station not in placed]:
            draw = draw_of(seed, station)
            if leader is None:
                group = 1 if draw < settings.test_share else group_draw_of(seed, station)
                follows = None
            else:
                group, follows = leader.group, leader.station
            placement = Placement(station, group, place, draw, follows)
            if leader is None:
                leader = placement  # The other new stations of the unit follow it (UC-08 E5).
            placements.append(placement)
            place += 1
    return placements


def _check_kept(
    stations: Sequence[StationContent],
    placements: Sequence[Placement],
    settings: DatasetSettings,
) -> tuple[frozenset[StationId], tuple[SplitCheck, ...]]:
    """Give the held-back stations of a kept split and the checks that it fails (D-631).

    The held-back stations are those that stand in group 1. A kept unit may now cross the split,
    because a station joined the unit after the older draw placed it apart from its mates. The
    unit then counts in the checks with its held-back stations only, so a station that trains is
    never held back and its tracks never count in the test.
    """
    group_of = {placement.station: placement.group for placement in placements}
    held_back = frozenset(station for station, group in group_of.items() if group == 1)
    held = _units(found for found in stations if found.station in held_back)
    units = _units(stations)
    placeable = _placeable(units, settings.test_share * sum(unit.tracks for unit in units))
    return held_back, _failed_checks(held, placeable, settings)


def extend_split(
    stations: Iterable[StationContent], settings: DatasetSettings, kept: KeptSplit
) -> Split:
    """Keep the split of the version that a new version extends (D-630, D-631, D-660).

    A station that the older draw placed keeps its group and its place. A station that the older
    draw never saw keeps its own draw at the organisation's share, with no exception for species.
    Below the share it joins group 1, and above it a second draw from the same hash picks one of
    groups 2 to 5 (UC-08 V4.2, D-658). The one exception is a new station that shares a unit with
    a placed station. The new station follows the placed one to its group, so that no model is
    tested on visits that the model learned from (UC-08 V4.2). When the stations that the version
    keeps fail a check, the split warns and keeps them, so that the scores stay comparable within
    the line (D-631). A unit that now holds stations which the older draw placed apart keeps them
    apart, and only the stations of group 1 are held back.

    A parent saved without a fair split (UC-08 E3) held back no station and has no five groups. An
    extension of such a parent therefore holds back no station, places none and records no draw for
    the stations new to the line, so every station trains. The design does not say how the draw of
    a new station combines with a parent that has no test, so the code decides this point, and it
    stays open to reopening (D-659, D-660).

    Args:
        stations: The stations of the scope.
        settings: The organisation's settings.
        kept: The older version's split.

    Returns:
        The split, whose seed is the older one and which draws no order.
    """
    scope = tuple(stations)
    units = _units(scope)
    if not any(placement.group == 1 for placement in kept.placements):
        # A parent saved under E3 has no held-back station to keep and no five groups for a new
        # station to join (D-659, D-630). A draw for the new stations alone would test a few of
        # them at places that no check passed, and would put them in groups that no older station
        # shares. The extension therefore stays as its parent, and a new line draws afresh once
        # the scope has grown (UC-08 E3, D-643).
        return Split(kept.seed, (), frozenset(), 0, (), fair_split=False)
    placed = {placement.station: placement for placement in kept.placements}
    kept_in_scope = [
        placed[station] for unit in units for station in unit.stations if station in placed
    ]
    placements = [*kept_in_scope, *_place_new(units, placed, kept.seed, settings)]
    held_back, failed = _check_kept(scope, placements, settings)
    return Split(kept.seed, tuple(placements), held_back, 0, failed, fair_split=True)


def draft_of(request: DatasetRequest, content: ScopeContent, split: Split) -> DatasetDraft:
    """Put the split and the scope's content together into the draft that a version is saved from.

    The media that the person left out and the media that the scope leaves out by itself stay
    out of the version, each with its reason (UC-08 E5.2). A medium that the actor left out is a
    copy of a near-identical group unless the scope names another reason.

    Args:
        request: The request that the person confirmed.
        content: What the scope holds.
        split: Where each station goes.

    Returns:
        The draft.
    """
    exclusions = dict(content.exclusions)
    for medium in request.left_out_media:
        exclusions.setdefault(medium, MediaExclusionReason.NEAR_IDENTICAL_COPY)
    held_media = tuple(
        MediumAt(medium, found.station, survey)
        for found in content.stations
        for medium, survey in sorted(found.media.items(), key=lambda item: str(item[0]))
        if medium not in exclusions
    )
    held_back = split.held_back
    return DatasetDraft(
        seed=split.seed,
        answers=select_answers(
            (fact for found in content.stations for fact in found.facts),
            request.evidence_level,
            content.species,
        ),
        stations=frozenset(found.station for found in content.stations),
        media=frozenset(held.medium for held in held_media),
        carried_fields=content.carried_fields,
        placements=split.placements,
        held_back=held_back,
        held_media=held_media,
        exclusions=exclusions,
        detectors=content.detectors,
        deployments=frozenset().union(*(found.deployments for found in content.stations)),
        held_back_deployments=frozenset().union(
            *(found.deployments for found in content.stations if found.station in held_back)
        ),
        draws_made=split.draws_made,
        failed_checks=split.failed_checks,
        fair_split=split.fair_split,
        content=content,
        target_fields=request.target_fields,
        decisions=request.decisions,
    )


def manifest_hash(manifest: Mapping[str, object]) -> Fingerprint:
    """Hash a version's manifest: the SHA-256 of its canonical JSON, which names the version.

    The manifest holds neither the name of the version's line nor its number, so a renumbering on
    arrival keeps the hash that training runs and evaluations record (D-629, D-906).

    Args:
        manifest: The manifest as plain values: lists sorted by the caller, text keys.

    Returns:
        The digest in lower-case hexadecimal.
    """
    text = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return Fingerprint(hashlib.sha256(text.encode()).hexdigest())
