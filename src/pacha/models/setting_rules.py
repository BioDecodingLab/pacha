"""Which comparison model is in force, and whether a model was ever current (UC-26).

Both follow from the changes of a setting that stand. ``standing_changes`` in the shared kernel's
``setting_chains.py`` picks those changes, so that every computer picks the same ones (D-832,
D-841, D-1091).
"""

from collections.abc import Sequence

from pacha.shared_kernel.identifiers import ModelId
from pacha.shared_kernel.setting_chains import Change


def comparison_in_force(
    current: Sequence[Change[ModelId]], comparison: Sequence[Change[ModelId | None]]
) -> ModelId | None:
    """Give the comparison model of the species job that its standing changes leave.

    A model that an expert made current after it was set as the comparison model leaves the slot
    empty, and it stays empty when another model supersedes it (UC-26 V2.5). The current model is
    never its own comparison model (I-39), also when two experts set each one without seeing the
    other's change.

    Args:
        current: The standing changes of the job's current model, in their order.
        comparison: The standing changes of the job's comparison model, in their order.

    Returns:
        The comparison model, or None when the slot is empty.
    """
    if not comparison or comparison[-1].value is None:
        return None
    chosen, at = comparison[-1].value, comparison[-1].made_at
    taken = any(change.value == chosen and change.made_at >= at for change in current)
    is_current = bool(current) and current[-1].value == chosen
    return None if taken or is_current else chosen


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
