"""The draw of the random check and each reason for which a field enters the review queue.

The draw hashes three texts that every computer holds (D-1085, D-1092, D-1095), and the queue's
reasons follow the cases of the consensus rule along the arrival order (D-246, D-721, D-944).
"""

import datetime as dt
import random
import uuid
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.consensus.draw import DRAW_SCALE, draw, draw_text, notary_form
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.history import FieldHistory, Spell
from pacha.annotation.consensus.judgement import FieldJudgement, judge
from pacha.annotation.consensus.restricted import by_agreement
from pacha.annotation.consensus.review_queue import (
    DrawnField,
    Draws,
    DrawShares,
    QueueEntry,
    SequenceDraw,
    drawn_entries,
    entry_identifier,
    field_entries,
)
from pacha.annotation.consensus.rule import FieldShape, Points, Rule
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.domain import ConsensusRule
from pacha.shared_kernel.enumerations import FieldKind, FieldState, ReviewReason, Role
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    OrganisationId,
    PersonId,
    RecordId,
    RuleVersionNumber,
    SequenceId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.support.votes import START, vote

PUBLISHED_SEQUENCE: Final = SequenceId(uuid.UUID("0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57"))
PUBLISHED_STAMP: Final = dt.datetime(2026, 5, 4, 14, 5, 9, tzinfo=dt.UTC)
EXAMPLE_SEQUENCE: Final = SequenceId(uuid.UUID("0b5e7f0c-6a51-4a7e-9d43-1c2f9e8b7a60"))
EXAMPLE_STAMP: Final = dt.datetime(2026, 11, 16, 14, 5, 9, 123456, tzinfo=dt.UTC)
RULE: Final = Rule.of(DEFAULT_RULE)
TAPIR: Final = FieldValueId(uuid.UUID(int=301))
DEER: Final = FieldValueId(uuid.UUID(int=303))
GOAT: Final = FieldValueId(uuid.UUID(int=304))
BLANK: Final = FieldValueId(uuid.UUID(int=401))
ANIMAL: Final = FieldValueId(uuid.UUID(int=402))
SPECIES: Final = FieldShape(
    FieldKind.SPECIES, several_values=False, sensitive_values=frozenset({TAPIR})
)
OBSERVATION_TYPE: Final = FieldShape(
    FieldKind.LIST_OF_VALUES, several_values=False, blank_value=BLANK, animal_value=ANIMAL
)
EXPERT: Final = 900
AUTHOR: Final = 901
SPECIALIST: Final = 901
ON_HAND: Final = ExpertsOnHand(frozenset({PersonId(uuid.UUID(int=EXPERT))}), frozenset())
NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())
FIELD: Final = FieldOfASequenceId(uuid.UUID(int=71))
OTHER_FIELD: Final = FieldOfASequenceId(uuid.UUID(int=72))
DEFAULT_SHARES: Final = DrawShares(version=1, random_check=0.10, blank_audit=0.10)


def _key(minute: int, record: int = 1) -> ArrivalKey:
    return ArrivalKey(START + dt.timedelta(minutes=minute), RecordId(uuid.UUID(int=record)))


def _judgement(state: FieldState, history: FieldHistory) -> FieldJudgement:
    return FieldJudgement(state, None, None, Points(0), 0, frozenset(), history=history)


# The draw (D-1085, D-1092, D-1095).


def test_the_published_example_of_adr_0040_hashes_to_its_published_value() -> None:
    text = draw_text(PUBLISHED_SEQUENCE, 3, PUBLISHED_STAMP)

    value = draw(PUBLISHED_SEQUENCE, 3, PUBLISHED_STAMP)

    assert text == "0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57|3|2026-05-04T14:05:09Z"
    # The first 8 bytes of the SHA-256 are 0x404d88fd879e1b5b: out of 10%, inside 30%.
    assert value == 0x404D88FD879E1B5B / DRAW_SCALE
    assert round(value, 4) == 0.2512


def test_a_stamp_with_a_fraction_of_a_second_hashes_to_its_fixed_value() -> None:
    text = draw_text(EXAMPLE_SEQUENCE, 1, EXAMPLE_STAMP)

    value = draw(EXAMPLE_SEQUENCE, 1, EXAMPLE_STAMP)

    assert text == "0b5e7f0c-6a51-4a7e-9d43-1c2f9e8b7a60|1|2026-11-16T14:05:09.123456Z"
    # The first 8 bytes are 0x00820b1c3c7bce46, below 0.10 of 2^64.
    assert value == 0x00820B1C3C7BCE46 / DRAW_SCALE


