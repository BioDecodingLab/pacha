"""The scenario binding of UC-10 E19: an expert sets her laptop's clock back to beat a removal.

Greta, the coordinator, founds the organisation, and Olga joins as an expert (the people are
invented). Olga's laptop has a clock of its own, which PACHA checks against the cloud's time, and
the shell of her laptop lists the reminder (D-371). The stamps of the notaries follow the world's
clock, which no person sets.
"""

import datetime as dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.shared_kernel.enumerations import (
    NoticeKind,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.adapters.clock import StoreClock, TimeSources
from pacha.synchronisation.clock_rule import CheckedClockError, ClockEpisodes, ClockReminder
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.synchronisation.uc_10_refusals import (
    MemberClock,
    advance_to,
    coordinators_hear_of_late_acts,
    organisation,
    remove_expert_role,
    verdicts,
)
from tests.support.clock import START
from tests.support.clock_episodes import FakeEpisodeStart
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.membership import put
from tests.support.synchronisation import (
    FakeClockErrors,
    FakeComputerClock,
    FakeServerTime,
    FakeStopwatch,
)

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

type Handler = Callable[["Uc10World", Step], bool]

CLOCK_FLOWS: Final = frozenset({"E19"})
_FOUNDED: Final = START.replace(hour=9, minute=40)
_REMOVED: Final = START.replace(hour=10, minute=0)
_REVIEWED: Final = START.replace(hour=10, minute=20)
_SET_BACK_TO: Final = START.replace(hour=9, minute=50)
_STAMPED: Final = START.replace(hour=10, minute=25)
_REVIEWS: Final = 12
_SECONDS_PER_REVIEW: Final = 4


@dataclass(frozen=True)
class ClockEpisode:
    """Olga's laptop: its clock, the cloud's time that PACHA asks, and the shell that tells her.

    Attributes:
        shown: The laptop's clock, which Olga sets by hand.
        cloud: The time that the cloud states.
        stopwatch: The counter that carries the last checked time.
        member: What the laptop's exchanges take.
        shell: The laptop's own shell, which lists the notices to Olga.
    """

    shown: FakeComputerClock
    cloud: FakeServerTime
    stopwatch: FakeStopwatch
    member: MemberClock
    shell: ShellSetup


def _laptop(world: "Uc10World") -> ClockEpisode:
    shown, cloud, stopwatch = FakeComputerClock(_FOUNDED), FakeServerTime(_FOUNDED), FakeStopwatch()
    episodes = ClockEpisodes(FakeClockErrors(), FakeEpisodeStart())
    clock = StoreClock(TimeSources((cloud,)), stopwatch, shown, episodes)
    folder = world.folder_for("olga-shell")
    shell = world.keep_open(shell_in(folder))
    member = MemberClock(
        clock, CheckedClockError(clock, episodes), ShellStoreNotices(shell.own, shell.clock)
    )
    return ClockEpisode(shown, cloud, stopwatch, member, shell)


def _greta_removes_olgas_expert_role(world: "Uc10World", _step: Step) -> bool:
    world.clock = _laptop(world)
    expert = organisation(
        world,
        _FOUNDED,
        "olga",
        role=Role.EXPERT,
        shell_reacts=True,
        member_clock=world.clock.member,
    )
    advance_to(world, _REMOVED)
    remove_expert_role(world, expert)
    return True


def _olga_sets_her_clock_back_and_reviews(world: "Uc10World", _step: Step) -> bool:
    olga, laptop = world.computers["annotator"], world.clock
    advance_to(world, _REVIEWED)
    laptop.cloud.stated, laptop.shown.shown = _REVIEWED, _SET_BACK_TO
    # PACHA checks the time when Olga opens it, as the running core does, and reminds her.
    reminder = ClockReminder(laptop.member.check, laptop.member.notices)
    reminder.check()
    reminder.tell(olga.author)
    # The cloud answers no more while she reviews, so the stopwatch alone carries its time.
    laptop.cloud.stated = None
    for _ in range(_REVIEWS):
        laptop.stopwatch.advance(_SECONDS_PER_REVIEW)
        world.sent.setdefault("reviews", []).extend(olga.append())
    return True


def _her_records_carry_the_clouds_time(world: "Uc10World", _step: Step) -> bool:
    made = [review.time for review in world.sent["reviews"]]
    return made == [
        _REVIEWED + dt.timedelta(seconds=_SECONDS_PER_REVIEW * (n + 1)) for n in range(_REVIEWS)
    ]


def _pacha_reminds_olga(world: "Uc10World", _step: Step) -> bool:
    olga = world.computers["annotator"].author
    notices = world.clock.shell.service.list_notices(olga, None)
    behind = str(int((_REVIEWED - _SET_BACK_TO).total_seconds()))
    return [(notice.kind, notice.text) for notice in notices] == [(NoticeKind.CLOCK_OFF, behind)]


def _olgas_file_arrives_at_1025(world: "Uc10World", _step: Step) -> bool:
    olga, laptop = world.computers["annotator"], world.clock
    # Olga changes one more record of this file by hand, so that it claims the clock's time. A
    # later step of the scenario reads it, and the stamps of 10:25 belong to this file alone.
    world.sent["claiming"] = [put(olga, "Answer", {"n": _REVIEWS}, time=_SET_BACK_TO)]
    advance_to(world, _STAMPED)
    laptop.cloud.stated = _STAMPED
    olga.service.synchronise(
        olga.author, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
    )
    world.world.advance()
    world.computers["greta"].synchronise(SynchronisationTrigger.REQUEST)
    return True


def _arrived_at(world: "Uc10World", records: list[Record]) -> set[dt.datetime]:
    made = {record.identifier for record in records}
    arrivals = world.computers["greta"].arrived()
    return {arrival.key.stamp for arrival in arrivals if arrival.record.identifier in made}


def _her_reviews_are_kept_not_counted(world: "Uc10World", _step: Step) -> bool:
    reviews = world.sent["reviews"]
    return verdicts(world, "greta", reviews) == {Verdict.NOT_COUNTED} and _arrived_at(
        world, reviews
    ) == {_STAMPED}


def _a_record_of_the_file_claims_950(world: "Uc10World", _step: Step) -> bool:
    (claiming,) = world.sent["claiming"]
    return claiming.time == _SET_BACK_TO


def _the_stamps_decide_when_it_counts(world: "Uc10World", _step: Step) -> bool:
    # At 9:50 Olga still was an expert, so a verdict by the claimed time would count the record.
    claiming = world.sent["claiming"]
    return _arrived_at(world, claiming) == {_STAMPED} and verdicts(world, "greta", claiming) == {
        Verdict.NOT_COUNTED
    }


def _the_coordinators_see_the_gap(world: "Uc10World", _step: Step) -> bool:
    # The notice of the kept acts leads Greta to them. No operation lists the gap yet, so the step
    # reads the two instants that a screen of the coordinators subtracts: the time that the record
    # claims and its file's later stamp.
    (claiming,) = world.sent["claiming"]
    told = coordinators_hear_of_late_acts(world, _REVIEWS + 1)
    row = (
        world.computers["greta"]
        .own.connection.execute(
            "SELECT time, arrived_at FROM record WHERE id = ?", (str(claiming.identifier),)
        )
        .fetchone()
    )
    claimed, arrived = (dt.datetime.fromisoformat(str(instant)) for instant in row)
    return told and (claimed, arrived - claimed) == (_SET_BACK_TO, _STAMPED - _SET_BACK_TO)


GIVEN: Final[Mapping[str, Handler]] = {
    "at 10:00 Greta, a coordinator, removes Olga's expert role": _greta_removes_olgas_expert_role,
}
WHEN: Final[Mapping[str, Handler]] = {
    "at 10:20 Olga sets her laptop's clock back to 9:50 and reviews 12 sequences": (
        _olga_sets_her_clock_back_and_reviews
    ),
    "Olga's file arrives with stamps of 10:25, after the change": _olgas_file_arrives_at_1025,
    "a record in Olga's file claims the time 9:50": _a_record_of_the_file_claims_950,
}
THEN: Final[Mapping[str, Handler]] = {
    "Olga's records carry 10:20, from the cloud's time and PACHA's stopwatch": (
        _her_records_carry_the_clouds_time
    ),
    "PACHA reminds Olga that her clock is off": _pacha_reminds_olga,
    "Olga's reviews are kept but do not count as an expert's": _her_reviews_are_kept_not_counted,
    "the stamps of 10:25 still decide when that record counts": _the_stamps_decide_when_it_counts,
    "the coordinators see the gap between 9:50 and the stamps": _the_coordinators_see_the_gap,
}
