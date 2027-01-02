"""How PACHA reads a count that a person raised by hand, in the vote and in the calibration."""


def count_reach(tolerance_share: float, count: float) -> float:
    """Give how far a count raised by hand may lie from another count and still agree (D-693).

    Example: with a share of a tenth, a raised count reaches 4 animals from 40, and 1 from 3.

    Args:
        tolerance_share: The share of the count that the rule's version tolerates.
        count: The count that the raised one is compared with.

    Returns:
        The distance, which is never less than one animal.
    """
    return max(1.0, tolerance_share * count)


def is_raised(count: float, animals: int | None) -> bool:
    """Tell whether a person raised a count by hand.

    The window sends the number of the animals that she named as one species, so a count above it
    is one that she raised (UC-02 E5, D-305).

    Example: for two animals named as tapir, the count 7 is raised and the count 2 is not.

    Args:
        count: The count that she gave.
        animals: How many animals she named as the species of the animal counted, or None when she
            named no species for it, which leaves nothing to compare the count with.

    Returns:
        True when the count exceeds those animals.
    """
    return animals is not None and count > animals
