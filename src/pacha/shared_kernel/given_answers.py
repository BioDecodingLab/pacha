"""Whether an answer still answers its field, as SQL that Annotation's readers and its views share.

PACHA asks a person a field once. An answer that a coordinator discarded counts as no answer, so
PACHA may ask the field again (D-521). An answer that names an individual of another species than
the animal's also counts as none, since PACHA asks the animal's individual again (UC-48 E2). An
answer that waits while the species field is Open still answers its field: it counts again,
unchanged, once the species is Final (UC-48 E9).

An answer replaces her earlier one on the field only once it arrives, because a waiting answer has
no place in the arrival order yet (D-1091). Until then both are Current, and only the one that she
wrote last says what she answers now (D-371).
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

IS_HER_LATEST: Final = (
    "NOT EXISTS (SELECT 1 FROM answer later"
    " JOIN observation written ON written.id = later.id"
    " WHERE written.field_of_a_sequence = {observation}.field_of_a_sequence"
    " AND later.classified_by = {answer}.classified_by AND later.state = {answer}.state"
    " AND (written.classification_timestamp, later.id)"
    "  > ({observation}.classification_timestamp, {answer}.id))"
)
"""The condition that a Current answer is the one that its author wrote last on its field.

``answer`` and ``observation`` name the aliases of the answer's two rows. Only Current answers are
compared: of two answers written at one instant, the arrival order chooses the one that stands, and
the other, which is Superseded, may have the higher identifier (D-694).
"""

COUNTS_ONCE_FINAL: Final = "({answer}.counted = 1 OR {answer}.stopped_by_species = 1)"
"""The condition that an answer counts, or counts again when its animal's species lets it."""

KEEPS_ITS_PLACE: Final = (
    "COALESCE({answer}.not_counted_reason, '') NOT IN ("
    f"'{NotCountedReason.DISCARDED_BY_A_COORDINATOR.value}',"
    f" '{NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES.value}')"
)
"""The same condition read from the answer's own row, for a reader that holds one sequence."""
