"""The rules that decide which version of an entry of the catalogue of individuals counts.

An individual and a characteristic change by new records, each of which supersedes the version
it replaces, so the history keeps every earlier version (D-265, D-580). Two experts may replace
one version at once on two computers. The version whose record arrives first counts, and the
other stays in the history marked not counted (UC-49 E3.1, D-370). Every computer orders the
arrivals alike (D-694, D-1091), so every computer shows the same version.

The rules here read no file and no clock, so a test checks them on any set of versions.
"""

import enum
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.values import ArrivalKey, MultilingualText


class PhotoChange(enum.StrEnum):
    """What one record does to one reference photo of an individual (UC-49 main-update.1)."""

    ADDED = "added"
    REMOVED = "removed"
    BEST = "best"


# The order in which the changes of one act apply: the new photos first, then the photos she
# replaced leave, then her best photo is marked, as the sequence diagram of update_individual
# orders its messages 4, 5 and 6.
CHANGE_ORDER: dict[PhotoChange, int] = {
    PhotoChange.ADDED: 0,
    PhotoChange.REMOVED: 1,
    PhotoChange.BEST: 2,
}


@dataclass(frozen=True, slots=True)
class CatalogueVersion:
    """One version of an individual or a characteristic, as the module's file keeps it.

    Attributes:
        record: The identifier of the version's record.
        number: The version's number: 1 for the record that creates the entry.
        supersedes: The record of the version that this one replaces; None for the creation.
        arrival: Where the record arrived; None while it waits in its author's outbox.
        counts: False when its arrival lost to an earlier one, such as a code that another
            individual took first (UC-49 E1.1) or a deletion that a sighting reached the cloud
            before (UC-49 E2.1).
    """

    record: RecordId
    number: int
    supersedes: RecordId | None
    arrival: ArrivalKey | None
    counts: bool = True


def chain_of(versions: Iterable[CatalogueVersion]) -> tuple[CatalogueVersion, ...]:
    """Give the versions that count, from the creation to the version that the catalogue shows.

    The chain first follows the arrived versions. Of the versions that replace one version, the
    one that arrived first counts, so a later rival is overtaken. The chain then follows the
    versions that still wait on this computer, because their author sees her own act at once
    (D-577). A waiting version that replaces an overtaken one stays out, since the arrivals
    already decided against it.

    Args:
        versions: Every version of one entry that the module's file keeps, in any order.

    Returns:
        The chain, oldest first; empty when no creation counts.
    """
    children: dict[RecordId | None, list[CatalogueVersion]] = {}
    for version in versions:
        if version.counts:
            children.setdefault(version.supersedes, []).append(version)
    chain: list[CatalogueVersion] = []
    seen: set[RecordId] = set()
    parent: RecordId | None = None
    for arrived in (True, False):
        while True:
            candidates = [
                v
                for v in children.get(parent, ())
                if (v.arrival is not None) == arrived and v.record not in seen
            ]
            if not candidates:
                break
            head = _first(candidates)
            chain.append(head)
            seen.add(head.record)
            parent = head.record
    return tuple(chain)


def _first(candidates: list[CatalogueVersion]) -> CatalogueVersion:
    # Arrived versions compare by arrival, the order every computer shares (D-1091). One
    # computer writes its waiting versions one after another, so the identifier, which starts
    # with the trusted time, gives their order (D-580). A list holds one kind or the other.
    arrived = [(v.arrival, v.record, v) for v in candidates if v.arrival is not None]
    if arrived:
        return min(arrived, key=lambda item: (item[0], item[1].bytes))[2]
    return min(candidates, key=lambda v: v.record.bytes)


def normal_wording(text: str) -> str:
    """Write a wording as the comparison of two wordings reads it.

    Two wordings are the same when they differ only in letter case, in the Unicode form of
    their accents or in the spaces between words, so «Pale  spectacle marks» is on a list that
    holds «pale spectacle marks» (UC-49 V4.2, D-983).

    Args:
        text: The wording as a person wrote it.

    Returns:
        The wording in its compared form.
    """
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def holds_wording(wording: MultilingualText, text: str) -> bool:
    """Tell whether a characteristic's wording, in any of its languages, is the given text.

    Args:
        wording: The characteristic's wording with its translations.
        text: The wording that an expert gives.

    Returns:
        True when the original or a translation is the same wording.
    """
    wanted = normal_wording(text)
    return any(
        normal_wording(written) == wanted
        for written in (wording.original, *wording.translations.values())
    )
