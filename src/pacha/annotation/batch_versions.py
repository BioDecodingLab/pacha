"""The versions of an annotation batch, its hold off the offer, and the rule that picks both.

A hand-back for a problem with the media holds the batch off the offer until a coordinator
releases it (UC-05 V5, UC-07 V9).

A release of a batch held off the offer is a new ``AnnotationBatch`` record that supersedes the
batch's last version (D-265, D-580). Two coordinators may release one batch on two computers, and
the arrival check may refuse a release, so the versions of one batch reach a computer in any
order. The module's file therefore keeps every later version of a batch in
``annotation_batch_version``, and the batch's row shows what the rule derives from all of them.
Every computer keeps the same versions, so every computer and every replay shows the same row
(D-694, C52 of D-1079).

The hold follows from the rows of the counted hand-backs and from the releases, compared by
arrival (D-1091, the arbiter's ruling of 24 December 2026 under D-1114).

The rule reads no file and no clock, so a test checks it on any set of versions.
"""

import datetime as dt
import sqlite3
import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from pacha.shared_kernel.enumerations import HandBackReason
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BatchId, RecordId
from pacha.shared_kernel.values import ArrivalKey


@dataclass(frozen=True, slots=True)
class BatchVersion:
    """One later version of an annotation batch, as the module's file keeps it.

    Attributes:
        record: The identifier of the version's record.
        supersedes: The record of the version it replaced; the batch's own identifier when it
            replaced the batch's first record.
        held_off_offer: Whether the version holds the batch off the offer; a release clears it.
        counts: True while the record waits or once it counted; False once the arrival check
            refused it.
        arrived: The record's arrival key, or None while the record waits.
    """

    record: RecordId
    supersedes: RecordId
    held_off_offer: bool
    counts: bool
    arrived: ArrivalKey | None = None


@dataclass(frozen=True, slots=True)
class BatchInForce:
    """What an annotation batch's row shows of its versions.

    Attributes:
        held_off_offer: Whether the batch stays off the offer of Take a batch (UC-01).
        record: The version in force, which the next version supersedes; None while the
            batch's first record stands.
    """

    held_off_offer: bool
    record: RecordId | None


def in_force(
    versions: Iterable[BatchVersion], media_holds: Iterable[ArrivalKey] = ()
) -> BatchInForce:
    """Give a batch's hold off the offer and its version in force from its later versions.

    A version that replaces another, directly or through versions that lost, comes after it,
    whatever order the records arrived in. Two rival versions, which replace no version of each
    other, compare by identifier: it starts with the trusted time of the act, so the later act
    wins on every computer (D-371, D-580). The version in force is the last counted version.

    A release that lost had released the hold that stood on the version it replaced, because
    only a held batch is released. That hold stands again when the lost release replaced the
    version in force, since no counted version came after the hold to clear it.

    For example, a batch held off after its version V0 gets two releases of V0, R1 from one
    coordinator and R2 from another. When R1 loses, R2 is in force and the batch stays on the
    offer. Had R2 replaced R1 after a second hold, R2 would come after R1 and release that
    hold, so the loss of R1 would leave R2 in force too.

    A counted hand-back for a problem with the media holds the batch too, until a counted release
    arrives after it. A release that waits has no stamp yet and will get one later than every
    hold that its coordinator saw, so it releases them all. A hand-back that arrives after a
    release holds the batch again, whichever of the two the computer handles first.

    Args:
        versions: Every later version of one batch that the module's file keeps.
        media_holds: The arrival keys of the batch's counted hand-backs for a problem with the
            media.

    Returns:
        The hold and the version in force; with no counted version, the batch's first record
        stands, held off again when a release lost.
    """
    kept = {version.record: version for version in versions}
    counted = [version for version in kept.values() if version.counts]
    replaced = _replaced(counted, kept)
    latest = max(
        (version for version in counted if version.record not in replaced),
        key=lambda version: version.record.bytes,
        default=None,
    )
    in_force_record = None if latest is None else latest.record
    held_again = any(
        not version.counts
        and not version.held_off_offer
        and (in_force_record is None or version.supersedes == in_force_record)
        for version in kept.values()
    )
    held = held_again or _held_by_a_hand_back(media_holds, kept.values())
    if latest is None:
        return BatchInForce(held_off_offer=held, record=None)
    return BatchInForce(held_off_offer=held or latest.held_off_offer, record=latest.record)


