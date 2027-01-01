"""Work that waits for something outside PACHA, on a thread that never holds PACHA's end.

A cloud store or a source of the time may stay silent for minutes. The core's one thread serves
the window, so it hands such a question to a thread of its own and reads the answer later (D-1059).
Python waits at its end for every thread of a ``ThreadPoolExecutor``, and the window ends a core
that is still there ten seconds after she quits. A daemon thread holds no such end.
"""

import threading
from collections.abc import Callable
from concurrent.futures import Future


def start_apart[T](work: Callable[[], T], name: str) -> Future[T]:
    """Start work on a daemon thread of its own.

    Args:
        work: The work. It writes no file of PACHA, since a daemon thread may stop at any line
            when the core ends.
        name: What the work asks, for the name of its thread.

    Returns:
        What the work gives or raises, once it has ended.
    """
    answer: Future[T] = Future()

    def run() -> None:
        try:
            answer.set_result(work())
        # pylint: disable-next=broad-exception-caught  # Whoever reads the answer gets the failure.
        except BaseException as failure:  # noqa: BLE001  # Whoever reads the answer gets the failure.
            answer.set_exception(failure)

    threading.Thread(target=run, name=f"pacha-{name}", daemon=True).start()
    return answer
