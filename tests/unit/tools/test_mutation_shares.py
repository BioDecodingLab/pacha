"""Tests of the split of the mutation step's tests into shares (D-1119)."""

import pytest

from tools.mutation_shares import SHARES_PER_WORKER, split_into_shares


@pytest.mark.parametrize(
    ("tests", "shares"),
    [
        pytest.param(1, 1, id="one test"),
        pytest.param(2 * SHARES_PER_WORKER - 1, 2 * SHARES_PER_WORKER - 1, id="one test a share"),
        pytest.param(2 * SHARES_PER_WORKER + 1, 2 * SHARES_PER_WORKER, id="more tests than shares"),
    ],
)
def test_each_test_lies_in_exactly_one_share_and_no_share_is_empty(tests: int, shares: int) -> None:
    # pytest reads an empty list of tests as the whole selection, so an empty share would make
    # one worker run every test.
    names = {f"tests/test_rule.py::test_{number}" for number in range(tests)}

    split = split_into_shares(names, workers=2)

    assert len(split) == shares
    assert all(split)
    assert sorted(name for share in split for name in share) == sorted(names)


def test_a_worker_that_ends_early_finds_another_share() -> None:
    # One scenario lasts minutes and most tests a tenth of a second. With one share per worker,
    # the other workers would wait for the slowest share.
    names = {f"tests/test_rule.py::test_{number}" for number in range(100)}

    assert len(split_into_shares(names, workers=2)) >= 4 * 2


def test_neighbours_in_name_go_to_different_shares() -> None:
    # Neighbours often last as long as each other. With the times of 24 December 2026, blocks of
    # neighbours would hold the timing for 1,402 s, against 430 s with these shares.
    names = [f"tests/test_rule.py::test_{number:02}" for number in range(2 * SHARES_PER_WORKER)]

    split = split_into_shares(names, workers=1)

    assert split[0] == [names[0], names[SHARES_PER_WORKER]]


def test_a_parametrized_test_goes_to_one_share_under_the_name_that_runs_every_case() -> None:
    # pytest finds none of the cases that Schemathesis generates by the case's own name, and one
    # unknown name stops the run of the whole share.
    cases = {f"tests/test_api.py::test_every_address[POST /{number}]" for number in range(5)}

    split = split_into_shares(cases | {"tests/test_rule.py::test_rule"}, workers=2)

    assert split == [["tests/test_api.py::test_every_address"], ["tests/test_rule.py::test_rule"]]


@pytest.mark.parametrize(("tests", "workers"), [(set[str](), 2), ({"tests/test_rule.py::test"}, 0)])
def test_a_split_without_a_test_or_a_worker_is_refused(tests: set[str], workers: int) -> None:
    with pytest.raises(ValueError, match=f"cannot split {len(tests)} tests among {workers}"):
        split_into_shares(tests, workers)
