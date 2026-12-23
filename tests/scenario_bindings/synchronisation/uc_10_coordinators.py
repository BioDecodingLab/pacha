"""The steps of UC-10 E18, E27 and E28: a revoked key, the item limit and absent coordinators.

In E18 Greta revokes the key of Iker's stolen laptop. In E27 the store nears the item limit of
its shared drive. In E28 Greta's computer, the only coordinator's, stays offline for three weeks
(the people are invented). The handlers serve ``Uc10World`` of ``uc_10``.
"""

import datetime as dt
import json
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Final, NoReturn

import pytest

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.shared_kernel.enumerations import (
    ExchangeOutcome,
    NoticeKind,
    RefusedActReason,
    Role,
    StoreWrites,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.exchange_store import FileState
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.synchronisation.uc_10_refusals import (
    advance_to,
    organisation,
    verdicts,
)
from tests.support.clock import START
from tests.support.clock_episodes import SetClockError
from tests.support.desktop_shell import shell_in
from tests.support.exchange_world import SHARED, Computer, FixedCoordinators, RoomWatchParts
from tests.support.membership import found, grant, person_of, revoke, sign_up
from tests.support.store_room import ROOMY, FakeRoom, make_coordinator, writes_of

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

type Handler = Callable[["Uc10World", Step], bool]

COORDINATOR_FLOWS: Final = frozenset({"E18", "E27", "E28"})
_REQUEST: Final = SynchronisationTrigger.REQUEST
_DAY: Final = START.replace(hour=0, minute=0)
_LIMIT: Final = 500_000
_WARNED_AT: Final = 400_000
_ONLY_RESERVE_LEFT: Final = 499_000
_STOLEN_ANSWERS: Final = 40
_KEY_REVOKED: Final = "the key that signed it was revoked before it arrived"
_COUNTERSIGNING: Final = (
    "the storage adapter naming the account that wrote a file, which a coordinator's computer "
    "reads before it countersigns a new key by itself, as flow V6 does"
)


def _at(hour: int, minute: int = 0, day: int = 0) -> dt.datetime:
    return _DAY.replace(hour=hour, minute=minute) + dt.timedelta(days=day)


def _synchronise(computer: Computer, trigger: SynchronisationTrigger = _REQUEST) -> None:
    # The exchange runs for the computer's own person, whose role decides what it does.
    computer.service.synchronise(computer.author, trigger, SynchronisationScope.RECORDS_AND_MEDIA)


# E18: a stolen laptop sends a file after its key was revoked ----------------------------------


def _ikers_laptop_is_stolen(world: "Uc10World", _step: Step) -> bool:
    organisation(world, _at(17, 40), "iker")
    advance_to(world, _at(18))
    return True


def _greta_revokes_its_key(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _at(18, 30))
    greta = world.computers["greta"]
    revoke(greta, world.computers["annotator"].key)
    _synchronise(greta, SynchronisationTrigger.URGENT_ACT)
    return True


def _the_thief_sends_answers(world: "Uc10World", _step: Step) -> bool:
    laptop = world.computers["annotator"]
    advance_to(world, _at(21))
    world.sent["stolen"] = laptop.append(_STOLEN_ANSWERS)
    advance_to(world, _at(21, 5))
    before = set(world.world.store.files)
    _synchronise(laptop)
    world.sent_paths = tuple(set(world.world.store.files) - before)
    world.world.advance()
    for name in ("greta", "nadia"):
        _synchronise(world.computers[name])
    return True


def _every_computer_counts_none(world: "Uc10World", _step: Step) -> bool:
    return all(
        verdicts(world, name, world.sent["stolen"]) == {Verdict.NOT_COUNTED}
        for name in ("greta", "nadia")
    )


def _the_file_stays_marked(world: "Uc10World", _step: Step) -> bool:
    # PACHA marks each record of the file, since a file may hold some that count (D-370).
    (path,) = world.sent_paths
    answers = {answer.identifier for answer in world.sent["stolen"]}
    arrived = [arrival.record for arrival in world.computers["greta"].arrived()]
    reasons = {record.reason for record in arrived if record.identifier in answers}
    return path in world.world.store.files and reasons == {_KEY_REVOKED}


def _greta_sees_the_laptop_among_the_refused_acts(world: "Uc10World", _step: Step) -> bool:
    greta, laptop = world.computers["greta"], world.computers["annotator"]
    acts = greta.service.list_refused_acts(greta.author)
    return bool(acts) and {(act.computer_key, act.reason) for act in acts} == {
        (laptop.key, RefusedActReason.KEY_REVOKED)
    }


def _a_file_without_stamps_arrives(world: "Uc10World", _step: Step) -> bool:
    # The thief sets no stamp on this file, and the date the store gives it proves nothing.
    laptop = world.computers["annotator"]
    world.world.silence_notaries()
    world.sent["unstamped"] = laptop.append(1)
    world.world.advance()
    _synchronise(laptop)
    world.world.advance()
    for name in ("greta", "nadia"):
        _synchronise(world.computers[name])
    return True


def _the_file_waits_for_a_proof(world: "Uc10World", _step: Step) -> bool:
    laptop = world.computers["annotator"]
    (answer,) = world.sent["unstamped"]
    return all(
        [file.key for file in reader.store.files_in(FileState.WAITING_FOR_STAMPS)] == [laptop.key]
        and answer.identifier not in {each.record.identifier for each in reader.arrived()}
        for reader in (world.computers["greta"], world.computers["nadia"])
    )


# E27: the store nears the item limit of its shared drive ---------------------------------------


def _the_drive_holds_500_000_items(world: "Uc10World", _step: Step) -> bool:
    world.open_episode(_at(9))
    folder = world.world.root / "shells"
    folder.mkdir(parents=True)
    world.shell = world.keep_open(shell_in(folder))
    world.room = FakeRoom(ROOMY, items=_WARNED_AT - 1, limit=_LIMIT)
    notices = ShellStoreNotices(world.shell.own, world.shell.clock)
    for name in ("greta", "lena", "iker"):
        world.computers[name] = world.world.computer(
            name, author=person_of(name), room=RoomWatchParts(world.room, notices)
        )
        if name != "iker":
            make_coordinator(world.computers[name].own, person_of(name))
        _synchronise(world.computers[name])
    world.computers["laptop"] = world.world.computer("stolen-laptop")
    return not world.shell.service.list_notices(person_of("greta"), None)


def _the_folder_reaches_400_000_items(world: "Uc10World", _step: Step) -> bool:
    world.room.counted = _WARNED_AT
    world.world.advance(24 * 60)
    world.computers["iker"].append(1)
    for name in ("greta", "lena", "iker"):
        _synchronise(world.computers[name])
    return True


def _hears_that_100_000_remain(name: str) -> Handler:
    def told(world: "Uc10World", _step: Step) -> bool:
        notices = world.shell.service.list_notices(person_of(name), None)
        remaining = str(_LIMIT - _WARNED_AT)
        return [(n.kind, n.text) for n in notices] == [(NoticeKind.ITEMS_REMAINING, remaining)]

    return told


def _imports_and_answers_go_on(world: "Uc10World", _step: Step) -> bool:
    iker = world.computers["iker"]
    return not iker.waiting() and writes_of(iker.folder) is StoreWrites.ACCEPTED


def _only_the_reserve_is_left(world: "Uc10World", _step: Step) -> bool:
    world.room.counted = _ONLY_RESERVE_LEFT
    world.world.advance(24 * 60)
    iker, greta = world.computers["iker"], world.computers["greta"]
    iker.append(1)
    _synchronise(iker)
    revoke(greta, world.computers["laptop"].key)
    _synchronise(greta, SynchronisationTrigger.URGENT_ACT)
    return True


def _ikers_answer_waits_as_in_a_full_store(world: "Uc10World", _step: Step) -> bool:
    iker = world.computers["iker"]
    outcome = iker.service.get_exchange_status(iker.author).outcome
    return outcome is ExchangeOutcome.STORE_FULL and len(iker.outbox.records_for(SHARED)) == 1


def _the_revocation_goes_through(world: "Uc10World", _step: Step) -> bool:
    greta = world.computers["greta"]
    return not greta.outbox.records_for(SHARED) and (
        writes_of(greta.folder) is StoreWrites.RESERVE_ONLY
    )


# E28: no coordinator's computer synchronises for three days ------------------------------------


def _greta_is_the_only_coordinator(world: "Uc10World", _step: Step) -> bool:
    world.open_episode(_at(9))
    world.world.acts = MembershipCheck()
    folder = world.world.root / "shells"
    folder.mkdir(parents=True)
    world.shell = world.keep_open(shell_in(folder))
    notices = ShellStoreNotices(world.shell.own, world.shell.clock)
    coordinators = FixedCoordinators({person_of("greta"): _at(9)})
    for name in ("greta", "nadia", "iker"):
        world.computers[name] = world.world.computer(
            name,
            author=person_of(name),
            reacts=True,
            days=True,
            bundles=name == "greta",
            coordinators=coordinators,
            clock_error=SetClockError() if name == "greta" else None,
            notices=notices,
        )
    greta = world.computers["greta"]
    found(greta)
    grant(greta, greta.author, Role.COORDINATOR, world.world.clock.now())
    _synchronise(greta)
    for name in ("nadia", "iker"):
        sign_up(world.computers[name])
        grant(greta, person_of(name), Role.ANNOTATOR, world.world.clock.now())
        _synchronise(world.computers[name])
    _synchronise(greta)
    return True


def _her_computer_signs_each_day(world: "Uc10World", _step: Step) -> bool:
    # Greta makes no act for four days, one more than a silence lasts before a notice.
    for _ in range(4):
        world.world.advance(24 * 60)
        for name in ("greta", "nadia", "iker"):
            _synchronise(world.computers[name])
    return not _silences(world, "nadia") and not _silences(world, "iker")


def _silences(world: "Uc10World", name: str) -> list[dict[str, object]]:
    notices = world.shell.service.list_notices(person_of(name), None)
    kind = NoticeKind.NO_COORDINATOR_SYNCHRONISED
    return [json.loads(notice.text or "{}") for notice in notices if notice.kind is kind]


def _greta_works_without_signal(world: "Uc10World", _step: Step) -> bool:
    # The second look falls on the third day after Greta's last file, and the first a day before.
    world.world.advance(2 * 24 * 60)
    for name in ("nadia", "iker"):
        _synchronise(world.computers[name])
    assert not _silences(world, "nadia"), "a notice after two days comes a day early"
    world.world.advance(24 * 60)
    for name in ("nadia", "iker"):
        _synchronise(world.computers[name])
    return True


def _every_member_sees_a_notice(world: "Uc10World", _step: Step) -> bool:
    return all(len(_silences(world, name)) == 1 for name in ("nadia", "iker"))


def _it_dates_the_last_file(world: "Uc10World", _step: Step) -> bool:
    (notice,) = _silences(world, "nadia")
    last = dt.datetime.fromisoformat(str(notice["last_file_at"]))
    days = (world.world.clock.now() - last).total_seconds() / 86_400
    return round(days) == 3


def _it_names_what_stopped(world: "Uc10World", _step: Step) -> bool:
    (notice,) = _silences(world, "nadia")
    return notice["stopped"] == [
        "AccessCheck",
        "Witnessing",
        "KeyCountersigning",
        "CopyRemoval",
        "PositionBlanking",
        "WeeklyBundle",
    ]


def _it_asks_for_one_computer_online(world: "Uc10World", _step: Step) -> bool:
    # The window writes the request from the notice's kind, which stands for this one state.
    return len(_silences(world, "nadia")) == 1


def _bruno_signs_in_on_a_new_laptop(_world: "Uc10World", step: Step) -> bool:
    return _pending(step, _COUNTERSIGNING)


def _pending(step: Step, tasks: str) -> NoReturn:
    pytest.skip(f"pending: UC-10 {step.flow} «{step.text}» waits for {tasks}")


GIVEN: Final[Mapping[str, Handler]] = {
    "Iker's laptop is stolen at 18:00": _ikers_laptop_is_stolen,
    "at 18:30 Greta, a coordinator, revokes its key": _greta_revokes_its_key,
    "the organisation's store sits on a shared drive that holds at most 500,000 items": (
        _the_drive_holds_500_000_items
    ),
    "Greta is the organisation's only active coordinator": _greta_is_the_only_coordinator,
    "while Greta works at the office, her computer writes its daily signed record even on days "
    "it only receives, so no notice appears": _her_computer_signs_each_day,
}
WHEN: Final[Mapping[str, Handler]] = {
    "at 21:00 the thief answers 40 sequences and the stolen laptop sends them in a file stamped "
    "21:05": _the_thief_sends_answers,
    "a file of that key without stamps, which the cloud store dates 18:20, arrives": (
        _a_file_without_stamps_arrives
    ),
    "the folder reaches 400,000 items, 80% of the limit": _the_folder_reaches_400_000_items,
    "only the reserve of items is left": _only_the_reserve_is_left,
    "Greta spends three weeks at a field station without signal": _greta_works_without_signal,
    "Bruno, an annotator, signs in on a new laptop in the second week and sends answers from it": (
        _bruno_signs_in_on_a_new_laptop
    ),
}
THEN: Final[Mapping[str, Handler]] = {
    "every computer finds the key revoked at 18:30, so the file counts for nothing": (
        _every_computer_counts_none
    ),
    "the file stays in the store, marked not counted with its reason": _the_file_stays_marked,
    "Greta sees the file, with the laptop that sent it, among the acts that were never allowed, "
    "which no coordinator can count": _greta_sees_the_laptop_among_the_refused_acts,
    "that file counts for nothing until a stamp or a witness shows that it arrived before "
    "18:30": _the_file_waits_for_a_proof,
    "PACHA tells Greta, a coordinator, at her next synchronisation that 100,000 items remain": (
        _hears_that_100_000_remain("greta")
    ),
    "PACHA tells every other coordinator at her own next synchronisation": (
        _hears_that_100_000_remain("lena")
    ),
    "imports and answers go on": _imports_and_answers_go_on,
    "PACHA refuses Iker's next answer, as for a full store": (
        _ikers_answer_waits_as_in_a_full_store
    ),
    "Greta's revocation of a stolen laptop's key still goes through": _the_revocation_goes_through,
    "on the third day without a record file from Greta's computer, Nadia and every other member "
    "see a notice": _every_member_sees_a_notice,
    "the notice says that no coordinator's computer has synchronised for three days": (
        _it_dates_the_last_file
    ),
    "the notice says that these are stopped: the access check, the witnessing of pending files, "
    "the countersigning of new keys, the removal of the copies that E17, E20 and E22 find, the "
    "blanking of a protected station's earlier positions and the weekly bundle": (
        _it_names_what_stopped
    ),
    "the notice asks the coordinators to keep one computer online": (
        _it_asks_for_one_computer_online
    ),
}
