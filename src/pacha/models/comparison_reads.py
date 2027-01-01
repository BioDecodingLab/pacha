"""Read from the module's file what the comparison of a job's models needs (UC-26).

The subscriber writes each row from its record, and these reads change nothing (D-1056, D-1057).
"""

import datetime as dt
import json
import uuid
from typing import Final

from pacha.models.comparison import EvaluationFigures
from pacha.shared_kernel.dtos import ChoiceNotice
from pacha.shared_kernel.enumerations import EvaluationState, RecommendedVerdict, VerdictValue
from pacha.shared_kernel.files import ColumnValue, OwnFile
from pacha.shared_kernel.identifiers import ModelId, ObservationFieldId, PersonId
from pacha.shared_kernel.values import Estimate

# The latest finished evaluation says how the model does now. The model allows one verdict for each
# evaluation (A145), so the handler that keeps a verdict must keep the first one alone (D-832). This
# read relies on that.
_LATEST_FINISHED: Final = """
SELECT evaluation.unseen_accuracy, evaluation.seen_accuracy, evaluation.core_score,
 evaluation.ghost_rate, evaluation.calibration_error, evaluation.largest_f1_drop,
 evaluation.animal_recall_per_sequence, verdict.value, evaluation.recommended_verdict
FROM evaluation LEFT JOIN verdict ON verdict.evaluation = evaluation.id
WHERE evaluation.model = ? AND evaluation.state = ?
ORDER BY evaluation.ran_at DESC, evaluation.id
LIMIT 1
"""
_ACCEPTANCE: Final = """
SELECT 1 FROM model_decision JOIN acceptance ON acceptance.id = model_decision.id
WHERE model_decision.model = ?
"""
_OTHER_CHOOSER: Final = """
SELECT expert, since FROM choice_notice WHERE job = ? AND expert <> ?
ORDER BY since DESC, id LIMIT 1
"""


def _estimate(column: ColumnValue) -> Estimate | None:
    """Read an estimate from its column, which to_column wrote as a JSON object."""
    if column is None:
        return None
    plain = json.loads(str(column))
    return Estimate(value=plain["value"], low=plain["low"], high=plain["high"])


class ComparisonReads:
    """Reads the evaluations, acceptances and choice notices behind a comparison."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def latest_evaluation(self, model: ModelId) -> EvaluationFigures | None:
        """Give the figures of the model's latest finished evaluation.

        Args:
            model: The model.

        Returns:
            The figures, or None when no evaluation of the model finished.
        """
        row = self._connection.execute(
            _LATEST_FINISHED, (str(model), EvaluationState.FINISHED.value)
        ).fetchone()
        if row is None:
            return None
        unseen, seen, core, ghosts, calibration, drop, recall, verdict, recommended = row
        return EvaluationFigures(
            unseen_accuracy=None if unseen is None else float(unseen),
            seen_accuracy=None if seen is None else float(seen),
            core_score=None if core is None else float(core),
            ghost_rate=_estimate(ghosts),
            calibration_error=_estimate(calibration),
            largest_f1_drop=_estimate(drop),
            animal_recall=_estimate(recall),
            verdict=None if verdict is None else VerdictValue(verdict),
            recommended=None if recommended is None else RecommendedVerdict(recommended),
        )

    def was_accepted(self, model: ModelId) -> bool:
        """Tell whether an expert accepted the model.

        Args:
            model: The model.

        Returns:
            True once an acceptance of it is kept.
        """
        return self._connection.execute(_ACCEPTANCE, (str(model),)).fetchone() is not None

    def latest_other_chooser(
        self, job: ObservationFieldId, expert: PersonId
    ) -> ChoiceNotice | None:
        """Give the latest notice that another expert is choosing a model for the job (D-488).

        Args:
            job: The job.
            expert: The person who reads, whose own notices do not count.

        Returns:
            The notice, or None when no other expert posted one.
        """
        row = self._connection.execute(_OTHER_CHOOSER, (str(job), str(expert))).fetchone()
        if row is None:
            return None
        since = dt.datetime.fromisoformat(str(row[1]))
        return ChoiceNotice(expert=PersonId(uuid.UUID(str(row[0]))), since=since)
