"""The keys of which the store shows a file that this computer never applied (UC-10 E13, E14, QA-0).

An exchange completes although it applied only some of the files, since it names each other file to
the coordinators and applies the rest (UC-10 E13.1, E14.1). One of those files may hold another
coordinator's removal of a role. The access check must then share nothing, or this computer would
open again the folder that hers closed (``access_check``, ``folder_shares``). Three traces tell of
such a file:

- a gap in the series of a key, because somebody deleted the file or the file has still to arrive;
- a file that waits for its key. A computer's first exchange leaves the files of every key but the
  founder's first one waiting, and the next exchange applies them (UC-10 V6);
- a file whose name tells a place that no applied file holds, or a rejected file whose first line
  does when its name tells none. Anyone who writes in the shared folder can alter a file, cut it
  short or write an older file over it, the former coordinator included. A computer with the
  original uploads it again under a new name, and the altered copy then hides nothing (UC-10
  E13.2).

Anyone there can also leave a file under any key, so each trace names its key. The access check asks
whether a coordinator holds the key (``keys_that_may_end_roles``, D-954).

The last file of a series leaves no trace once somebody deletes it, since no later file names it.
Neither does an altered file under the name of an applied one, which looks like an altered copy of
that one. The access check may then open the folder once more, until the next exchange of a
coordinator's computer that holds the removal.
"""

from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from pacha.synchronisation.exchange_store import (
    OTHER_FOLDER,
    ExchangeStore,
    FileState,
    ReceivedFile,
)
from pacha.synchronisation.file_parts import (
    folder_of_path,
    key_start,
    key_start_in_name,
    number_in_name,
)


@dataclass(frozen=True, slots=True)
class _Place:
    """The place of a record file in a series, as far as a file's name can tell it (D-582).

    Each key numbers one series in each folder, so file 2 of the shared folder and file 2 of the
    coordinators' folder are two files (D-581).

    Attributes:
        folder: The folder of the series.
        key_start: The start of the key that numbers the series.
        number: The file's number.
    """

    folder: str
    key_start: str
    number: int


def keys_with_unapplied_files(store: ExchangeStore, listed: AbstractSet[str]) -> frozenset[str]:
    """Name each key of which the store shows a file that this computer never applied.

    For example, Félix changes one word in the file with which Beatriz removed his coordinator
    role. Greta's computer rejects the file, and this answer names Beatriz's key until her computer
    uploads the original again.

    Args:
        store: The exchange's rows, before the exchange removes any misplaced copy.
        listed: The path of each record file that the exchange found in the store.

    Returns:
        The start of each key, which is all that a file's name tells of it (D-582). A file that
        waits for its stamps counts as applied, since this computer reads its records.
    """
    series = store.numbers_in_series()
    applied = {
        _Place(folder, key_start(key), number)
        for (key, folder), numbers in series.items()
        for number in numbers
    }
    gaps = {key_start(key) for (key, _), numbers in series.items() if len(numbers) < max(numbers)}
    # The rows keep the bytes of a file that waits for its key. It therefore counts although
    # somebody renamed it or took it out of the store.
    waiting = {
        key_start(file.key)
        for file in store.files_in(FileState.WAITING_FOR_KEY)
        if file.key is not None
    }
    rejected = {file.path: file for file in store.files_in(FileState.REJECTED)}
    # Every path is asked, whatever its file's state. An older file written over the act's file
    # passes its check as a copy, and only the name still tells the place of the act.
    places = (_place_of(path, rejected.get(path), applied) for path in listed)
    hidden = {place.key_start for place in places if place is not None and place not in applied}
    return frozenset(gaps | waiting | hidden)


def _place_of(
    path: str, rejected: ReceivedFile | None, applied: AbstractSet[_Place]
) -> _Place | None:
    """Give the place that a listed file should hold, or None when nothing tells it.

    Args:
        path: The file's path in the cloud store.
        rejected: The file's row when it failed the arrival check; None for any other file.
        applied: The place of every file that this computer applied.
    """
    first_line = None if rejected is None else _first_line_place(rejected)
    if rejected is not None and rejected.reason == OTHER_FOLDER and first_line in applied:
        # This is a copy of a file that applied in the folder where it belongs (UC-10 E22).
        return first_line
    # No signature vouches for the first line of a file that failed its check, so an altered line
    # may name the place of another file. The name therefore tells the place first. A file that
    # tells none counts as deleted, and its gap shows once a later file of its series arrives.
    return _named_place(path) or first_line


def _named_place(path: str) -> _Place | None:
    """Give the place that a file's name tells, or None for a name that PACHA did not give."""
    start, number = key_start_in_name(path), number_in_name(path)
    if start is None or number is None:
        return None
    return _Place(folder_of_path(path), start, number)


def _first_line_place(file: ReceivedFile) -> _Place | None:
    """Give the place that a file's first line names, or None when the line does not read."""
    if file.key is None or file.folder is None or file.number is None:
        return None
    return _Place(file.folder, key_start(file.key), file.number)
