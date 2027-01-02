"""How the import's preview builds every deployment that the entries describe, doubts included.

``imports.plan_import`` builds the deployments that a placement opens, revisions join and a
retrieval closes. It skips swaps and relocations, so its deployment runs on past them, and it
leaves out the entries that no placement opens. The preview must show those entries too, each
with its doubt and proposed fix, because PACHA never fixes a visit silently (UC-13 E14.1,
D-652). The walk here follows each camera's entries in the order of their visits and gives
every entry a deployment.

A swap ends one camera's deployment and starts that of the camera it brings, so the walk
follows all the cameras at once, in the order of the visits.

plan_import's deployments equal the walk's, in visits and dates, only where no relocation or
swap of the camera cuts them before their retrieval or the camera's next placement. The walk
names each run by its entries, as plan_import does, so such a deployment keeps plan_import's
identifier. The preview, list_import_doubts and confirm_import all plan with the walk, so they
name each deployment and each doubt alike (row FR7-1 of docs/design/field-register.md).
"""

import dataclasses
import datetime as dt
import itertools
import uuid
from collections.abc import Collection, Iterator, Mapping, Sequence

from pacha.field_register.domain import Entry, Station
from pacha.field_register.entries import entry_order, shown_deployment, visit_moment
from pacha.field_register.import_views import (
    StationJoinLimits,
    StationPoint,
    place_at_station,
)
from pacha.field_register.imports import PLAN_NAMESPACE, PlannedDeployment, planned_id
from pacha.field_register.rules import distance_km
from pacha.shared_kernel.dtos import Period, Position
from pacha.shared_kernel.enumerations import DoubtKind, VisitAction
from pacha.shared_kernel.identifiers import DeploymentId, ImportDoubtId, StationId

type Place = StationId
"""Where an entry stands: the listed station it joins, or else the new one that it proposes."""


@dataclasses.dataclass(frozen=True, kw_only=True)
class EntryDoubt:
    """A doubt of UC-13 E14.1 that the walk finds about a deployment or one of its visits.

    Attributes:
        kind: The case of the doubt.
        entry: The Epicollect identifier of the entry whose visit the doubt marks; None when it
            marks the whole deployment.
    """

    kind: DoubtKind
    entry: str | None


@dataclasses.dataclass(frozen=True, kw_only=True)
class RecordedRun:
    """The Active deployment that the register holds for a camera before the import.

    Attributes:
        deployment: The recorded deployment.
        start: When it started, which the visits that continue it keep (UC-13 V9.2).
        station: The station where it stands.
        station_code: That station's code, which the preview shows as the deployment's station.
        last_working: The last moment that the register knows the camera worked, from the
            deployment's own visits and confirmed media (D-664, D-666); None counts the start.
    """

    deployment: DeploymentId
    start: dt.datetime
    station: StationId
    station_code: str
    last_working: dt.datetime | None = None


@dataclasses.dataclass(frozen=True, kw_only=True)
class Naming:
    """The cameras that her resolutions give entries of an import (UC-13 E14.2).

    The walk reads these in place of what an entry types. The entry itself keeps the typed
    words, so the register still knows what Epicollect held (D-656).

    Attributes:
        cameras: The camera label of each entry that a resolution gives to another camera, by
            the entry's identifier.
        brought: The camera label that a resolution names for each swap that names none.
    """

    cameras: Mapping[str, str] = dataclasses.field(default_factory=dict)
    brought: Mapping[str, str] = dataclasses.field(default_factory=dict)

    def camera_of(self, entry: Entry) -> str:
        """Give the label of the camera whose deployments hold the entry's visit."""
        return self.cameras.get(entry.identifier, entry.camera_label)

    def brought_by(self, entry: Entry) -> str | None:
        """Give the label of the camera that the entry's swap brings; None when it brings none.

        Only a swap's entry names a camera brought. A swap that names the camera it takes out
        brings none, since no camera replaces itself. A typed camera brought that repeats the
        entry's typed camera therefore counts as none, even when her answers give the entry to
        another camera: only her answer for the swap names one.
        """
        typed = None if entry.camera_brought == entry.camera_label else entry.camera_brought
        label = self.brought.get(entry.identifier, typed)
        return None if label == self.camera_of(entry) else label

    def labels_of(self, entries: Collection[Entry]) -> set[str]:
        """Give the labels of the cameras whose deployments the entries touch."""
        brought = {label for e in entries if (label := self.brought_by(e)) is not None}
        return brought | {self.camera_of(e) for e in entries}


