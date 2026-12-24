"""A fake of the Field register's station view, for the tests of the rule page's preview."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from pacha.shared_kernel.dtos import StationPositionChange
from pacha.shared_kernel.identifiers import SpeciesId


@dataclass
class FakeStations:
    """Fakes the stations that a sensitive species would protect.

    Attributes:
        named: For each species, the code of each station where it was named, with whether that
            station is protected already.
    """

    named: dict[SpeciesId, dict[str, bool]] = field(default_factory=dict)

    def give(
        self, species: SpeciesId, *, protected: Iterable[str] = (), open_to: Iterable[str] = ()
    ) -> None:
        """Name a species at stations that are protected already, and at others that are not."""
        self.named[species] = dict.fromkeys(protected, True) | dict.fromkeys(open_to, False)

    def positions_under(self, species: SpeciesId) -> list[StationPositionChange]:
        """List the stations of a species by code, from about 1 km or 11 km to about 11 km."""
        return [
            StationPositionChange(station=code, from_km=11 if protected else 1, to_km=11)
            for code, protected in sorted(self.named.get(species, {}).items())
        ]
