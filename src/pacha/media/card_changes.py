"""How a move changes the media and sequences of several cards, and how a capture time follows.

A sequence that an answer or an open batch holds stays whole: a move takes all its media, and
neither a regrouping nor a clock correction cuts it (D-681). Every other sequence that an act
touches is cut again by its card's grouping interval, each group becoming a new sequence, and
each old sequence left without media ends as a record of removal (D-228). The card cuts its own
sequences (Card.cut_again, Card.regroup, Card.correct_times); a move selects media of several
cards, so its plan sits here and asks each card in turn. The plans read objects and return
objects, so a unit test checks each alone; the service loads the rows and appends the objects as
records.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace

from pacha.media.domain import Card, CardChange, CardMedium, Sequence
from pacha.shared_kernel.identifiers import CardId, DeploymentId, MediaId, SequenceId


def _in_time_order(media: Iterable[CardMedium]) -> list[CardMedium]:
    return sorted(media, key=lambda medium: (medium.timestamp, str(medium.id)))


@dataclass(frozen=True, slots=True)
class MovePlan:
    """What a move of media to another deployment changes (UC-14 V3.2, V12.1).

    Attributes:
        moved: The media that move: those selected, with every other medium of a held sequence
            that holds a selected one, since such a sequence moves whole.
        change: The media as they end, and the sequences that the move makes and removes.
    """

    moved: frozenset[MediaId]
    change: CardChange


def plan_move(
    selected: Collection[CardMedium],
    members: Mapping[SequenceId, Collection[CardMedium]],
    held: Collection[SequenceId],
    deployment: DeploymentId,
    cards: Mapping[CardId, Card],
) -> MovePlan:
    """Move media to the deployment they belong to, regrouping the sequences nobody holds.

    A held sequence moves whole and keeps its sequence. A sequence that nobody holds is cut again
    by its card's interval, so the media that stay and the media that move each make their own
    sequences (D-681).

    Args:
        selected: The media that the coordinator selected.
        members: Every medium of each sequence that holds a selected medium.
        held: The sequences that an answer or an open batch holds.
        deployment: The deployment that the media move to.
        cards: Each card of those media.

    Returns:
        The plan.
    """
    touched = {m.sequence for m in selected if m.sequence is not None}
    moving = {m.id: m for m in selected}
    for sequence in sorted(touched & set(held), key=str):
        moving.update({m.id: m for m in members.get(sequence, ())})
    moved = {i: m.replace_deployment(deployment) for i, m in moving.items()}
    cut: defaultdict[CardId, list[CardMedium]] = defaultdict(list)
    for sequence in sorted(touched - set(held), key=str):
        for medium in members.get(sequence, ()):
            cut[medium.card].append(moved.get(medium.id, medium))
    regrouping = _cut_each_card(cut, cards)
    ending = dict(moved)
    ending.update({m.id: m for m in regrouping.media})
    return MovePlan(
        frozenset(moving), replace(regrouping, media=tuple(_in_time_order(ending.values())))
    )


def _cut_each_card(
    cut: Mapping[CardId, list[CardMedium]], cards: Mapping[CardId, Card]
) -> CardChange:
    """Ask each card to cut its own sequences by its own interval, and gather the changes.

    A card without a row cuts none: a photo that only its erasure keeps outlives the card of its
    cancelled import, so no card gives the interval, and the photo keeps the sequence that its
    record names (MI37 in docs/design/media.md).
    """
    changes = [
        cards[card].cut_again(cards[card].grouping_interval, cut[card])
        for card in sorted(cut, key=str)
        if card in cards
    ]
    return CardChange(
        sequences=tuple(s for change in changes for s in change.sequences),
        media=tuple(m for change in changes for m in change.media),
        removed=tuple(r for change in changes for r in change.removed),
    )


def refreshed_capture_times(
    sequences: Mapping[SequenceId, Sequence],
    members: Mapping[SequenceId, Collection[CardMedium]],
    change: CardChange,
) -> list[Sequence]:
    """Give each kept sequence whose earliest medium moved its new capture time (D-235).

    Args:
        sequences: The card's sequences as they were.
        members: Every medium of each of those sequences, as it was.
        change: The act's change, whose media are as they end.

    Returns:
        The kept sequences whose capture time changes, with the new time.
    """
    ending = {m.id: m for m in change.media}
    removed = {r.id for r in change.removed}
    refreshed: list[Sequence] = []
    for identifier in sorted(sequences, key=str):
        if identifier in removed:
            continue
        kept = [ending.get(m.id, m) for m in members.get(identifier, ())]
        kept = [m for m in kept if m.sequence == identifier]
        if not kept:
            continue
        earliest = min(m.timestamp for m in kept)
        sequence = sequences[identifier]
        if earliest != sequence.captured_at:
            refreshed.append(replace(sequence, captured_at=earliest))
    return refreshed
