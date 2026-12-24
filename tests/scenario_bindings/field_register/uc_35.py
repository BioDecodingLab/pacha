"""The scenario binding of UC-35, Manage surveys: every flow on one invented computer.

The world arranges each survey with the period that its scenario gives and reaches each figure
of trap-nights or deployments with filler deployments, which it adds before the first act of
the scenario, since a later Given may still add a deployment. A filler ends on its survey's last
day, so no filler runs past the period, and each one stands at a station of its own. Every
person, station and figure is the feature file's, and every name is invented (D-1082).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-lines  # One handler per step of the use case's 13 flows.

import dataclasses
import datetime as dt
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.field_register.errors import (
    PeriodEndsBeforeStart,
    RestoreUndoBlocked,
    SurveyEditedMeanwhile,
    SurveyNameInUse,
    WarningNotConfirmed,
)
from pacha.field_register.rules import generalise, generalise_protected
from pacha.field_register.tables import DeploymentRow, StationRow, SurveyDeploymentsRow
from pacha.shared_kernel.dtos import (
    ContributorEntry,
    DeploymentFilter,
    NewStation,
    Period,
    Position,
    SurveyChanges,
    SurveyData,
    SurveyDetail,
)
from pacha.shared_kernel.enumerations import (
    ContributorKind,
    DeploymentState,
    DeploymentWarning,
    Role,
    SamplingDesign,
    SurveyState,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import DeploymentId, PersonId, SurveyId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import PROTECTED_KM
from tests.acceptance.steps.scenario import Keyword, Step
from tests.contract_bindings.field_register.surveys import EXPERT, changes, name_fix
from tests.support.field_register import (
    ANNOTATOR,
    COORDINATOR,
    NOW,
    RegisterWorld,
    new_deployment,
)

_BEATRIZ: Final = COORDINATOR
_IRENE: Final = EXPERT
_SARA: Final = ANNOTATOR
_PEOPLE: Final = {"Beatriz": _BEATRIZ, "Irene Lara": _IRENE, "Sara Gil": _SARA}
_NAMES: Final = {_BEATRIZ: "Beatriz Soria", _IRENE: "Irene Lara", _SARA: "Sara Gil"}
_PERIODS: Final = {
    "Monitoreo 2025": (dt.date(2025, 2, 3), dt.date(2025, 10, 31)),
    "Monitoreo 2026": (dt.date(2026, 1, 12), dt.date(2026, 11, 30)),
    "Época seca 2026": (dt.date(2026, 7, 1), dt.date(2026, 9, 30)),
    "Piloto 2024": (dt.date(2024, 1, 1), dt.date(2024, 12, 31)),
    "Prueba de cámaras nuevas": (dt.date(2026, 10, 1), dt.date(2026, 12, 31)),
}
_PLACES: Final = {
    "LOM20": Position(latitude=-0.6123, longitude=-78.2876),
    "LOM21": Position(latitude=-0.6789, longitude=-78.3456),
}
_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_DAY: Final = r"\d{1,2} \w+(?: \d{4})?"


def _step(*keywords: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.extend((keyword, re.compile(pattern), method) for keyword in keywords)
        return method

    return register


def _day(text: str, year_of: str) -> dt.date:
    """Read a day such as «20 October 2025», or «3 February» in the year of another day."""
    year = "" if re.search(r"\d{4}$", text) else f" {year_of[-4:]}"
    return dt.datetime.strptime(f"{text}{year}", "%d %B %Y").replace(tzinfo=dt.UTC).date()


def _moment(day: dt.date) -> dt.datetime:
    """Give noon of a day at the deployments' offset, five hours behind UTC."""
    return dt.datetime(day.year, day.month, day.day, 17, tzinfo=dt.UTC)


