"""What the detector gave one sequence, which the consensus rule reads beside the answers.

A box that the detector placed disputes a blank from the box's arrival on, and a run that found
nothing votes for a blank (D-277, D-1008).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pacha.shared_kernel.values import ArrivalKey


class DetectorFinding(StrEnum):
    """Whether the detector ran on the sequence and found nothing, which a blank reads (D-1008)."""

    NOT_RUN = "not run"
    """No record says that it ran and found nothing, so it gives no vote."""
    NOTHING_FOUND = "nothing found"
    """It ran and found nothing, so its fixed vote goes to a blank."""


@dataclass(frozen=True)
class Detector:
    """What the detector gave the fields of one sequence (D-277, D-1008).

    Attributes:
        finding: Whether it ran on the sequence and found nothing.
        boxes: The arrival of each box it placed on the sequence, which is the arrival of the
            observation that the box belongs to. A box disputes a blank from that arrival on.
    """

    finding: DetectorFinding = DetectorFinding.NOT_RUN
    boxes: frozenset[ArrivalKey] = frozenset()


NOTHING_DETECTED: Final = Detector()
"""No record of the detector on the sequence: no vote for a blank and no box."""
