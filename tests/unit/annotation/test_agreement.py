"""Krippendorff's alpha, its interval and its mark, as UC-09 gives them (D-350, D-366, D-795)."""

import itertools
import math
import uuid
from collections import Counter
from collections.abc import Callable, Hashable, Mapping, Sequence
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation import agreement
from pacha.annotation.agreement import (
    RESAMPLES,
    Pair,
    Unit,
    alpha_of,
    chance_below_lines,
    coincidences,
    figure_of,
    interval_of,
    mark_of,
    raw_agreement_of,
    resampled_alphas,
    seed_of,
    sequences_needed,
)
from pacha.shared_kernel.enumerations import AgreementMark, LevelOfMeasurement, NoAlphaReason
from pacha.shared_kernel.identifiers import SequenceId

NOMINAL, ORDINAL, RATIO = (
    LevelOfMeasurement.NOMINAL,
    LevelOfMeasurement.ORDINAL,
    LevelOfMeasurement.RATIO,
)


def a_unit(name: str, values: tuple[Hashable, ...]) -> Unit:
    """Make a unit in the sequence that the name stands for, the same one for the same name."""
    return Unit(SequenceId(uuid.uuid5(uuid.NAMESPACE_OID, name)), values)


def pooled(units: Sequence[Unit]) -> dict[tuple[Hashable, Hashable], float]:
    """Add the coincidences of every sequence into one matrix."""
    total: Counter[tuple[Hashable, Hashable]] = Counter()
    for matrix in coincidences(units).values():
        total.update(matrix)
    return dict(total)


def reference_alpha(units: Sequence[Unit], distance: Callable[[Any, Any], float]) -> float | None:
    """Compute alpha from its definition on pairs, with no coincidence matrix.

    The observed disagreement averages the distance of the pairs inside a unit, each unit weighing
    by its answers; the expected one averages the distance of every pair of pooled values.
    """
    pairable = [unit.values for unit in units if len(unit.values) > 1]
    values = [value for unit in pairable for value in unit]
    count = len(values)
    if count < 2:
        return None
    observed = (
        sum(
            sum(distance(a, b) for a, b in itertools.permutations(unit, 2)) / (len(unit) - 1)
            for unit in pairable
        )
        / count
    )
    expected = sum(distance(a, b) for a, b in itertools.permutations(values, 2)) / (
        count * (count - 1)
    )
    return None if expected == 0 else 1 - observed / expected


def test_two_coders_who_split_on_two_units_of_twenty_two_have_the_hand_computed_alpha() -> None:
    """Ten units of 0 and ten of 1 agree, and two split: alpha is 1 - (4/44) / (968/1892)."""
    units = [
        a_unit(str(i), (a, b))
        for i, (a, b) in enumerate([(0, 0)] * 10 + [(1, 1)] * 10 + [(0, 1)] * 2)
    ]
    alpha = alpha_of(pooled(units), NOMINAL)
    assert alpha == pytest.approx(1 - (4 / 44) / (2 * 22 * 22 / (44 * 43)))
    assert raw_agreement_of(pooled(units)) == pytest.approx(40 / 44)


def test_a_unit_of_three_answers_weighs_each_pair_by_a_half() -> None:
    """Three answers make six ordered pairs of weight 1/2, and a lone answer makes none."""
    matrix = coincidences([a_unit("s", ("a", "a", "b")), a_unit("t", ("a",))])
    assert set(matrix) == {a_unit("s", ()).sequence}
    assert matrix[a_unit("s", ()).sequence][("a", "a")] == 1.0
    assert matrix[a_unit("s", ()).sequence][("a", "b")] == 1.0
    assert sum(matrix[a_unit("s", ()).sequence].values()) == 3.0 * 2 / 2


def test_agreement_on_half_the_pairs_gives_the_hand_computed_alpha_and_one_value_gives_none() -> (
    None
):
    """Units aa, bb, ab and ab give 1 - (4/8) / (32/56) = 0.125; a single value has no alpha."""
    assert alpha_of({}, NOMINAL) is None
    assert alpha_of(pooled([a_unit(str(i), ("a", "a")) for i in range(5)]), NOMINAL) is None
    half = pooled(
        [
            a_unit("1", ("a", "a")),
            a_unit("2", ("b", "b")),
            a_unit("3", ("a", "b")),
            a_unit("4", ("a", "b")),
        ]
    )
    assert alpha_of(half, NOMINAL) == pytest.approx(0.125)


