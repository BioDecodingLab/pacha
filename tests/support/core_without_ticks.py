"""The core's own program, whose clock starts no exchange while a test runs.

``python -m tests.support.core_without_ticks`` runs PACHA's core as the window starts it, except
that its clock ticks once a day. The core's own clock ticks once a minute, and a tick exchanges
when five minutes have passed (D-583). On a busy machine, such an exchange could fall between two
steps of a test that takes the drive away, and it would meet the silence before the test's own act
does (UC-01 E6).
"""

import datetime as dt
import sys
from unittest.mock import patch

from pacha.local_api import __main__ as start


def main() -> int:
    """Run the core until its standard input ends.

    Returns:
        The program's exit status, as the core's own entry gives it.
    """
    with patch.object(start, "EXCHANGE_TICK", dt.timedelta(days=1)):
        return start.main()


if __name__ == "__main__":
    sys.exit(main())
