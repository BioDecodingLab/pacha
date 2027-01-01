"""The automatic exchanges run synchronise for this computer's person, and only when it has one.

A fake service records each exchange, and a fake member says who this computer exchanges for and
how its last exchange ended, so each rule of UC-10 V1 and D-565 has its own test. The tests of
``FoundedMember`` read a real module file in the test's folder, as a founding leaves it.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.synchronisation.automatic import AutomaticExchanges, DueExchange, FoundedMember
from pacha.synchronisation.errors import KeyFilesNotRemembered
from pacha.synchronisation.exchange_store import ExchangeEntry, ExchangeOutcome, ExchangeStore
from pacha.synchronisation.schedule import UrgentActs
from tests.support.clock import FakeClock
from tests.support.founding import founding_world
from tests.support.people import founded_world
from tests.support.records import sample_record

PERSON = PersonId(uuid.UUID("01b8fbb5-b5c0-78fd-a9fe-01849e648857"))
MINUTE = dt.timedelta(minutes=1)


@dataclass
class _Service:
    runs: list[tuple[PersonId, SynchronisationTrigger, SynchronisationScope]] = field(
        default_factory=list
    )
    restored: bool = False

    def synchronise(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        self.runs.append((member, trigger, scope))
        if self.restored:
            message = "the store holds file 0002 of this key, which this computer did not send"
            raise KeyFilesNotRemembered(message)


@dataclass
class _Member:
    person: PersonId | None = PERSON
    last: ExchangeOutcome | None = None

    def member(self) -> PersonId | None:
        return self.person

    def last_outcome(self) -> ExchangeOutcome | None:
        return self.last


@dataclass
class _Parts:
    service: _Service
    member: _Member
    clock: FakeClock
    urgent: UrgentActs
    exchanges: AutomaticExchanges


@pytest.fixture
def parts() -> _Parts:
    service, member, clock, urgent = _Service(), _Member(), FakeClock(), UrgentActs()
    exchanges = AutomaticExchanges(exchange=service, member=member, clock=clock, urgent=urgent)
    return _Parts(service, member, clock, urgent, exchanges)


def _run(due: DueExchange | None) -> bool:
    """Run the exchange that is due, as the core's thread does once the store was asked."""
    if due is None:
        return False
    due()
    return True


def test_a_clock_exchange_runs_for_this_computers_person_with_the_media(parts: _Parts) -> None:
    ran = _run(parts.exchanges.tick())

    assert ran is True
    assert parts.service.runs == [
        (PERSON, SynchronisationTrigger.CLOCK, SynchronisationScope.RECORDS_AND_MEDIA)
    ]


def test_ticks_start_an_exchange_every_five_minutes(parts: _Parts) -> None:
    ticks = []
    for _ in range(6):
        ticks.append(_run(parts.exchanges.tick()))
        parts.clock.advance(MINUTE)

    assert ticks == [True, False, False, False, False, True]


def test_a_computer_of_no_organisation_starts_nothing_until_it_joins(parts: _Parts) -> None:
    parts.member.person = None
    before = [_run(parts.exchanges.tick()), _run(parts.exchanges.closing())]
    parts.clock.advance(MINUTE)
    parts.member.person = PERSON

    joined = _run(parts.exchanges.tick())

    assert before == [False, False]
    assert joined is True
    assert len(parts.service.runs) == 1


def test_the_clock_exchange_after_an_outage_is_the_returning_connection(parts: _Parts) -> None:
    parts.member.last = ExchangeOutcome.UNREACHABLE

    _run(parts.exchanges.tick())

    assert [run[1] for run in parts.service.runs] == [SynchronisationTrigger.CONNECTION_RETURNED]


def test_a_clock_exchange_reads_the_last_outcome_when_it_runs(parts: _Parts) -> None:
    due = parts.exchanges.tick()
    # Her own request met a silent store while the clock's exchange waited for its answer.
    parts.member.last = ExchangeOutcome.UNREACHABLE

    _run(due)

    assert [run[1] for run in parts.service.runs] == [SynchronisationTrigger.CONNECTION_RETURNED]