@dataclasses.dataclass(frozen=True, kw_only=True)
class SwappedIn:
    """The swap that starts a deployment of the camera it brings (D-613, D-649).

    Attributes:
        deployment: The deployment that the swap ends, of the walk or recorded.
        entry: The Epicollect identifier of the entry whose visit is the swap.
    """

    deployment: DeploymentId
    entry: str


@dataclasses.dataclass(frozen=True, kw_only=True)
class ShownDeployment:  # pylint: disable=too-many-instance-attributes  # One per thing the walk found.
    """One deployment that the preview shows, with the doubts that the walk found in it.

    Attributes:
        planned: The deployment as the preview builds it.
        doubts: The doubts of swaps, relocations, misplaced visits and missing placements.
        place: Where the walk stands the deployment. A move within the second limit keeps the
            station of the deployment it cuts (UC-13 E14.1).
        recorded: The camera's recorded Active deployment that these visits continue; None when
            they continue none.
        cuts: The deployment that this one's first visit, a relocation, ends: the camera's
            earlier deployment of the walk or its recorded one; None when no relocation opens it.
        follows: The swap that starts it; None when no swap brings its camera.
        stretch: How many placements of its camera, and swaps that bring it, the walk had met
            when it closed this deployment. Each of them starts the camera's next stretch.
        turn: When the walk closed it, counted across all the cameras. A deployment closes
            after the one that a move or a swap ends, so this breaks a tie of their starts.
    """

    planned: PlannedDeployment
    doubts: tuple[EntryDoubt, ...]
    place: Place
    recorded: RecordedRun | None = None
    cuts: DeploymentId | None = None
    follows: SwappedIn | None = None
    stretch: int = 0
    turn: int = 0

    @property
    def opens_afresh(self) -> bool:
        """Tell whether a swap or a placement opens it, so it continues no open deployment."""
        visits = self.planned.built.visits
        return self.follows is not None or (
            bool(visits) and visits[0].entry.action is VisitAction.PLACEMENT
        )

    @property
    def entry_ids(self) -> list[str]:
        """The entries it holds, with the swap that starts it, whose visit the old one holds."""
        swap = [] if self.follows is None else [self.follows.entry]
        return swap + [visit.entry.identifier for visit in self.planned.built.visits]


def swapped_in_id(entry: str) -> DeploymentId:
    """Give the identifier of the deployment that a swap's entry starts.

    Args:
        entry: The swap's Epicollect identifier. The deployment may hold no visit yet, so the
            swap names it.

    Returns:
        A UUID that the same entry always gives.
    """
    return DeploymentId(uuid.uuid5(PLAN_NAMESPACE, f"swapped-in|{entry}"))


@dataclasses.dataclass(frozen=True, kw_only=True)
class ProposedStation:
    """A new station that the import proposes, named by its first entry (D-620).

    Attributes:
        id: The identifier that the same first entry always gives.
        code: The station name that its first entry types.
        position: The GPS reading of its first entry that has one.
        altitude_metres: Its first entry's altitude, or else that of the entry that gave the
            point.
        far_from: The station of its name from whose point it lies beyond reach, which makes
            each deployment that starts at it a doubt (UC-13 V9.2); None for any other.
    """

    id: StationId
    code: str
    position: Position | None
    altitude_metres: float | None = None
    far_from: StationPoint | None = None


