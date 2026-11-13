"""The record envelope and the verdict of the arrival check.

Every act of PACHA is a signed record, and the record is the event between modules (D-265, D-1056).
The kernel holds the envelope once, so every module writes and reads the same form (D-1050).

tools/skeletons writes this file from the class diagram of Synchronisation and membership.
"""

import datetime as dt
from enum import StrEnum

from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId


class Verdict(StrEnum):
    """The verdict of a record's arrival check, which every computer reaches alike.

    A record that passes the check counts. A record that fails stays in the history, marked
    not counted with its reason, and a coordinator may count it after all by a signed act of
    her own (D-370).
    """

    COUNTS = "counts"
    NOT_COUNTED = "not counted"


class Record(FrozenModel):
    """One record: the envelope of eight fields with its body, and the verdict of its arrival.

    Every record has the same envelope: its identifier, a UUID version 7; its type; the version of
    its type; its author; the computer's key, by its full fingerprint; the time it was made; the
    record it supersedes, if any; and its body (D-580). Each computer judges the record when it
    arrives and keeps the verdict with its reason (D-370). A record is the event between modules
    (D-1056).
    """

    identifier: RecordId
    type: str
    version: int
    author: PersonId
    key: ComputerKeyId
    time: dt.datetime
    superseded_record: RecordId | None
    body: dict[str, object]
    verdict: "Verdict"
    reason: str | None