def test_a_cub_taken_for_an_adult_weighs_more_than_a_juvenile_taken_for_an_adult() -> None:
    """Ordinal alpha is lower when the errors lie two places apart than one place apart (D-793)."""
    near = [a_unit("1", (0, 0)), a_unit("2", (1, 1)), a_unit("3", (2, 2)), a_unit("4", (1, 2))]
    far = [a_unit("1", (0, 0)), a_unit("2", (1, 1)), a_unit("3", (2, 2)), a_unit("4", (0, 2))]
    close, distant = alpha_of(pooled(near), ORDINAL), alpha_of(pooled(far), ORDINAL)
    assert close is not None
    assert distant is not None
    assert close > distant
    # A nominal reading cannot tell the two errors apart.
    assert alpha_of(pooled(near), NOMINAL) == pytest.approx(alpha_of(pooled(far), NOMINAL))


def test_the_ordinal_alpha_of_a_small_matrix_equals_the_one_worked_out_by_hand() -> None:
    """Five units over three ordered values give 0.7 by Krippendorff's ordinal distance (D-793).

    The units pair (0,0), (1,1), (2,2), (0,1) and (1,2), so the values occur 3, 4 and 3 times of 10.
    The squared distance of two values is the share of the values from one to the other, with each
    end counted by half: 3.5 squared for the neighbours and 7 squared for the ends. The observed
    disagreement is 4 times 12.25 over 10 = 4.9, the expected one is 1470 over 90, so alpha is
    1 - 4.9 / 16.333 = 0.7.
    """
    units = [
        a_unit("1", (0, 0)),
        a_unit("2", (1, 1)),
        a_unit("3", (2, 2)),
        a_unit("4", (0, 1)),
        a_unit("5", (1, 2)),
    ]
    assert alpha_of(pooled(units), ORDINAL) == pytest.approx(0.7)


def test_the_ratio_distance_makes_a_miss_of_one_on_two_weigh_more_than_on_four() -> None:
    """The difference over the sum: 1 against 2 is further apart than 4 against 5."""
    units = [
        a_unit("1", (1.0, 2.0)),
        a_unit("2", (4.0, 5.0)),
        a_unit("3", (1.0, 1.0)),
        a_unit("4", (2.0, 2.0)),
        a_unit("5", (4.0, 4.0)),
        a_unit("6", (5.0, 5.0)),
    ]
    nominal = alpha_of(pooled(units), NOMINAL)
    ratio = alpha_of(pooled(units), RATIO)
    assert nominal is not None
    assert ratio is not None
    assert ratio > nominal


@st.composite
def unit_sets(draw: st.DrawFn, values: st.SearchStrategy[Hashable]) -> list[Unit]:
    """Draw units of two to three answers over a few values."""
    answers = draw(st.lists(st.lists(values, min_size=2, max_size=3), min_size=2, max_size=8))
    return [a_unit(str(place), tuple(each)) for place, each in enumerate(answers)]


@given(unit_sets(st.sampled_from(["a", "b", "c"])))
def test_the_matrix_alpha_equals_the_alpha_that_pairs_define_for_nominal_values(
    units: list[Unit],
) -> None:
    """The coincidence matrix is a bookkeeping device: it gives the alpha of the pairs."""
    expected = reference_alpha(units, lambda a, b: float(a != b))
    found = alpha_of(pooled(units), NOMINAL)
    assert (expected is None) is (found is None)
    if expected is not None and found is not None:
        assert found == pytest.approx(expected)


@given(unit_sets(st.sampled_from([1.0, 2.0, 5.0, 9.0])))
def test_the_matrix_alpha_equals_the_alpha_that_pairs_define_for_ratio_values(
    units: list[Unit],
) -> None:
    """The ratio distance is the square of the difference over the sum."""
    expected = reference_alpha(units, lambda a, b: ((a - b) / (a + b)) ** 2)
    found = alpha_of(pooled(units), RATIO)
    assert (expected is None) is (found is None)
    if expected is not None and found is not None:
        assert found == pytest.approx(expected)