@dataclasses.dataclass(frozen=True, kw_only=True)
class WalkPlaces:
    """What the walk needs to tell where an entry stands.

    Attributes:
        stations: The stations of PACHA's list.
        limits: The organisation's two limits of UC-13 V9.2; a move within the second stays at
            its station (UC-13 E14.1).
        proposed: The new station that each entry joining no listed one proposes, by the
            entry's identifier (``proposed_stations``).
    """

    stations: Sequence[Station]
    limits: StationJoinLimits
    proposed: Mapping[str, ProposedStation]

    def of(self, entry: Entry) -> Place:
        """Give the place of an entry, as the preview's station groupings place it (D-620)."""
        found = place_at_station(entry.station_name, entry.gps_reading, self.stations, self.limits)
        # Every entry that joins no listed station has its proposal.
        return found.station or self.proposed[entry.identifier].id

    def point_of(self, place: Place, entry: Entry) -> Position | None:
        """Give the point of a place: its station's, or else the entry's reading."""
        stations = itertools.chain[StationPoint](self.stations, self.proposed.values())
        found = next((s for s in stations if s.id == place), None)
        return entry.gps_reading if found is None else found.position


def proposed_stations(
    entries: Collection[Entry],
    utc_offset: dt.timedelta,
    listed: Sequence[StationPoint],
    limits: StationJoinLimits,
) -> dict[str, ProposedStation]:
    """Give the new station that each entry joining no listed one proposes (D-620).

    A first import finds no listed station, so the rule that joins an entry to a listed one also
    joins it to a station that an earlier entry proposed. The entries go in their visits' order,
    so the first one at a place names the station. A station whose first entry has no reading
    takes the point of the next one that has it, since without a point every later entry of the
    name would join it at any distance.

    Args:
        entries: The entries of the import.
        utc_offset: The offset of the import's deployments from UTC.
        listed: The stations of PACHA's list.
        limits: The organisation's two limits of UC-13 V9.2.

    Returns:
        The proposed station of each such entry, by its Epicollect identifier.

    Example:
        «Rio Claro» and «Rio Klaro», typed 20 m apart, propose one station, «Rio Claro».
    """
    proposed: dict[StationId, ProposedStation] = {}
    found: dict[str, StationId] = {}
    for entry in sorted(entries, key=lambda e: entry_order(e, utc_offset)):
        name, reading = entry.station_name.strip(), entry.gps_reading
        in_list = place_at_station(name, reading, listed, limits)
        if in_list.station is not None:
            continue
        join = place_at_station(name, reading, tuple(proposed.values()), limits)
        if join.station is None:
            named = in_list.far_from or join.far_from
            # A refused doubt puts a deployment at the station of the name, so the new station
            # keeps the one that is itself far from no station of that name.
            if isinstance(named, ProposedStation):
                named = named.far_from or named
            station = ProposedStation(
                id=StationId(uuid.uuid5(PLAN_NAMESPACE, f"station|{entry.identifier}")),
                code=name,
                position=reading,
                altitude_metres=entry.altitude_metres,
                far_from=named,
            )
        else:
            station = proposed[join.station]
            if station.position is None and reading is not None:
                altitude = station.altitude_metres
                station = dataclasses.replace(
                    station,
                    position=reading,
                    altitude_metres=entry.altitude_metres if altitude is None else altitude,
                )
        proposed[station.id] = station
        found[entry.identifier] = station.id
    return {entry: proposed[station_id] for entry, station_id in found.items()}


def entry_doubt_id(kind: DoubtKind, deployment: DeploymentId, entry: str | None) -> ImportDoubtId:
    """Give the identifier of a doubt that the walk finds, named by its deployment and entry.

    Args:
        kind: The case of the doubt.
        deployment: The deployment that the preview shows the doubt in.
        entry: The entry whose visit the doubt marks; None for the whole deployment.

    Returns:
        A UUID that the same entries always give.
    """
    return ImportDoubtId(uuid.uuid5(PLAN_NAMESPACE, f"{kind.value}|{deployment}|{entry or ''}"))


