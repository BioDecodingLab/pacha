"""The reads that Media's queries on media make in its own file (D-1057).

Every function reads inside ``own.bound()`` and changes nothing. A medium shows here the state
that its row holds now, the mark of the check of the cloud store included, because a query tells
what this computer can use and a medium marked unverified must stay out of a partition (UC-06 E5.1,
UC-10 E20.2; D-301). The loaders of ``pacha.media.records`` give the state of the records instead,
since their objects end in records.
"""

# pylint: disable=duplicate-code  # The facts of a card mirror the line of the DTO that the service builds.

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Collection, Iterable, Mapping
from typing import Final, cast

import peewee

from pacha.media.file_changes import brought_a_file
from pacha.media.tables import (
    CardMediumRow,
    CardRow,
    MediaRow,
    MediaShortfallRow,
    RowRecordRow,
)
from pacha.shared_kernel.dtos import MediaShortfall
from pacha.shared_kernel.enumerations import FileState, MediaKind
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    MediaId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.periods import card_days
from pacha.shared_kernel.values import Interval

_CHUNK: Final = 500
"""How many identifiers one statement binds, under SQLite's cap on the parameters of a statement."""


@dataclasses.dataclass(frozen=True, slots=True)
class MediumFacts:
    """What a query on media reads of one medium.

    Attributes:
        id: The medium.
        kind: Whether it is a still or a clip.
        state: Its file state now.
        taken_at: Its corrected time.
        duration: A clip's length; None for a still.
        store_path: The path of its copy in the local store, which orders the media.
        sequence: The sequence that holds it.
    """

    id: MediaId
    kind: MediaKind
    state: FileState
    taken_at: dt.datetime
    duration: dt.timedelta | None
    store_path: str
    sequence: SequenceId


@dataclasses.dataclass(frozen=True, slots=True)
class ImportedCardFacts:  # pylint: disable=too-many-instance-attributes  # One fact per column of a line of the list (UC-52 V1.1).
    """What the list of a survey's imports reads of one card.

    Attributes:
        card: The card.
        deployment: Its deployment.
        period_start: The day its period starts.
        period_end: The day its period ends; the day of its last file while the period is open.
        imported_by: The person who imported its last medium.
        imported_at: When its last medium was imported.
        computer: The key of the computer that signed that medium's record; None until it arrives.
        sequences: The sequences it gave.
        media_unverified: The media that are still unverified.
    """

    card: CardId
    deployment: DeploymentId
    period_start: dt.date
    period_end: dt.date
    imported_by: PersonId
    imported_at: dt.datetime
    computer: str | None
    sequences: int
    media_unverified: int


def _facts_of(rows: Iterable[tuple[object, ...]]) -> list[MediumFacts]:
    """Make the facts of each row of the select that ``_select`` builds."""
    return [
        MediumFacts(
            id=MediaId(uuid.UUID(str(row[0]))),
            kind=MediaKind(str(row[1])),
            state=FileState(str(row[2])),
            taken_at=dt.datetime.fromisoformat(str(row[3])),
            duration=None if row[4] is None else dt.timedelta(microseconds=int(str(row[4]))),
            store_path=str(row[5]),
            sequence=SequenceId(uuid.UUID(str(row[6]))),
        )
        for row in rows
    ]


def _select(column: peewee.TextField, wanted: list[str]) -> list[MediumFacts]:
    """Read the media whose column holds one of some identifiers, in chunks."""
    found: list[MediumFacts] = []
    for start in range(0, len(wanted), _CHUNK):
        rows = (
            CardMediumRow.select(
                CardMediumRow.id,
                MediaRow.kind,
                MediaRow.file_state,
                CardMediumRow.timestamp,
                CardMediumRow.duration,
                CardMediumRow.store_path,
                CardMediumRow.sequence,
            )
            .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
            .where(column.in_(wanted[start : start + _CHUNK]))
            .tuples()
        )
        # peewee's tuples() yields plain tuples, which its stubs type as rows of the model.
        found.extend(_facts_of(cast("Iterable[tuple[object, ...]]", rows)))
    return sorted(found, key=lambda medium: (medium.taken_at, medium.store_path))


