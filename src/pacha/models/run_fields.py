"""What a run of the models reads of the organisation's fields and values, which Annotation holds.

Annotation says which fields' models run, which values stand for an animal and which name a
sensitive species, so Models and datasets keeps no copy of a field or of a value (D-1038). The
three answers decide which models a run holds, which boxes the classifiers read and which
proposals protect a station (D-949, D-980).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Self

from pacha.shared_kernel.enumerations import TrackKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId
from pacha.shared_kernel.views import FieldValueView, FieldView, OwnerFile


class RunFields(Protocol):
    """What a run reads of the organisation's fields and values, which Annotation holds (D-1038)."""

    def model_fields(self) -> frozenset[ObservationFieldId]:
        """Give the fields whose model runs after the detector: the species and the turned-on ones.

        Returns:
            The fields (D-980).
        """

    def animal_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that stand for an animal, whose boxes a species model reads.

        Args:
            values: The values that a detector's mapping gives its categories.

        Returns:
            Those that stand for an animal.
        """

    def kinds_among(self, values: set[FieldValueId]) -> Mapping[FieldValueId, TrackKind]:
        """Tell which values stand for an animal, a person or a vehicle.

        Args:
            values: The values that a detector's mapping gives its categories.

        Returns:
            What each of them stands for; a value that stands for none of the three is left out.
        """

    def sensitive_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that name a species which the rule in force marks as sensitive.

        Args:
            values: The values that proposals give.

        Returns:
            The sensitive species among them (D-949).
        """


@dataclass(frozen=True, slots=True)
class AnnotationRunFields:
    """Serves ``RunFields`` from the read-only views of Annotation's file (D-1057).

    Attributes:
        fields: The view of the observation fields.
        values: The view of their values.
    """

    fields: FieldView
    values: FieldValueView

    @classmethod
    def in_folder(cls, folder: Path) -> Self:
        """Read Annotation's file in the data folder, opened read-only at each question.

        Args:
            folder: PACHA's data folder.

        Returns:
            The views over that file.
        """
        annotation = OwnerFile.of(folder, Module.ANNOTATION)
        return cls(FieldView(annotation), FieldValueView(annotation))

    def model_fields(self) -> frozenset[ObservationFieldId]:
        """Give the fields whose model runs after the detector (D-980).

        Returns:
            The fields.
        """
        return self.fields.model_fields()

    def animal_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that stand for an animal.

        Args:
            values: The values to look up.

        Returns:
            Those that stand for an animal.
        """
        return self.values.animal_among(values)

    def kinds_among(self, values: set[FieldValueId]) -> Mapping[FieldValueId, TrackKind]:
        """Tell which values stand for an animal, a person or a vehicle.

        Args:
            values: The values to look up.

        Returns:
            What each of them stands for; the others are left out.
        """
        return self.values.kinds_among(values)

    def sensitive_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that name a sensitive species (D-949).

        Args:
            values: The values to look up.

        Returns:
            The sensitive species among them.
        """
        return self.values.sensitive_among(values)