def _number(text: str) -> int:
    """Read a figure such as «2,163»."""
    return int(text.replace(",", ""))


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per fact that a step keeps.
class SurveysWorld:
    """One computer's Field register and what the scenario's steps keep between them.

    Attributes:
        world: The register, with its file and fakes.
        surveys: Each survey by its name.
        deployments: Each named deployment by its station's code.
        nights: The trap-nights that each survey must count when the first act comes.
        counts: The deployments that each survey must group when the first act comes.
        later: What waits for the first act: a deletion, a name taken, a deleted deployment.
        quiet: A period that the fillers of other surveys leave free.
        pending: The change of each survey that the coordinator types before saving.
        shown: What the last query of a When step returned.
        refusal: The error of the last act that PACHA refused.
        settled: Whether the fillers and the waiting arrangements were added.
    """

    world: RegisterWorld
    surveys: dict[str, SurveyId] = dataclasses.field(default_factory=dict)
    deployments: dict[str, DeploymentId] = dataclasses.field(default_factory=dict)
    nights: dict[str, int] = dataclasses.field(default_factory=dict)
    counts: dict[str, int] = dataclasses.field(default_factory=dict)
    later: list[Callable[[], None]] = dataclasses.field(default_factory=list)
    quiet: tuple[dt.date, dt.date] | None = None
    pending: dict[str, SurveyChanges] = dataclasses.field(default_factory=dict)
    shown: dict[str, object] = dataclasses.field(default_factory=dict)
    refusal: Exception | None = None
    settled: bool = False

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, after the waiting arrangements."""
        self._settle()
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the module's file and the records made."""
        return self.world.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-35 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # Arrangements.

    def _survey(self, name: str, contributors: tuple[ContributorEntry, ...] = ()) -> SurveyId:
        """Give a survey by name, created with its scenario's period on first mention."""
        if name not in self.surveys:
            start, end = _PERIODS[name]
            data = SurveyData(
                name=name,
                period=Period(start=start, end=end),
                design=SamplingDesign.SYSTEMATIC_RANDOM,
                contributors=contributors,
            )
            self.world.service.create_survey(_BEATRIZ, data)
            self.surveys[name] = self._by_name(name).survey
        return self.surveys[name]

    def _by_name(self, name: str) -> SurveyDetail:
        return self.world.service.get_survey_by_name(_BEATRIZ, name)

    def _deploy(
        self, station: str, start: dt.date, end: dt.date | None, surveys: frozenset[SurveyId]
    ) -> DeploymentId:
        """Place a new camera at a new station, and end the deployment on a day when given."""
        number = len(self.world.rows(DeploymentRow)) + 1
        camera = self.world.camera(f"CAM {600 + number}")
        # Every other station lies between LOM21 and LOM20, in their exact and their generalised
        # positions, so those two stay the corners of a survey's area (C4.area).
        default = Position(latitude=-0.62 - number / 2000, longitude=-78.3 + number / 10000)
        place = NewStation(
            code=station,
            location_name=f"Trail {station}",
            coordinates=_PLACES.get(station, default),
        )
        request = new_deployment(camera, surveys, start=_moment(start), place=place)
        warned = request.model_copy(update={"acknowledged_warnings": frozenset(DeploymentWarning)})
        deployment = self.world.place(warned)
        if end is not None:
            self._row(deployment, period=to_column(Interval(_moment(start), _moment(end))))
            self._row(deployment, state=to_column(DeploymentState.ENDED))
        self.deployments[station] = deployment
        return deployment

    def _row(self, deployment: DeploymentId, **values: object) -> None:
        """Set columns of a deployment's row, the facts that other modules' acts would give."""
        with self.world.own.bound():
            DeploymentRow.update(**values).where(DeploymentRow.id == str(deployment)).execute()

    def _trap_nights(self, name: str) -> int:
        nothing = changes()
        return self.world.service.get_trap_nights_change(
            _BEATRIZ, self.surveys[name], nothing
        ).before

    def _settle(self) -> None:
        """Add the fillers and the waiting arrangements once, before the scenario's first act."""
        if self.settled:
            return
        self.settled = True
        for name, count in self.counts.items():
            start, _ = _PERIODS[name]
            links = SurveyDeploymentsRow.survey == str(self.surveys[name])
            for number in range(len(self.world.rows(SurveyDeploymentsRow, links)), count):
                first = start + dt.timedelta(days=30)
                self._deploy(f"GRP{number:02}", first, first + dt.timedelta(days=3), self._of(name))
        for name, target in self.nights.items():
            self._fill(name, target)
        for arrangement in self.later:
            arrangement()

    def _fill(self, name: str, target: int) -> None:
        """Add deployments whose nights bring a survey's trap-nights to the target."""
        start, end = _PERIODS[name]
        if self.quiet is not None and start < self.quiet[0] <= end:
            end = self.quiet[0] - dt.timedelta(days=1)
        missing, number = target - self._trap_nights(name), 0
        while missing > 0:
            nights = min(missing, (end - start).days)
            self._deploy(f"FIL{number:02}", start, start + dt.timedelta(nights), self._of(name))
            missing, number = missing - nights, number + 1
        assert self._trap_nights(name) == target, f"{name} cannot reach {target} trap-nights"

    def _of(self, name: str) -> frozenset[SurveyId]:
        return frozenset({self._survey(name)})

    def _detail(self, person: PersonId, name: str) -> SurveyDetail:
        detail = self.world.service.get_survey(person, self.surveys[name])
        self.shown["detail"] = detail
        return detail

    def _shown(self) -> SurveyDetail:
        detail = self.shown["detail"]
        assert isinstance(detail, SurveyDetail)
        return detail

    def _attempt(self, act: Callable[[], None]) -> None:
        """Carry out an act that PACHA may refuse, and keep the refusal."""
        self.refusal = None
        try:
            act()
        except (
            PeriodEndsBeforeStart,
            RestoreUndoBlocked,
            SurveyEditedMeanwhile,
            SurveyNameInUse,
            WarningNotConfirmed,
        ) as refused:
            self.refusal = refused

    def _counted(self, detail: SurveyDetail, station: str) -> int:
        assert detail.deployments is not None
        (item,) = [x for x in detail.deployments if x.deployment == self.deployments[station]]
        return item.nights_counted

    # Given steps.

    @_step(Keyword.GIVEN, pattern=r"Beatriz Soria is an identified coordinator")
    def _coordinator(self, found: re.Match[str]) -> None:
        del found  # The world's coordinator is Beatriz; the view gives each person's name.
        self.world.members.names.update(_NAMES)

    @_step(Keyword.GIVEN, pattern=rf"(?P<name>.+?) runs from {_DAY} to {_DAY}(?P<rest>.*)")
    def _runs(self, found: re.Match[str]) -> None:
        """Create the survey; a figure of trap-nights waits for the fillers."""
        self._survey(found["name"])
        counts = re.fullmatch(r" and counts (?P<n>[\d,]+) trap-nights", found["rest"])
        if counts is not None:
            self.nights[found["name"]] = _number(counts["n"])
        if found["rest"] == " and has no deployments yet":
            self.quiet = _PERIODS[found["name"]]

    @_step(Keyword.GIVEN, pattern=r"(?P<name>[^,]+?) counts (?P<n>[\d,]+) trap-nights(?:, .*)?")
    def _counts(self, found: re.Match[str]) -> None:
        self._survey(found["name"])
        self.nights[found["name"]] = _number(found["n"])

    @_step(Keyword.GIVEN, pattern=r"(?P<name>.+?) groups (?P<n>\d+) deployments")
    def _groups(self, found: re.Match[str]) -> None:
        self._survey(found["name"])
        self.counts[found["name"]] = int(found["n"])

    @_step(
        Keyword.GIVEN,
        pattern=(
            rf"the deployment of (?P<station>\w+) from (?P<start>{_DAY}) to (?P<end>{_DAY})"
            r"(?P<nine>, one of the 9,)? (?P<also>also )?belongs to (?P<survey>[^,]+)(?:, .*)?"
        ),
    )
    def _deployment(self, found: re.Match[str]) -> None:
        """Place a deployment; «also» puts it in the survey that groups deployments as well."""
        start, end = _day(found["start"], found["end"]), _day(found["end"], found["end"])
        surveys = {self._survey(found["survey"])}
        if found["also"] and not found["nine"]:
            surveys |= {self._survey(name) for name in self.counts}
        self._deploy(found["station"], start, end, frozenset(surveys))
        later = re.search(r", which counts (?P<n>[\d,]+) trap-nights$", found[0])
        if later is not None:
            self.nights[found["survey"]] = _number(later["n"])

    @_step(Keyword.GIVEN, pattern=r"the same deployment belongs to (?P<name>.+), where it .+")
    def _also_in(self, found: re.Match[str]) -> None:
        """Add the deployment just placed to a second survey, which counted no night before."""
        survey, placed = self._survey(found["name"]), next(reversed(self.deployments.values()))
        given = changes(deployments_to_add=frozenset({placed}))
        self.world.service.update_survey(_BEATRIZ, survey, given, warning_confirmed=True)

    @_step(Keyword.GIVEN, pattern=r"none of the deployments of .+ runs past .+")
    def _none_past(self, found: re.Match[str]) -> None:
        del found  # Each filler ends on its survey's last day.

    @_step(Keyword.GIVEN, pattern=r"the survey Prueba de cámaras nuevas was created by mistake .+")
    def _mistake(self, found: re.Match[str]) -> None:
        del found  # The survey groups no deployment.
        self._survey("Prueba de cámaras nuevas")

    @_step(Keyword.GIVEN, pattern=r"the survey (?P<name>.+) exists")
    def _exists(self, found: re.Match[str]) -> None:
        self._survey(found["name"])

    @_step(Keyword.GIVEN, pattern=r"the list of surveys holds (?P<a>.+) and (?P<b>.+)")
    def _holds(self, found: re.Match[str]) -> None:
        self._survey(found["a"])
        self._survey(found["b"])

    @_step(Keyword.GIVEN, pattern=r"Monitoreo 2025 runs from .+, with the design «.+»")
    def _design(self, found: re.Match[str]) -> None:
        del found  # The words describe the systematic design that the survey carries.
        self._survey("Monitoreo 2025")

    @_step(Keyword.GIVEN, pattern=r"Monitoreo 2025 lists two contributors: .+")
    def _two_contributors(self, found: re.Match[str]) -> None:
        del found  # The next step gives their roles and records both.

    @_step(Keyword.GIVEN, pattern=r"Beatriz Soria is its principal investigator, .+")
    def _roles(self, found: re.Match[str]) -> None:
        del found  # Beatriz is a member; Ramiro Paz is a name typed by hand.
        entries = (
            ContributorEntry(
                member=_BEATRIZ, typed_name=None, typed_kind=None, role="principal investigator"
            ),
            ContributorEntry(
                member=None, typed_name="Ramiro Paz", typed_kind=None, role="field technician"
            ),
        )
        survey = self._survey("Monitoreo 2025")
        given = changes(contributors=entries)
        self.world.service.update_survey(_BEATRIZ, survey, given, warning_confirmed=True)

    @_step(Keyword.GIVEN, pattern=r"the deployment of (?P<station>\w+) is Ingested")
    def _ingested(self, found: re.Match[str]) -> None:
        state = to_column(DeploymentState.INGESTED)
        self._row(self.deployments[found["station"]], state=state)

    @_step(Keyword.GIVEN, pattern=r"station (?P<station>\w+) is protected, .+")
    def _protected(self, found: re.Match[str]) -> None:
        with self.world.own.bound():
            StationRow.update(protected_since=to_column(NOW)).where(
                StationRow.code == found["station"]
            ).execute()

    @_step(Keyword.GIVEN, pattern=r"the species of sequence \S+ is Final as (?P<species>\w+)")
    def _final(self, found: re.Match[str]) -> None:
        self.world.answers.species[self._survey("Monitoreo 2025")] = [found["species"]]

    @_step(Keyword.GIVEN, pattern=r"sequence \S+ is still Open with an answer of \w+, .+")
    def _open(self, found: re.Match[str]) -> None:
        del found  # Annotation's view gives only species at Final, so an Open one adds none.

    @_step(Keyword.GIVEN, pattern=r"the survey Piloto 2024, PIL24, was deleted on .+")
    def _pilot_deleted(self, found: re.Match[str]) -> None:
        """Create the survey; its deletion waits until its deployments stand."""
        del found
        survey = self._survey("Piloto 2024")
        self.later.insert(
            0, lambda: self.world.service.delete_survey(_BEATRIZ, survey, warning_confirmed=True)
        )

    @_step(Keyword.GIVEN, pattern=r"PIL24 groups three deployments, .+ count 251 trap-nights")
    def _pilot_deployments(self, found: re.Match[str]) -> None:
        del found  # 100, 100 and 51 nights inside 2024.
        survey = frozenset({self._survey("Piloto 2024")})
        for number, (first, nights) in enumerate(((3, 100), (4, 100), (5, 51))):
            start = dt.date(2024, first, 1)
            self._deploy(f"PIL{number}", start, start + dt.timedelta(nights), survey)

    @_step(Keyword.GIVEN, pattern=r"on 12 October 2026 a new survey, PIL24B, took the name .+")
    def _name_taken(self, found: re.Match[str]) -> None:
        del found  # The new survey comes after the deletion.
        self.later.append(lambda: self._new_holder("Piloto 2024"))

    def _new_holder(self, name: str) -> None:
        data = SurveyData(
            name=name,
            period=Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31)),
            design=SamplingDesign.OPPORTUNISTIC,
            contributors=(),
        )
        self.world.service.create_survey(_BEATRIZ, data)

    @_step(Keyword.GIVEN, pattern=r"the period of (?P<name>.+) overlaps 10 deployments, .+")
    def _overlaps(self, found: re.Match[str]) -> None:
        """Wait to add 8 deployments across the period and a deleted one beside LOM12."""
        start, end = _PERIODS[found["name"]]

        def overlapping() -> None:
            first, last = start - dt.timedelta(days=10), end + dt.timedelta(days=10)
            for number in range(8):
                self._deploy(f"SEC{number}", first, last, frozenset())
            gone = self._deploy("SEC9", first, last, frozenset())
            self._row(gone, deleted_at=to_column(NOW))

        self.later.append(overlapping)

    @_step(Keyword.GIVEN, pattern=r"none of the other 9 has a period without work, .+")
    def _no_idle(self, found: re.Match[str]) -> None:
        del found  # No arranged deployment has a period without work.

    # Create, list, delete and retrieve.

    @_step(Keyword.WHEN, pattern=r"Beatriz creates the survey (?P<name>.+), from .+:")
    def _create(self, found: re.Match[str]) -> None:
        del found  # The step's table gives the contributors.
        entries = (
            ContributorEntry(
                member=_BEATRIZ, typed_name=None, typed_kind=None, role="principal investigator"
            ),
            ContributorEntry(
                member=None,
                typed_name="Instituto Bosque Alto",
                typed_kind=ContributorKind.INSTITUTION,
                role="partner",
            ),
            ContributorEntry(
                member=None, typed_name="Ramiro Paz", typed_kind=None, role="field technician"
            ),
        )
        period = Period(start=dt.date(2027, 2, 1), end=dt.date(2027, 12, 15))
        data = SurveyData(
            name="Monitoreo 2027",
            period=period,
            design=SamplingDesign.SYSTEMATIC_RANDOM,
            contributors=entries,
        )
        self.world.service.create_survey(_BEATRIZ, data)

    @_step(
        Keyword.THEN,
        pattern=r"PACHA shows the survey created, with its identifier(?: \w+)?(?P<rest>.*)",
    )
    def _created(self, found: re.Match[str]) -> None:
        detail = self._by_name("Monitoreo 2027")
        self.surveys["Monitoreo 2027"] = detail.survey
        assert detail.code == "MON27"
        if found["rest"]:
            assert detail.deployments == ()

    @_step(Keyword.THEN, pattern=r"PACHA keeps the name Ramiro Paz in the coordinators' folder, .+")
    def _kept_for_coordinators(self, found: re.Match[str]) -> None:
        del found  # Only the coordinators' record carries the typed person's name (D-928).
        made = self.world.outbox.waiting.made
        held = [r for r in made if r.body.get("name") == "Ramiro Paz"]
        assert held
        assert all(r.type.endswith("ForCoordinators") for r in held)
        assert {r.body.get("kind") for r in held} == {ContributorKind.PERSON.value}

    @_step(Keyword.WHEN, pattern=r"(?P<person>Irene Lara|Sara Gil), an \w+, opens (?P<name>.+)")
    def _opens(self, found: re.Match[str]) -> None:
        self.surveys.setdefault(found["name"], self._by_name(found["name"]).survey)
        self._detail(_PEOPLE[found["person"]], found["name"])

    @_step(Keyword.WHEN, pattern=r"Beatriz opens (?P<name>.+)")
    def _beatriz_opens(self, found: re.Match[str]) -> None:
        self._detail(_BEATRIZ, found["name"])

    @_step(Keyword.THEN, pattern=r"Irene sees Beatriz Soria and Instituto Bosque Alto .+")
    def _irene_sees(self, found: re.Match[str]) -> None:
        del found
        names = {view.name for view in self._shown().contributors}
        assert names == {"Beatriz Soria", "Instituto Bosque Alto"}

    @_step(Keyword.WHEN, pattern=r"Beatriz asks for the surveys")
    def _asks(self, found: re.Match[str]) -> None:
        del found
        self.shown["list"] = self.world.service.list_surveys(_BEATRIZ)

    @_step(Keyword.THEN, pattern=r"PACHA lists each survey with its period and .+")
    def _listed(self, found: re.Match[str]) -> None:
        del found
        listed = self.world.service.list_surveys(_BEATRIZ)
        assert {item.name for item in listed} == {"Monitoreo 2025", "Monitoreo 2026"}

    @_step(Keyword.THEN, pattern=r"Monitoreo 2025 shows 23 deployments")
    def _shows_23(self, found: re.Match[str]) -> None:
        del found
        listed = self.world.service.list_surveys(_BEATRIZ)
        assert [i.deployments_count for i in listed if i.name == "Monitoreo 2025"] == [23]

    @_step(Keyword.THEN, pattern=r"Monitoreo 2026 shows the period from 12 January .+")
    def _shows_period(self, found: re.Match[str]) -> None:
        del found
        listed = self.world.service.list_surveys(_BEATRIZ)
        start, end = _PERIODS["Monitoreo 2026"]
        assert [i.period for i in listed if i.name == "Monitoreo 2026"] == [
            Period(start=start, end=end)
        ]

    @_step(Keyword.WHEN, pattern=r"Beatriz deletes (?P<name>.+)")
    def _deletes(self, found: re.Match[str]) -> None:
        survey = self.surveys[found["name"]]
        self._attempt(
            lambda: self.world.service.delete_survey(_BEATRIZ, survey, warning_confirmed=False)
        )
        self.pending[found["name"]] = changes()

    @_step(
        Keyword.THEN,
        pattern=r"PACHA shows the survey removed from the lists|(?P<name>.+) leaves "
        r"the lists",
    )
    def _removed(self, found: re.Match[str]) -> None:
        name = found["name"] or "Prueba de cámaras nuevas"
        state = self.world.service.get_survey_state(_BEATRIZ, self.surveys[name])
        assert state is SurveyState.DELETED
        assert name not in {item.name for item in self.world.service.list_surveys(_BEATRIZ)}

    @_step(Keyword.THEN, pattern=r"the survey stays in the history, and Beatriz can restore it")
    def _restorable(self, found: re.Match[str]) -> None:
        del found
        deleted = self.world.service.list_deleted_surveys(_BEATRIZ)
        assert [(i.name, i.needs_fix) for i in deleted] == [("Prueba de cámaras nuevas", False)]

    @_step(Keyword.THEN, pattern=r"PACHA shows its name, period and design")
    def _name_period_design(self, found: re.Match[str]) -> None:
        del found
        detail, (start, end) = self._shown(), _PERIODS["Monitoreo 2025"]
        assert detail.name == "Monitoreo 2025"
        assert detail.period == Period(start=start, end=end)
        assert detail.design is SamplingDesign.SYSTEMATIC_RANDOM

    @_step(Keyword.THEN, pattern=r"PACHA shows its area, derived .+, exact because .+")
    def _exact_area(self, found: re.Match[str]) -> None:
        del found
        area = self._shown().area
        assert area is not None
        # The rectangle's south-west corner is LOM21 and its north-east corner LOM20 (_deploy).
        assert (area.positions, area.precision) == ((_PLACES["LOM21"], _PLACES["LOM20"]), 0.0)

    @_step(Keyword.THEN, pattern=r"the area that Beatriz sees uses the exact place of LOM21, .+")
    def _exact_lom21(self, found: re.Match[str]) -> None:
        del found
        area = self._shown().area
        assert area is not None
        assert _PLACES["LOM21"] in area.positions
        assert generalise_protected(generalise(_PLACES["LOM21"])) not in area.positions

    @_step(Keyword.THEN, pattern=r"PACHA shows its contributors with their roles, .+")
    def _all_contributors(self, found: re.Match[str]) -> None:
        del found
        shown = {(v.name, v.role, v.is_account) for v in self._shown().contributors}
        assert shown == {
            ("Beatriz Soria", "principal investigator", True),
            ("Ramiro Paz", "field technician", False),
        }

    @_step(Keyword.THEN, pattern=r"PACHA shows its deployments with their states and the nights .+")
    def _deployments_shown(self, found: re.Match[str]) -> None:
        del found
        deployments = self._shown().deployments
        assert deployments is not None
        assert {x.deployment for x in deployments} >= {
            self.deployments["LOM20"],
            self.deployments["LOM21"],
        }

    @_step(Keyword.THEN, pattern=r"the deployment of LOM20 shows its state, Ingested")
    def _lom20_ingested(self, found: re.Match[str]) -> None:
        del found
        deployments = self._shown().deployments
        assert deployments is not None
        states = [x.state for x in deployments if x.deployment == self.deployments["LOM20"]]
        assert states == [DeploymentState.INGESTED]

    @_step(Keyword.THEN, pattern=r"the deployment of LOM20 counts only the 12 nights from .+")
    def _lom20_twelve(self, found: re.Match[str]) -> None:
        del found
        assert self._counted(self._shown(), "LOM20") == 12

    @_step(Keyword.THEN, pattern=r"PACHA shows its 2,055 trap-nights and its species list .+")
    def _figures(self, found: re.Match[str]) -> None:
        del found
        assert self._shown().trap_nights == 2055

    @_step(
        Keyword.THEN,
        pattern=r"the species list (?:that Sara sees )?holds the puma and leaves out the tayra",
    )
    def _species(self, found: re.Match[str]) -> None:
        del found
        assert self._shown().species == ("puma",)

    @_step(Keyword.THEN, pattern=r"PACHA shows Irene the area drawn from the deployments' .+")
    def _generalised_area(self, found: re.Match[str]) -> None:
        del found
        area = self._shown().area
        assert area is not None
        assert area.precision == PROTECTED_KM
        assert not set(area.positions) & set(_PLACES.values())

    @_step(Keyword.THEN, pattern=r"the area that Irene sees uses about 11 km for LOM21 and .+")
    def _eleven_and_one(self, found: re.Match[str]) -> None:
        del found
        area = self._shown().area
        assert area is not None
        corners = (generalise_protected(generalise(_PLACES["LOM21"])), generalise(_PLACES["LOM20"]))
        assert (area.positions, area.precision) == (corners, PROTECTED_KM)

    @_step(Keyword.THEN, pattern=r"PACHA shows Irene the deployments, with Beatriz Soria as .+")
    def _irene_deployments(self, found: re.Match[str]) -> None:
        del found
        detail = self._shown()
        assert detail.deployments
        assert [view.name for view in detail.contributors] == ["Beatriz Soria"]

    @_step(Keyword.THEN, pattern=r"PACHA shows Sara its name, period and design, .+")
    def _sara_sees(self, found: re.Match[str]) -> None:
        del found
        detail = self._shown()
        assert detail.name == "Monitoreo 2025"
        assert [view.name for view in detail.contributors] == ["Beatriz Soria"]
        assert detail.trap_nights == 2055

    @_step(Keyword.THEN, pattern=r"Sara sees no area, no list of deployments and no Ramiro Paz")
    def _sara_lacks(self, found: re.Match[str]) -> None:
        del found
        detail = self._shown()
        assert detail.area is None
        assert detail.deployments is None
        assert "Ramiro Paz" not in {view.name for view in detail.contributors}

    @_step(Keyword.THEN, pattern=r"nothing changes")
    def _nothing_changes(self, found: re.Match[str]) -> None:
        del found  # Each Then step checks that the state stays as it was (scenario.py).

    # Update, its warning and the list of deployments to add.

    @_step(
        Keyword.GIVEN,
        Keyword.WHEN,
        pattern=r"Beatriz extends (?P<name>.+?) (?:again )?to (?P<end>\d+ \w+ \d{4})",
    )
    def _extends(self, found: re.Match[str]) -> None:
        """Open the survey, as the screen does before a change, and type the new end."""
        name = found["name"]
        detail = self._detail(_BEATRIZ, name)
        period = Period(start=detail.period.start, end=_day(found["end"], found["end"]))
        self.pending[name] = changes(period=period)

    @_step(
        Keyword.WHEN,
        pattern=r"in the same save Beatriz adds the deployment of (?P<station>\w+), chosen from "
        r"the list narrowed to (?P<other>.+)",
    )
    def _adds_from_list(self, found: re.Match[str]) -> None:
        narrowed = DeploymentFilter(
            survey=self.surveys[found["other"]],
            camera=None,
            state=None,
            period=None,
            purposes=frozenset(),
        )
        self._add(next(iter(self.pending)), found["station"], narrowed)

    def _add(self, name: str, station: str, narrowed: DeploymentFilter) -> None:
        offered = self.world.service.list_deployments_to_add(_BEATRIZ, self.surveys[name], narrowed)
        assert self.deployments[station] in {item.deployment for item in offered}
        typed = self.pending.get(name, changes())
        added = typed.deployments_to_add | {self.deployments[station]}
        self.pending[name] = typed.model_copy(update={"deployments_to_add": added})

    @_step(
        Keyword.THEN,
        pattern=r"PACHA gives one warning: (?P<name>.+) goes from (?P<a>[\d,]+) to (?P<b>[\d,]+) "
        r"trap-nights",
    )
    def _warning(self, found: re.Match[str]) -> None:
        name = found["name"]
        change = self.world.service.get_trap_nights_change(
            _BEATRIZ, self.surveys[name], self.pending[name]
        )
        assert (change.before, change.after) == (_number(found["a"]), _number(found["b"]))

    @_step(Keyword.THEN, pattern=r"the warning says that the extension adds none and .+")
    def _extension_adds_none(self, found: re.Match[str]) -> None:
        del found
        name = next(iter(self.pending))
        alone = changes(period=self.pending[name].period)
        change = self.world.service.get_trap_nights_change(_BEATRIZ, self.surveys[name], alone)
        assert change.before == change.after

    @_step(Keyword.THEN, pattern=r"the warning says that reports already made keep .+")
    def _reports_keep(self, found: re.Match[str]) -> None:
        del found  # PACHA stores no computed figure, so a report keeps its own (D-792).
        assert isinstance(self.refusal, WarningNotConfirmed)

    @_step(Keyword.WHEN, pattern=r"Beatriz confirms")
    def _confirms(self, found: re.Match[str]) -> None:
        """Confirm the act that the last warning held back."""
        del found
        act = self.shown.pop("confirm", None)
        if callable(act):
            act()
            return
        name = next(iter(self.pending))
        given, survey = self.pending.pop(name), self.surveys[name]
        if given == changes():
            self.world.service.delete_survey(_BEATRIZ, survey, warning_confirmed=True)
        else:
            self.world.service.update_survey(_BEATRIZ, survey, given, warning_confirmed=True)

    @_step(
        Keyword.THEN,
        pattern=r"PACHA shows the deployment of LOM20 counting 8 nights in Monitoreo 2026, .+",
    )
    def _eight_nights(self, found: re.Match[str]) -> None:
        del found
        assert self._counted(self._detail(_BEATRIZ, "Monitoreo 2026"), "LOM20") == 8

    @_step(
        Keyword.THEN,
        pattern=r"(?:(?P<name>Monitoreo 202\d|Época seca 2026) (?:still )?counts|the deployment "
        r"stays in (?P<stays>.+), which still counts) (?P<n>[\d,]+) trap-nights(?:, .*)?",
    )
    def _survey_counts(self, found: re.Match[str]) -> None:
        name = found["name"] or found["stays"]
        assert self._detail(_BEATRIZ, name).trap_nights == _number(found["n"])
        if found["stays"]:
            assert self.deployments["LOM20"] in self._grouped(name)

    def _grouped(self, name: str) -> set[DeploymentId]:
        deployments = self._detail(_BEATRIZ, name).deployments
        assert deployments is not None
        return {item.deployment for item in deployments}

    @_step(
        Keyword.WHEN, pattern=r"Beatriz removes the deployment of (?P<station>\w+) from (?P<n>.+)"
    )
    def _removes(self, found: re.Match[str]) -> None:
        name, removed = found["n"], frozenset({self.deployments[found["station"]]})
        self.pending[name] = changes(deployments_to_remove=removed)
        survey, given = self.surveys[name], self.pending[name]
        self._attempt(
            lambda: self.world.service.update_survey(
                _BEATRIZ, survey, given, warning_confirmed=False
            )
        )

    @_step(
        Keyword.THEN,
        pattern=r"the deployment of LOM20 still counts its 8 nights in Monitoreo 2026",
    )
    def _still_eight(self, found: re.Match[str]) -> None:
        del found
        assert self._counted(self._detail(_BEATRIZ, "Monitoreo 2026"), "LOM20") == 8

    # Deletion of a survey that groups deployments.

    @_step(Keyword.THEN, pattern=r"PACHA warns that the 23 deployments keep the reference, .+")
    def _deletion_warning(self, found: re.Match[str]) -> None:
        del found
        assert isinstance(self.refusal, WarningNotConfirmed)
        warning = self.world.service.get_survey_deletion_warning(
            _BEATRIZ, self.surveys["Monitoreo 2025"]
        )
        assert warning.deployments == 23
        self.shown["warning"] = warning

    @_step(Keyword.THEN, pattern=r"the warning adds that the deployment of LOM20 still counts .+")
    def _still_counted(self, found: re.Match[str]) -> None:
        del found
        warning = self.world.service.get_survey_deletion_warning(
            _BEATRIZ, self.surveys["Monitoreo 2025"]
        )
        shared = [(x.deployment, x.other_survey, x.nights) for x in warning.counted_elsewhere]
        assert shared == [(self.deployments["LOM20"], "Monitoreo 2026", 8)]

    # Restore and its undo.

    @_step(Keyword.WHEN, pattern=r"Beatriz asks for the deleted surveys and restores PIL24")
    def _restores(self, found: re.Match[str]) -> None:
        del found
        deleted = self.world.service.list_deleted_surveys(_BEATRIZ)
        assert [(i.code, i.needs_fix) for i in deleted] == [("PIL24", True)]
        survey = self.surveys["Piloto 2024"]
        self.shown["conflicts"] = self.world.service.list_survey_restore_conflicts(_BEATRIZ, survey)

    @_step(Keyword.THEN, pattern=r"PACHA names the conflict and proposes the name (?P<n>.+)")
    def _proposes(self, found: re.Match[str]) -> None:
        conflicts = self.shown["conflicts"]
        assert isinstance(conflicts, list)
        assert [c.proposed_name for c in conflicts] == [found["n"]]

    @_step(Keyword.WHEN, pattern=r"Beatriz confirms that name")
    def _confirms_name(self, found: re.Match[str]) -> None:
        del found
        self._restore("Piloto 2024 (restaurada)")

    def _restore(self, name: str) -> None:
        survey = self.surveys["Piloto 2024"]
        self.world.service.restore_survey(_BEATRIZ, survey, [name_fix(name)])

    @_step(Keyword.THEN, pattern=r"PIL24 returns to the lists, and its three deployments .+")
    def _returns(self, found: re.Match[str]) -> None:
        del found
        detail = self._detail(_BEATRIZ, "Piloto 2024")
        assert detail.state is SurveyState.LIVE
        assert detail.deployments is not None
        assert (len(detail.deployments), detail.trap_nights) == (3, 251)

    @_step(Keyword.WHEN, pattern=r"Beatriz undoes the restore at once, .+")
    def _undoes(self, found: re.Match[str]) -> None:
        del found
        survey = self.surveys["Piloto 2024"]
        self.shown["confirm"] = lambda: self.world.service.undo_survey_restore(_BEATRIZ, survey)

    @_step(Keyword.THEN, pattern=r"PACHA warns that PIL24 will leave the lists again under .+")
    def _undo_warning(self, found: re.Match[str]) -> None:
        del found
        preview = self.world.service.get_survey_restore_undo_preview(
            _BEATRIZ, self.surveys["Piloto 2024"]
        )
        assert preview.blocked_by is None
        assert preview.changes[:2] == ("deleted_again", "name_returns:Piloto 2024")

    @_step(Keyword.THEN, pattern=r"the warning says that its three deployments and .+")
    def _undo_figures(self, found: re.Match[str]) -> None:
        del found
        preview = self.world.service.get_survey_restore_undo_preview(
            _BEATRIZ, self.surveys["Piloto 2024"]
        )
        assert preview.changes[2:] == (
            "deployments_stop_counting:3",
            "trap_nights_stop_counting:251",
        )

    @_step(Keyword.THEN, pattern=r"PIL24 is deleted again, as Piloto 2024")
    def _deleted_again(self, found: re.Match[str]) -> None:
        del found
        survey = self.surveys["Piloto 2024"]
        assert self.world.service.get_survey_state(_BEATRIZ, survey) is SurveyState.DELETED
        deleted = self.world.service.list_deleted_surveys(_BEATRIZ)
        assert [(i.survey, i.name) for i in deleted] == [(survey, "Piloto 2024")]

    @_step(Keyword.WHEN, pattern=r"Beatriz restores PIL24 again and confirms the name (?P<n>.+)")
    def _restores_again(self, found: re.Match[str]) -> None:
        survey = self.surveys["Piloto 2024"]
        self.world.service.list_survey_restore_conflicts(_BEATRIZ, survey)
        self._restore(found["n"])

    @_step(Keyword.WHEN, pattern=r"Beatriz adds the deployment of LOM05 to PIL24")
    def _adds_lom05(self, found: re.Match[str]) -> None:
        del found  # A deployment of 2024 that no survey groups yet.
        self._deploy("LOM05", dt.date(2024, 6, 1), dt.date(2024, 6, 21), frozenset())
        narrowed = DeploymentFilter(
            survey=None, camera=None, state=None, period=None, purposes=frozenset()
        )
        self._add("Piloto 2024", "LOM05", narrowed)
        given = self.pending.pop("Piloto 2024")
        survey = self.surveys["Piloto 2024"]
        self.world.service.update_survey(_BEATRIZ, survey, given, warning_confirmed=True)

    @_step(Keyword.WHEN, pattern=r"Beatriz asks to undo the restore")
    def _asks_undo(self, found: re.Match[str]) -> None:
        del found
        survey = self.surveys["Piloto 2024"]
        self._attempt(lambda: self.world.service.undo_survey_restore(_BEATRIZ, survey))

    @_step(Keyword.THEN, pattern=r"PACHA refuses the undo")
    def _refuses_undo(self, found: re.Match[str]) -> None:
        del found
        assert isinstance(self.refusal, RestoreUndoBlocked)

    @_step(Keyword.THEN, pattern=r"PACHA names the addition of LOM05's deployment as .+")
    def _names_lom05(self, found: re.Match[str]) -> None:
        del found
        preview = self.world.service.get_survey_restore_undo_preview(
            _BEATRIZ, self.surveys["Piloto 2024"]
        )
        (code,) = [
            row.code
            for row in self.world.rows(
                DeploymentRow, DeploymentRow.id == str(self.deployments["LOM05"])
            )
        ]
        assert preview.blocked_by == f"deployment_added:{code}"

    # Adding deployments by a date range.

    @_step(Keyword.WHEN, pattern=r"Beatriz adds deployments to (?P<name>.+) by a date range")
    def _by_range(self, found: re.Match[str]) -> None:
        name = found["name"]
        start, end = _PERIODS[name]
        narrowed = DeploymentFilter(
            survey=None,
            camera=None,
            state=None,
            period=Period(start=start, end=end),
            purposes=frozenset(),
        )
        offered = self.world.service.list_deployments_to_add(_BEATRIZ, self.surveys[name], narrowed)
        self.shown["offered"] = offered
        chosen = frozenset(item.deployment for item in offered)
        self.pending[name] = changes(deployments_to_add=chosen)
        # A survey that counts no trap-night saves without a warning (UC-35 V3), so her confirm
        # saves unwarned, and a warning that PACHA gives becomes the refusal that a Then reads.
        self.shown["confirm"] = lambda: self._save_unwarned(name)

    def _save_unwarned(self, name: str) -> None:
        """Save a survey's pending change without a confirmed warning, and keep any refusal."""
        given, survey = self.pending.pop(name), self.surveys[name]
        self._attempt(
            lambda: self.world.service.update_survey(
                _BEATRIZ, survey, given, warning_confirmed=False
            )
        )

    @_step(Keyword.THEN, pattern=r"the range opens on the survey's own period")
    def _range_opens(self, found: re.Match[str]) -> None:
        del found  # The When step narrows by the survey's own period, as the screen opens it.
        assert self.shown["offered"]

    @_step(
        Keyword.THEN, pattern=r"PACHA leaves the deleted deployment out and shows the other 9, .+"
    )
    def _nine(self, found: re.Match[str]) -> None:
        del found
        offered = self.shown["offered"]
        assert isinstance(offered, list)
        assert self.deployments["SEC9"] not in {item.deployment for item in offered}
        assert (len(offered), sum(item.nights_counted for item in offered)) == (9, 828)

    @_step(Keyword.THEN, pattern=r"PACHA gives no warning, since the survey counted no trap-nights")
    def _no_warning(self, found: re.Match[str]) -> None:
        del found
        assert self.refusal is None  # The save went through without a confirmed warning.
        assert self._detail(_BEATRIZ, "Época seca 2026").deployments

    @_step(Keyword.THEN, pattern=r"the deployment of LOM12 still belongs to Monitoreo 2026")
    def _lom12_stays(self, found: re.Match[str]) -> None:
        del found
        assert self.deployments["LOM12"] in self._grouped("Monitoreo 2026")

    # A name in use, a period that ends before it starts, and a change made meanwhile.

    @_step(Keyword.WHEN, pattern=r"Beatriz names (?:a new survey|it) (?P<name>.+)")
    def _names(self, found: re.Match[str]) -> None:
        self._attempt(lambda: self._create_named(found["name"], dt.date(2027, 12, 15)))

    def _create_named(self, name: str, end: dt.date) -> None:
        data = SurveyData(
            name=name,
            period=Period(start=dt.date(2027, 2, 1), end=end),
            design=SamplingDesign.SYSTEMATIC_RANDOM,
            contributors=(),
        )
        self.world.service.create_survey(_BEATRIZ, data)

    @_step(Keyword.THEN, pattern=r"PACHA says that the survey (?P<name>.+) already holds that name")
    def _name_held(self, found: re.Match[str]) -> None:
        assert isinstance(self.refusal, SurveyNameInUse)
        holder = self._by_name(found["name"])
        assert holder.survey == self.surveys[found["name"]]

    @_step(
        Keyword.WHEN,
        pattern=r"Beatriz gives a new survey the period from 1 February 2027 to 15 January 2027",
    )
    def _wrong_period(self, found: re.Match[str]) -> None:
        del found
        self._attempt(lambda: self._create_named("Monitoreo 2027", dt.date(2027, 1, 15)))

    @_step(Keyword.THEN, pattern=r"PACHA says which dates conflict")
    def _dates_conflict(self, found: re.Match[str]) -> None:
        del found
        assert isinstance(self.refusal, PeriodEndsBeforeStart)
        assert "2027-01-15" in str(self.refusal)
        assert "2027-02-01" in str(self.refusal)

    @_step(Keyword.WHEN, pattern=r"Beatriz corrects the end to 15 December 2027")
    def _corrects_end(self, found: re.Match[str]) -> None:
        del found
        self._create_named("Monitoreo 2027", dt.date(2027, 12, 15))

    @_step(
        Keyword.WHEN, pattern=r"Irene Lara, an expert, changes the design of (?P<name>.+) meanwhile"
    )
    def _irene_changes(self, found: re.Match[str]) -> None:
        given = changes(design=SamplingDesign.OPPORTUNISTIC)
        survey = self.surveys[found["name"]]
        self.world.service.update_survey(_IRENE, survey, given, warning_confirmed=False)

    @_step(Keyword.WHEN, pattern=r"Beatriz saves")
    def _saves(self, found: re.Match[str]) -> None:
        del found
        name = next(iter(self.pending))
        survey, given = self.surveys[name], self.pending[name]
        self._attempt(
            lambda: self.world.service.update_survey(
                _BEATRIZ, survey, given, warning_confirmed=False
            )
        )

    @_step(Keyword.THEN, pattern=r"PACHA does not save Beatriz's extension")
    def _not_saved(self, found: re.Match[str]) -> None:
        del found
        assert isinstance(self.refusal, SurveyEditedMeanwhile)

    @_step(
        Keyword.THEN,
        pattern=r"PACHA shows (?:Beatriz the survey as it is now|Monitoreo 2026 ending on "
        r"(?P<end>.+?)), with Irene's design(?: and its end on (?P<now>.+))?",
    )
    def _as_it_is(self, found: re.Match[str]) -> None:
        detail = self._detail(_BEATRIZ, "Monitoreo 2026")
        end = found["end"] or found["now"]
        assert detail.period.end == _day(end, end)
        assert detail.design is SamplingDesign.OPPORTUNISTIC

    # Withdrawing before saving.

    @_step(Keyword.WHEN, pattern=r"Beatriz starts a survey named (?P<name>.+)")
    def _starts(self, found: re.Match[str]) -> None:
        del found  # The window keeps what she types until she saves.
        self.shown["list"] = self.world.service.list_surveys(_BEATRIZ)

    @_step(Keyword.WHEN, pattern=r"Beatriz withdraws before saving")
    def _withdraws(self, found: re.Match[str]) -> None:
        del found  # Withdrawing calls no operation.

    @_step(Keyword.THEN, pattern=r"PACHA discards what she typed")
    def _discarded(self, found: re.Match[str]) -> None:
        del found
        names = {item.name for item in self.world.service.list_surveys(_BEATRIZ)}
        assert "Monitoreo invierno" not in names

    @_step(Keyword.THEN, pattern=r"the list of surveys stays as it was")
    def _list_stays(self, found: re.Match[str]) -> None:
        del found
        assert self.world.service.list_surveys(_BEATRIZ) == self.shown["list"]


@contextmanager
def open_world(folder: Path) -> Iterator[SurveysWorld]:
    """Open the computer's Field register in the folder, with an expert beside the coordinator."""
    with RegisterWorld.open(folder) as world:
        world.people[_IRENE] = frozenset({Role.EXPERT})
        yield SurveysWorld(world)