@given(unit_sets(st.sampled_from([0, 1, 2, 3])))
def test_the_ordinal_alpha_does_not_change_when_the_people_or_the_units_change_places(
    units: list[Unit],
) -> None:
    """Renaming the sequences, reordering the units and the answers inside them change nothing."""
    shuffled = [
        a_unit(f"other-{unit.sequence}", tuple(reversed(unit.values))) for unit in reversed(units)
    ]
    first, second = alpha_of(pooled(units), ORDINAL), alpha_of(pooled(shuffled), ORDINAL)
    assert (first is None) is (second is None)
    if first is not None and second is not None:
        assert math.isclose(first, second, abs_tol=1e-9)


def test_the_draw_of_an_interval_depends_on_the_field_and_on_the_sequences_of_the_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The seed comes from the field and the sequences, so another scope draws another set."""
    seeds: list[int] = []
    real = agreement.resampled_alphas

    def spy(
        by_sequence: Mapping[SequenceId, Mapping[Pair, float]], level: LevelOfMeasurement, seed: int
    ) -> list[float]:
        seeds.append(seed)
        return real(by_sequence, level, seed)

    monkeypatch.setattr(agreement, "resampled_alphas", spy)
    units = varied_units(120)
    elsewhere = [a_unit(f"other {unit.sequence}", unit.values) for unit in units]
    figure_of(units, NOMINAL, seed_name="field", smallest_share=0.3)
    figure_of(elsewhere, NOMINAL, seed_name="field", smallest_share=0.3)
    figure_of(units, NOMINAL, seed_name="another field", smallest_share=0.3)
    assert len(set(seeds)) == 3


@pytest.mark.parametrize(
    ("low", "mark"),
    [
        (0.800, AgreementMark.CAN_BE_TRUSTED),
        (0.7999, AgreementMark.TENTATIVE_CONCLUSIONS),
        (0.667, AgreementMark.TENTATIVE_CONCLUSIONS),
        (0.6669, AgreementMark.NOT_ENOUGH),
        (-0.2, AgreementMark.NOT_ENOUGH),
    ],
)
def test_a_mark_reads_the_lower_end_of_the_interval_at_the_lines_of_krippendorff(
    low: float, mark: AgreementMark
) -> None:
    """The line itself earns the mark, and the number just below it does not (D-795)."""
    assert mark_of(low) is mark


def test_the_guidance_asks_for_more_sequences_the_rarer_the_value() -> None:
    """A value seen in 4 of 412 sequences asks for more than the 412 of the scope (UC-09 main)."""
    assert sequences_needed(4 / 412, 2) > 412
    assert sequences_needed(0.2, 2) < 412
    assert sequences_needed(0.0, 2) == math.inf
    assert sequences_needed(0.1, 5) < sequences_needed(0.1, 2)


def test_the_guidance_gives_the_number_that_its_formula_works_out_by_hand() -> None:
    """A least share of 0.25 over two observers asks for 35.72 sequences, over three for 23.81.

    The formula is z^2 (1 + a)(3 - a) / (4 m (1 - a) p (1 - p)), with z = 1.645 and a = 0.800
    (D-795). Its top is 2.706025 * 1.8 * 2.2 = 10.7159. Its bottom is 4 * 2 * 0.2 * 0.1875 = 0.3
    for two observers and 0.45 for three. A lone observer asks as much as two, and a share and its
    complement ask the same.
    """
    assert sequences_needed(0.25, 2) == pytest.approx(35.7195, abs=1e-3)
    assert sequences_needed(0.25, 3) == pytest.approx(23.8130, abs=1e-3)
    assert sequences_needed(0.25, 1) == sequences_needed(0.25, 2)
    assert sequences_needed(0.75, 2) == pytest.approx(sequences_needed(0.25, 2))
    assert sequences_needed(1.0, 2) == math.inf


def test_the_most_observers_of_a_sequence_set_the_sample_that_an_interval_needs() -> None:
    """Thirty sequences are enough for three observers and too few for two, so one with three wins.

    A least share of 0.25 asks for 23.81 sequences from three observers and 35.72 from two, and
    one of the thirty sequences has three answers.
    """
    units = [*varied_units(29), a_unit("three", ("a", "a", "b"))]
    figure = figure_of(units, NOMINAL, seed_name="field", smallest_share=0.25)
    assert figure.several == 30
    assert figure.low is not None
    two_only = figure_of(varied_units(30), NOMINAL, seed_name="field", smallest_share=0.25)
    assert two_only.low is None


def test_a_matrix_of_one_answer_has_no_alpha_and_a_hundred_alphas_give_an_interval() -> None:
    """A matrix whose weights sum to 1 pairs no answer, so it has no alpha (D-795)."""
    assert alpha_of({("a", "b"): 0.5, ("b", "a"): 0.5}, NOMINAL) is None
    assert raw_agreement_of({}) == 0.0
    assert interval_of([0.5] * 100) == (0.5, 0.5)


def test_an_interval_needs_enough_defined_resamples_and_reads_the_quantiles() -> None:
    """With fewer than a hundred alphas there is no interval; otherwise the 2.5th and 97.5th."""
    assert interval_of([0.5] * 99) is None
    alphas = [n / 1000 for n in range(1001)]
    assert interval_of(alphas) == (0.025, 0.975)


def varied_units(count: int) -> list[Unit]:
    """Make units that two coders mostly agree on over several values."""
    return [
        a_unit(
            str(place),
            ("abc"[place % 3], "abc"[place % 3] if place % 7 else "abc"[(place + 1) % 3]),
        )
        for place in range(count)
    ]


def test_a_rerun_gives_the_same_interval_and_a_larger_sample_gives_one() -> None:
    """The picks are seeded by what they measure, so a run repeats; a rare value waits for more."""
    units = varied_units(120)
    first = figure_of(units, NOMINAL, seed_name="field", smallest_share=0.3)
    again = figure_of(units, NOMINAL, seed_name="field", smallest_share=0.3)
    assert first == again
    assert first.low is not None
    assert first.high is not None
    assert first.low <= (first.alpha or 0) <= first.high
    assert first.mark is mark_of(first.low)
    assert [line.line for line in first.chance_below] == [0.8, 0.667]
    rare = figure_of(units, NOMINAL, seed_name="field", smallest_share=0.001)
    assert rare.alpha == first.alpha
    assert (rare.low, rare.high, rare.mark, rare.chance_below) == (None, None, None, ())
    other = figure_of(units, NOMINAL, seed_name="another field", smallest_share=0.3)
    assert other.alpha == first.alpha


def test_the_resamples_are_a_thousand_picks_of_whole_sequences() -> None:
    """Each pick has as many sequences as the scope, and the alphas come back sorted."""
    units = varied_units(30)
    picked = resampled_alphas(coincidences(units), NOMINAL, seed_of("x"))
    assert RESAMPLES == 1000
    assert 0 < len(picked) <= RESAMPLES
    assert picked == sorted(picked)
    assert seed_of("a", "b") != seed_of("b", "a")


def test_a_field_with_no_pair_or_one_value_has_a_reason_for_having_no_alpha() -> None:
    """The reason says why: nobody paired, or every answer gives one value (UC-09 V2)."""
    nobody = figure_of([a_unit("1", ("a",))], NOMINAL, seed_name="f", smallest_share=0.5)
    assert nobody.reason is NoAlphaReason.NO_SEQUENCE_WITH_TWO_PEOPLE
    assert (nobody.several, nobody.single) == (0, 1)
    same = figure_of(
        [a_unit("1", ("a", "a")), a_unit("2", ("a", "a"))],
        NOMINAL,
        seed_name="f",
        smallest_share=0.5,
    )
    assert same.reason is NoAlphaReason.EVERY_ANSWER_GIVES_SAME_VALUE
    assert same.alpha is None
    assert same.raw_agreement == 1.0


def test_a_line_is_below_no_resample_that_equals_it() -> None:
    """The chance of falling below a line counts the sets under it, and the line itself passes."""
    chances = {each.line: each.chance_below for each in chance_below_lines([0.5, 0.8, 0.9, 0.667])}
    assert chances == {0.8: 0.5, 0.667: 0.25}
    assert not chance_below_lines([])
