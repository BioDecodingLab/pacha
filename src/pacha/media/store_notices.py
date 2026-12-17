"""The notices that the check of the cloud store gives the coordinator whose computer ran it.

A finding is no act, so no record carries it (D-1056), and the Desktop shell lists a notice only
for a record. The check therefore hands the shell each notice through the port ``FindingNotices``
(UC-10 E20.1, E24.1; row SC11 in docs/design/media.md). Each rule here is a pure function over
values, so a test checks it without a file or a store; ``pacha.media.store_check`` reads the rows
and calls the port.

A notice lasts as long as its finding: the occasion that names it holds the time of the run that
first found the problem, so every later run of the same episode names the same notice, and a
problem that returns after the medium was verified again starts a new one (D-890).
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.media.store_rules import Finding, StoreProblem
from pacha.shared_kernel.enumerations import NoticeKind

NOTICE_OF: Final[Mapping[StoreProblem, NoticeKind]] = MappingProxyType(
    {
        StoreProblem.MISSING: NoticeKind.MEDIUM_MISSING_OR_ALTERED,
        StoreProblem.ALTERED: NoticeKind.MEDIUM_MISSING_OR_ALTERED,
        StoreProblem.PLANTED: NoticeKind.UNIMPORTED_FILE,
        # NoticeKind holds no value of its own for a deleted file that came back (D-956). It is a
        # copy that PACHA removed, which is what CopyRemoved names (SC11 in docs/design/media.md).
        StoreProblem.ERASED_AGAIN: NoticeKind.COPY_REMOVED,
    }
)
"""The kind of notice that each problem of the check lists; a new problem adds one row."""


@dataclass(frozen=True, slots=True)
class PhotoName:
    """The name by which a coordinator knows a medium: its file on the card, and the card.

    Attributes:
        file: The file's name on the card, such as ``IMG_0003.JPG``.
        card: The card's label, such as ``CAM03_R1``; None when the card's row is missing.
    """

    file: str
    card: str | None


@dataclass(frozen=True, slots=True)
class FindingNotice:
    """One notice that a finding gives, ready for the shell to list.

    Attributes:
        kind: What the notice is about.
        text: What the notice names, as JSON with the keys ``problem``, ``folder`` and ``name``,
            and ``file`` and ``card`` when the finding concerns a medium of an import. The
            window words each kind in Spanish from these keys, since the core writes no screen
            text (C1 of D-1063).
        occasion: The problem, the finding's key and the time of the run that first found it.
    """

    kind: NoticeKind
    text: str
    occasion: str


def notice_of(key: str, finding: Finding, since: str, photo: PhotoName | None) -> FindingNotice:
    """Make the notice of one finding.

    A medium's notice names the photo as the coordinator knows it, since the store names a file
    by an identifier that she never sees. A planted file has no medium, so its notice names its
    folder and its name, which tell her where it lies (UC-10 E24.1).

    Args:
        key: The finding's row, which names the medium for a mark and the folder and the file's
            name otherwise.
        finding: What the check found.
        since: The time of the run that first found this problem, which stays while the problem
            stands.
        photo: The medium's file and card; None for a file that no import names and for a
            photo that an expert brought, which no card holds.

    Returns:
        The notice, whose occasion is the same for every run of this episode.
    """
    details = {
        "problem": finding.problem.value,
        "folder": finding.folder.value,
        "name": finding.name,
    }
    if photo is not None:
        details["file"] = photo.file
        if photo.card is not None:
            details["card"] = photo.card
    text = json.dumps(details, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return FindingNotice(
        kind=NOTICE_OF[finding.problem],
        text=text,
        occasion=f"{finding.problem.value}|{key}|{since}",
    )
