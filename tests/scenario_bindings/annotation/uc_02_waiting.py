"""Why each flow of UC-02 that the binding does not perform yet reports pending.

A flow absent from the table waits for the task of its own operations (``_STEPS_WAIT`` of
``uc_02.py``). The task that binds a flow's steps removes its entry and adds the flow to ``_MINE``.
"""

from typing import Final

WAITING: Final = {
    "V15": (
        "record_sequence_answers names the individual of a track, and the task A-INDIVIDUAL-RULE"
        " writes the clauses that keep it and that refuse one individual on two tracks"
    ),
    "V10": (
        "no notice tells the other authors and the coordinators that a revised answer reopened a"
        " Final field, since the shell tells them only of excluded answers (D-943)"
    ),
}
"""The reason each other flow waits, by the flow's name."""
