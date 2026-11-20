"""The learning rate of each epoch and the count of early stopping, the same rules for every run.

The rate climbs linearly over the first 3 epochs to the top that the practitioner sets, then
falls along a half cosine to zero at the last epoch the run may train (D-822). Early stopping
counts the epochs without a new lowest validation loss, but only once the rate has fallen below
half its top, so that a run reaches the low rates of its schedule before it may stop (D-821,
D-923). A run of at most 50 epochs at a top of 0.0003 therefore starts counting at epoch 27, at
about 0.000145, and stops at the earliest after epoch 36.
"""

import math
from dataclasses import dataclass, replace
from typing import Final, Self

WARM_UP_EPOCHS: Final = 3
"""The epochs over which the rate climbs to its top (D-822)."""


def learning_rate(epoch: int, max_epochs: int, top: float) -> float:
    """Give the rate at which one epoch trains.

    Args:
        epoch: The epoch, counted from 1.
        max_epochs: «Épocas», the most epochs the run may train.
        top: The top of the schedule.

    Returns:
        top * epoch / 3 during the warm-up, then top * (1 + cos(pi * (epoch - 3) / (max - 3))) / 2,
        which reaches zero at the last epoch. A run of 3 epochs or fewer only climbs.

    Raises:
        ValueError: The epoch lies outside 1 to max_epochs.
    """
    if not 1 <= epoch <= max_epochs:
        problem = f"a run of {max_epochs} epochs has no epoch {epoch}"
        raise ValueError(problem)
    if epoch <= WARM_UP_EPOCHS:
        return top * epoch / WARM_UP_EPOCHS
    fallen = (epoch - WARM_UP_EPOCHS) / (max_epochs - WARM_UP_EPOCHS)
    return top * (1 + math.cos(math.pi * fallen)) / 2


def counts_toward_stopping(epoch: int, max_epochs: int, top: float) -> bool:
    """Tell whether an epoch without a new lowest validation loss counts toward early stopping.

    Args:
        epoch: The epoch, counted from 1.
        max_epochs: «Épocas», the most epochs the run may train.
        top: The top of the schedule.

    Returns:
        True once the rate has fallen below half the top after the warm-up (D-923); the low
        rates of the warm-up's climb never count.
    """
    fallen = learning_rate(epoch, max_epochs, top) < top / 2
    return epoch > WARM_UP_EPOCHS and fallen


@dataclass(frozen=True, slots=True)
class Progress:
    """Where a run stands toward early stopping, as its rolling checkpoint keeps it (D-821).

    Attributes:
        best_loss: The lowest validation loss so far; None before the first validation.
        best_epoch: The epoch of the lowest loss; 0 for weights that a run continued from
            another run's checkpoint (UC-29 V4), and None before the first validation.
        without_improvement: The epochs counted since the lowest loss.
    """

    best_loss: float | None = None
    best_epoch: int | None = None
    without_improvement: int = 0

    def after(self, epoch: int, loss: float, *, counts: bool) -> Self:
        """Take one epoch's validation loss.

        Args:
            epoch: The epoch just validated.
            loss: Its validation loss.
            counts: Whether the epoch counts toward early stopping when it does not improve.

        Returns:
            The progress with a new best when the loss is lower than every earlier one, else
            with one more epoch counted when the epoch counts.
        """
        if self.best_loss is None or loss < self.best_loss:
            return replace(self, best_loss=loss, best_epoch=epoch, without_improvement=0)
        if counts:
            return replace(self, without_improvement=self.without_improvement + 1)
        return self

    def improved_at(self, epoch: int) -> bool:
        """Tell whether the given epoch holds the lowest loss so far.

        Args:
            epoch: The epoch just validated.

        Returns:
            True when that epoch set the best loss.
        """
        return self.best_epoch == epoch

    def stops(self, patience: int) -> bool:
        """Tell whether early stopping ends the run now.

        Args:
            patience: «Parar tras … épocas sin mejora».

        Returns:
            True once the count reaches the patience.
        """
        return self.without_improvement >= patience
