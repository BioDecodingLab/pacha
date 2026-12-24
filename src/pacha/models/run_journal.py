"""The journal of each inference run that works on this computer (QA-4, D-577).

A power cut loses the boxes that the core holds until a run ends, so the core also appends each
result to a journal file of the run, which only a retry reads: the retried run takes the boxes back
from it, and the worker scores the media that the journal lacks (UR7 of
docs/design/models-and-datasets.md). The journal is no record, since a cancelled or failed run
discards it (D-570).
"""

from collections.abc import Collection
from pathlib import Path

from pydantic import ValidationError

from pacha.models.worker_messages import FROM_WORKER, Detected, MediumUnread
from pacha.shared_kernel.identifiers import InferenceRunId


class RunJournals:
    """The folder of the run journals, which holds one file for each run that works here."""

    def __init__(self, folder: Path) -> None:
        """Keep the folder.

        Args:
            folder: The folder of the journals; it need not exist yet.
        """
        self._folder = folder

    def append(self, run: InferenceRunId, message: Detected | MediumUnread) -> None:
        """Append one result to a run's journal, so a power cut loses no finished medium.

        Args:
            run: The run.
            message: The worker's result for one medium.
        """
        self._folder.mkdir(parents=True, exist_ok=True)
        with self._journal_of(run).open("a", encoding="utf-8") as journal:
            journal.write(message.model_dump_json() + "\n")

    def finished_media(
        self, run: InferenceRunId, media: Collection[Path]
    ) -> dict[Path, Detected | MediumUnread]:
        """Give the first journal result of each medium of a run that its journal holds.

        Args:
            run: The run.
            media: The paths of the run's media.

        Returns:
            The result of each medium that the worker finished before the cut.
        """
        # The set is built once, since a run over a survey holds 100,000 media and as many lines.
        listed = set(media)
        kept: dict[Path, Detected | MediumUnread] = {}
        for message in self._journalled(run):
            if message.medium in listed:
                kept.setdefault(message.medium, message)
        return kept

    def discard(self, run: InferenceRunId) -> None:
        """Delete a run's journal, once no retry can continue the run (D-570).

        Args:
            run: The run, whether or not it holds a journal.
        """
        self._journal_of(run).unlink(missing_ok=True)

    def _journalled(self, run: InferenceRunId) -> list[Detected | MediumUnread]:
        """Read the results that a run's journal holds, in the order the worker sent them.

        A line that cannot be read ends the list: a power cut may leave the last line half
        written, and the worker then scores that medium again (D-577). The cut may even fall
        inside a character, as in the folder of a user named «José», so such a character reads as
        a mark that ends its line's JSON.
        """
        journal = self._journal_of(run)
        if not journal.is_file():
            return []
        found: list[Detected | MediumUnread] = []
        for line in journal.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                message = FROM_WORKER.validate_json(line)
            except ValidationError:
                break
            if isinstance(message, Detected | MediumUnread):
                found.append(message)
        return found

    def _journal_of(self, run: InferenceRunId) -> Path:
        return self._folder / f"{run}.jsonl"
