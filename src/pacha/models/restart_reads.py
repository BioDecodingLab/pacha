"""What the restart of a run reads of the sequences in the module's file (UC-14 V8, D-833)."""

import json
import sqlite3
import uuid
from collections.abc import Iterable

from pacha.models.runs import run_detector
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole
from pacha.shared_kernel.identifiers import MediaId, ModelId, SequenceId


def sequences_holding(
    connection: sqlite3.Connection, media: Iterable[MediaId]
) -> frozenset[SequenceId]:
    """Give the sequences that hold some media now, after any regrouping.

    Args:
        connection: The module's own file.
        media: The media.

    Returns:
        The sequences.
    """
    rows = connection.execute(
        "SELECT DISTINCT sequence FROM imported_medium"
        " WHERE id IN (SELECT value FROM json_each(?))",
        (json.dumps([str(medium) for medium in media]),),
    )
    return _sequences(rows)


def removed_sequences(connection: sqlite3.Connection) -> frozenset[SequenceId]:
    """Give the sequences that a record removed, such as by a regrouping.

    Args:
        connection: The module's own file.

    Returns:
        The sequences.
    """
    return _sequences(connection.execute("SELECT sequence FROM removed_sequence"))


def withdrawn_sequences(connection: sqlite3.Connection) -> frozenset[SequenceId]:
    """Give the sequences that are withdrawn from annotation (D-302).

    Args:
        connection: The module's own file.

    Returns:
        The sequences.
    """
    return _sequences(connection.execute("SELECT sequence FROM withdrawn_sequence"))


def coming_from_other_runs(
    connection: sqlite3.Connection, detector: ModelId, sent: Iterable[SequenceId]
) -> frozenset[SequenceId]:
    """Give the sequences new to a run whose detector result another run is still to give.

    Another run gives that result when it uses the usual settings, sends its sequences to the
    same detector and is neither Finished nor Failed, such as a run that an earlier restart made
    here or one of the computer that regrouped. A run sends to one detector, the one that
    ``run_detector`` picks, so a comparison detector that ``model_use`` also lists gets no result
    (UR4 of docs/design/models-and-datasets.md). A Finished run holds results only for what it
    covered, and a Failed run writes no proposal (D-570, D-835).

    A sequence that the run was already sent is never given: the other run may be interrupted
    and then never give it a result.

    Args:
        connection: The module's own file.
        detector: The detector of the run that asks.
        sent: The sequences that the run that asks was sent.

    Returns:
        The sequences.
    """
    unfinished = connection.execute(
        "SELECT id FROM inference_run WHERE uses_usual_settings AND state NOT IN (?, ?)",
        (InferenceRunState.FINISHED.value, InferenceRunState.FAILED.value),
    ).fetchall()
    sending = [
        str(run) for (run,) in unfinished if _detector_of_run(connection, str(run)) == detector
    ]
    rows = connection.execute(
        "SELECT sequence FROM run_sequence WHERE inference_run IN (SELECT value FROM json_each(?))",
        (json.dumps(sending),),
    )
    return _sequences(rows).difference(sent)


def _detector_of_run(connection: sqlite3.Connection, run: str) -> ModelId | None:
    rows = connection.execute(
        "SELECT model_use.model, model_use.role FROM model_use"
        " JOIN detector ON detector.id = model_use.model WHERE model_use.inference_run = ?",
        (run,),
    )
    return run_detector((ModelId(uuid.UUID(str(row[0]))), ModelUseRole(row[1])) for row in rows)


def _sequences(rows: Iterable[tuple[object, ...]]) -> frozenset[SequenceId]:
    return frozenset(SequenceId(uuid.UUID(str(row[0]))) for row in rows)
