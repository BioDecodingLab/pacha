"""Why each flow of UC-02 that the binding does not perform yet reports pending.

A flow absent from the table waits for the task of its own operations (``_STEPS_WAIT`` of
``uc_02.py``). The task that binds a flow's steps removes its entry and adds the flow to ``_MINE``.
"""

from typing import Final

WAITING: Final = {
    "V8": "its package steps call export_package of Publication and analysis, still a skeleton",
    "V15": (
        "one individual on two tracks is refused by record_individual_answer"
        " (IndividualOnTwoTracks, UC-48 E4), a skeleton, and record_sequence_answers refuses"
        " nothing of the kind"
    ),
    "V10": (
        "no notice tells the other authors and the coordinators that a revised answer reopened a"
        " Final field, since the shell tells them only of excluded answers (D-943)"
    ),
    "V6": (
        "a blank answer has no record yet, so record_sequence_answers refuses the answer that"
        " follows clear_proposals"
    ),
    "V12": "a blank answer has no record yet, so record_sequence_answers refuses it",
    "E2": (
        "no operation keeps work in progress outside a set-aside, and the next sequence carries"
        " no mark that PACHA recovered it"
    ),
}
"""The reason each other flow waits, by the flow's name."""
