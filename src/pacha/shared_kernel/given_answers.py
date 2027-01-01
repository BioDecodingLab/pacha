"""Whether an answer still answers its field, as SQL that Annotation's readers and its views share.

PACHA asks a person a field once. An answer that a coordinator discarded counts as no answer, so
PACHA may ask the field again (D-521). An answer that names an individual of another species than
the animal's also counts as none, since PACHA asks the animal's individual again (UC-48 E2). An
answer that waits while the species field is Open still answers its field: it counts again,
unchanged, once the species is Final (UC-48 E9).
"""

from typing import Final

from pacha.shared_kernel.enumerations import NotCountedReason

STILL_ANSWERS: Final = (
    "{answer}.id NOT IN ("  # noqa: S608  # nosec B608  # Fixed text, no value.
    "SELECT answer FROM discard_discarded_answers)"
    " AND {answer}.not_counted_reason IS NOT '"
    + NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES.value
    + "'"
)
"""The condition that an answer still answers its field; ``answer`` names the table's alias."""

COUNTS_ONCE_FINAL: Final = "({answer}.counted = 1 OR {answer}.stopped_by_species = 1)"
"""The condition that an answer counts, or counts again when its animal's species lets it."""

KEEPS_ITS_PLACE: Final = (
    "COALESCE({answer}.not_counted_reason, '') NOT IN ("
    f"'{NotCountedReason.DISCARDED_BY_A_COORDINATOR.value}',"
    f" '{NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES.value}')"
)
"""The same condition read from the answer's own row, for a reader that holds one sequence."""
