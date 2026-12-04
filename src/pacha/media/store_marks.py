"""The mark that the check of the cloud store puts on a medium, and how records leave it alone.

The check marks a medium unverified on the computer that finds its file altered or missing, so
that no batch offers it, and no record carries the mark (UC-10 E20.2). The row of the table
«media» then shows the mark, while the finding keeps the state that the records gave. Three rules
keep the mark local:

- A record of the medium that still carries the state before the mark leaves the mark in place,
  and a record that carries another state ends it, since an act changed the medium (D-1056).
- A record that this computer writes from the rows, a grouping, gives the state before the mark,
  so the mark never travels to another computer.
- A restore from the backup lifts the mark before it records the medium available (UC-14 V5.2).
"""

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
    columns in place of the mark's, so the mark never travels to another computer.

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
    key: str, finding: Finding, earlier: StoreFindingRow | None, found_at: str, *, removed: bool
) -> None:
    """Write one finding's row, keeping the time and the state that an earlier run kept.

    A finding that marks a medium also shows the mark in the medium's row.

    Args:
        key: The row's identifier: the medium for a mark, else the folder and the file's name.
        finding: What the check found.
        earlier: The row that an earlier run wrote for the key, or None.
        found_at: The time of this run, which dates a finding that no earlier run found.
        removed: Whether the check removed the file in this run.
    """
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
        removed=removed or (earlier is not None and earlier.removed),
        kept_state=kept_state,
        kept_reason=kept_reason,
        kept_since=kept_since,
    )
    row.save(force_insert=earlier is None)
    if finding.problem in MARKING:
        mark(key, row)


def keep_over_record(body: dict[str, JsonValue]) -> None:
    """Change a medium's record body so that it leaves the mark in place, or end the mark.

    A record made on a computer without the finding carries the state that the records gave, so
    the mark stays and the finding keeps that record's reason and time. A record that carries
    another state, such as «lost» or «borrado», decides the medium's state, so the mark ends.

    Args:
        body: The medium's body, which the handler is about to write as the rows.
    """
    finding = marking_of(str(body["id"]))
    if finding is None:
        return
    if body["file_state"] != finding.kept_state:
        peewee.ModelDelete(StoreFindingRow).where(StoreFindingRow.id == finding.id).execute()
        return
    # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
    StoreFindingRow.update(
        kept_reason=body["file_state_reason"], kept_since=body["file_state_since"]
    ).where(StoreFindingRow.id == finding.id).execute()
    body["file_state"] = FileState.UNVERIFIED.value
    body["file_state_reason"] = finding.problem
    body["file_state_since"] = finding.found_at


def mark(medium: str, finding: StoreFindingRow) -> None:
    """Show a finding's mark in the medium's row.

    Args:
        medium: The medium's identifier as text.
        finding: The finding that marks the medium.
    """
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
    if finding is None:
        return
    # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
    MediaRow.update(
        file_state=finding.kept_state,
        file_state_reason=finding.kept_reason,
        file_state_since=finding.kept_since,
    ).where(MediaRow.id == medium).execute()
    peewee.ModelDelete(StoreFindingRow).where(StoreFindingRow.id == medium).execute()