def stretch_doubt_id(deployment: DeploymentId, stretch: Period) -> ImportDoubtId:
    """Give the identifier of the doubt of a stretch whose times cannot be rebuilt.

    A deployment may hold several stretches, so the days of the stretch name the doubt.

    Args:
        deployment: The deployment that holds the stretch.
        stretch: The first and the last day of the stretch.

    Returns:
        A UUID that the same stretch always gives.
    """
    name = f"{DoubtKind.UNRECOVERABLE_TIMES.value}|{deployment}|{stretch.start}|{stretch.end}"
    return ImportDoubtId(uuid.uuid5(PLAN_NAMESPACE, name))


def walk_import(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The walk's inputs, each read apart.
    entries: Collection[Entry],
    utc_offset: dt.timedelta,
    places: WalkPlaces,
    recorded: Mapping[str, RecordedRun],
    *,
    held: Collection[str] = frozenset(),
    naming: Naming | None = None,
) -> list[ShownDeployment]:
    """Build every deployment that the entries of an import describe (UC-13 V9.2, E14.1).

    The entries go in the order of ``entries.entry_order``, which ``plan_import`` uses too
    (rule 1 of D-652). A placement, a revision and a retrieval act as they do there. The other
    cases follow E14.1:

    - A relocation ends the deployment and starts another at its point, with a MoveToNewStation
      doubt when the point lies beyond the second limit of the camera's station, or when a
      missing GPS reading leaves the distance unknown.
    - A swap ends the deployment and starts that of the camera it brings at the same station,
      which the camera's later visits join (D-613, D-649). A swap that names no camera brought
      ends the deployment with a SwapWithoutCameraBrought doubt. A swap that the register
      holds starts nothing, because the register already has what it started.
    - A visit at another place than its deployment's station gives SameCameraAtTwoPlaces when the
      camera's earlier deployment, left without retrieval, stands there, and else
      VisitWithoutDeployment.
    - A camera's first visits from its recorded Active deployment's start on continue that
      deployment, with its identifier, start and station. Any other visit that no deployment
      holds starts one with a PlacementNotInRegister doubt.

    Args:
        entries: The entries that Epicollect gives for the import's period.
        utc_offset: The offset of the import's deployments from UTC.
        places: The stations and limits that place each entry.
        recorded: The recorded Active deployment of each camera label that has one.
        held: The Epicollect identifiers of the entries that the register holds.
        naming: The cameras that her resolutions name; None before she resolves any doubt.

    Returns:
        The deployments, by camera label and then in the order of their visits.
    """
    named = Naming() if naming is None else naming
    walks: dict[str, _CameraWalk] = {}
    turns = itertools.count()

    def walk_of(label: str) -> _CameraWalk:
        if label not in walks:
            walks[label] = _CameraWalk(
                label=label,
                utc_offset=utc_offset,
                places=places,
                recorded=recorded.get(label),
                turns=turns,
            )
        return walks[label]

    for entry in sorted(entries, key=lambda e: entry_order(e, utc_offset)):
        swap = walk_of(named.camera_of(entry)).step(entry, named.brought_by(entry))
        if swap is not None and entry.identifier not in held:
            walk_of(swap.camera).receive(swap)
    return [shown for label in sorted(walks) for shown in walks[label].finish()]


@dataclasses.dataclass(frozen=True, kw_only=True)
class _Swap:
    """What a swap gives the walk of the camera it brings.

    Attributes:
        camera: The label of the camera brought.
        entry: The swap's entry.
        place: The place of the deployment that the swap ends, where the new one stands.
        station_label: That deployment's station, as the preview shows it.
        ends: That deployment's identifier.
    """

    camera: str
    entry: Entry
    place: Place
    station_label: str
    ends: DeploymentId


