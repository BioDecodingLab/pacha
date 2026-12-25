"""What the restart of a run reads of the sequences in the module's file (UC-14 V8, D-833)."""

import json
import sqlite3
import uuid
from collections.abc import Iterable

from pacha.models.runs import run_detector
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole
from pacha.shared_kernel.identifiers import InferenceRunId, MediaId, ModelId, SequenceId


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


def lost_a_sequence(connection: sqlite3.Connection, run: InferenceRunId) -> bool:
    """Tell whether a regrouping removed a sequence that a run was sent.

    The core asks after every call of the window while the run works, so the read goes from the
    run's own sequences to the removed ones by index. The words CROSS JOIN keep SQLite to that
    order, since the removed sequences grow with the store (D-1114).

    Args:
        connection: The module's own file.
        run: The run.

    Returns:
        True when a record removed at least one of them, whichever computer made it (D-833).
    """
    found = connection.execute(
        "SELECT 1 FROM run_sequence AS sent CROSS JOIN removed_sequence AS gone"
        " WHERE sent.inference_run = ? AND gone.sequence = sent.sequence LIMIT 1",
        (str(run),),
    ).fetchone()
    return found is not None


def withdrawn_sequences(connection: sqlite3.Connection) -> frozenset[SequenceId]:
    """Give the sequences that are withdrawn from annotation (D-302).

    Args:
        connection: The module's own file.

    Returns:
        The sequences.
    """
    return _sequences(connection.execute("SELECT sequence FROM withdrawn_sequence"))


def coming_from_other_runs(
    connection: sqlite3.Connection,
    detector: ModelId,
    classifiers: frozenset[ModelId],
    sent: Iterable[SequenceId],
) -> frozenset[SequenceId]:
    """Give the sequences new to a run whose results another run is still to give.

    Another run gives them when it uses the usual settings, sends its sequences to the same
    detector and to every classifier of the run that asks, and is neither Finished nor Failed,
    such as a run that an earlier restart made here or one of the computer that regrouped. A run
    sends to one detector, the one that ``run_detector`` picks, so a comparison detector that
    ``model_use`` also lists gets no result (UR4 of docs/design/models-and-datasets.md). A
    Finished run holds results only for what it covered, and a Failed run writes no proposal
    (D-570, D-835).

    A sequence that the run was already sent is never given: the other run may be interrupted
    and then never give it a result.

    Args:
        connection: The module's own file.
        detector: The detector of the run that asks.
        classifiers: The classifiers of the run that asks.
        sent: The sequences that the run that asks was sent.

    Returns:
        The sequences.
    """
    unfinished = connection.execute(
        "SELECT id FROM inference_run WHERE uses_usual_settings AND state NOT IN (?, ?)",
        (InferenceRunState.FINISHED.value, InferenceRunState.FAILED.value),
    ).fetchall()
    sending = [
        str(run)
        for (run,) in unfinished
        if run_detector(detectors_of_run(connection, str(run))) == detector
        and classifiers <= classifiers_of_run(connection, str(run))
    ]
    rows = connection.execute(
        "SELECT sequence FROM run_sequence WHERE inference_run IN (SELECT value FROM json_each(?))",
        (json.dumps(sending),),
    )
    return _sequences(rows).difference(sent)


def classifiers_of_run(connection: sqlite3.Connection, run: str) -> frozenset[ModelId]:
    """Give the classifiers that a run sends to the worker.

    Args:
        connection: The module's own file.
        run: The run's identifier, as the file writes it.

    Returns:
        The classifiers.
    """
    rows = connection.execute(
        "SELECT model FROM model_use WHERE inference_run = ? AND names_boxes", (run,)
    )
    return frozenset(ModelId(uuid.UUID(str(row[0]))) for row in rows)


def detectors_of_run(
    connection: sqlite3.Connection, run: str
) -> list[tuple[ModelId, ModelUseRole]]:
    """Give the detectors that a run lists, without its species models.

    Args:
        connection: The module's own file.
        run: The run's identifier, as the file writes it.

    Returns:
        Each detector with its role, of which ``run_detector`` picks the one that runs.
    """
    rows = connection.execute(
        "SELECT model_use.model, model_use.role FROM model_use"
        " JOIN detector ON detector.id = model_use.model WHERE model_use.inference_run = ?",
        (run,),
    )
    return [(ModelId(uuid.UUID(str(model))), ModelUseRole(str(role))) for model, role in rows]


def _sequences(rows: Iterable[tuple[object, ...]]) -> frozenset[SequenceId]:
    return frozenset(SequenceId(uuid.UUID(str(row[0]))) for row in rows)
