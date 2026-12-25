"""The values that a module's statements bind, as Peewee logs them.

SQLite refuses a statement that binds more values than its limit, so a statement that binds one
value for each file of a season fails on a real card (QA-6). SQLCipher's driver offers no call
that lowers the limit, so a test counts the values of the statements of a small card instead.
"""

import pytest


def most_bound_values(caplog: pytest.LogCaptureFixture) -> int:
    """Count the values of the statement that bound the most.

    Args:
        caplog: The captured log, which holds the lines of the logger «peewee» at DEBUG.

    Returns:
        The count; 0 when Peewee logged no statement.
    """
    # Peewee logs each statement as a pair, its text and its values.
    return max((len(line.msg[1]) for line in caplog.records if line.name == "peewee"), default=0)