def test_an_exchange_whose_key_went_in_the_wait_runs_for_nobody(parts: _Parts) -> None:
    due = parts.exchanges.closing()
    parts.member.person = None

    assert _run(due)

    assert parts.service.runs == []


@pytest.mark.parametrize("last", [None, *ExchangeOutcome])
def test_work_that_needs_the_store_follows_only_a_completed_exchange(
    parts: _Parts, last: ExchangeOutcome | None
) -> None:
    # The timer counts an exchange that ended Unreachable, Full, Refused or Stopped as ran. After
    # Full or Refused, the store's state also stops PACHA's hand-back at the enforcement point,
    # so after Unreachable and Stopped this check alone keeps the hand-back from following (CE-4).
    parts.member.last = last

    completed = parts.exchanges.last_completed()

    assert completed is (last is ExchangeOutcome.COMPLETED)


@pytest.mark.parametrize("last", [None, *ExchangeOutcome])
def test_work_that_would_ask_the_store_waits_only_after_a_silent_store(
    parts: _Parts, last: ExchangeOutcome | None
) -> None:
    # An exchange that the store refused, found full or dropped may have brought records, whose
    # work starts at once, such as the download of a take's photos (UC-01 main.4).
    parts.member.last = last

    reached = parts.exchanges.last_reached()

    assert reached is (last is not ExchangeOutcome.UNREACHABLE)


def test_an_urgent_act_runs_one_exchange_of_its_records(parts: _Parts) -> None:
    parts.urgent.saved([sample_record(record_type="Cancellation")])
    owed = parts.exchanges.urgent_owed

    first, second = _run(parts.exchanges.after_act()), _run(parts.exchanges.after_act())

    assert owed is True
    assert (first, second) == (True, False)
    assert parts.service.runs == [
        (PERSON, SynchronisationTrigger.URGENT_ACT, SynchronisationScope.RECORDS_ONLY)
    ]


def test_the_send_of_an_act_that_needs_the_store_covers_an_urgent_act(parts: _Parts) -> None:
    # An act may be urgent and need the store too, and one exchange sends all that waits (D-583).
    parts.urgent.saved([sample_record(record_type="Cancellation")])

    ran = _run(parts.exchanges.send_now())

    assert ran is True
    assert parts.exchanges.urgent_owed is False
    assert parts.service.runs == [
        (PERSON, SynchronisationTrigger.URGENT_ACT, SynchronisationScope.RECORDS_ONLY)
    ]


def test_no_urgent_act_runs_no_exchange(parts: _Parts) -> None:
    parts.urgent.saved([sample_record(record_type="Answer")])

    ran = _run(parts.exchanges.after_act())

    assert ran is False
    assert parts.exchanges.urgent_owed is False
    assert parts.service.runs == []


def test_an_urgent_act_on_a_computer_of_no_organisation_is_forgotten(parts: _Parts) -> None:
    parts.member.person = None
    parts.urgent.saved([sample_record(record_type="Cancellation")])

    ran = _run(parts.exchanges.after_act())

    assert ran is False
    assert parts.exchanges.urgent_owed is False


def test_the_closing_exchange_carries_the_records_only(parts: _Parts) -> None:
    ran = _run(parts.exchanges.closing())

    assert ran is True
    assert parts.service.runs == [
        (PERSON, SynchronisationTrigger.CLOSING, SynchronisationScope.RECORDS_ONLY)
    ]


def test_the_exchange_at_opening_sends_what_waits_and_no_media(parts: _Parts) -> None:
    # A power cut stopped the last exchange, so the connection counts as returned (UC-10 V1).
    parts.member.last = ExchangeOutcome.STOPPED

    ran = _run(parts.exchanges.at_opening())

    assert ran is True
    assert parts.service.runs == [
        (PERSON, SynchronisationTrigger.CONNECTION_RETURNED, SynchronisationScope.RECORDS_ONLY)
    ]


