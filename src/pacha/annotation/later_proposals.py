"""Which proposals stay off the screen of a person who had already answered (UC-33 E6, D-247).

A model may run over sequences that people answered, to compare its proposals with their answers.
The proposals would bring a person back to her own answer with a hint, and the comparison would
then measure the model against itself. Her recompute is the exception, since she asked for it
(UC-02 V16).
"""

import sqlite3
import uuid
from collections.abc import Iterable, Mapping
from typing import Final, Protocol

from pacha.shared_kernel.identifiers import InferenceRunId, ObservationId, PersonId, SequenceId
from pacha.shared_kernel.model_results import RunSettings

# The proposals on each field of the sequence that she had answered before they came. Arrivals
# order the two, as on every computer (D-1091). What still waits comes after what arrived, and two
# records that wait on one computer follow its clock. An answer that she changed later counts too,
# because her first one shows that she had decided without the model.
_AFTER_HER_ANSWER: Final = (
    "SELECT p.id, p.inference_run FROM proposal p JOIN observation o ON o.id = p.id"
    " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence WHERE s.sequence = ?1"
    " AND EXISTS (SELECT 1 FROM answer a JOIN observation h ON h.id = a.id"
    "  JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence"
    "  WHERE a.classified_by = ?2 AND f.sequence = s.sequence AND f.field = s.field"
    "  AND (COALESCE(h.arrived_at, '~'), h.classification_timestamp)"
    "   < (COALESCE(o.arrived_at, '~'), o.classification_timestamp))"
)


class RunReads(Protocol):
    """The one read of Models and datasets that this rule needs."""

    def run_settings(self, runs: Iterable[InferenceRunId]) -> Mapping[InferenceRunId, RunSettings]:
        """Give how each run was made; an unknown run is left out."""


def proposals_after_her_answer(
    connection: sqlite3.Connection, models: RunReads, sequence: SequenceId, person: PersonId
) -> frozenset[ObservationId]:
    """Pick the proposals of a sequence that came after the person's own answer on their field.

    Args:
        connection: Annotation's file.
        models: The view of Models and datasets, read only when such a proposal exists.
        sequence: The sequence.
        person: Who looks.

    Returns:
        The proposals that her screen and her acceptance leave out.
    """
    later = {
        ObservationId(uuid.UUID(str(proposal))): InferenceRunId(uuid.UUID(str(run)))
        for proposal, run in connection.execute(_AFTER_HER_ANSWER, (str(sequence), str(person)))
    }
    if not later:
        return frozenset()
    asked = {
        run
        for run, settings in models.run_settings(set(later.values())).items()
        if not settings.usual_settings and settings.shows_to(person)
    }
    return frozenset(proposal for proposal, run in later.items() if run not in asked)
