"""The reads of the service over the dataset versions in the module's own file.

The service only reads its file; the subscriber writes each row from its record (D-1056, D-1057).
These reads are the store roles lines[line_name], datasetVersions[DatasetVersionId] and
begunVersions[parent] of the internal sequence diagrams of UC-08. A version counts as removed once
its removal's record arrived and counts (D-228, D-370).
"""

import datetime as dt
import json
import uuid
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.models.datasets import BegunVersionId, KeptSplit, LineId, Placement
from pacha.shared_kernel.dtos import DatasetVersionMark
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    EvaluationId,
    MediaId,
    PersonId,
    RecordId,
    RetrainingRequestId,
    StationId,
)

# A version leaves the reads that choose it once its removal counts (UC-08 V1.1). Two queries write
# that clause out, since a query built from text would need a check of its own against injection:
# `_VERSION`, which `version` runs, and the extending-version branch of `_USES`. Three reads leave
# the clause out. `line_of` and `kept_split` serve only a parent that the same command also reads
# through `version`, which raises for a removed one, as `generate_dataset_version` does before it
# saves anything; a caller that reads them alone would read a removed version. `numbers_of` keeps
# removed versions on purpose, so that a number never names two versions (D-643).

# The work that rests on a version and keeps it from deletion, one kind per branch (UC-08 V1.1,
# D-216, D-527, D-922). A training run counts in every state, since a run that has not started
# still names the version. A declared training counts through its model while the model exists.
_USES: Final = """
SELECT 'TrainingRun' FROM training_run WHERE dataset_version = :v
UNION ALL SELECT 'Evaluation' FROM evaluation WHERE dataset_version = :v
UNION ALL SELECT 'ModelDeclaringIt' FROM model WHERE declared_version = :v
 AND model.id NOT IN (SELECT model FROM model_removal WHERE counted)
UNION ALL SELECT 'ExtendingVersion' FROM dataset_version WHERE parent = :v
 AND id NOT IN (SELECT version FROM version_removal WHERE counted)
"""


if TYPE_CHECKING:
    import sqlite3

_VERSION: Final = (
    "SELECT id, generated_by, line, record, frames_per_second, crops_per_track, test_share, seed"
    " FROM dataset_version WHERE id = ?"
    " AND id NOT IN (SELECT version FROM version_removal WHERE counted)"
)


@dataclass(frozen=True, slots=True)
class StoredLine:
    """One line of versions as its row keeps it.

    Attributes:
        id: The line.
        name: Its name.
        number_on_scope: Its number among the lines drawn on its scope (D-906).
    """

    id: LineId
    name: str
    number_on_scope: int


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each column that a command reads.
class StoredVersion:
    """What the commands of UC-08 read of one version's row.

    Attributes:
        id: The version.
        generated_by: The person who generated it (A169).
        line: The line that holds it.
        record: The record that saved it, which a removal supersedes (D-228).
        frames_per_second: The frames taken from videos that it used (Q11).
        crops_per_track: The crops per track that it used (Q12).
        test_share: The share of the tracks that its held-back stations hold (Q13).
        seed: The seed of the order that its stations were drawn in.
    """

    id: DatasetVersionId
    generated_by: PersonId
    line: LineId
    record: RecordId
    frames_per_second: float
    crops_per_track: int
    test_share: float
    seed: int


@dataclass(frozen=True, slots=True)
class StoredBegun:
    """The record of a begun version as its row keeps it.

    Attributes:
        id: The begun version.
        record: The record that began it, which an abandon supersedes (D-228).
        began_at: When it began.
    """

    id: BegunVersionId
    record: RecordId
    began_at: dt.datetime


@dataclass(frozen=True, slots=True)
class BegunRow:
    """A begun version that still stands, as the list of begun versions shows it.

    Attributes:
        author: The person who began it.
        began_at: When it began.
    """

    author: PersonId
    began_at: dt.datetime


# A begun version stands until an abandon removes it or its author records the version. The
# version of the same author, parent and request that was saved at or after the begin is the
# version that the begun record announced, so the list leaves the begun record out (UC-08 V4.1,
# D-906). A later deletion of that version brings nothing back: the begun record ended when the
# version was recorded. The order puts the earlier begin first, which takes the earlier number
# (UC-08 E8.2).
_BEGUN_FROM: Final = """
SELECT begun.author, begun.began_at FROM begun_version AS begun
WHERE begun.parent_version = ? AND begun.retraining_request IS ?
 AND begun.id NOT IN (SELECT begun FROM begun_removal)
 AND NOT EXISTS (SELECT 1 FROM dataset_version AS saved
  WHERE saved.generated_by = begun.author AND saved.parent = begun.parent_version
   AND saved.retraining_request IS begun.retraining_request AND saved.saved_at >= begun.began_at)
ORDER BY begun.began_at, begun.record
"""