@dataclasses.dataclass
class _Run:
    """The deployment that the walk is filling for one camera."""

    entries: list[Entry]
    place: Place
    recorded: RecordedRun | None = None
    doubts: list[EntryDoubt] = dataclasses.field(default_factory=list)
    cuts: DeploymentId | None = None
    swap: _Swap | None = None


@dataclasses.dataclass
class _CameraWalk:  # pylint: disable=too-many-instance-attributes  # The walk's inputs and state.
    """The walk over one camera's ordered entries, which closes each deployment in turn."""

    label: str
    utc_offset: dt.timedelta
    places: WalkPlaces
    recorded: RecordedRun | None
    turns: Iterator[int]
    stretch: int = 0
    run: _Run | None = None
    earlier_place: Place | None = None
    shown: list[ShownDeployment] = dataclasses.field(default_factory=list)

    def step(self, entry: Entry, brought: str | None) -> _Swap | None:
        """Place one entry in its deployment, closing or opening deployments as its action says.

        Args:
            entry: The entry, in the camera's order.
            brought: The label of the camera that the entry's swap brings; None when it brings
                none.

        Returns:
            The swap that brings another camera, which that camera's walk receives; else None.
        """
        if entry.action is VisitAction.PLACEMENT:
            self._leave_open(entry)
            self.run = _Run(entries=[entry], place=self.places.of(entry))
            return None
        run = self.run or self._recorded_run(entry)
        if entry.action is VisitAction.RELOCATION:
            self._move(run, entry)
            return None
        if run is None:
            run = _Run(entries=[], place=self.places.of(entry))
            run.doubts.append(EntryDoubt(kind=DoubtKind.PLACEMENT_NOT_IN_REGISTER, entry=None))
        self.run = run
        if (place := self.places.of(entry)) != run.place:
            two = place == self.earlier_place
            kind = (
                DoubtKind.SAME_CAMERA_AT_TWO_PLACES if two else DoubtKind.VISIT_WITHOUT_DEPLOYMENT
            )
            run.doubts.append(EntryDoubt(kind=kind, entry=entry.identifier))
        run.entries.append(entry)
        if entry.action is VisitAction.SWAP and brought is None:
            run.doubts.append(
                EntryDoubt(kind=DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT, entry=entry.identifier)
            )
        if entry.action not in {VisitAction.RETRIEVAL, VisitAction.SWAP}:
            return None
        ended = self._close(end=visit_moment(entry, self.utc_offset), missing_retrieval=False)
        if brought is None or ended is None:
            return None
        return _Swap(
            camera=brought,
            entry=entry,
            place=run.place,
            station_label=self.shown[-1].planned.station_label,
            ends=ended,
        )

    def receive(self, swap: _Swap) -> None:
        """Start the deployment of the camera that a swap brings, at the old one's station.

        A deployment of this camera that is still open misses its retrieval, as at a placement,
        since a camera cannot stand in two places (UC-13 E14.1).
        """
        self._leave_open(swap.entry)
        self.run = _Run(entries=[], place=swap.place, swap=swap)

    def _leave_open(self, entry: Entry) -> None:
        """Close the open deployment, which a new one of the camera leaves without retrieval."""
        left_open = self.run or self._recorded_run(entry)
        # The deployment left open may still get visits, which then show the same camera at
        # two places (UC-13 E14.1).
        self.earlier_place = None if left_open is None else left_open.place
        self._close(end=None, missing_retrieval=self.run is not None)
        self.stretch += 1

    def finish(self) -> list[ShownDeployment]:
        """Close the camera's last deployment, which still runs, and give every deployment."""
        self._close(end=None, missing_retrieval=False)
        return self.shown

    def _recorded_run(self, entry: Entry) -> _Run | None:
        """Give the recorded deployment that this entry continues, if it continues one.

        Only an entry from the recorded start on, before any deployment of the walk, continues
        it: the walk calls this while it fills no deployment, so a deployment it has shown
        stands between the recorded one and the entry.
        """
        recorded = self.recorded
        if self.shown or recorded is None or recorded.start > visit_moment(entry, self.utc_offset):
            return None
        return _Run(entries=[], place=recorded.station, recorded=recorded)

    def _move(self, run: _Run | None, entry: Entry) -> None:
        """End the deployment at a relocation and start the next one at its point (D-649)."""
        moved = _Run(entries=[entry], place=self.places.of(entry))
        if run is None:
            moved.doubts.append(
                EntryDoubt(kind=DoubtKind.VISIT_WITHOUT_DEPLOYMENT, entry=entry.identifier)
            )
        elif self._within_reach(run, entry):
            moved.place = run.place
        else:
            moved.doubts.append(
                EntryDoubt(kind=DoubtKind.MOVE_TO_NEW_STATION, entry=entry.identifier)
            )
        # A recorded deployment that the move ends holds no entry of the import, so the preview
        # shows only the walk's own deployment ending here. The moved deployment still names it,
        # so that confirm_import ends it at the relocation (D-649).
        closed = self._close(end=visit_moment(entry, self.utc_offset), missing_retrieval=False)
        if closed is None and run is not None and run.recorded is not None:
            closed = run.recorded.deployment
        moved.cuts = closed
        self.run = moved

    def _within_reach(self, run: _Run, entry: Entry) -> bool:
        """Tell whether a relocation's point stays within the second limit of its station."""
        # A deployment that a swap starts has no visit of its own yet, so the swap's reading
        # places it.
        own = run.entries[0] if run.entries else entry
        first = own if run.swap is None else run.swap.entry
        point = self.places.point_of(run.place, first)
        if point is None or entry.gps_reading is None:
            return False
        metres = distance_km(point, entry.gps_reading) * 1000
        return metres <= self.places.limits.any_name_metres

    def _close(self, *, end: dt.datetime | None, missing_retrieval: bool) -> DeploymentId | None:
        """Give the deployment that the walk was filling, if it fills one, and its identifier."""
        run, self.run = self.run, None
        if run is None:
            return None
        shown = _shown(run, self.label, self.utc_offset, end, missing_retrieval=missing_retrieval)
        self.shown.append(dataclasses.replace(shown, stretch=self.stretch, turn=next(self.turns)))
        return self.shown[-1].planned.id


