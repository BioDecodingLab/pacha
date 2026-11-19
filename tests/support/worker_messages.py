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
from typing import Final

from hypothesis import strategies as st

from pacha.models.worker_messages import JobSheet, RunSettings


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


MESSAGE_STRATEGIES: Final = MessageStrategies(
    whole={},
    fields={
        # A job sheet names the run or model it serves, since the worker reports and stops jobs
        # by that subject.
        JobSheet: {"subject": st.text(min_size=1)},
        # A model reads at least one pixel, and a score lies between 0 and 1.
        RunSettings: {
            "input_size": st.integers(min_value=1),
            "lowest_score": st.floats(min_value=0.0, max_value=1.0),
        },
    },
)