# The held media that stand at another station today: a moved medium stands in the deployment of
# its latest record, and a deployment at the station of its latest record. A record's trusted time
# orders two records of one row, and its identifier breaks a tie (D-371, D-1091).
_MOVED_ELSEWHERE: Final = """
WITH now AS (
    SELECT medium, deployment, ROW_NUMBER() OVER (
        PARTITION BY medium ORDER BY recorded_at DESC, record DESC
    ) AS latest
    FROM moved_medium WHERE medium IN (SELECT value FROM json_each(?))
), place AS (
    SELECT deployment, station, ROW_NUMBER() OVER (
        PARTITION BY deployment ORDER BY recorded_at DESC, record DESC
    ) AS latest
    FROM deployment_station
)
SELECT held.dataset_version, held.medium FROM held_medium AS held
JOIN now ON now.medium = held.medium AND now.latest = 1
JOIN place ON place.deployment = now.deployment AND place.latest = 1
WHERE place.station <> held.station_when_saved
AND held.dataset_version NOT IN (SELECT version FROM version_removal WHERE counted)
ORDER BY held.dataset_version, held.medium
"""


class VersionStore:
    """Reads the lines, versions and begun versions of the module's own file."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which this store only reads.

        Args:
            own: The module's own file.
        """
        self._connection: sqlite3.Connection = own.connection

    def line_named(self, name: str) -> StoredLine | None:
        """Read the line that carries a name.

        Args:
            name: The name that a version drawn afresh asks for.

        Returns:
            The line, or None when no line of the organisation has the name (X1).
        """
        row = self._connection.execute(
            "SELECT id, name, number_on_scope FROM line_of_versions WHERE name = ?", (name,)
        ).fetchone()
        return None if row is None else _line(row)

    def line_of(self, version: DatasetVersionId) -> StoredLine:
        """Read the line that holds a version.

        Args:
            version: A version that exists (P2).

        Returns:
            The line.

        Raises:
            UnknownIdentifierError: When no line holds the version, so the local API answers 404.
        """
        row = self._connection.execute(
            "SELECT line.id, line.name, line.number_on_scope FROM line_of_versions AS line"
            " JOIN dataset_version AS version ON version.line = line.id WHERE version.id = ?",
            (str(version),),
        ).fetchone()
        if row is None:
            message = f"no line holds version {version}"
            raise UnknownIdentifierError(message)
        return _line(row)

    def lines_on(self, scope: str) -> int:
        """Count the lines drawn on a scope, which fix the next line's number (D-906).

        Args:
            scope: The scope's key.

        Returns:
            The number of lines.
        """
        row = self._connection.execute(
            "SELECT COUNT(*) FROM line_of_versions WHERE scope = ?", (scope,)
        ).fetchone()
        return int(row[0])

    def numbers_of(self, line: LineId) -> list[int]:
        """List the numbers of every version of a line, a removed version's included.

        A number never names two versions, so a removed version's number stays taken (D-643).

        Args:
            line: The line.

        Returns:
            The numbers.
        """
        rows = self._connection.execute(
            "SELECT number FROM dataset_version WHERE line = ?", (str(line),)
        ).fetchall()
        return [int(row[0]) for row in rows]

    def version(self, version: DatasetVersionId) -> StoredVersion:
        """Read a version that exists and is not removed.

        Args:
            version: The version, which the caller chose from the list of versions (P2).

        Returns:
            Its row.

        Raises:
            UnknownIdentifierError: When no such version exists, so the local API answers 404.
        """
        row = self._connection.execute(_VERSION, (str(version),)).fetchone()
        if row is None:
            message = f"no dataset version {version}"
            raise UnknownIdentifierError(message)
        return StoredVersion(
            DatasetVersionId(uuid.UUID(row[0])),
            PersonId(uuid.UUID(row[1])),
            LineId(uuid.UUID(row[2])),
            RecordId(uuid.UUID(row[3])),
            float(row[4]),
            int(row[5]),
            float(row[6]),
            int(row[7]),
        )

    def uses_of(self, version: DatasetVersionId) -> list[str]:
        """Name the work that rests on a version, one entry for each piece of it.

        Args:
            version: The version.

        Returns:
            The kinds of use: TrainingRun, Evaluation, ModelDeclaringIt and ExtendingVersion.
        """
        rows = self._connection.execute(_USES, {"v": str(version)}).fetchall()
        return [str(row[0]) for row in rows]

    def marks_of(self, media: Collection[MediaId]) -> tuple[DatasetVersionMark, ...]:
        """Give each version that holds one of the media that now stands at another station.

        The mark names the version, every evaluation made on it and those media (UC-14 V3.2,
        V12.3; D-681). A medium moved back to its first station marks nothing. Media's result of
        a move will list these marks once it reads them through a view.

        Args:
            media: The media that a coordinator moved.

        Returns:
            One mark for each such version that is not removed, by version.
        """
        moved: defaultdict[str, set[MediaId]] = defaultdict(set)
        for version, medium in self._connection.execute(
            _MOVED_ELSEWHERE, (json.dumps([str(each) for each in media]),)
        ):
            moved[str(version)].add(MediaId(uuid.UUID(str(medium))))
        return tuple(
            DatasetVersionMark(
                dataset_version=DatasetVersionId(uuid.UUID(version)),
                evaluations=frozenset(
                    EvaluationId(uuid.UUID(str(row[0])))
                    for row in self._connection.execute(
                        "SELECT id FROM evaluation WHERE dataset_version = ?", (version,)
                    )
                ),
                media_now_elsewhere=frozenset(found),
            )
            for version, found in moved.items()
        )

    def kept_split(self, version: DatasetVersionId) -> KeptSplit:
        """Read the split that a version drew, which a version that extends it keeps (D-630).

        Args:
            version: The version that is extended.

        Returns:
            Its seed and the placement of each station that it placed, with the station that a
            placement follows.
        """
        seed = self._connection.execute(
            "SELECT seed FROM dataset_version WHERE id = ?", (str(version),)
        ).fetchone()
        rows = self._connection.execute(
            'SELECT p.station, p."group", p.draw_order, p.draw, followed.station'
            " FROM station_placement AS p"
            " LEFT JOIN station_placement AS followed ON followed.id = p.follows"
            " WHERE p.dataset_version = ? ORDER BY p.draw_order",
            (str(version),),
        ).fetchall()
        placements = tuple(
            Placement(
                StationId(uuid.UUID(row[0])),
                int(row[1]),
                int(row[2]),
                None if row[3] is None else float(row[3]),
                None if row[4] is None else StationId(uuid.UUID(row[4])),
            )
            for row in rows
        )
        return KeptSplit(int(seed[0]), placements)

    def latest_begun(
        self,
        author: PersonId,
        parent: DatasetVersionId | None,
        retraining_request: RetrainingRequestId | None,
    ) -> StoredBegun | None:
        """Read the latest begun version of a person, parent and request that no abandon removed.

        Args:
            author: The person who began it.
            parent: The version that it extends.
            retraining_request: The request that it follows, if any.

        Returns:
            The begun version, or None when the person has none for this parent and request.
        """
        row = self._connection.execute(
            "SELECT id, record, began_at FROM begun_version WHERE author = ?"
            " AND parent_version IS ? AND retraining_request IS ?"
            " AND id NOT IN (SELECT begun FROM begun_removal)"
            " ORDER BY began_at DESC, record DESC LIMIT 1",
            (
                str(author),
                None if parent is None else str(parent),
                None if retraining_request is None else str(retraining_request),
            ),
        ).fetchone()
        if row is None:
            return None
        return StoredBegun(
            BegunVersionId(uuid.UUID(row[0])),
            RecordId(uuid.UUID(row[1])),
            dt.datetime.fromisoformat(row[2]),
        )

    def begun_from(
        self, parent: DatasetVersionId, retraining_request: RetrainingRequestId | None
    ) -> list[BegunRow]:
        """List the versions that anyone began from a parent for a request and has not finished.

        Args:
            parent: The version that the begun versions extend.
            retraining_request: The request that they follow, or None for none.

        Returns:
            The begun versions that no abandon and no saved version ended, the earlier first.
        """
        rows = self._connection.execute(
            _BEGUN_FROM,
            (str(parent), None if retraining_request is None else str(retraining_request)),
        ).fetchall()
        return [
            BegunRow(PersonId(uuid.UUID(row[0])), dt.datetime.fromisoformat(row[1])) for row in rows
        ]


def _line(row: tuple[str, str, int]) -> StoredLine:
    """Build a line from the columns that the reads above select."""
    return StoredLine(LineId(uuid.UUID(row[0])), row[1], int(row[2]))
