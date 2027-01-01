"""How many sequences a run finished once the line holds it no more, from its journal (QA-4).

An interrupted run lives in its journal alone. A sequence is finished when the journal holds every
medium of it that the run still reads: a medium that a run leaves out, and one whose copy left this
computer's store, keeps no sequence unfinished (D-956). A journal of 100,000 lines takes a while to
read, so the count is kept until the journal grows.
"""

import uuid
from collections import defaultdict
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from pacha.models.run_journal import RunJournals
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import InferenceRunId, MediaId, SequenceId
from pacha.shared_kernel.paths import joined
from pacha.shared_kernel.views import identifier_list


@dataclass(frozen=True, slots=True)
class _Count:
    """The finished sequences of a run, as counted when its journal had one size.

    Attributes:
        journal_size: The size of the journal in bytes, which grows with each result.
        sequences: The finished sequences.
    """

    journal_size: int
    sequences: int


class JournalledProgress:
    """Counts the finished sequences of a run from its journal."""

    def __init__(
        self,
        own: OwnFile,
        journals: RunJournals,
        media_store: Path,
        left_out: Callable[[Sequence[SequenceId]], Collection[MediaId]],
    ) -> None:
        """Keep where the media are listed, the journals, the copies and what no run reads.

        Args:
            own: The module's own file.
            journals: The journals of the runs.
            media_store: The folder of Media's local store (TC-11).
            left_out: The media of some sequences that no run reads, which the line sends to no
                worker, although the store may still hold their copies (D-956).
        """
        self._own = own
        self._journals = journals
        self._store = media_store
        self._left_out = left_out
        self._counted: dict[InferenceRunId, _Count] = {}

    def sequences_done(
        self, run: InferenceRunId, sent: Callable[[], Collection[SequenceId]]
    ) -> int:
        """Count the sequences of a run whose every medium that it reads the worker finished.

        Args:
            run: The run.
            sent: Reads the sequences that the run was sent. A run may hold 100,000, so only a
                count that the journal's size calls for reads them.

        Returns:
            The finished sequences; 0 for a run with no journal.
        """
        size = self._journals.size_of(run)
        if not size:
            return 0
        counted = self._counted.get(run)
        if counted is None or counted.journal_size != size:
            counted = _Count(size, self._count(run, tuple(sent())))
            self._counted[run] = counted
        return counted.sequences

    def _count(self, run: InferenceRunId, sent: Sequence[SequenceId]) -> int:
        journalled = self._journals.journalled_media(run)
        aside = set(self._left_out(sent))
        # One statement lists the media of every sequence of the run, which may hold 100,000.
        rows = self._own.connection.execute(
            "SELECT id, sequence, store_path FROM imported_medium"
            " WHERE sequence IN (SELECT value FROM json_each(?))",
            (identifier_list(sent),),
        )
        begun: set[str] = set()
        lacking: defaultdict[str, list[Path]] = defaultdict(list)
        for medium, sequence, store_path in rows:
            path = joined(self._store, str(store_path))
            # A result in the journal stays the run's work, even for a medium left out since.
            if path in journalled:
                begun.add(str(sequence))
            elif MediaId(uuid.UUID(str(medium))) not in aside:
                lacking[str(sequence)].append(path)
        # A medium whose copy left the store is not read, so it keeps no sequence unfinished. Only
        # the sequences that the journal begins need a look at their other files.
        return sum(1 for sequence in begun if not any(path.is_file() for path in lacking[sequence]))
