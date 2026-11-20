"""However the records of a run reach the shell, its task shows what the latest record says.

The records of one run may wait before they arrive, arrive in any order, and be handled again.
Each of these leaves the task of one arrival of each record, because the task follows the run's
records by their time, never by the order they came in (C52 of D-1079, D-1091; D-1059).
"""

import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from pacha.desktop_shell import store
from pacha.desktop_shell.runs import RUN_TYPES, task_of_run
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.records import Record
from tests.support.bus import arrival
from tests.support.heavy_runs import RUN, run_record, run_shell

_STATES = ("Queued", "Running", "Interrupted", "Finished", "Failed")


@st.composite
def _histories(draw: st.DrawFn) -> tuple[list[Record], list[int], int]:
    """Draw a run's records a minute apart, the minutes they arrive, and how many wait first."""
    states = draw(st.lists(st.sampled_from(_STATES), min_size=1, max_size=5))
    records = [run_record("TrainingRun", state, minute) for minute, state in enumerate(states, 1)]
    arrivals = draw(st.permutations(range(10, 10 + len(records))))
    return records, arrivals, draw(st.integers(min_value=0, max_value=len(records)))


@given(_histories())
def test_any_order_of_arrival_shows_the_state_of_the_latest_record(
    history: tuple[list[Record], list[int], int],
) -> None:
    records, minutes, waiting = history
    with tempfile.TemporaryDirectory() as folder:
        with run_shell(Path(folder) / "once", installed=True) as once:
            once.history.land(*(arrival(r, m) for r, m in zip(records, minutes, strict=True)))
            once.bus.catch_up()
            expected = database_digest(once.shell.own.connection)
            shown = store.find_task(once.shell.own.connection, task_of_run(RUN))
        with run_shell(Path(folder) / "twice", installed=True) as twice:
            twice.make(*records[:waiting])
            for record, minute in zip(records, minutes, strict=True):
                twice.land(record, minute)
            twice.bus.hand_on_waiting(records)
            twice.land(records[0], minutes[0])
            again = database_digest(twice.shell.own.connection)

    assert shown is not None
    assert shown.state is RUN_TYPES["TrainingRun"].states[str(records[-1].body["state"])]
    assert again == expected