def test_the_version_in_force_changes_the_draw_of_the_same_sequence() -> None:
    # Version 4 gives 0x8d69894c43ee25bb, about 0.5524, in place of version 3's 0.2512.
    value = draw(PUBLISHED_SEQUENCE, 4, PUBLISHED_STAMP)

    assert value == 0x8D69894C43EE25BB / DRAW_SCALE


@pytest.mark.parametrize(
    ("microsecond", "written"),
    [
        (0, "2026-05-04T14:05:09Z"),
        (120_000, "2026-05-04T14:05:09.12Z"),
        (123_456, "2026-05-04T14:05:09.123456Z"),
        (1, "2026-05-04T14:05:09.000001Z"),
    ],
)
def test_the_stamp_keeps_the_notary_token_s_precision(microsecond: int, written: str) -> None:
    # RFC 3161 drops a fraction's trailing zeros, and a zero fraction whole (D-1092).
    stamp = PUBLISHED_STAMP.replace(microsecond=microsecond)

    assert notary_form(stamp) == written


def test_a_year_before_1000_keeps_its_four_digits() -> None:
    assert notary_form(dt.datetime(999, 1, 2, 3, 4, 5, tzinfo=dt.UTC)) == "0999-01-02T03:04:05Z"


def test_a_stamp_in_another_zone_draws_as_its_instant_in_utc() -> None:
    quito = EXAMPLE_STAMP.astimezone(dt.timezone(dt.timedelta(hours=-5)))

    assert draw_text(EXAMPLE_SEQUENCE, 1, quito) == draw_text(EXAMPLE_SEQUENCE, 1, EXAMPLE_STAMP)


def test_a_stamp_without_its_time_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="time zone"):
        draw(EXAMPLE_SEQUENCE, 1, EXAMPLE_STAMP.replace(tzinfo=None))


def test_the_domain_rule_draws_with_its_own_version() -> None:
    rule = ConsensusRule(
        id=RecordId(uuid.UUID(int=8)),
        number=RuleVersionNumber(1),
        organisation=OrganisationId(uuid.UUID(int=3)),
        signed_by=PersonId(uuid.UUID(int=1)),
        signed_at=EXAMPLE_STAMP,
        values=DEFAULT_RULE,
    )

    assert rule.draw(EXAMPLE_SEQUENCE, EXAMPLE_STAMP) == draw(EXAMPLE_SEQUENCE, 1, EXAMPLE_STAMP)


@settings(max_examples=10, deadline=None)
@given(
    share=st.floats(min_value=0.01, max_value=0.50),
    seed=st.integers(min_value=0, max_value=2**32 - 1),
    version=st.integers(min_value=1, max_value=1_000),
)
def test_the_drawn_share_nears_the_rule_s_share(share: float, seed: int, version: int) -> None:
    # Over 20,000 sequences the drawn share's standard error is at most 0.0036, so a gap of
    # 0.025 is seven errors wide and no seed fails by chance (D-721).
    invented = random.Random(seed)  # noqa: S311  # It invents identifiers and guards no secret.
    sequences = [SequenceId(uuid.UUID(int=invented.getrandbits(128))) for _ in range(20_000)]

    drawn = sum(draw(sequence, version, EXAMPLE_STAMP) < share for sequence in sequences)

    assert abs(drawn / len(sequences) - share) < 0.025


@given(
    sequence=st.uuids(),
    version=st.integers(min_value=1, max_value=10_000),
    stamp=st.datetimes(timezones=st.just(dt.UTC)),
)
def test_every_draw_lies_from_zero_up_to_one(
    sequence: uuid.UUID, version: int, stamp: dt.datetime
) -> None:
    assert 0.0 <= draw(SequenceId(sequence), version, stamp) < 1.0


# The entries that a field's own answers give (D-246, D-944, D-731).


@pytest.mark.parametrize("state", [FieldState.OPEN, FieldState.FINAL])
@pytest.mark.parametrize("holds", [True, False])
def test_a_flag_spell_gives_the_flag_entry_from_its_start(
    state: FieldState, *, holds: bool
) -> None:
    # The judge decides whether a Final field still waits, so the entry follows the spell alone.
    history = FieldHistory(flag=Spell(_key(3), holds=holds))

    entries = field_entries(_judgement(state, history))

    assert entries == (QueueEntry(ReviewReason.FLAG, _key(3).stamp, _key(3).record, waiting=holds),)


