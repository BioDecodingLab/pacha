"""The pure rules of the Clock's schedule and the experts' check (UC-47 V4, V6).

The draw must give every computer the same sequences from the same records (D-1085), so its
properties hold for any order and any repetition of the candidates.
"""

import datetime as dt
import hashlib
import random
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.domain import ExpertsCheckChoice, OrganisationSettings
from pacha.annotation.experts_check import check_text, drawn_for_the_check, taking_part
from pacha.shared_kernel.dtos import CalibrationSchedule, ExpertsCheckSetting
from pacha.shared_kernel.enumerations import (
    CalibrationFrequency,
    ExpertsCheckTrigger,
    ScheduleFrequency,
)
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, SequenceId
from pacha.shared_kernel.values import Schedule

SETTINGS = dt.datetime(2026, 5, 4, 14, 5, 9, tzinfo=dt.UTC)
STARTED = dt.datetime(2026, 11, 16, 14, 5, 9, 120000, tzinfo=dt.UTC)
_SEQUENCES = st.lists(st.uuids().map(SequenceId), max_size=30)
_PEOPLE = st.frozensets(st.uuids().map(PersonId), max_size=6)


def _settings() -> OrganisationSettings:
    return OrganisationSettings.starting(OrganisationId(uuid.uuid4()))


def _hash(sequence: SequenceId) -> bytes:
    return hashlib.sha256(check_text(sequence, SETTINGS, STARTED).encode()).digest()


def test_the_draw_hashes_the_sequence_and_both_stamps_as_the_notary_writes_them() -> None:
    sequence = SequenceId(uuid.UUID("0190F5A2-7C3E-7D41-9B2A-3F6E1C8D4A57"))
    assert check_text(
        sequence, SETTINGS, STARTED.astimezone(dt.timezone(dt.timedelta(hours=-5)))
    ) == ("0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57|2026-05-04T14:05:09Z|2026-11-16T14:05:09.12Z")


@given(_SEQUENCES, st.randoms(use_true_random=False), st.integers(min_value=0, max_value=40))
def test_two_computers_with_the_same_records_draw_the_same_sequences(
    candidates: list[SequenceId], order: random.Random, size: int
) -> None:
    other = [*candidates, *candidates[:3]]
    order.shuffle(other)
    assert drawn_for_the_check(other, SETTINGS, STARTED, size) == drawn_for_the_check(
        candidates, SETTINGS, STARTED, size
    )


@given(_SEQUENCES, st.integers(min_value=0, max_value=40))
def test_the_draw_takes_the_lowest_hashes_as_many_as_the_check_asks(
    candidates: list[SequenceId], size: int
) -> None:
    drawn = drawn_for_the_check(candidates, SETTINGS, STARTED, size)
    left = set(candidates) - set(drawn)
    assert len(drawn) == min(size, len(set(candidates)))
    assert [_hash(sequence) for sequence in drawn] == sorted(_hash(s) for s in drawn)
    assert all(_hash(kept) < _hash(other) for kept in drawn for other in left)


def test_a_later_start_draws_from_other_hashes() -> None:
    candidates = [SequenceId(uuid.UUID(int=n)) for n in range(1, 41)]
    later = STARTED + dt.timedelta(seconds=1)
    first = drawn_for_the_check(candidates, SETTINGS, STARTED, 5)
    assert first != drawn_for_the_check(candidates, SETTINGS, later, 5)
    assert first != drawn_for_the_check(candidates, later, STARTED, 5)


@given(_PEOPLE, _PEOPLE)
def test_nobody_chosen_asks_every_expert_on_hand_and_no_specialist(
    experts: frozenset[PersonId], specialists: frozenset[PersonId]
) -> None:
    now = ExpertsOnHand(experts=experts, specialists=specialists)
    assert (
        taking_part(ExpertsCheckChoice.starting(), now, ExpertsOnHand(frozenset(), frozenset()))
        == experts
    )


def test_a_choice_keeps_the_chosen_on_hand_and_adds_the_experts_who_joined_since() -> None:
    irene, bea, teo, ana, sol, zoe = (PersonId(uuid.uuid4()) for _ in range(6))
    choice = ExpertsCheckChoice(frozenset(), final_needed=1, experts=frozenset({irene, ana, sol}))
    at_settings = ExpertsOnHand(experts=frozenset({irene, teo, sol}), specialists=frozenset({ana}))
    # Sol left, Teo stays unchosen, Bea joined after the setting, and Ana is a chosen specialist.
    # Zoe also joined since, and a specialist takes part only when chosen.
    now = ExpertsOnHand(experts=frozenset({irene, teo, bea}), specialists=frozenset({ana, zoe}))
    assert taking_part(choice, now, at_settings) == {irene, bea, ana}


