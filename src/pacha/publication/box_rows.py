"""Make the rows of the level «media»: the box of each animal on each photo or frame.

Camtrap DP takes a box only in a row that names its photo or clip. The rows of the level «event»
hold the animals and their counts, which a reader adds up, so a box row counts nothing and holds
no behaviour (D-208). A box in force gives one row when ``media.csv`` lists its photo or clip and
its animal has a row of the level «event» (D-687). The box row repeats the type, the species, the
life stage, the sex, the individual and the comment of that event row. The event rows already
passed ``places.protect``, so a box row holds the random code of a protected station wherever they
do (UC-11 V1).

A season may hold 390,000 files, so the module reads and gives the rows of one deployment at a
time (QA-6, TC-4).
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from typing import Final

from pacha.publication.observations import observation_id
from pacha.publication.rows import (
    BoxRow,
    FoundBox,
    MediumRow,
    ObservationRow,
    PackageSources,
)
from pacha.shared_kernel.copied_tables import CopiedTables, ScopedQuery, ScopedTable
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import EvidenceLevel
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, SequenceId, TrackId

# The vote keeps one box for each animal on each photo or frame that it put in force (D-687), so a
# box that is not in force has no row here and reaches no package.
_BOXES: Final = ScopedQuery(
    """
SELECT sequence, track, medium, instant, box FROM annotation.box_in_force
WHERE list_contains($listed::VARCHAR[], sequence)
""",
    (ScopedTable(Module.ANNOTATION, "box_in_force", "sequence"),),
)

type Animals = Mapping[tuple[SequenceId, TrackId | None], ObservationRow]
"""One row of the level «event» for each animal, by its sequence and track."""


def read_box_rows(
    session: CopiedTables, package: PackageSources, level: EvidenceLevel
) -> Iterator[tuple[DeploymentId, list[BoxRow]]]:
    """Read the box rows of one package, one deployment at a time.

    Args:
        session: The session that read the package's rows, so both show one moment.
        package: The package's rows, after ``places.protect``.
        level: The level of evidence of the export. Only people's answers give a box, so the level
            «models only» gives none.

    Yields:
        Each deployment that has box rows, with its rows. The deployments come in the order of
        the package.
    """
    if level is EvidenceLevel.MODELS_ONLY:
        return
    animals: dict[tuple[SequenceId, TrackId | None], ObservationRow] = {}
    for row in package.observations:
        # The rows of one animal, one for each behaviour and span, repeat the same facts.
        animals.setdefault((row.sequence, row.track), row)
    media = {item.id: item for item in package.media}
    sequences: dict[DeploymentId, list[SequenceId]] = defaultdict(list)
    for sequence in package.sequences:
        sequences[sequence.deployment].append(sequence.id)
    for deployment in package.deployments:
        listed = frozenset(str(item) for item in sequences[deployment.id])
        found = map(_found, session.scoped_rows(_BOXES, listed))
        rows = rows_of_boxes(found, animals, media)
        if rows:
            yield deployment.id, rows


def rows_of_boxes(
    found: Iterable[FoundBox], animals: Animals, media: Mapping[MediaId, MediumRow]
) -> list[BoxRow]:
    """Make the row of each box whose photo and animal the package holds.

    Args:
        found: The boxes in force.
        animals: The row of the level «event» of each animal that has one.
        media: The media that ``media.csv`` lists, which leaves out a file in «Papelera», an
            erased one and one outside the period.

    Returns:
        The rows in the order of their moments, then of their media and tracks.
    """
    rows: list[tuple[dt.datetime, str, str, BoxRow]] = []
    for box in found:
        medium = media.get(box.medium)
        animal = animals.get((box.sequence, box.track))
        if medium is None or animal is None:
            continue
        moment = medium.timestamp + (box.instant or dt.timedelta())
        name = f"{box.sequence}/{box.track}/box/{box.medium}/{box.instant}"
        row = dataclasses.replace(
            animal,
            observation_id=observation_id(name),
            event_start=moment,
            event_end=moment,
            count=None,
            behavior=None,
            tags=(),
        )
        rows.append((moment, str(box.medium), str(box.track), BoxRow(row, box.medium, box.box)))
    return [row for *_, row in sorted(rows, key=lambda item: item[:3])]


def _found(row: Mapping[str, object]) -> FoundBox:
    """Read one row of the file's table of the boxes in force."""
    left, top, width, height = json.loads(str(row["box"]))
    instant = row["instant"]
    return FoundBox(
        sequence=SequenceId(uuid.UUID(str(row["sequence"]))),
        track=TrackId(uuid.UUID(str(row["track"]))),
        medium=MediaId(uuid.UUID(str(row["medium"]))),
        instant=None if instant is None else dt.timedelta(microseconds=int(str(instant))),
        box=Box(bbox_x=left, bbox_y=top, bbox_width=width, bbox_height=height),
    )