def test_an_urgent_exchange_leaves_the_clock_on_its_own_five_minutes(parts: _Parts) -> None:
    _run(parts.exchanges.tick())
    parts.clock.advance(3 * MINUTE)
    parts.urgent.saved([sample_record(record_type="BatchAssignment")])
    _run(parts.exchanges.after_act())
    parts.clock.advance(2 * MINUTE)

    ran = _run(parts.exchanges.tick())

    assert ran is True
    assert [run[1] for run in parts.service.runs] == [
        SynchronisationTrigger.CLOCK,
        SynchronisationTrigger.URGENT_ACT,
        SynchronisationTrigger.CLOCK,
    ]


def test_a_failed_clock_exchange_counts_so_the_next_one_starts_five_minutes_later(
    parts: _Parts,
) -> None:
    # The timer counts each exchange from its start, so a restored computer (UC-10 E12) tries
    # again every five minutes and never every minute (D-583).
    parts.service.restored = True
    with pytest.raises(KeyFilesNotRemembered):
        _run(parts.exchanges.tick())
    within_five_minutes = []
    for _ in range(4):
        parts.clock.advance(MINUTE)
        within_five_minutes.append(_run(parts.exchanges.tick()))
    parts.clock.advance(MINUTE)

    with pytest.raises(KeyFilesNotRemembered):
        _run(parts.exchanges.tick())

    assert within_five_minutes == [False] * 4
    assert len(parts.service.runs) == 2


def test_an_urgent_act_whose_exchange_failed_is_owed_no_more(parts: _Parts) -> None:
    # The act's records stay in the outbox and leave with the clock's next send (D-583).
    parts.service.restored = True
    parts.urgent.saved([sample_record(record_type="Cancellation")])

    with pytest.raises(KeyFilesNotRemembered):
        _run(parts.exchanges.after_act())

    assert parts.exchanges.urgent_owed is False
    assert _run(parts.exchanges.after_act()) is False
    assert len(parts.service.runs) == 1


def test_a_computer_of_no_organisation_has_no_member_and_no_last_outcome(tmp_path: Path) -> None:
    # Every tick asks for the member, so a computer that founded or joined nothing must answer
    # None, and the timer then starts nothing (UC-10 V1).
    with founding_world(tmp_path) as world:
        founded = FoundedMember(world.own, world.secrets)

        member, last = founded.member(), founded.last_outcome()

    assert (member, last) == (None, None)


def test_the_founders_computer_exchanges_for_the_founder_and_reads_its_last_outcome(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        founded = FoundedMember(world.own, world.secrets)
        before_any_exchange = founded.last_outcome()
        row = world.own.connection.execute("SELECT computer_key FROM founding_record").fetchone()
        ExchangeStore(world.own).log(_outcome_row(ComputerKeyId(str(row[0])), world.clock.now()))

        member, last = founded.member(), founded.last_outcome()

    assert before_any_exchange is None
    assert (member, last) == (founder, ExchangeOutcome.UNREACHABLE)


def test_a_computer_whose_secure_store_lost_the_key_has_no_member(tmp_path: Path) -> None:
    # Only the key whose private part the secure store holds is this computer's (D-885).
    with founded_world(tmp_path) as (world, _):
        world.secrets.private_keys.clear()
        founded = FoundedMember(world.own, world.secrets)

        member, last = founded.member(), founded.last_outcome()

    assert (member, last) == (None, None)


def _outcome_row(key: ComputerKeyId, at: dt.datetime) -> ExchangeEntry:
    return ExchangeEntry(
        key=key,
        started_at=at,
        finished_at=at,
        trigger=SynchronisationTrigger.CLOCK,
        scope=SynchronisationScope.RECORDS_AND_MEDIA,
        sent_files=0,
        sent_records=0,
        received_files=0,
        received_records=0,
        outcome=ExchangeOutcome.UNREACHABLE,
        reason="the cloud store did not answer",
    )
