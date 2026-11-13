"""The subscriber of Synchronisation and membership, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike.
"""

from pacha.shared_kernel.values import ArrivalKey


class SynchronisationSubscriber:
    """Reacts to the records that Synchronisation and membership subscribes to (D-1056).

    The subscriber keeps its checkpoint, the arrival position of the last record it handled, in the
    module's own file. It catches up from the record files at every start and handles a record twice
    without effect (C52 of D-1079, D-1091). It keeps one adapter per old version of each record type
    that the module owns (D-1093).
    """

    checkpoint: ArrivalKey