def test_a_sensitive_spell_gives_the_sensitive_species_entry() -> None:
    history = FieldHistory(sensitive=Spell(_key(5), holds=True))

    entries = field_entries(_judgement(FieldState.OPEN, history))

    sensitive = QueueEntry(
        ReviewReason.SENSITIVE_SPECIES, _key(5).stamp, _key(5).record, waiting=True
    )
    assert entries == (sensitive,)


def test_a_field_without_spells_has_no_entry_of_its_own() -> None:
    assert not field_entries(_judgement(FieldState.FINAL, FieldHistory(final_since=_key(2))))


# The entries of the draw (D-721, D-277, D-1085).


def _value_of_example() -> float:
    return draw(EXAMPLE_SEQUENCE, 1, EXAMPLE_STAMP)


def _around_example(minutes: int, record: int) -> ArrivalKey:
    return ArrivalKey(
        EXAMPLE_STAMP + dt.timedelta(minutes=minutes), RecordId(uuid.UUID(int=record))
    )


LAST: Final = _around_example(0, record=9)
EARLIER: Final = _around_example(-60, record=8)
FIRST: Final = _around_example(-120, record=7)
LATER: Final = _around_example(1, record=10)
DRAWN: Final = (ReviewReason.RANDOM_CHECK,)


def _drawn(
    now: SequenceDraw | None, *fields: DrawnField
) -> dict[FieldOfASequenceId, tuple[object, ...]]:
    found = drawn_entries(EXAMPLE_SEQUENCE, fields, now)
    return {
        field: tuple(
            (entry.reason, entry.entered_queue_at, entry.entered_queue_record, entry.waiting)
            for entry in entries
        )
        for field, entries in found.items()
    }


def _final(
    field: FieldOfASequenceId,
    since: ArrivalKey | None = EARLIER,
    *,
    blank: bool = False,
    checked: ArrivalKey | None = None,
    earlier: ArrivalKey | None = None,
) -> DrawnField:
    held = {} if earlier is None else dict.fromkeys(DRAWN, Draws(first=earlier, latest=earlier))
    return DrawnField(field, since, blank=blank, checked=checked, earlier=held)


def _entry(arrival: ArrivalKey, *, waiting: bool) -> tuple[object, ...]:
    return ((ReviewReason.RANDOM_CHECK, arrival.stamp, arrival.record, waiting),)


def _now(shares: DrawShares = DEFAULT_SHARES) -> SequenceDraw:
    return SequenceDraw(LAST, shares)


def test_a_sequence_below_the_share_sends_every_final_field_to_the_random_check() -> None:
    drawn = _drawn(_now(), _final(FIELD), _final(OTHER_FIELD, LAST))

    assert drawn == {FIELD: _entry(LAST, waiting=True), OTHER_FIELD: _entry(LAST, waiting=True)}


@pytest.mark.parametrize("above", [0.0, 1e-12])
def test_a_sequence_at_or_above_the_share_stays_out(above: float) -> None:
    shares = DrawShares(1, random_check=_value_of_example() - above, blank_audit=0.0)

    assert _drawn(_now(shares), _final(FIELD, blank=True)) == {}


def test_a_final_blank_below_the_blank_share_enters_the_blank_sweep() -> None:
    shares = DrawShares(1, random_check=0.0, blank_audit=0.10)

    drawn = _drawn(_now(shares), _final(FIELD, blank=True), _final(OTHER_FIELD))

    blank = (ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT, LAST.stamp, LAST.record, True)
    assert drawn == {FIELD: (blank,)}


def test_an_expert_s_answer_after_the_draw_ends_the_wait() -> None:
    drawn = _drawn(_now(), _final(FIELD, blank=True, checked=LATER))

    assert drawn == {
        FIELD: (
            (ReviewReason.RANDOM_CHECK, LAST.stamp, LAST.record, False),
            (ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT, LAST.stamp, LAST.record, False),
        )
    }


def test_an_expert_s_answer_that_made_the_sequence_final_leaves_the_field_waiting() -> None:
    # Only an answer after the draw's record checks the field (D-731, D-1091).
    drawn = _drawn(_now(), _final(FIELD, LAST, checked=LAST))

    assert drawn == {FIELD: _entry(LAST, waiting=True)}


