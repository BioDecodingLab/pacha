"""The organisation's fields and values as a test of a run of the models sets them."""

from dataclasses import dataclass, field

from pacha.shared_kernel.enumerations import TrackKind
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId


@dataclass
class FakeRunFields:
    """Stands for Annotation's fields and values in a run (``RunFields``).

    Attributes:
        turned_on: The fields whose model runs after the detector.
        animals: The values that stand for an animal.
        sensitive: The values that name a sensitive species.
        kinds: The values that stand for a person or a vehicle, each with its kind.
    """

    turned_on: set[ObservationFieldId] = field(default_factory=set)
    animals: set[FieldValueId] = field(default_factory=set)
    sensitive: set[FieldValueId] = field(default_factory=set)
    kinds: dict[FieldValueId, TrackKind] = field(default_factory=dict)

    def model_fields(self) -> frozenset[ObservationFieldId]:
        """Give the turned-on fields."""
        return frozenset(self.turned_on)

    def animal_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that the test marked as animals."""
        return values & self.animals

    def kinds_among(self, values: set[FieldValueId]) -> dict[FieldValueId, TrackKind]:
        """Give the kind of each value that the test named, and «animal» for its animals."""
        return dict.fromkeys(values & self.animals, TrackKind.ANIMAL) | {
            value: self.kinds[value] for value in values & self.kinds.keys()
        }

    def sensitive_among(self, values: set[FieldValueId]) -> set[FieldValueId]:
        """Give the values that the test marked as sensitive."""
        return values & self.sensitive
