"""What another module reads of the models' stored results (UC-21 V12, UC-26 V3).

Annotation counts the sequences of the level «Solo modelos» for UC-21 E1.1, and Publication
exports their labels. Neither module may import the other, so the rule of which proposals count
lives here once (C14 of D-1066). ``RunSettings`` is what ``ModelsView`` gives of the run that
made a proposal.
"""

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from pacha.shared_kernel.identifiers import FieldValueId, ModelId, ObservationId, PersonId

DEFAULT_DETECTION_THRESHOLD: Final = 0.2
"""The detection threshold of a detector whose expert set none (D-965)."""

type AutomatedCategories = Mapping[ModelId, Mapping[FieldValueId, float]]
"""The categories that each model labels by itself, each with its threshold.

The acceptance fixes a species model's threshold (D-837), and the expert sets a detector's
(D-965). A label counts only when its proposal's probability is at or above the threshold.
"""


@dataclass(frozen=True, slots=True)
class RunSettings:
    """How one inference run was made.

    Attributes:
        finished: Whether the run ended Finished, since a run that did not finish covers nothing
            (D-570).
        usual_settings: Whether it used the organisation's usual settings, which a recompute does
            not (D-835).
        started_by: Who asked for the run, or None for a run that PACHA started.
        detection_threshold: Its detector's threshold at its start, or None when no expert had
            set one, so the detector ran at its default (D-965).
    """

    finished: bool
    usual_settings: bool
    started_by: PersonId | None
    detection_threshold: float | None

    @property
    def counts_for_everyone(self) -> bool:
        """Whether every person and every figure reads the run's results (D-570, D-835)."""
        return self.finished and self.usual_settings

    def shows_to(self, person: PersonId) -> bool:
        """Tell whether a person sees the run's proposals (UC-16 main.4, D-835).

        Args:
            person: Who looks.

        Returns:
            True for a run with the usual settings, and for her own recompute.
        """
        return self.usual_settings or self.started_by == person


class ModelProposal(Protocol):
    """The values that one model proposed on one field of a sequence, as the rule reads them."""

    @property
    def proposal(self) -> ObservationId:
        """The proposal, which orders two proposals of the same moment."""

    @property
    def model(self) -> ModelId:
        """The model that made it."""

    @property
    def made_at(self) -> dt.datetime:
        """When the model made it."""

    @property
    def probability(self) -> float | None:
        """How sure the model was, or None when the proposal records nothing."""

    @property
    def named_values(self) -> frozenset[FieldValueId]:
        """The proposed values without a blank, which never labels (D-939)."""


def agreed_labels[ProposalT: ModelProposal](
    proposals: Iterable[ProposalT], automated: AutomatedCategories
) -> tuple[tuple[ProposalT, frozenset[FieldValueId]], ...]:
    """Pick what the models' proposals on one field label by themselves (UC-21 V12).

    The rules follow:

    1. Each model counts by its latest proposal, so a later run replaces the model's earlier one.
    2. A proposal labels the values in categories that its model automated, and only when its
       probability is at or above the category's threshold (D-316, D-837, D-839).
    3. A model covers a value when it automated that value. The field counts only when every
       model that covers a labelled value labels exactly the labelled values. A model that covers
       one but proposes another value, or stays below its threshold, leaves the field to a person,
       and a model that covers none takes no part.

    Args:
        proposals: The proposals that the usual runs made on one field of one sequence.
        automated: The categories that each model automated. A model that is not in the mapping
            automates nothing, as a model that is untested (D-851).

    Returns:
        Each model's latest proposal that labels something, with the values it labels, or nothing
        when the models that cover a value disagree.
    """
    latest: dict[ModelId, ProposalT] = {}
    for item in sorted(proposals, key=lambda found: (found.made_at, str(found.proposal))):
        latest[item.model] = item
    labelled = [(item, _labelled(item, automated.get(item.model, {}))) for item in latest.values()]
    named = frozenset().union(*(values for _, values in labelled))
    if any(
        automated.get(item.model, {}).keys() & named and values != named
        for item, values in labelled
    ):
        return ()
    return tuple((item, values) for item, values in labelled if values)


def _labelled(
    item: ModelProposal, thresholds: Mapping[FieldValueId, float]
) -> frozenset[FieldValueId]:
    """Give the values of a proposal that count by themselves."""
    probability = item.probability
    if probability is None:
        return frozenset()
    return frozenset(
        value
        for value in item.named_values
        if value in thresholds and probability >= thresholds[value]
    )
