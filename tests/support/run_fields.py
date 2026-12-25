"""The organisation's fields and values as a test of a run of the models sets them."""

from dataclasses import dataclass, field

from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId


@dataclass
class FakeRunFields:
    """Stands for Annotation's fields and values in a run (``RunFields``).

    Attributes:
        turned_on: The fields whose model runs after the detector.
        animals: The values that stand for an animal.
        sensitive: The values that name a sensitive species.
    """

    turned_on: set[ObservationFieldId] = field(default_factory=set)
    animals: set[FieldValueId] = field(default_factory=set)
    sensitive: set[FieldValueId] = field(default_factory=set)

    def model_fields(self) -> frozenset[ObservationFieldId]:
        """Give the turned-on fields."""
        return frozenset(self.turned_on)

    def animal_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that the test marked as animals."""
        return values & self.animals

    def sensitive_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that the test marked as sensitive."""
        return values & self.sensitive
