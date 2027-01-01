"""The order in which a camera numbered the files of a card (MI16).

Media's import rules order a card's files by it, and MediaView reads the stretches of unrecoverable
time by it too, so the rule exists once, in the kernel that both may import (D-1057, D-981).
"""

import datetime as dt
import re
from collections.abc import Iterable, Mapping
from typing import Final

_DIGITS: Final = re.compile(r"(\d+)")

# A camera that names each file by the month and day it wrote and then a counter that runs across
# the card (MMDDNNNN) is numbered by the counter. The date inside the name cannot give the order:
# a clock that stopped at 1 January 2019 (UC-14 E4) or a card that crosses a new year would sort
# the later files first, and the rules that rest on the numbering (D-664, D-1094) would read them
# as the card's first files or last file.
_DATED_COUNTER: Final = re.compile(r"(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])([0-9]{4})")


def path_on_card(store_path: str, file_name: str) -> str:
    """Give the path that a recorded file had inside its card folder, under the camera's own name.

    The local store keeps a file under a name of its own when another medium already held its path
    (MR9 in docs/design/media.md; D-1114). The added part of the fingerprint holds digits that the
    camera never wrote, and the counter then stands in two names of one folder, as it does after a
    wrap. The camera's numbering therefore reads this path, never the store's (MI36 there).

    Args:
        store_path: The path of the file's copy in the local store, which starts with the card's
            folder, such as ``CAM03_R4/DCIM/IMG_0042-9f3a61c0.JPG``.
        file_name: The name that the camera gave the file, such as ``IMG_0042.JPG``.

    Returns:
        The path, such as ``DCIM/IMG_0042.JPG``.
    """
    folder, slash, _ = store_path.partition("/")[2].rpartition("/")
    return f"{folder}{slash}{file_name}"


def natural_key(path: str) -> tuple[tuple[int, int | str], ...]:
    """Order file paths as a camera numbers them: IMG_9 before IMG_10.

    A file name that holds eight digits as MMDDNNNN, a month, a day and a counter of four digits,
    is the form of the cameras that write the date they took the file and then a counter that runs
    across the card. Such a name compares by its counter first and its date second, so a stopped
    clock or a new year leaves the files in the order the camera took them. The form is read only
    in the file's own name, never in a folder's name. A plain counter of eight digits reads as such
    a date only from 01010000, above a million files, while a season holds up to 390,000 (QA-6),
    so every camera takes this reading (D-1114). A counter that wraps after 9999 repeats in its
    folder, and camera_numbering then orders that folder by the camera's times.

    Args:
        path: A file's path inside the card folder, with «/» between folders.

    Returns:
        A key that compares the digit runs as numbers and the rest as text.
    """
    name_start = path.rfind("/") + 1
    key: list[tuple[int, int | str]] = []
    offset = 0
    for index, part in enumerate(_DIGITS.split(path)):
        if index % 2 == 1:
            key.extend(_digit_key(part, dated=offset >= name_start))
        elif part:
            key.append((1, part.lower()))
        offset += len(part)
    return tuple(key)


def _digit_key(run: str, *, dated: bool) -> list[tuple[int, int]]:
    """Key one run of digits: its number, or the counter and then the date of a dated name.

    Args:
        run: The digits.
        dated: Whether the run lies in a file's own name, where MMDDNNNN may be the camera's form.

    Returns:
        The key parts of the run.
    """
    form = _DATED_COUNTER.fullmatch(run) if dated else None
    if form is None:
        return [(0, int(run))]
    month, day, counter = form.groups()
    return [(0, int(counter)), (0, int(month) * 100 + int(day))]


def wrapped_folders(paths: Iterable[str]) -> frozenset[str]:
    """Find the folders of a card whose camera counter ran past 9999 and started again.

    A camera that names its files MMDDNNNN starts its counter at the card's first file, so two
    names of one folder with the same counter show that the counter wrapped. Only the file's own
    name carries the counter, as natural_key reads it, and a counter repeated in two folders
    shows nothing, since each folder may start its own counter (MI16).

    Args:
        paths: The paths of the card's files inside the card folder, with «/» between folders.

    Returns:
        The folder part of each wrapped folder's paths, «» for the card folder itself.
    """
    seen: set[tuple[str, int]] = set()
    wrapped: set[str] = set()
    for path in paths:
        folder, _, name = path.rpartition("/")
        counter = _counter_of(name)
        if counter is None:
            continue
        if (folder, counter) in seen:
            wrapped.add(folder)
        seen.add((folder, counter))
    return frozenset(wrapped)


def _counter_of(name: str) -> int | None:
    """Give the counter of a file name of the form MMDDNNNN, from its first such run of digits.

    Args:
        name: The file's own name, without its folders.

    Returns:
        The four-digit counter, or None when no run of the name reads as MMDDNNNN.
    """
    for run in _DIGITS.findall(name):
        form = _DATED_COUNTER.fullmatch(run)
        if form is not None:
            return int(form.group(3))
    return None


def camera_numbering(times: Mapping[str, dt.datetime | None]) -> list[str]:
    """Order a card's files as the camera numbered them, by camera time in a wrapped folder.

    Every folder keeps the order of natural_key, except a folder whose counter wrapped. Its
    repeated counters would put the files after the wrap among the earliest ones, so its files
    with a time take that folder's places in the order of their camera times. A file without a
    time keeps its place, and two files of one time keep the order of their names. The camera's
    time is the only order left in such a folder, and a failed clock can break it, so the
    arrival photo rule offers no photo that rests on that order, and plan_times finds no first
    photo or jump in it (MI16, D-1094).

    Args:
        times: The camera time of each file of the card, by its path; None for a file without a
            readable time.

    Returns:
        The paths in the camera's numbering.
    """
    ordered = sorted(times, key=natural_key)
    wrapped = wrapped_folders(ordered)
    timed = {path: time for path, time in times.items() if time is not None}
    places: dict[str, list[int]] = {}
    for place, path in enumerate(ordered):
        folder = path.rpartition("/")[0]
        if folder in wrapped and path in timed:
            places.setdefault(folder, []).append(place)
    for slots in places.values():
        by_time = sorted((ordered[slot] for slot in slots), key=timed.__getitem__)
        for slot, path in zip(slots, by_time, strict=True):
            ordered[slot] = path
    return ordered