def media_of_sequences(sequences: Iterable[SequenceId]) -> dict[SequenceId, list[MediumFacts]]:
    """Read the media of some sequences, each sequence's in the order they were taken.

    Args:
        sequences: The sequences.

    Returns:
        The media of each sequence; a sequence without media is absent.
    """
    found = _select(CardMediumRow.sequence, sorted(str(sequence) for sequence in sequences))
    grouped: dict[SequenceId, list[MediumFacts]] = {}
    for medium in found:
        grouped.setdefault(medium.sequence, []).append(medium)
    return grouped


def media_named(media: Iterable[MediaId]) -> list[MediumFacts]:
    """Read the media that a selection names, in the order they were taken.

    Args:
        media: The media's identifiers; one that names no medium gives nothing.

    Returns:
        The media found.
    """
    return _select(CardMediumRow.id, sorted(str(medium) for medium in media))


def sequence_exists(sequence: SequenceId) -> bool:
    """Tell whether a medium of Media's file belongs to a sequence.

    Args:
        sequence: The sequence.

    Returns:
        True when some medium names it; a sequence without media is no sequence of Media.
    """
    return CardMediumRow.get_or_none(CardMediumRow.sequence == str(sequence)) is not None


def media_of_cards(cards: Collection[CardId]) -> set[MediaId]:
    """Read the identifiers of the media of some cards.

    Args:
        cards: The cards.

    Returns:
        Their media.
    """
    return _ids_where(CardMediumRow.card, sorted(str(card) for card in cards))


def media_of_deployments(deployments: Collection[DeploymentId]) -> set[MediaId]:
    """Read the identifiers of the media that some deployments hold.

    Args:
        deployments: The deployments.

    Returns:
        Their media.
    """
    return _ids_where(CardMediumRow.deployment, sorted(str(d) for d in deployments))


def sequences_of_deployments(deployments: Collection[DeploymentId]) -> set[SequenceId]:
    """Read the sequences whose media some deployments hold, with one statement.

    Args:
        deployments: The deployments.

    Returns:
        Their sequences.
    """
    # One JSON list carries the deployments, so any number of them takes one statement.
    listed = json.dumps(sorted(str(d) for d in deployments))
    among = peewee.SQL("(SELECT value FROM json_each(?))", [listed])
    rows = CardMediumRow.select(CardMediumRow.sequence)
    rows = rows.where(CardMediumRow.deployment.in_(among)).distinct()
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return {SequenceId(uuid.UUID(str(row.sequence))) for row in rows}


def deployments_of_sequences(sequences: Collection[SequenceId]) -> dict[SequenceId, DeploymentId]:
    """Read the deployment of each sequence whose media Media holds, with one statement.

    Args:
        sequences: The sequences.

    Returns:
        The deployment of each one; a sequence without media on this computer is not listed.
    """
    listed = json.dumps(sorted(str(s) for s in sequences))
    among = peewee.SQL("(SELECT value FROM json_each(?))", [listed])
    rows = CardMediumRow.select(CardMediumRow.sequence, CardMediumRow.deployment)
    rows = rows.where(CardMediumRow.sequence.in_(among)).distinct()
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return {
        SequenceId(uuid.UUID(str(row.sequence))): DeploymentId(uuid.UUID(str(row.deployment)))
        for row in rows
    }