@pytest.mark.parametrize(
    ("final_record", "checked_record", "waiting"),
    [(8, 8, True), (10, 8, False), (8, 10, False)],
    ids=["both before the draw", "Final again after the draw", "checked after the draw"],
)
def test_the_record_orders_the_arrivals_that_share_the_stamp_of_the_draw(
    final_record: int, checked_record: int, *, waiting: bool
) -> None:
    # The records of one file share its stamp, and every computer orders them by record (D-1091).
    field = _final(
        FIELD,
        _around_example(0, final_record),
        checked=_around_example(0, checked_record),
        earlier=LAST,
    )

    assert _drawn(None, field) == {FIELD: _entry(LAST, waiting=waiting)}


def test_a_drawn_field_that_stays_final_keeps_waiting_while_another_field_leaves_final() -> None:
    # D-731 and D-935: the check asks the expert for every field that was Final at the draw,
    # the field whose record made the sequence Final included.
    fields = (_final(FIELD, LAST, earlier=LAST), _final(OTHER_FIELD, None, earlier=LAST))

    drawn = _drawn(None, *fields)

    assert drawn == {FIELD: _entry(LAST, waiting=True), OTHER_FIELD: _entry(LAST, waiting=False)}


def test_an_expert_s_answer_that_disputes_one_field_keeps_both_entries_without_a_wait() -> None:
    # She agrees on one field and disputes the other, which leaves Final (D-935).
    fields = (
        _final(FIELD, checked=LATER, earlier=LAST),
        _final(OTHER_FIELD, None, checked=LATER, earlier=LAST),
    )

    drawn = _drawn(None, *fields)

    assert drawn == {FIELD: _entry(LAST, waiting=False), OTHER_FIELD: _entry(LAST, waiting=False)}


def test_a_later_draw_gives_new_entries_only_to_fields_that_left_final_since_their_draw() -> None:
    # The first draw took both fields at EARLIER; the other field then left Final and came back
    # at LAST, so the draw at LAST takes the sequence again (D-1085).
    fields = (_final(FIELD, FIRST, earlier=EARLIER), _final(OTHER_FIELD, LAST, earlier=EARLIER))

    drawn = _drawn(_now(), *fields)

    assert drawn == {FIELD: _entry(EARLIER, waiting=True), OTHER_FIELD: _entry(LAST, waiting=True)}


def test_a_later_draw_keeps_the_arrival_of_the_first_one_beside_its_own() -> None:
    # The report judges the rule by what the first draw checked (UC-47 V2, D-740). The expert who
    # answered between two draws checked an earlier one, so the latest still waits (D-731).
    twice = {ReviewReason.RANDOM_CHECK: Draws(first=FIRST, latest=EARLIER)}
    field = DrawnField(FIELD, LAST, checked=EARLIER, earlier=twice)

    (entry,) = drawn_entries(EXAMPLE_SEQUENCE, [field], _now())[FIELD]

    assert (entry.first_drawn, entry.entered_queue_record) == (FIRST, LAST.record)
    assert entry.waiting


def test_a_third_draw_leaves_a_field_that_stayed_final_since_the_second_one() -> None:
    # The field came back to Final at the second draw and stayed Final, so that draw's entry
    # still waits for the expert (D-731, D-935).
    twice = {ReviewReason.RANDOM_CHECK: Draws(first=FIRST, latest=EARLIER)}
    field = DrawnField(FIELD, EARLIER, earlier=twice)

    (entry,) = drawn_entries(EXAMPLE_SEQUENCE, [field], _now())[FIELD]

    assert (entry.entered_queue_record, entry.waiting) == (EARLIER.record, True)


def test_a_later_draw_that_leaves_the_sequence_out_keeps_each_earlier_entry() -> None:
    shares = DrawShares(1, random_check=0.0, blank_audit=0.0)
    fields = (_final(FIELD, FIRST, earlier=EARLIER), _final(OTHER_FIELD, LAST, earlier=EARLIER))

    drawn = _drawn(_now(shares), *fields)

    assert drawn == {
        FIELD: _entry(EARLIER, waiting=True),
        OTHER_FIELD: _entry(EARLIER, waiting=False),
    }