def _held_by_a_hand_back(holds: Iterable[ArrivalKey], versions: Iterable[BatchVersion]) -> bool:
    releases = [each for each in versions if each.counts and not each.held_off_offer]
    if any(release.arrived is None for release in releases):
        return False
    latest = max((each.arrived for each in releases if each.arrived is not None), default=None)
    return any(latest is None or hold > latest for hold in holds)


def _arrival(stamp: object, record: object) -> ArrivalKey:
    return ArrivalKey(dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record))))


def _replaced(
    counted: list[BatchVersion], kept: dict[RecordId, BatchVersion]
) -> frozenset[RecordId]:
    # Every version that a counted version replaced, directly or through the versions between
    # them, lost ones included. The walk stops at a version that the file does not hold, such
    # as the batch's first record, and at one already walked, so a forged cycle ends too.
    replaced: set[RecordId] = set()
    for version in counted:
        step = version.supersedes
        while step in kept and step not in replaced:
            replaced.add(step)
            step = kept[step].supersedes
    return frozenset(replaced)


class BatchVersionRows:
    """Keeps the later versions of the annotation batches and shows each batch's version in force.

    A version that waits or counts keeps its row, and one that the arrival check refuses keeps
    it marked as not counting, because the rule reads the lost releases too. Handing a version
    again writes the same rows (C52 of D-1079).
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file, inside the subscriber's transaction.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def keep(self, batch: BatchId, version: BatchVersion) -> None:
        """Keep one later version of a batch, then show the batch's version in force.

        Args:
            batch: The annotation batch that the version names.
            version: The version, as its record and the arrival check give it.
        """
        stamp = None if version.arrived is None else to_column(version.arrived.stamp)
        self._connection.execute(
            "INSERT OR REPLACE INTO annotation_batch_version"
            " (id, batch, supersedes, held_off_offer, counts, arrived_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(version.record),
                str(batch),
                str(version.supersedes),
                int(version.held_off_offer),
                int(version.counts),
                stamp,
            ),
        )
        self.show(batch)

    def show(self, batch: BatchId) -> None:
        """Write the batch's hold and version in force from everything that the file keeps.

        A second handing writes the same values, and a batch that the file holds no row of, such
        as a review batch, changes nothing.

        Args:
            batch: The batch.
        """
        rows = self._connection.execute(
            "SELECT id, supersedes, held_off_offer, counts, arrived_at"
            " FROM annotation_batch_version WHERE batch = ?",
            (str(batch),),
        ).fetchall()
        # A hand-back has a row only once it counted, so each row holds (UC-05 E2, D-370).
        holds = self._connection.execute(
            "SELECT h.arrived_at, h.id FROM hand_back h"
            " JOIN assignment_closing c ON c.id = h.id"
            " JOIN batch_assignment b ON b.id = c.assignment"
            " WHERE b.batch = ? AND h.reason = ?",
            (str(batch), HandBackReason.A_PROBLEM_WITH_THE_MEDIA.value),
        ).fetchall()
        shown = in_force(
            (
                BatchVersion(
                    record=RecordId(uuid.UUID(str(row[0]))),
                    supersedes=RecordId(uuid.UUID(str(row[1]))),
                    held_off_offer=bool(row[2]),
                    counts=bool(row[3]),
                    arrived=None if row[4] is None else _arrival(row[4], row[0]),
                )
                for row in rows
            ),
            [_arrival(stamp, record) for stamp, record in holds],
        )
        self._connection.execute(
            "UPDATE annotation_batch SET held_off_offer = ?, record = ? WHERE id = ?",
            (
                int(shown.held_off_offer),
                None if shown.record is None else str(shown.record),
                str(batch),
            ),
        )
