"""The training pack: PyTorch, which only a computer that trains receives, checked by its signature.

The installer carries the worker with ONNX Runtime only, and PyTorch reaches a computer that
trains as the training pack, which the core downloads and checks by its signature before it
sends a training sheet (S5 of D-1061, C49 of D-1075, D-1096). The worker therefore loads PyTorch
only through a pack source, behind a protocol so that a test plugs in a fake (C12 of D-1066), and
refuses a training sheet when the source has no PyTorch to give.
"""

import importlib
from dataclasses import dataclass
from typing import Final, Protocol

PYTORCH: Final = "torch"
"""The module that the training pack makes importable."""


class TrainingPackError(Exception):
    """This computer lacks the training pack, so the worker cannot train; the message says why."""


class TrainingPack(Protocol):
    """Makes PyTorch importable for a job that trains."""

    def load(self) -> None:
        """Make PyTorch importable.

        Raises:
            TrainingPackError: The pack is not on this computer.
        """


@dataclass(frozen=True, slots=True)
class InstalledPack:
    """Finds PyTorch on the worker's import path, where the installed training pack places it.

    Attributes:
        module: The module that the pack provides.
    """

    module: str = PYTORCH

    def load(self) -> None:
        """Import PyTorch from the worker's import path.

        Raises:
            TrainingPackError: PyTorch cannot be imported, so the pack is not installed.
        """
        try:
            importlib.import_module(self.module)
        except ImportError as error:
            problem = f"this computer lacks the training pack: {error}"
            raise TrainingPackError(problem) from error
