"""The sequences that wait for the run after their import, and the media of the sequences of a run.

The subscriber of the module marks each sequence that this computer grouped as owed a run
(pacha.models.subscriber). The line of runs reads the marks and the media here, and it marks the
sequences taken once the record of their run is out (pacha.models.classification, D-833).
"""

import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Sequence
from pathlib import Path
from typing import Final

from pacha.models.line_runs import LineMedium
from pacha.models.restart_reads import classifiers_of_run, detectors_of_run
from pacha.models.runs import run_detector
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, MediaId, ModelId, PersonId, SequenceId
from pacha.shared_kernel.paths import joined

# A sequence withdrawn from annotation is owed no run, whichever record came first. Its mark stays,
# since the arrival check may refuse the withdrawal, and the sequence then waits again (D-302,
# D-370).
_WAITING: Final = (
    " FROM classification_owed AS owed WHERE owed.taken = 0 AND NOT EXISTS"
    " (SELECT 1 FROM withdrawn_sequence AS gone WHERE gone.sequence = owed.sequence)"
)


def a_sequence_waits(connection: sqlite3.Connection) -> bool:
    """Tell whether any sequence still waits for the run after its import.

    A look asks after each call of the window, and a card may wait days for the weights of its
    detector. The answer reads the first waiting row alone, whatever the number of rows (QA-6).

    Args:
        connection: The module's own file.

    Returns:
        True when at least one waits.
    """
    # The text joins constants of this module alone, so nobody can write SQL into it.
    query = f"SELECT 1{_WAITING} LIMIT 1"
    return connection.execute(query).fetchone() is not None


def owed_sequences(connection: sqlite3.Connection) -> dict[SequenceId, PersonId]:
    """Read the sequences that no run after an import took, with the person who grouped each.

    An update that changes the module's tables replaces its file, which loses the taken marks. The
    replay marks as owed again each sequence whose Sequence record still waits for its arrival (S2
    of D-1061), so ``served_sequences`` tells which of them a run already serves.

    Args:
        connection: The module's own file.

    Returns:
        The person who grouped each owed sequence, by the sequence.
    """
    # The text joins constants of this module alone, so nobody can write SQL into it.
    query = f"SELECT owed.sequence, owed.grouped_by{_WAITING}"
    return {
        SequenceId(uuid.UUID(str(sequence))): PersonId(uuid.UUID(str(author)))
        for sequence, author in connection.execute(query)
    }


def served_sequences(
    connection: sqlite3.Connection, detector: ModelId, classifiers: frozenset[ModelId]
) -> frozenset[SequenceId]:
    """Give the owed sequences that need no run of the current models (D-833, D-835).

    A sequence needs none once the detector and each classifier are served, by one run or by
    several. A run serves a classifier when it sends the classifier to the worker and serves the
    detector by the rule below. A run of a named species model that lacks the current one thus
    leaves the sequence owed to the current one.

    Two kinds of run serve a sequence for the detector, each with the usual settings (IR18 of
    docs/design/models-and-datasets.md):

    - A run whose detector was current when the run started stands for the run after the import,
      however it ended, since a person may have cancelled it on purpose.
    - A run of a detector that a person named serves the sequence only once that detector is the
      current one. It then counts when the sequence holds its result or still waits for it.

    A recompute serves none, since its proposals never are the usual ones.

    Args:
        connection: The module's own file.
        detector: The current detector.
        classifiers: The classifiers of the run after the import.

    Returns:
        The sequences, which a second run of these models would give each proposal twice.
    """
    # The read goes from the owed sequences to their runs by index, because the runs of a season
    # list far more sequences than a card brings. CROSS JOIN keeps SQLite to that order.
    rows = connection.execute(
        "SELECT sent.inference_run, sent.sequence FROM classification_owed AS owed"
        " CROSS JOIN run_sequence AS sent WHERE owed.taken = 0 AND sent.sequence = owed.sequence"
    )
    sent: defaultdict[str, set[str]] = defaultdict(set)
    for run, sequence in rows:
        sent[str(run)].add(str(sequence))
    served: dict[ModelId, set[str]] = {model: set() for model in (detector, *classifiers)}
    for run, sequences in sent.items():
        found = _served_by(connection, run, sequences, detector)
        for model in {detector, *classifiers_of_run(connection, run)} & served.keys():
            served[model] |= found
    held = set.intersection(*served.values())
    return frozenset(SequenceId(uuid.UUID(sequence)) for sequence in held)