def _ids_where(column: peewee.TextField, wanted: list[str]) -> set[MediaId]:
    found: set[MediaId] = set()
    for start in range(0, len(wanted), _CHUNK):
        rows = CardMediumRow.select(CardMediumRow.id).where(
            column.in_(wanted[start : start + _CHUNK])
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        found.update(MediaId(uuid.UUID(row.id)) for row in rows)
    return found


def card_sequences(card: CardId) -> set[SequenceId]:
    """Read the sequences that hold a medium of a card.

    Args:
        card: The card.

    Returns:
        The sequences of the card's media; empty when Media's file holds no medium of the card.
    """
    rows = CardMediumRow.select(CardMediumRow.sequence).where(CardMediumRow.card == str(card))
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return {SequenceId(uuid.UUID(row.sequence)) for row in rows.distinct()}


def card_labels(cards: Iterable[CardId]) -> Mapping[CardId, str]:
    """Read the label of each card, which is the name of its folder.

    Args:
        cards: The cards.

    Returns:
        The label of each card that Media's file holds.
    """
    wanted = sorted(str(card) for card in cards)
    labels: dict[CardId, str] = {}
    for start in range(0, len(wanted), _CHUNK):
        rows = CardRow.select(CardRow.id, CardRow.label).where(
            CardRow.id.in_(wanted[start : start + _CHUNK])
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        labels.update({CardId(uuid.UUID(row.id)): row.label for row in rows})
    return labels


def imported_cards(deployments: Collection[DeploymentId]) -> list[ImportedCardFacts]:
    """Read the cards that some deployments imported, with what the list of imports shows.

    A card without a medium that an import brought was never imported, so it is left out. The
    card's row has columns for who imported it and when, but they stay empty, since both are
    derived attributes (D-235). The contract derives them from the card's last medium (A195), and
    the record of that medium names the computer, as RecordView.computerOf does (UC-52 V1.1; QR4
    in docs/design/media.md).

    Args:
        deployments: The deployments of a survey.

    Returns:
        The cards, ordered by label.
    """
    wanted = sorted(str(deployment) for deployment in deployments)
    cards: list[CardRow] = []
    for start in range(0, len(wanted), _CHUNK):
        rows = CardRow.select().where(CardRow.deployment.in_(wanted[start : start + _CHUNK]))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        cards.extend(rows)
    return [
        facts
        for card in sorted(cards, key=lambda row: row.label)
        if (facts := _facts_of_card(card)) is not None
    ]


def _facts_of_card(card: CardRow) -> ImportedCardFacts | None:
    """Make the facts of one card's import from the media it brought; None when it brought none.

    A photo that only its erasure keeps came with an import that a person cancelled, so it gives
    the card no importer and no time of import (MI38 in docs/design/media.md, UC-52 V1).
    """
    # The query looks up the records of each medium of the card. A list of every medium that an
    # import brought would read the records of all cards again for each card (QA-6).
    brought = RowRecordRow.select(RowRecordRow.record).where(
        (RowRecordRow.row == CardMediumRow.id) & brought_a_file()
    )
    rows = (
        CardMediumRow.select(
            CardMediumRow.id,
            CardMediumRow.sequence,
            CardMediumRow.timestamp,
            MediaRow.imported_by,
            MediaRow.imported_at,
            MediaRow.file_state,
        )
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .where((CardMediumRow.card == card.id) & peewee.fn.EXISTS(brought))
        .tuples()
    )
    # peewee's tuples() yields plain tuples, which its stubs type as rows of the model.
    media = list(cast("Iterable[tuple[str, str, str, str, str, str]]", rows))
    if not media:
        return None
    last = max(media, key=lambda medium: (dt.datetime.fromisoformat(medium[4]), medium[0]))
    stored = json.loads(card.period)
    ended = stored["end"]
    days = card_days(
        Interval(
            dt.datetime.fromisoformat(stored["start"]),
            None if ended is None else dt.datetime.fromisoformat(ended),
        ),
        last_file=max(dt.datetime.fromisoformat(medium[2]) for medium in media),
    )
    recorded = RowRecordRow.select(RowRecordRow.computer).where(
        (RowRecordRow.row == last[0]) & brought_a_file()
    )
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    computers = [record.computer for record in recorded if record.computer is not None]
    return ImportedCardFacts(
        card=CardId(uuid.UUID(card.id)),
        deployment=DeploymentId(uuid.UUID(card.deployment)),
        period_start=days.start,
        period_end=days.end,
        imported_by=PersonId(uuid.UUID(last[3])),
        imported_at=dt.datetime.fromisoformat(last[4]),
        computer=min(computers, default=None),
        sequences=len({medium[1] for medium in media}),
        media_unverified=sum(1 for medium in media if medium[5] == FileState.UNVERIFIED.value),
    )


def shortfall_reports() -> set[MediaShortfall]:
    """Read the reports of media that did not fit on the computer of an assignment's holder.

    Returns:
        Every report that Media's file holds, those of ended assignments included.
    """
    return {
        MediaShortfall(
            person=PersonId(uuid.UUID(row.person)),
            batch=BatchId(uuid.UUID(row.batch)),
            sequences_waiting=int(row.sequences_waiting),
            room_needed=int(row.room_needed),
            room_free_above_floor=int(row.room_free_above_floor),
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for row in MediaShortfallRow.select()
    }
