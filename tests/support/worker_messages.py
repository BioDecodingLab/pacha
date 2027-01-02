"""Strategies for the worker's messages whose constructor refuses some values.

The contract test of the worker's messages draws each message field by field from its types
(tests/contracts/worker/test_worker_messages.py). A message whose constructor checks a rule,
as C9 of D-1066 asks, refuses some of those draws, so the draw fails before any trip through
JSON. The task that adds such a rule therefore adds one line to ``MESSAGE_STRATEGIES``, outside
the protected folders, and the contract test reads it before it draws a message or any message
inside it. For example, a job sheet that refuses an empty subject takes the following line in
``fields``, and its other fields keep their draw from their types::

    JobSheet: {"subject": st.text(min_size=1)},
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from hypothesis import strategies as st

from pacha.models.worker_messages import (
    BoxClassifier,
    JobSheet,
    LearnedField,
    RunSettings,
    TrainingSettings,
)
from pacha.shared_kernel.identifiers import ObservationFieldId


@dataclass(frozen=True)
class MessageStrategies:
    """The strategies that replace the contract test's own draw for some messages.

    Attributes:
        whole: The strategy of each message whose constructor checks a rule across its fields,
            such as a start that must come before an end. The strategy draws every field, with
            finite numbers only, since JSON carries no other.
        fields: For each message whose constructor checks single fields, the strategy of each
            such field by its name.
    """

    whole: Mapping[object, st.SearchStrategy[object]] = field(default_factory=dict)
    fields: Mapping[type, Mapping[str, st.SearchStrategy[object]]] = field(default_factory=dict)


_PATHS: Final = st.lists(
    st.text(alphabet="abcdefghij-_0123456789", min_size=1, max_size=8), min_size=1, max_size=3
).map(lambda parts: Path(*parts))
_FINITE: Final = st.floats(allow_nan=False, allow_infinity=False)
_FROM_SCRATCH: Final = st.one_of(
    st.tuples(st.none(), st.none()),
    st.tuples(st.text(min_size=1, max_size=12), st.text(min_size=1, max_size=4)),
)

TRAINING_SETTINGS: Final = st.builds(
    lambda scratch, **chosen: TrainingSettings(
        architecture=scratch[0], model_size=scratch[1], **chosen
    ),
    scratch=_FROM_SCRATCH,
    checkpoint=_PATHS,
    model_folder=_PATHS,
    max_epochs=st.integers(min_value=1),
    learning_rate=_FINITE.filter(lambda rate: rate > 0),
    batch_size=st.integers(min_value=1),
    seed=st.integers(min_value=0),
    patience=st.integers(min_value=1),
    continued_from=st.none() | _PATHS,
)
"""Draws training settings that a run can train with: a run from scratch names its architecture
and its size, and every count, rate and seed lies in its range."""

MESSAGE_STRATEGIES: Final = MessageStrategies(
    whole={
        # A run from scratch names its architecture and its size together, a rule across fields.
        TrainingSettings: TRAINING_SETTINGS,
    },
    fields={
        # A job sheet names the run or model it serves, since the worker reports and stops jobs
        # by that subject.
        JobSheet: {"subject": st.text(min_size=1)},
        # A model reads at least one pixel, a score lies between 0 and 1, and a stride is at
        # least one frame.
        RunSettings: {
            "input_size": st.integers(min_value=1),
            "lowest_score": st.floats(min_value=0.0, max_value=1.0),
            "frame_stride": st.none() | st.integers(min_value=1),
        },
        # A field that a model names has at least one category.
        LearnedField: {"categories": st.lists(st.text(), min_size=1, max_size=4).map(tuple)},
        # A classifier reads at least one pixel and names at least one field.
        BoxClassifier: {
            "input_size": st.integers(min_value=1),
            "fields": st.lists(
                st.builds(
                    LearnedField,
                    field=st.uuids().map(ObservationFieldId),
                    categories=st.lists(st.text(), min_size=1, max_size=4).map(tuple),
                ),
                min_size=1,
                max_size=2,
            ).map(tuple),
        },
    },
)
