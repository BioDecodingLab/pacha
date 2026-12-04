"""Keep pytest on Windows from importing the tests that need the node's POSIX system.

The program runs scripts/check.sh and scripts/nightly.sh only on the node, which runs Linux
(D-1119). Three modules here use what Windows lacks: test_advisory_queue.py and
test_browser_queue.py take fcntl's locks and read /proc, and test_stop_on_signal.py sends
SIGHUP and SIGKILL. Each module asserts that it runs elsewhere than on Windows, so that mypy
skips it when it checks the code as Windows. Importing any of them on Windows would fail, so
GitHub's Windows run of the Python suite collects every module here but these three.
"""

import sys

collect_ignore = (
    ["test_advisory_queue.py", "test_browser_queue.py", "test_stop_on_signal.py"]
    if sys.platform == "win32"
    else []
)
