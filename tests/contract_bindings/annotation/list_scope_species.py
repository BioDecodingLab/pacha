"""The contract binding of list_scope_species: the season's species, the mountain tapir sensitive.

The sequences of the scope come from Media's real view, and the species from the fields that are
Final on them. The silent sequence's species field is open, so it adds none (UC-11 V1.1).
"""

from pacha.shared_kernel.dtos import ScopeSpecies
from tests.contract_bindings.annotation.count_media_showing_people import ScopeBinding

open_world = ScopeBinding.opening(
    [
        ScopeSpecies(scientific_name="Tapirus", sensitive=False),
        ScopeSpecies(scientific_name="Tapirus pinchaque", sensitive=True),
    ]
)
