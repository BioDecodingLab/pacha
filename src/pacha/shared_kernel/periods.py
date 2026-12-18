"""The window of an export's period in UTC, which every module that reads a scope shares (D-764).

A coordinator picks whole days for an export, and the photos of a deployment carry the times of
that deployment's own offset from UTC. The export, the count of media that show people and the
list of media missing from a computer must cut a scope at the same instants, so the rule lives
here once and no module repeats it.
"""

import datetime as dt

from pacha.shared_kernel.dtos import Period


def period_window(days: Period, utc_offset: dt.timedelta) -> tuple[dt.datetime, dt.datetime]:
    """Give the first and the last instant of a period of days, as a deployment's clock reads them.

    A coordinator picks days, and a deployment's photos carry the times of its own offset from UTC,
    so the period starts at the deployment's midnight of its first day and ends at the last
    microsecond of its last day (QA-7). Both days belong to the period.

    Example: the days 5 and 6 May at an offset of -5 hours run from 05:00 UTC on 5 May to
    04:59:59.999999 UTC on 7 May.

    Args:
        days: The first and the last day of the export's period.
        utc_offset: The offset from UTC at which the deployment writes its times.

    Returns:
        The first and the last instant of the period, in UTC.
    """
    zone = dt.timezone(utc_offset)
    first = dt.datetime.combine(days.start, dt.time.min, tzinfo=zone)
    last = dt.datetime.combine(days.end, dt.time.max, tzinfo=zone)
    return first.astimezone(dt.UTC), last.astimezone(dt.UTC)
