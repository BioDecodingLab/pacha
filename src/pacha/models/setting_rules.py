"""Which comparison model is in force, and whether a model was ever current (UC-26).

Both follow from the changes of a setting that stand. ``standing_changes`` in the shared kernel's
``setting_chains.py`` picks those changes, so that every computer picks the same ones (D-832,
D-841, D-1091).
"""

from collections.abc import Sequence

from pacha.shared_kernel.identifiers import ModelId
from pacha.shared_kernel.setting_chains import Change


def _emptying_change(
    current: Sequence[Change[ModelId]], chosen: Change[ModelId | None]
) -> Change[ModelId] | None:
    """Give the change of the current model that leaves the comparison slot empty, if any.

    A model that an expert made current after it was set as the comparison model empties the slot,
    and it stays empty when another model supersedes it (UC-26 V2.5). The current model is never
    its own comparison model (I-39), also when two experts set each one without seeing the other's
    change, so the change that keeps it current empties the slot even when it was made before.
    """
    later = (
        change
        for change in current
        if change.value == chosen.value and change.made_at >= chosen.made_at
    )
    in_use = current[-1] if current and current[-1].value == chosen.value else None
    return next(later, in_use)


def comparison_in_force(
    current: Sequence[Change[ModelId]], comparison: Sequence[Change[ModelId | None]]
) -> ModelId | None:
    """Give the comparison model of the species job that its standing changes leave.

    Args:
        current: The standing changes of the job's current model, in their order.
        comparison: The standing changes of the job's comparison model, in their order.

    Returns:
        The comparison model, or None when the slot is empty.
    """
    if not comparison or _emptying_change(current, comparison[-1]) is not None:
        return None
    return comparison[-1].value


def slot_change(
    current: Sequence[Change[ModelId]], comparison: Sequence[Change[ModelId | None]]
) -> Change[ModelId] | Change[ModelId | None]:
    """Give the change that left the comparison slot of the species job as it is now.

    Making the comparison model current empties the slot, so that change, and not the one that
    filled the slot, says who emptied it and when (UC-26 V2.5).

    Args:
        current: The standing changes of the species job's current model, in their order.
        comparison: The standing changes of its comparison model, at least one.

    Returns:
        The change of the current model that emptied the slot, or else the last change of the
        comparison model.
    """
    return _emptying_change(current, comparison[-1]) or comparison[-1]


def was_current(path: Sequence[Change[ModelId]], model: ModelId) -> bool:
    """Tell whether a model is or was the current one along a job's standing changes.

    A model that only a refused or a losing change named was never current.

    Args:
        path: The standing changes of the job's current model, in their order.
        model: The model.

    Returns:
        True when a standing change made it current.
    """
    return any(change.value == model for change in path)
