"""How the import's preview builds every deployment that the entries describe, doubts included.

``imports.plan_import`` builds the deployments that a placement opens, revisions join and a
retrieval closes. It skips swaps and relocations, so its deployment runs on past them, and it
leaves out the entries that no placement opens. The preview must show those entries too, each
with its doubt and proposed fix, because PACHA never fixes a visit silently (UC-13 E14.1,
D-652). The walk here follows each camera's entries in the order of their visits and gives
every entry a deployment.

plan_import's deployments equal the walk's, in visits and dates, only where no relocation or
swap of the camera cuts them before their retrieval or the camera's next placement. The walk
names each run by its entries, as plan_import does, so such a deployment keeps plan_import's
identifier. The preview, list_import_doubts and confirm_import all plan with the walk, so they
name each deployment and each doubt alike (row FR7-1 of docs/design/field-register.md).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Collection, Mapping, Sequence

from pacha.field_register.domain import Entry, Station
from pacha.field_register.entries import entry_order, shown_deployment, visit_moment
from pacha.field_register.import_views import StationJoinLimits, place_at_station
from pacha.field_register.imports import PLAN_NAMESPACE, PlannedDeployment, planned_id
from pacha.field_register.rules import distance_km
from pacha.shared_kernel.dtos import Period, Position
from pacha.shared_kernel.enumerations import DoubtKind, VisitAction
from pacha.shared_kernel.identifiers import DeploymentId, ImportDoubtId, StationId

type Place = StationId | str
"""Where an entry stands: the listed station it joins, or else the station name it types."""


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
class ShownDeployment:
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
    """

    planned: PlannedDeployment
    doubts: tuple[EntryDoubt, ...]
    place: Place
    recorded: RecordedRun | None = None
    cuts: DeploymentId | None = None


@dataclasses.dataclass(frozen=True, kw_only=True)
class WalkPlaces:
    """What the walk needs to tell where an entry stands.

    Attributes:
        stations: The stations of PACHA's list.
        limits: The organisation's two limits of UC-13 V9.2; a move within the second stays at
            its station (UC-13 E14.1).
    """

    stations: Sequence[Station]
    limits: StationJoinLimits

    def of(self, entry: Entry) -> Place:
        """Give the place of an entry, as the preview's station groupings place it (D-620)."""
        found = place_at_station(entry.station_name, entry.gps_reading, self.stations, self.limits)
        return found.station or entry.station_name.strip()

    def point_of(self, place: Place, entry: Entry) -> Position | None:
        """Give the point of a place: its listed station's, or else the entry's reading."""
        listed = next((s for s in self.stations if s.id == place), None)
        return entry.gps_reading if listed is None else listed.position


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


def walk_import(
    entries: Collection[Entry],
    utc_offset: dt.timedelta,
    places: WalkPlaces,
    recorded: Mapping[str, RecordedRun],
) -> list[ShownDeployment]:
    """Build every deployment that the entries of an import describe (UC-13 V9.2, E14.1).

    Each camera's entries go in the order of ``entries.entry_order``, which ``plan_import`` uses
    too (rule 1 of D-652). A placement, a revision and a retrieval act as they do there. The
    other cases follow E14.1:

    - A relocation ends the deployment and starts another at its point, with a MoveToNewStation
      doubt when the point lies beyond the second limit of the camera's station, or when a
      missing GPS reading leaves the distance unknown.
    - A swap ends the deployment with a SwapWithoutCameraBrought doubt, because no entry names
      the camera that the team brought.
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

    Returns:
        The deployments, by camera label and then in the order of their visits.
    """
    by_camera: dict[str, list[Entry]] = {}
    for entry in entries:
        by_camera.setdefault(entry.camera_label, []).append(entry)
    shown: list[ShownDeployment] = []
    for label in sorted(by_camera):
        walk = _CameraWalk(utc_offset=utc_offset, places=places, recorded=recorded.get(label))
        for entry in sorted(by_camera[label], key=lambda e: entry_order(e, utc_offset)):
            walk.step(entry)
        shown += walk.finish()
    return shown


@dataclasses.dataclass
class _Run:
    """The deployment that the walk is filling for one camera."""

    entries: list[Entry]
    place: Place
    recorded: RecordedRun | None = None
    doubts: list[EntryDoubt] = dataclasses.field(default_factory=list)
    cuts: DeploymentId | None = None


@dataclasses.dataclass
class _CameraWalk:
    """The walk over one camera's ordered entries, which closes each deployment in turn."""

    utc_offset: dt.timedelta
    places: WalkPlaces
    recorded: RecordedRun | None
    run: _Run | None = None
    earlier_place: Place | None = None
    shown: list[ShownDeployment] = dataclasses.field(default_factory=list)

    def step(self, entry: Entry) -> None:
        """Place one entry in its deployment, closing or opening deployments as its action says."""
        if entry.action is VisitAction.PLACEMENT:
            left_open = self.run or self._recorded_run(entry)
            # The deployment that this placement leaves without retrieval may still get visits,
            # which then show the same camera at two places (UC-13 E14.1).
            self.earlier_place = None if left_open is None else left_open.place
            self._close(end=None, missing_retrieval=self.run is not None)
            self.run = _Run(entries=[entry], place=self.places.of(entry))
            return
        run = self.run or self._recorded_run(entry)
        if entry.action is VisitAction.RELOCATION:
            self._move(run, entry)
            return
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
        if entry.action is VisitAction.SWAP:
            run.doubts.append(
                EntryDoubt(kind=DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT, entry=entry.identifier)
            )
        if entry.action in {VisitAction.RETRIEVAL, VisitAction.SWAP}:
            self._close(end=visit_moment(entry, self.utc_offset), missing_retrieval=False)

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
        first = run.entries[0] if run.entries else entry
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
        self.shown.append(_shown(run, self.utc_offset, end, missing_retrieval=missing_retrieval))
        return self.shown[-1].planned.id


def _shown(
    run: _Run, utc_offset: dt.timedelta, end: dt.datetime | None, *, missing_retrieval: bool
) -> ShownDeployment:
    """Give a deployment of the walk, under its recorded identifier or the one its entries name."""
    recorded = run.recorded
    built = shown_deployment(
        run.entries,
        utc_offset,
        end=end,
        start=None if recorded is None else recorded.start,
        worked=None if recorded is None else recorded.last_working,
    )
    if recorded is not None:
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
    )


def held_only(shown: ShownDeployment, held: Collection[str]) -> bool:
    """Tell whether the register holds every entry of a shown deployment already (UC-13 V6.1)."""
    return all(visit.entry.identifier in held for visit in shown.planned.built.visits)
