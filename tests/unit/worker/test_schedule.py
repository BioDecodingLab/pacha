"""Tests of the learning rate's schedule and of the count of early stopping (D-822, D-923)."""

from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha_worker.schedule import (
    WARM_UP_EPOCHS,
    Progress,
    counts_toward_stopping,
    learning_rate,
)

_TOPS = st.floats(min_value=1e-6, max_value=1.0)
_LONG_RUNS = st.integers(min_value=WARM_UP_EPOCHS + 1, max_value=500)


def test_the_warm_up_climbs_in_thirds_as_the_decision_s_example_gives() -> None:
    rates = [learning_rate(epoch, 30, 0.0003) for epoch in (1, 2, 3)]

    assert rates == pytest.approx([0.0001, 0.0002, 0.0003])


def test_a_run_of_50_epochs_counts_from_epoch_27_and_stops_at_the_earliest_after_epoch_36() -> None:
    counting = [epoch for epoch in range(1, 51) if counts_toward_stopping(epoch, 50, 0.0003)]
    progress = Progress()

    # The validation loss falls until epoch 12 and never improves again, as in UC-29's scene.
    for epoch in range(1, 37):
        loss = 1.0 - epoch / 100 if epoch <= 12 else 2.0
        progress = progress.after(epoch, loss, counts=epoch in counting)

    assert counting[0] == 27
    assert learning_rate(27, 50, 0.0003) == pytest.approx(0.000145, abs=5e-7)
    assert progress.best_epoch == 12
    assert progress.without_improvement == 10
    assert progress.stops(10)


@given(top=_TOPS, max_epochs=_LONG_RUNS)
def test_after_the_warm_up_the_rate_falls_to_zero_at_the_last_epoch(
    top: float, max_epochs: int
) -> None:
    rates = [
        learning_rate(epoch, max_epochs, top) for epoch in range(WARM_UP_EPOCHS, max_epochs + 1)
    ]

    assert rates[0] == pytest.approx(top)
    assert all(later <= earlier for earlier, later in pairwise(rates))
    assert rates[-1] == pytest.approx(0.0, abs=top * 1e-12)


@given(top=_TOPS, max_epochs=st.integers(min_value=1, max_value=WARM_UP_EPOCHS))
def test_a_run_of_three_epochs_or_fewer_only_climbs(top: float, max_epochs: int) -> None:
    rates = [learning_rate(epoch, max_epochs, top) for epoch in range(1, max_epochs + 1)]

    assert rates == pytest.approx(
        [top * epoch / WARM_UP_EPOCHS for epoch in range(1, max_epochs + 1)]
    )


@given(top=_TOPS, max_epochs=st.integers(min_value=1, max_value=WARM_UP_EPOCHS))
def test_no_epoch_of_the_warm_up_counts_toward_stopping(top: float, max_epochs: int) -> None:
    assert not any(
        counts_toward_stopping(epoch, max_epochs, top) for epoch in range(1, max_epochs + 1)
    )


@pytest.mark.parametrize("epoch", [0, 11])
def test_an_epoch_outside_the_run_has_no_rate(epoch: int) -> None:
    with pytest.raises(ValueError, match=f"a run of 10 epochs has no epoch {epoch}"):
        learning_rate(epoch, 10, 0.001)


def test_a_new_lowest_loss_resets_the_count() -> None:
    progress = Progress(best_loss=0.5, best_epoch=3, without_improvement=4)

    after = progress.after(9, 0.4, counts=True)

    assert after == Progress(best_loss=0.4, best_epoch=9, without_improvement=0)
    assert after.improved_at(9)


def test_an_equal_loss_is_no_improvement() -> None:
    progress = Progress(best_loss=0.5, best_epoch=3, without_improvement=4)

    assert progress.after(9, 0.5, counts=True).without_improvement == 5


def test_an_epoch_before_half_the_top_rate_does_not_count() -> None:
    progress = Progress(best_loss=0.5, best_epoch=3, without_improvement=0)

    assert progress.after(4, 0.9, counts=False) == progress


@given(
    patience=st.integers(min_value=1, max_value=50), counted=st.integers(min_value=0, max_value=60)
)
def test_the_run_stops_once_the_count_reaches_the_patience(patience: int, counted: int) -> None:
    progress = Progress(best_loss=0.1, best_epoch=1, without_improvement=counted)

    assert progress.stops(patience) == (counted >= patience)
