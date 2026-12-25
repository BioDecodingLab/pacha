"""The reads of the runs and the current models behind a card's results (UC-14 V13, UC-20 E3).

The service only reads its file; the subscriber writes each row from its record (D-1056, D-1057).
A run counts toward a card's result only once it is Finished, and a job's current model is the one
that its setting names (A210).
"""

import json
import uuid
from collections.abc import Collection
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    CardId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    SequenceId,
)

if TYPE_CHECKING:
    import sqlite3

# The finished runs whose cards hold one card, with what each covered (UC-14 V13.1).
_RUNS_OVER: Final = """
SELECT run.id, run.covered_sequences FROM inference_run AS run
WHERE run.state = 'Finished' AND EXISTS (SELECT 1 FROM json_each(run.cards) WHERE value = ?)
ORDER BY run.recorded_at, run.record
"""

# The current detectors and, for the fields whose models run, the current classifiers (UC-20 E3.1,
# D-835, D-980).
_CURRENT_MODELS: Final = """
SELECT job_setting.current_model, detector.id IS NOT NULL FROM job_setting
 LEFT JOIN detector ON detector.id = job_setting.current_model
WHERE job_setting.current_model NOT IN (SELECT model FROM model_removal WHERE counted)
 AND (detector.id IS NOT NULL OR job_setting.job IN (SELECT value FROM json_each(?)))
"""


class ResultReads:
    """Reads the finished runs over a card and the current models that a run gives results of."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which these reads only read.

        Args:
            own: The module's own file.
        """
        self._connection: sqlite3.Connection = own.connection

    def runs_over(self, card: CardId) -> list[tuple[InferenceRunId, frozenset[SequenceId]]]:
        """List the finished runs that covered sequences of a card, with the sequences each covered.

        Args:
            card: A card that Media holds.

        Returns:
            Each finished run whose cards hold the card, in the order of its latest record, with
            the sequences that it covered.
        """
        rows = self._connection.execute(_RUNS_OVER, (str(card),)).fetchall()
        return [
            (
                InferenceRunId(uuid.UUID(row[0])),
                frozenset(SequenceId(uuid.UUID(found)) for found in json.loads(row[1])),
            )
            for row in rows
        ]

    def current_models(self, model_fields: Collection[ObservationFieldId]) -> frozenset[ModelId]:
        """Give the current models whose result every sequence should hold (A210, D-980).

        Args:
            model_fields: The species field and the fields that a coordinator turned on.

        Returns:
            The current detectors and the current classifiers of those fields that no counted
            removal names; none when no detector is current, since a classifier then has no box
            to read.
        """
        rows = self._connection.execute(
            _CURRENT_MODELS, (json.dumps([str(field) for field in model_fields]),)
        ).fetchall()
        if not any(detector for _, detector in rows):
            return frozenset()
        return frozenset(ModelId(uuid.UUID(model)) for model, _ in rows)
