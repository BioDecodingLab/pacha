"""The mark that the check of the cloud store puts on a medium, and how records leave it alone.

The check marks a medium unverified on the computer that finds its file altered or missing, so
that no batch offers it, and no record carries the mark (UC-10 E20.2). The row of the table
«media» then shows the mark, while the finding keeps the state that the records gave. Three rules
keep the mark local:

- A record of the medium that gives the state a time no later than ``last_found_at`` leaves the
  mark in place, whatever state it carries, and so does a record that gives no time.
  ``last_found_at`` dates the latest run on this computer, a check or a download, that found the
  problem. A replay hands the older records again, and a computer that had not yet received a
  restore writes an old one too, so such a record only updates the state that the mark keeps.
  A record that gives a later time ends the mark, since an act after that run, such as a
  coordinator's restore, changed the medium. The times of two computers compare, because PACHA's
  clock takes real time from the cloud store (TC-16; D-1056, D-694; UC-10 E20.2; SC4 in
  docs/design/media.md).
- A record that this computer writes from the rows carries the state before the mark, so the
  mark never travels to another computer: the loaders of a regrouping, a clock correction and a
  move read that state, and the grouping of an import takes it from ``kept_by_medium``.
- A restore from the backup records the medium available at the time of the restore, which ends
  the mark on every computer, the restoring one included (UC-14 V5.2).

A file in «Papelera» keeps its state in the row, since a mark would show the file to everyone, and
the finding stands beside it. An erasure ends the mark (GF11 in docs/design/media.md; D-1012).

A mark has one of two owners. The check sets a mark from the whole store, and a download sets a
mark from the one file it fetched. A download that fits lifts only a mark that a download set, so
a coordinator's download of an intact original does not end the mark of an altered members' copy.
A download that finds a problem under the check's mark only dates the mark again, through
``confirm_mark``, and the check stays its owner (SC9 in docs/design/media.md).
"""

import datetime as dt
from typing import Final

import peewee
from pydantic import JsonValue

from pacha.media.store_rules import MARKING, Finding
from pacha.media.tables import MediaRow, StoreFindingRow
from pacha.shared_kernel.enumerations import FileState

_MARKS: Final = sorted(problem.value for problem in MARKING)


def marking_of(medium: str) -> StoreFindingRow | None:
    """Read the finding that marks a medium, inside ``own.bound()``.

    Args:
        medium: The medium's identifier as text.

    Returns:
        The finding, or None when the check keeps no mark on the medium.
    """
    return StoreFindingRow.get_or_none(
        (StoreFindingRow.id == medium) & StoreFindingRow.problem.in_(_MARKS)
    )


def kept_by_medium() -> dict[str, dict[str, JsonValue]]:
    """Give the state columns that the records gave each medium before the check marked it.

    Call it inside ``own.bound()``. A record that this computer writes from the rows takes these
    columns in place of the mark's, so the mark never travels to another computer. The loaders of
    ``pacha.media.records`` and the grouping of an import read it.

    Returns:
        The three columns of the state in the form of a record's body, by medium; a medium
        without a mark has none.
    """
    return {
        finding.id: {
            "file_state": finding.kept_state,
            "file_state_reason": finding.kept_reason,
            "file_state_since": finding.kept_since,
        }
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for finding in StoreFindingRow.select().where(StoreFindingRow.problem.in_(_MARKS))
    }


def write_finding(
    key: str, finding: Finding, found_at: str, *, removed: bool, by_download: bool
) -> None:
    """Write one finding's row, keeping the time and the state that an earlier run kept.

    A finding that marks a medium also shows the mark in the medium's row, and keeps the state
    that the rows held before it. A later run keeps the state, reason and time that the finding
    holds then, which each record that leaves the mark updates. ``found_at``, the row's time,
    stays as the first run set it, and ``last_found_at`` takes the time of every run that writes
    the finding, which is the time that a record must pass to end the mark. Call it inside a
    transaction of the module's file.

    Args:
        key: The row's identifier: the medium for a mark, else the folder and the file's name.
        finding: What the check or the download found.
        found_at: The time of this run, which dates a finding that no earlier run found and
            becomes its ``last_found_at`` in every case.
        removed: Whether the check removed the file in this run.
        by_download: Whether a download sets the mark, which only a download that fits lifts. The
            check writes False, and so takes over a mark that a download set.
    """
    earlier = StoreFindingRow.get_or_none(StoreFindingRow.id == key)
    kept_state = kept_reason = kept_since = None
    if finding.problem in MARKING:
        if earlier is not None and earlier.kept_state is not None:
            kept_state, kept_reason, kept_since = (
                earlier.kept_state,
                earlier.kept_reason,
                earlier.kept_since,
            )
        else:
            medium = MediaRow.get(MediaRow.id == key)
            kept_state, kept_reason, kept_since = (
                medium.file_state,
                medium.file_state_reason,
                medium.file_state_since,
            )
    row = StoreFindingRow(
        id=key,
        problem=finding.problem.value,
        folder=finding.folder.value,
        name=finding.name,
        medium=None if finding.medium is None else str(finding.medium),
        found_at=found_at if earlier is None else earlier.found_at,
        last_found_at=found_at,
        removed=removed or (earlier is not None and earlier.removed),
        by_download=by_download,
        kept_state=kept_state,
        kept_reason=kept_reason,
        kept_since=kept_since,
    )
    row.save(force_insert=earlier is None)
    if finding.problem in MARKING:
        mark(key, row)


