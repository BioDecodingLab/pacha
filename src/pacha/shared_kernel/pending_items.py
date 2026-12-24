"""How an item of a person's home is made, whichever module holds the work that waits (UC-51).

Several modules give items to one home, and the shell ranks them side by side (D-1038). The days
of a wait must therefore count by one rule, which ``PendingItems`` holds. For example, a doubt
answered three days ago and a member who signed up three days ago both waited 3 days.
"""

import datetime as dt
from dataclasses import dataclass

from pacha.shared_kernel.dtos import PendingItem
from pacha.shared_kernel.enumerations import ItemWarning, PendingItemKind


@dataclass(frozen=True, slots=True)
class PendingItems:
    """Makes the items of one home as they stand at one instant.

    Attributes:
        now: The trusted time, from which the days of a wait count (D-371).
    """

    now: dt.datetime

    def item(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword for each fact of an item.
        self,
        kind: PendingItemKind,
        count: int,
        *,
        since: dt.datetime | None = None,
        time_limit: dt.datetime | None = None,
        subject: str | None = None,
        warning: ItemWarning | None = None,
    ) -> PendingItem:
        """Make an item, whose facts that the work lacks stay empty.

        Args:
            kind: The kind of work.
            count: How many things wait.
            since: The instant from which the work waits, or None for work that counts no days.
            time_limit: The instant at which the work ends for her.
            subject: What names the one thing that the item opens.
            warning: What the home warns of beside the count.

        Returns:
            The item, with the whole days that passed since the work began to wait.
        """
        # The instant may lie ahead of a clock that ran offline (D-371), and no wait is negative.
        waited = None if since is None else max((self.now - since).days, 0)
        return PendingItem(
            kind=kind,
            count=count,
            waited_days=waited,
            time_limit=time_limit,
            subject=subject,
            warning=warning,
        )
