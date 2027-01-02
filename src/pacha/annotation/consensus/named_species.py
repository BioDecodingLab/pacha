"""When an answer that names an individual stops counting because its species was corrected.

An individual belongs to one species. Once the animal is Final on another species, or an expert
corrected its species to another one, an answer that names an individual of the old one stays in
the history and counts no more (UC-18 V4, D-286, D-865). The row keeps the answer's own verdict,
so the answer counts again if the animal becomes Final on the individual's species. An expert who
agrees with the species corrects nothing, so her answer takes no vote away (UC-18 V3).

The judge reads the condition when it marks the answers of an individual field
(pacha.annotation.consensus.named_individuals), and every count of answers reads that mark. Only the
note «species corrected» of the catalogue reads the condition itself, because the note also holds
while the corrected species is Open (UC-49).
"""

from typing import Final

# True for the observation ``o`` of a statement when it names an individual of a species that its
# animal left. ``s`` is the species field of the same animal. An answer that names nobody gives
# no row, so the condition is false for it.
NAMES_ANOTHER_SPECIES: Final = (
    "EXISTS (SELECT 1 FROM individual i"
    " JOIN field_of_a_sequence af ON af.id = o.field_of_a_sequence"
    # The «+» keeps SQLite on the sequence's index: the trackless rows of a library are many.
    " JOIN field_of_a_sequence s ON s.sequence = af.sequence AND +s.track IS af.track"
    " JOIN observation_field so ON so.id = s.field AND so.kind = 'species'"
    " WHERE i.id = o.named_individual"
    # The judge deletes the values of a field that leaves Final (D-184), so a species field with
    # values is Final on them, and the condition needs no state.
    " AND NOT EXISTS (SELECT 1 FROM field_of_a_sequence_final_values v"
    " WHERE v.field_of_a_sequence = s.id AND v.field_value = i.species)"
    " AND (EXISTS (SELECT 1 FROM field_of_a_sequence_final_values w"
    " WHERE w.field_of_a_sequence = s.id)"
    " OR EXISTS (SELECT 1 FROM observation co JOIN answer ca ON ca.id = co.id"
    " WHERE co.field_of_a_sequence = s.id AND ca.assignment IS NULL AND ca.counted = 1"
    " AND co.arrived_at IS NOT NULL"
    # The correction names a species, and not the individual's.
    " AND EXISTS (SELECT 1 FROM observation_values cv WHERE cv.observation = co.id)"
    " AND NOT EXISTS (SELECT 1 FROM observation_values cv"
    " WHERE cv.observation = co.id AND cv.field_value = i.species))))"
)