def test_drawing_again_at_the_same_arrival_decides_its_entries_afresh() -> None:
    shares = DrawShares(1, random_check=0.0, blank_audit=0.0)

    assert _drawn(_now(shares), _final(FIELD, earlier=LAST)) == {}


@pytest.mark.parametrize(
    ("since", "share", "waiting"),
    [(EARLIER, 0.0, False), (FIRST, 1.0, True)],
    ids=["left-out-after-leaving-final", "taken-again-after-staying-final"],
)
def test_drawing_again_at_the_second_arrival_leaves_the_first_draw_in_place(
    since: ArrivalKey, share: float, *, waiting: bool
) -> None:
    # The removal of a track gave the second draw its arrival. A coordinator then discards an
    # answer, so the last Final arrival moves back, and the draw runs again at the removal with
    # another stamp to hash (D-1085). The first draw still took the field, so the entry goes back
    # to it, and waits only if the field has stayed Final since (D-731, D-740).
    twice = {ReviewReason.RANDOM_CHECK: Draws(first=FIRST, latest=LAST)}
    field = DrawnField(FIELD, since, earlier=twice)
    again = SequenceDraw(EARLIER, DrawShares(1, share, blank_audit=0.0), last_ended=LAST)

    (entry,) = drawn_entries(EXAMPLE_SEQUENCE, [field], again)[FIELD]

    assert (entry.first_drawn, entry.entered_queue_record) == (FIRST, FIRST.record)
    assert entry.waiting is waiting


def test_a_field_without_an_entry_and_out_of_a_draw_has_none() -> None:
    assert _drawn(None, _final(FIELD), _final(OTHER_FIELD, None)) == {}


def test_a_track_that_ends_last_enters_the_fields_at_its_removal() -> None:
    drawn = _drawn(SequenceDraw(LAST, DEFAULT_SHARES, LATER), _final(FIELD), _final(OTHER_FIELD))

    assert drawn == {FIELD: _entry(LATER, waiting=True), OTHER_FIELD: _entry(LATER, waiting=True)}


def test_a_track_that_ended_before_the_last_final_arrival_leaves_the_draw_there() -> None:
    drawn = _drawn(SequenceDraw(LAST, DEFAULT_SHARES, EARLIER), _final(FIELD, LAST))

    assert drawn == {FIELD: _entry(LAST, waiting=True)}


def test_an_expert_s_answer_before_the_track_ended_leaves_the_field_waiting() -> None:
    # She answered after the last Final arrival but before the removal, so no draw had taken
    # the sequence yet (D-731).
    between = _around_example(0, record=12)

    drawn = _drawn(SequenceDraw(LAST, DEFAULT_SHARES, LATER), _final(FIELD, checked=between))

    assert drawn == {FIELD: _entry(LATER, waiting=True)}


@pytest.mark.parametrize(("above", "taken"), [(1e-12, True), (0.0, False)])
def test_a_track_that_ends_last_leaves_the_draw_hashing_the_last_final_stamp(
    above: float, *, taken: bool
) -> None:
    shares = DrawShares(1, random_check=_value_of_example() + above, blank_audit=0.0)

    drawn = _drawn(SequenceDraw(LAST, shares, LATER), _final(FIELD))

    assert bool(drawn) is taken


def test_drawing_again_at_the_removal_s_arrival_decides_its_entries_afresh() -> None:
    shares = DrawShares(1, random_check=0.0, blank_audit=0.0)

    assert _drawn(SequenceDraw(LAST, shares, LATER), _final(FIELD, earlier=LATER)) == {}


def test_each_entry_has_the_same_identifier_on_every_computer() -> None:
    first = entry_identifier(FIELD, ReviewReason.RANDOM_CHECK)

    assert first == entry_identifier(FIELD, ReviewReason.RANDOM_CHECK)
    assert first != entry_identifier(FIELD, ReviewReason.FLAG)
    assert first != entry_identifier(OTHER_FIELD, ReviewReason.RANDOM_CHECK)


# The spells that the judge follows along the arrival order.


def test_a_flag_holds_the_field_for_an_expert_until_her_answer_arrives() -> None:
    flagged = vote(DEER, flagged=True, on_hand=ON_HAND)
    agreeing = [vote(DEER, on_hand=ON_HAND) for _ in range(3)]
    expert = vote(DEER, role=Role.EXPERT, author=EXPERT, on_hand=ON_HAND)

    waiting = judge([flagged, *agreeing], SPECIES, RULE)
    answered = judge([flagged, *agreeing, expert], SPECIES, RULE)

    assert waiting.history.flag == Spell(flagged.arrival, holds=True)
    assert answered.history.flag == Spell(flagged.arrival, holds=False)
    assert answered.state is FieldState.FINAL
    assert answered.history.final_since == expert.arrival


