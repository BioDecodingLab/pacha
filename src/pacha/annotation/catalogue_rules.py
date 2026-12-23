"""The rules that shape what the catalogue of individuals shows, apart from any file (UC-49).

The reads of pacha.annotation.catalogue_reads give rows, and the service joins them with what
the other modules hold. The rules here decide the code that PACHA proposes when one is taken,
which files a reader can open, and which flanks of an animal have no photo to open. Each rule
takes values and gives a value, so a test reads it without a file (C15 of D-1066).
"""

import re
from collections.abc import Iterable
from typing import Final

from pacha.shared_kernel.enumerations import FileState, Flank

# A code such as «Oso andino 4» or «OA-007» ends in the number that counts the individuals.
_NUMBERED: Final = re.compile(r"(?P<stem>.*?)(?P<number>[0-9]+)\Z", re.DOTALL)
# Every member opens a file that is available. A coordinator also opens one that waits in
# «Papelera» or that she keeps marked «retener» (D-1012, D-968). Nobody opens any other.
_OPEN_TO_ALL: Final = frozenset({FileState.AVAILABLE})
_OPEN_TO_COORDINATORS: Final = _OPEN_TO_ALL | {FileState.IN_THE_RECYCLE_BIN, FileState.RETAINED}


def next_code(taken: str, held: Iterable[str]) -> str:
    """Propose the next code that no individual ever held, after the code that is taken (E1).

    Codes that share the taken code's text before its final number form one series, such as
    «Oso andino 1» to «Oso andino 3», whose next code is «Oso andino 4». The proposal follows
    the greatest number of the series and never fills a gap, since a code is never given again
    (I-16). A code with no final number starts a series of its own at 2.

    Args:
        taken: The code that an expert gave and that an individual holds.
        held: Every code that any individual of the organisation holds, merged and deleted ones
            included.

    Returns:
        The proposed code, with the zeros that pad the taken code's number.
    """
    given = _NUMBERED.match(taken)
    stem = f"{taken} " if given is None else given["stem"]
    width = 1 if given is None else len(given["number"])
    numbers = [
        int(found["number"])
        for code in held
        if (found := _NUMBERED.match(code)) is not None and found["stem"] == stem
    ]
    return f"{stem}{max(numbers, default=1) + 1:0{width}d}"


def openable(state: FileState, *, coordinator: bool) -> bool:
    """Tell whether a reader can open a file in this state (D-1012, D-968).

    Args:
        state: The state of the file.
        coordinator: Whether the reader holds the coordinator's role.

    Returns:
        True for an available file, and for a coordinator also one in «Papelera» or «retener».
    """
    return state in (_OPEN_TO_COORDINATORS if coordinator else _OPEN_TO_ALL)


def flanks_without_photo(
    photos: Iterable[tuple[Flank, FileState]], *, coordinator: bool
) -> frozenset[Flank]:
    """Give the flanks that no reference photo shows in a file the reader can open (UC-49 V3).

    Args:
        photos: The flank of each reference photo, with the state of its file.
        coordinator: Whether the reader holds the coordinator's role, who also opens a file in
            «Papelera» or marked «retener» (D-1012).

    Returns:
        The flanks with no photo to open; both for an individual with no photo.
    """
    return frozenset(Flank) - {
        flank for flank, state in photos if openable(state, coordinator=coordinator)
    }