def keep_over_record(body: dict[str, JsonValue]) -> None:
    """Change a medium's record body so that it leaves the mark in place, or end the mark.

    A record that gives the state a time no later than the finding's ``last_found_at``, or no
    time, leaves the mark, whatever state it carries: a computer that had not yet received a
    restore writes such a record, and a replay hands the older records again in arrival order
    (D-694). The finding then keeps that record's state, reason and time, so the state that a
    lift gives back follows the records. A record that gives a later time is an act after the
    latest run that found the problem, such as a coordinator's restore, which ends the mark on
    every computer, including a member's, which runs no check that would end it (UC-10 E20.2,
    UC-14 V5).

    Args:
        body: The medium's body, which the handler is about to write as the rows.
    """
    finding = marking_of(str(body["id"]))
    if finding is None:
        return
    state = FileState(str(body["file_state"]))
    # Nobody misses the file of an erased medium, so its erasure ends the mark (UC-10 E20.1).
    if state is FileState.ERASED or _is_later(body["file_state_since"], finding.last_found_at):
        peewee.ModelDelete(StoreFindingRow).where(StoreFindingRow.id == finding.id).execute()
        return
    # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
    StoreFindingRow.update(
        kept_state=body["file_state"],
        kept_reason=body["file_state_reason"],
        kept_since=body["file_state_since"],
    ).where(StoreFindingRow.id == finding.id).execute()
    if state is FileState.IN_THE_RECYCLE_BIN:
        return
    body["file_state"] = FileState.UNVERIFIED.value
    body["file_state_reason"] = finding.problem
    body["file_state_since"] = finding.found_at


def confirm_mark(medium: str, found_at: str) -> None:
    """Date a medium's mark again when a run finds its problem once more, and change nothing else.

    A download that finds a problem under the check's mark changes no other column of the
    finding, so the check stays the mark's owner and the first run's time stays the row's time.
    The time that a record must pass to end the mark moves to this run, since a restore made
    before this run does not make the file whole again (UC-10 E20.2; SC9 in
    docs/design/media.md).

    Args:
        medium: The medium's identifier as text.
        found_at: The time of this run.
    """
    # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
    StoreFindingRow.update(last_found_at=found_at).where(StoreFindingRow.id == medium).execute()


def mark(medium: str, finding: StoreFindingRow) -> None:
    """Show a finding's mark in the medium's row.

    Args:
        medium: The medium's identifier as text.
        finding: The finding that marks the medium.
    """
    # A file in «Papelera» is in no batch already, and showing it unverified would show it to
    # everyone, while only coordinators may see it (D-1012).
    if finding.kept_state == FileState.IN_THE_RECYCLE_BIN.value:
        return
    # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
    MediaRow.update(
        file_state=FileState.UNVERIFIED.value,
        file_state_reason=finding.problem,
        file_state_since=finding.found_at,
    ).where(MediaRow.id == medium).execute()


def lift(medium: str) -> None:
    """End a medium's mark: give the row the state that the records gave, and drop the finding.

    Args:
        medium: The medium's identifier as text.
    """
    finding = marking_of(medium)
    if finding is not None:
        _end(finding)


def lift_download_mark(medium: str) -> None:
    """End a medium's mark when a download set it, and leave a mark that the check set.

    A coordinator's download reads the coordinators' folder first, so an intact original there
    says nothing about the members' copy that the check found altered (UC-10 E20.2).

    Args:
        medium: The medium's identifier as text.
    """
    finding = marking_of(medium)
    if finding is not None and finding.by_download:
        _end(finding)


def _end(finding: StoreFindingRow) -> None:
    """Give the row of a marked medium the state that the records gave, and drop the finding."""
    # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
    MediaRow.update(
        file_state=finding.kept_state,
        file_state_reason=finding.kept_reason,
        file_state_since=finding.kept_since,
    ).where(MediaRow.id == finding.id).execute()
    peewee.ModelDelete(StoreFindingRow).where(StoreFindingRow.id == finding.id).execute()


def _is_later(since: JsonValue, last_found_at: str) -> bool:
    """Tell whether a record gives the state a time later than the finding's ``last_found_at``.

    A record written from rows that a run saw gives the state a time before that run, so only an
    act after the latest run gives a later one. A record that gives no time carries the import's
    own state, which any act's time follows.
    """
    if since is None:
        return False
    return dt.datetime.fromisoformat(str(since)) > dt.datetime.fromisoformat(last_found_at)