def test_a_flagged_field_stays_waiting_after_an_expert_answers_until_it_becomes_final() -> None:
    # UC-06 V5: a field leaves the queue when it becomes Final or when the answers that made it
    # doubtful are discarded, so one expert's agreement that leaves it Open ends no wait.
    flagged = vote(DEER, flagged=True, on_hand=ON_HAND)
    expert = vote(DEER, role=Role.EXPERT, author=EXPERT, on_hand=ON_HAND)
    annotator = vote(DEER, on_hand=ON_HAND)

    answered = judge([flagged, expert], SPECIES, RULE)
    final = judge([flagged, expert, annotator], SPECIES, RULE)

    assert answered.state is FieldState.OPEN
    assert answered.history.flag == Spell(flagged.arrival, holds=True)
    assert final.state is FieldState.FINAL
    assert final.history.flag == Spell(flagged.arrival, holds=False)


def test_a_flag_no_longer_waits_once_its_author_answers_again_without_a_doubt() -> None:
    # The flag stands only while it is her current answer, so her newer answer ends it (D-241).
    flagged = vote(DEER, flagged=True, author=AUTHOR, on_hand=ON_HAND)
    again = vote(DEER, author=AUTHOR, on_hand=ON_HAND)

    judged = judge([flagged, again], SPECIES, RULE)

    assert judged.state is FieldState.OPEN
    assert judged.history.flag == Spell(flagged.arrival, holds=False)


def test_a_waived_flag_holds_nothing_while_its_field_is_open() -> None:
    answers = [vote(DEER, flagged=True, on_hand=NOBODY), vote(DEER, on_hand=NOBODY)]

    judged = judge(answers, SPECIES, RULE)

    assert judged.state is FieldState.OPEN
    assert judged.history.flag is None


def test_a_field_made_final_under_the_flag_s_waiver_waits_for_the_first_expert() -> None:
    answers = [
        vote(DEER, flagged=True, on_hand=NOBODY),
        *(vote(DEER, on_hand=NOBODY) for _ in range(4)),
    ]
    # An annotator's answer after the first expert joined leaves the field Final and waiting.
    later = vote(DEER, on_hand=ON_HAND)
    expert = vote(DEER, role=Role.EXPERT, author=EXPERT, on_hand=ON_HAND)

    made = judge(answers, SPECIES, RULE)
    joined = judge([*answers, later], SPECIES, RULE)
    answered = judge([*answers, later, expert], SPECIES, RULE)

    # D-251 and D-273: the field stays Final in the queue until an expert answers it.
    final_at = answers[-1].arrival
    assert made.state is FieldState.FINAL
    assert made.final_under_waiver
    assert made.history.flag == Spell(final_at, holds=True)
    assert joined.state is FieldState.FINAL
    assert joined.history.flag == Spell(final_at, holds=True)
    assert answered.state is FieldState.FINAL
    assert answered.history.flag == Spell(final_at, holds=False)
    assert answered.history.sensitive is None


def test_a_sensitive_species_made_final_under_the_waiver_waits_for_an_expert_or_specialist() -> (
    None
):
    answers = [vote(TAPIR, on_hand=NOBODY) for _ in range(4)]
    joined = ExpertsOnHand(frozenset(), frozenset({PersonId(uuid.UUID(int=SPECIALIST))}))
    specialist = vote(TAPIR, role=Role.SPECIALIST, author=SPECIALIST, on_hand=joined)

    made = judge(answers, SPECIES, RULE)
    answered = judge([*answers, specialist], SPECIES, RULE)

    # UC-16 pre: «a sensitive species' species ... that became Final while the organisation had
    # no active expert» enters the queue, still Final.
    assert made.state is FieldState.FINAL
    assert made.history.sensitive == Spell(answers[-1].arrival, holds=True)
    assert made.history.flag is None
    assert answered.history.sensitive == Spell(answers[-1].arrival, holds=False)