def _served_by(
    connection: sqlite3.Connection, run: str, sent: set[str], detector: ModelId
) -> set[str]:
    """Give which of the sequences that a run was sent it serves, by the rule of IR18."""
    ((state, usual, covered),) = connection.execute(
        "SELECT state, uses_usual_settings, covered_sequences FROM inference_run WHERE id = ?",
        (run,),
    )
    if not usual:
        return set()
    # Only the role of a detector counts, since a person may also name a species model, which runs
    # beside the current detector (UC-33 V3).
    detectors = detectors_of_run(connection, run)
    if ModelUseRole.NAMED not in {role for _, role in detectors}:
        return sent
    if run_detector(detectors) != detector or state == InferenceRunState.FAILED:
        return set()
    # A finished run holds results only for what it covered, such as no unreadable photo.
    return sent & set(json.loads(str(covered))) if state == InferenceRunState.FINISHED else sent


def take_sequences(own: OwnFile, sequences: Iterable[SequenceId]) -> None:
    """Mark sequences as taken, so no later look reads them again.

    The line marks them once their run's record is out. A cut between the two leaves them owed, and
    the next look finds them in the record of that run, so each gets exactly one run.

    Args:
        own: The module's own file, open for writing.
        sequences: The sequences.
    """
    taken = [(str(sequence),) for sequence in sequences]
    if not taken:
        return
    with own.transaction() as connection:
        connection.executemany("UPDATE classification_owed SET taken = 1 WHERE sequence = ?", taken)


class LineMedia:
    """Finds the media of sequences whose copy lies in this computer's store."""

    def __init__(
        self,
        own: OwnFile,
        store: Path,
        left_out: Callable[[Sequence[SequenceId]], Collection[MediaId]],
        camera_order: Callable[[Sequence[SequenceId]], Sequence[MediaId]],
    ) -> None:
        """Keep where the media are listed, where their copies lie, and what Media says of them.

        Args:
            own: The module's own file.
            store: The folder of Media's local store (TC-11).
            left_out: The media of some sequences that no run reads, such as those in «Papelera»,
                whose copies the store still holds (D-956).
            camera_order: The media of some sequences in the order that their camera took them.
        """
        self._own = own
        self._store = store
        self._left_out = left_out
        self._camera_order = camera_order

    def by_card(self, sequences: Iterable[SequenceId]) -> dict[CardId, list[LineMedium]]:
        """Give the media of some sequences under the card that each came from.

        Args:
            sequences: The sequences.

        Returns:
            The media of each card, in the order of their paths.
        """
        found: dict[CardId, list[LineMedium]] = defaultdict(list)
        for medium, card in self._with_cards(sequences):
            found[card].append(medium)
        return found

    def of(self, sequences: Iterable[SequenceId]) -> list[LineMedium]:
        """Give the media of some sequences.

        Args:
            sequences: The sequences.

        Returns:
            The media, in the order of their paths.
        """
        return [medium for medium, _ in self._with_cards(sequences)]

    def _with_cards(self, sequences: Iterable[SequenceId]) -> list[tuple[LineMedium, CardId]]:
        # The media come in the order of their paths whatever the order of the sequences, so every
        # sheet of a run lists them in one fixed order and the worker scores them the same way each
        # time (UR5 of docs/design/models-and-datasets.md).
        found: list[tuple[LineMedium, CardId]] = []
        sequences = tuple(sequences)
        aside = set(self._left_out(sequences))
        places = {medium: place for place, medium in enumerate(self._camera_order(sequences))}
        for sequence in sequences:
            rows = self._own.connection.execute(
                "SELECT id, card, store_path FROM imported_medium WHERE sequence = ?"
                " ORDER BY store_path",
                (str(sequence),),
            ).fetchall()
            for medium, card, store_path in rows:
                path = joined(self._store, str(store_path))
                identifier = MediaId(uuid.UUID(str(medium)))
                # A cancelled import removes the copies of the files it took back, so only the
                # media whose copy stays in the store are sent (UC-14 V15).
                if path.is_file() and identifier not in aside:
                    # A medium that Media's file lacks goes after the others, in path order.
                    place = places.setdefault(identifier, len(places))
                    sent = LineMedium(identifier, sequence, path, place)
                    found.append((sent, CardId(uuid.UUID(str(card)))))
        return sorted(found, key=lambda item: str(item[0].path))