@pytest.mark.parametrize("chosen_who_left", [0, 1])
def test_every_expert_completes_a_group_of_fewer_than_three(chosen_who_left: int) -> None:
    people = [PersonId(uuid.UUID(int=number)) for number in range(1, 6)]
    chosen, others = people[:3], people[3:]
    choice = ExpertsCheckChoice(frozenset(), final_needed=1, experts=frozenset(chosen))
    at_settings = ExpertsOnHand(experts=frozenset(people), specialists=frozenset())
    stayed = chosen[chosen_who_left:]
    unchosen = PersonId(uuid.UUID(int=6))
    now = ExpertsOnHand(experts=frozenset(stayed + others), specialists=frozenset({unchosen}))
    # With three chosen experts on hand, the two left out stay out, and a specialist whom nobody
    # chose never completes the group (D-742).
    expected = chosen if chosen_who_left == 0 else stayed + others
    assert taking_part(choice, now, at_settings) == set(expected)


def test_an_organisation_starts_with_a_check_of_100_sequences_when_its_experts_change() -> None:
    settings = _settings()
    assert settings.experts_check_size == 100
    assert settings.experts_check == ExpertsCheckChoice(
        frozenset({ExpertsCheckTrigger.EXPERT_JOINS_OR_LEAVES}), final_needed=100, experts=None
    )


@pytest.mark.parametrize(
    ("frequency", "day", "hour"),
    [
        (CalibrationFrequency.EVERY_WEEK, 0, 6),
        (CalibrationFrequency.EVERY_WEEK, 8, 6),
        (CalibrationFrequency.EVERY_MONTH, 29, 6),
        (CalibrationFrequency.EVERY_MONTH, 1, -1),
        (CalibrationFrequency.EVERY_MONTH, 1, 24),
    ],
)
def test_a_schedule_refuses_a_day_or_an_hour_outside_its_range(
    frequency: CalibrationFrequency, day: int, hour: int
) -> None:
    with pytest.raises(ValueError, match="runs from"):
        Schedule(frequency, day, hour)


@pytest.mark.parametrize(
    ("frequency", "day", "hour"),
    [
        (CalibrationFrequency.EVERY_WEEK, 1, 0),
        (CalibrationFrequency.EVERY_WEEK, 7, 23),
        (CalibrationFrequency.EVERY_MONTH, 28, 12),
    ],
)
def test_a_schedule_keeps_the_first_and_last_day_and_hour(
    frequency: CalibrationFrequency, day: int, hour: int
) -> None:
    assert Schedule(frequency, day, hour).day == day


@pytest.mark.parametrize(
    ("asked", "stored"),
    [
        (ScheduleFrequency.EVERY_WEEK, CalibrationFrequency.EVERY_WEEK),
        (ScheduleFrequency.EVERY_MONTH, CalibrationFrequency.EVERY_MONTH),
    ],
)
def test_a_schedule_turns_the_clock_on_at_the_whole_hour(
    asked: ScheduleFrequency, stored: CalibrationFrequency
) -> None:
    revised = _settings().change_calibration_schedule(
        CalibrationSchedule(frequency=asked, day=1, hour=dt.time(6))
    )
    assert revised.calibration_schedule == Schedule(stored, 1, 6)
    assert revised.calibration_clock_on
    off = revised.change_calibration_schedule(None)
    assert (off.calibration_schedule, off.calibration_clock_on) == (None, False)


@pytest.mark.parametrize(
    "schedule",
    [
        CalibrationSchedule(frequency=ScheduleFrequency.NEVER, day=None, hour=None),
        CalibrationSchedule(frequency=ScheduleFrequency.EVERY_MONTH, day=None, hour=dt.time(6)),
        CalibrationSchedule(frequency=ScheduleFrequency.EVERY_MONTH, day=3, hour=None),
        CalibrationSchedule(frequency=ScheduleFrequency.EVERY_WEEK, day=1, hour=dt.time(6, 30)),
    ],
)
def test_a_schedule_without_its_day_its_whole_hour_or_a_frequency_is_refused(
    schedule: CalibrationSchedule,
) -> None:
    with pytest.raises(ValueError, match=r"never|needs its day|on the hour"):
        _settings().change_calibration_schedule(schedule)


def test_the_check_waits_for_at_least_one_final_sequence_and_checks_one() -> None:
    assert ExpertsCheckChoice(frozenset(), final_needed=1, experts=None).final_needed == 1
    with pytest.raises(ValueError, match="at least 1 Final"):
        ExpertsCheckChoice(frozenset(), final_needed=0, experts=None)
    setting = ExpertsCheckSetting(
        triggers=frozenset(), final_sequences_needed=1, experts=frozenset(), sequences=0
    )
    with pytest.raises(ValueError, match="sequences, and they start at 1"):
        _settings().change_experts_check(setting, SETTINGS)


@given(
    st.frozensets(st.sampled_from(ExpertsCheckTrigger)),
    st.integers(min_value=1, max_value=10_000),
    st.none() | _PEOPLE,
    st.none() | st.just(SETTINGS),
)
def test_a_choice_reads_back_what_its_record_writes(
    when: frozenset[ExpertsCheckTrigger],
    needed: int,
    experts: frozenset[PersonId] | None,
    set_at: dt.datetime | None,
) -> None:
    choice = ExpertsCheckChoice(when, final_needed=needed, experts=experts, set_at=set_at)
    assert ExpertsCheckChoice.from_body(choice.body()) == choice