def test_a_flagged_sensitive_species_made_final_under_the_waiver_waits_for_both_reasons() -> None:
    answers = [
        vote(TAPIR, flagged=True, on_hand=NOBODY),
        *(vote(TAPIR, on_hand=NOBODY) for _ in range(4)),
    ]

    history = judge(answers, SPECIES, RULE).history

    waiting = Spell(answers[-1].arrival, holds=True)
    assert (history.flag, history.sensitive) == (waiting, waiting)


def test_a_flag_on_a_disputed_blank_that_stays_final_calls_no_expert_of_its_own() -> None:
    blanks = [vote(BLANK, on_hand=ON_HAND) for _ in range(5)]
    disputing = vote(ANIMAL, on_hand=ON_HAND)
    flagged = vote(BLANK, flagged=True, on_hand=ON_HAND)

    judged = judge([*blanks, disputing, flagged], OBSERVATION_TYPE, RULE)

    # The disputed blank keeps the field Final for the blank sweep's expert (D-247), and a Final
    # field leaves the flag's wait (D-731).
    assert judged.state is FieldState.FINAL
    assert judged.disputed_blank
    assert judged.history.flag is None


def test_two_annotators_on_a_sensitive_species_send_it_to_the_experts() -> None:
    first, second = vote(TAPIR, on_hand=ON_HAND), vote(TAPIR, on_hand=ON_HAND)
    expert = vote(TAPIR, role=Role.EXPERT, author=EXPERT, on_hand=ON_HAND)

    alone = judge([first], SPECIES, RULE)
    sent = judge([first, second], SPECIES, RULE)
    settled = judge([first, second, expert], SPECIES, RULE)

    assert alone.history.sensitive is None
    assert sent.history.sensitive == Spell(second.arrival, holds=True)
    assert settled.state is FieldState.FINAL
    assert settled.history.sensitive == Spell(second.arrival, holds=False)


def test_an_expert_who_agrees_on_a_sensitive_species_ends_its_wait_while_the_field_stays_open() -> (
    None
):
    first, second = vote(TAPIR, on_hand=ON_HAND), vote(TAPIR, on_hand=ON_HAND)
    others = [vote(DEER, on_hand=ON_HAND) for _ in range(2)]
    expert = vote(TAPIR, role=Role.EXPERT, author=EXPERT, on_hand=ON_HAND)

    waiting = judge([first, second, *others], SPECIES, RULE)
    agreed = judge([first, second, *others, expert], SPECIES, RULE)

    # Annotators may finish the field beside her, so it waits for no further expert (D-741).
    assert waiting.history.sensitive == Spell(second.arrival, holds=True)
    assert agreed.state is FieldState.OPEN
    assert agreed.history.sensitive == Spell(second.arrival, holds=False)


def test_the_field_is_final_since_the_answer_that_last_made_it_final() -> None:
    made = [vote(DEER) for _ in range(3)]
    agreeing = vote(DEER)
    reopening = [vote(GOAT) for _ in range(4)]
    again = [vote(DEER) for _ in range(6)]

    first = judge([*made, agreeing], SPECIES, RULE)
    reopened = judge([*made, agreeing, *reopening], SPECIES, RULE)
    last = judge([*made, agreeing, *reopening, *again], SPECIES, RULE)

    # An agreeing answer keeps the arrival that made the field Final.
    assert first.history.final_since == made[-1].arrival
    assert reopened.history.final_since is None
    assert last.state is FieldState.FINAL
    assert last.history.final_since is not None
    assert last.history.final_since in {answer.arrival for answer in again}


def test_people_who_agree_on_a_restricted_blank_end_the_wait_of_its_dispute() -> None:
    answers = [vote(value) for value in (BLANK, ANIMAL, BLANK)]
    by_points = judge(answers, OBSERVATION_TYPE, RULE)

    by_people = by_agreement(by_points, answers, asked=2)

    spells = (by_points.history.disputed, by_people.history.disputed)
    assert [spell is not None and spell.holds for spell in spells] == [True, False]


def test_a_specialist_ends_the_wait_of_a_disputed_blank_as_an_expert_does() -> None:
    disputed = [vote(BLANK), vote(ANIMAL)]
    answered = [*disputed, vote(BLANK, role=Role.SPECIALIST)]

    spells = [
        judge(answers, OBSERVATION_TYPE, RULE).history.disputed for answers in (disputed, answered)
    ]

    # The blank sweep asks for one answer of an expert or a specialist (D-277, UC-16 V7).
    assert [spell is not None and spell.holds for spell in spells] == [True, False]