def _shown(
    run: _Run,
    label: str,
    utc_offset: dt.timedelta,
    end: dt.datetime | None,
    *,
    missing_retrieval: bool,
) -> ShownDeployment:
    """Give a deployment of the walk, named by its record, its swap or its entries."""
    recorded, swap = run.recorded, run.swap
    opened = None if recorded is None else recorded.start
    if swap is not None:
        opened = visit_moment(swap.entry, utc_offset)
    built = shown_deployment(
        run.entries,
        utc_offset,
        label=label,
        end=end,
        start=opened,
        worked=None if recorded is None else recorded.last_working,
    )
    follows = None
    if swap is not None:
        planned_as, station = swapped_in_id(swap.entry.identifier), swap.station_label
        follows = SwappedIn(deployment=swap.ends, entry=swap.entry.identifier)
    elif recorded is not None:
        planned_as, station = recorded.deployment, recorded.station_code
    else:
        # planned_id names a run by its entries, as plan_import names its own, so a run that no
        # relocation or swap cuts bears plan_import's identifier (row FR7-1).
        planned_as, station = planned_id(run.entries), run.entries[0].station_name
    return ShownDeployment(
        planned=PlannedDeployment(
            id=planned_as, station_label=station, built=built, missing_retrieval=missing_retrieval
        ),
        doubts=tuple(run.doubts),
        place=run.place,
        recorded=recorded,
        cuts=run.cuts,
        follows=follows,
    )


def held_only(shown: ShownDeployment, held: Collection[str]) -> bool:
    """Tell whether the register holds every entry of a shown deployment already (UC-13 V6.1)."""
    return all(entry in held for entry in shown.entry_ids)
