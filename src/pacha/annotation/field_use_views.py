"""The adapter that reads what other modules hold of an observation field, through their views.

Models and datasets owns the models and the dataset versions, and Publication and analysis the
packages. Each file is private to its module, so Annotation reads them only through the read-only
views that its design names (D-1038, D-1057).
"""

from pathlib import Path
from typing import Self

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ModelId, ObservationFieldId
from pacha.shared_kernel.views import DatasetVersionView, ModelView, OwnerFile, PackageView


class FieldUseViews:
    """Serves FieldUses from the read-only views of the modules that own the data (D-1057)."""

    def __init__(
        self, models: ModelView, versions: DatasetVersionView, packages: PackageView
    ) -> None:
        """Keep the three views.

        Args:
            models: The view of Models and datasets' models.
            versions: The view of its dataset versions.
            packages: The view of Publication and analysis' packages.
        """
        self._models = models
        self._versions = versions
        self._packages = packages

    @classmethod
    def in_folder(cls, folder: Path) -> Self:
        """Open the views over the owners' files in PACHA's data folder.

        Args:
            folder: The data folder, which holds one file per module.

        Returns:
            The adapter, which reads the files when a query asks.
        """
        models = OwnerFile.of(folder, Module.MODELS)
        return cls(
            ModelView(models),
            DatasetVersionView(models),
            PackageView(OwnerFile.of(folder, Module.PUBLICATION)),
        )

    def is_current_for(self, model: ModelId, field: ObservationFieldId) -> bool:
        """Tell whether a model is the one in use for a field (D-852)."""
        return self._models.is_current_for(model, field)

    def versions_carrying(self, field: ObservationFieldId) -> tuple[str, ...]:
        """Name the dataset versions that carry a field (UC-43 E8)."""
        return tuple(version.name for version in self._versions.carrying(field))

    def packages_carrying(self, field: ObservationFieldId) -> tuple[str, ...]:
        """Name the published packages that carry a field as observation tags (UC-43 E8)."""
        return tuple(package.name for package in self._packages.carrying(field))
