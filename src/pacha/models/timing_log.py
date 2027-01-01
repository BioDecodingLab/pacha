"""The measurement log of the Desktop shell, read through its view (D-1038, D-1059).

The comparison of a job's models shows the minutes that this computer measured (UC-26 E4).
"""

import datetime as dt
from collections.abc import Mapping
from pathlib import Path
from typing import Self

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId, ModelId
from pacha.shared_kernel.views import MeasurementLogView, OwnerFile


class ShellTimingLog:
    """Serves ``TimingLog`` with the timings that this computer measured."""

    def __init__(self, view: MeasurementLogView, computer: ComputerKeyId) -> None:
        """Keep the view and the computer whose timings count.

        Args:
            view: The view of the Desktop shell's measurement log.
            computer: This computer's key, which signed its timings (D-580).
        """
        self._view = view
        self._computer = computer

    @classmethod
    def in_folder(cls, folder: Path, computer: ComputerKeyId) -> Self:
        """Read the log of the Desktop shell's file in PACHA's data folder.

        Args:
            folder: The data folder.
            computer: This computer's key.

        Returns:
            The log.
        """
        view = MeasurementLogView(OwnerFile.of(folder, Module.DESKTOP_SHELL))
        return cls(view, computer)

    def minutes_per_1000(self, models: set[ModelId]) -> Mapping[ModelId, dt.timedelta]:
        """Give the latest time that this computer measured for each model (IFR-10).

        Args:
            models: The models.

        Returns:
            The time for 1,000 media of each model that this computer timed.
        """
        timings = self._view.minutes_per_1000(models, self._computer)
        return {each.model: each.minutes_per1000_media for each in timings}
