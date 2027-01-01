"""Card.backedUp and Sequence.incomplete equal a full derivation after every record.

The record handler derives both columns again only after a record that changes what they read: a
medium that joins or leaves a card, a file that turns erased or lost or back, a medium that moves
while lost, and a sequence's own record (UC-15 E2.2; D-863, D-302). Hypothesis draws histories of
such records over an imported card and compares both columns, after each record, with the rule
applied to every row from scratch. One kind of step hands a medium's records out of order: its
lost record first, then the older move, which places the medium without giving its columns (MI19).

A file that is erased keeps that state when a coordinator marks it lost, and its sequence is then
answered without it, as with a lost file (GF7 and GF10 in docs/design/media.md; D-302).
"""

import contextlib
import datetime as dt
import itertools
import uuid
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import cast

from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.media.records import RowHandler, medium_body, sequence_body
from pacha.media.tables import (
    BackupPlaceRow,
    CardMediumRow,
    CardRow,
    GoneMediumRow,
    MediaRow,
    SequenceRow,
    VerifiedCopyRow,
)
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import CardId
from pacha.shared_kernel.records import Record, make_record, sequence_opened_by
from pacha.shared_kernel.values import Fingerprint
from tests.support.media_world import FIRST_PHOTO, KEY, MediaWorld, burst

CARD = "/cards/CAM03_R4"

type _MediumRows = Iterable[tuple[str, str, str, str]]
"""Each medium's identifier, card, sequence and file state, as Peewee gives them."""

MEDIA = 6
STATES = (FileState.AVAILABLE, FileState.UNVERIFIED, FileState.LOST, FileState.ERASED)
OTHER_CARD = "00000000-0000-7000-8000-00000000c0de"
"""A card that no row holds: a medium moved there leaves its own card with one medium less."""

_EXAMPLES = itertools.count()

_STEPS = st.one_of(
    st.tuples(st.just("state"), st.integers(0, MEDIA - 1), st.sampled_from(STATES)),
    st.tuples(st.just("move"), st.integers(0, MEDIA - 1), st.integers(0, MEDIA - 1)),
    st.tuples(st.just("card"), st.integers(0, MEDIA - 1), st.just(OTHER_CARD)),
    st.tuples(st.just("withdraw"), st.integers(0, MEDIA - 1), st.booleans()),
    st.tuples(st.just("new"), st.integers(0, MEDIA - 1), st.sampled_from(STATES)),
    st.tuples(st.just("late"), st.integers(0, MEDIA - 1), st.integers(0, MEDIA - 1)),
)
_ERASE_ALL_BUT_THE_FIRST = [("state", n, FileState.ERASED) for n in range(1, MEDIA)]


@contextlib.contextmanager
def _imported(folder: Path) -> Iterator[MediaWorld]:
    """Import one card of six photos in three sequences into a world of its own."""
    with MediaWorld.open(folder) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 60, 10, 60, 10]))
        world.import_card(CARD)
        yield world


def _records(world: MediaWorld, step: tuple[str, int, object]) -> list[Record]:
    """Write the records of one step from the rows, as a command does, in the order of arrival."""
    kind, index, value = step
    # Each act has an instant of its own, since two changes of one file at one instant follow the
    # identifiers of their records, which are random (GF9 in docs/design/media.md).
    world.shell.clock.advance(dt.timedelta(seconds=1))
    if kind == "late":
        return _lost_before_its_older_move(world, index, int(str(value)))
    with world.own.bound():
        media = list(CardMediumRow.select().order_by(CardMediumRow.file_name))
        medium = media[index]
        if kind == "withdraw":
            # A command writes a sequence's record from its row, and the command that marks a
            # medium lost withdraws only a sequence that a row holds (UC-14 E13.3). A new medium
            # names a sequence that no row holds until its card's grouping (MI19), so the step
            # draws among the sequences that rows hold.
            held = list(SequenceRow.select().order_by(SequenceRow.id))
            record_type = "Sequence"
            body = sequence_body(held[index % len(held)], {"withdrawn": int(bool(value))})
        else:
            changes = _changes(world, step, medium, media)
            record_type = "CardMedium"
            body = medium_body(medium, MediaRow.get_by_id(medium.id), changes)
    return [_record(world, body, record_type)]


def _lost_before_its_older_move(world: MediaWorld, index: int, target: int) -> list[Record]:
    """Write a move of a medium, then its lost record, and give the later record first.

    A medium that opens its own sequence keeps its row by its lost record, so the older move only
    places it, in the sequence of the medium at ``target`` (MI19). Each record gets an instant of
    its own, since two records of one millisecond order at random.
    """
    with world.own.bound():
        media = list(CardMediumRow.select().order_by(CardMediumRow.file_name))
        medium, row = media[index], MediaRow.get_by_id(media[index].id)
        move = medium_body(medium, row, {"sequence": str(media[target].sequence)})
        lost = medium_body(medium, row, _act_on_file(world, FileState.LOST.value))
    world.shell.clock.advance(dt.timedelta(seconds=1))
    older = _record(world, move, "CardMedium")
    world.shell.clock.advance(dt.timedelta(seconds=1))
    return [_record(world, lost, "CardMedium"), older]


def _record(world: MediaWorld, body: dict[str, JsonValue], record_type: str) -> Record:
    """Sign a record of the coordinator's at the clock's time."""
    return make_record(
        world.shell.clock,
        body=body,
        key=KEY,
        author=world.coordinator,
        version=1,
        record_type=record_type,
    )


def _hand_on(world: MediaWorld, record: Record) -> None:
    """Hand a record to Media's record handler, as the bus does at its arrival."""
    with world.own.transaction():
        RowHandler(world.own).handle(record, None)


def _act_on_file(world: MediaWorld, state: str) -> dict[str, JsonValue]:
    """Give the columns of an act that gives a file a state.

    An act dates the state. A record without that time only repeats the state that its writer
    last saw, so it would change nothing of most media (GF9 in docs/design/media.md).
    """
    return {"file_state": state, "file_state_since": str(to_column(world.shell.clock.now()))}


def _changes(
    world: MediaWorld,
    step: tuple[str, int, object],
    medium: CardMediumRow,
    media: list[CardMediumRow],
) -> dict[str, JsonValue]:
    """Give the columns that one step changes in a medium's body."""
    kind, _, value = step
    if kind == "state":
        return _act_on_file(world, str(getattr(value, "value", value)))
    if kind == "move":
        return {"sequence": str(media[int(str(value))].sequence)}
    if kind == "card":
        return {"card": str(value)}
    return _new_medium(medium, str(getattr(value, "value", value)))


def _new_medium(medium: CardMediumRow, state: str) -> dict[str, JsonValue]:
    """Give the columns of a new medium of the card, which opens a sequence of its own."""
    number = next(_EXAMPLES)
    fingerprint = Fingerprint(f"{number:064x}")
    return {
        "id": str(uuid.UUID(int=number)),
        "fingerprint": str(fingerprint),
        "file_state": state,
        # An import dates no state, and the copied row may hold the date of an act on its file.
        "file_state_since": None,
        "sequence": str(sequence_opened_by(CardId(uuid.UUID(medium.card)), fingerprint)),
    }


def _derived(world: MediaWorld) -> tuple[dict[str, bool], dict[str, bool]]:
    """Give each card's backedUp and each sequence's incomplete, as the rows hold them."""
    with world.own.bound():
        cards = {str(row.id): bool(row.backed_up) for row in CardRow.select()}
        sequences = {str(row.id): bool(row.incomplete) for row in SequenceRow.select()}
    return cards, sequences


def _derived_from_scratch(world: MediaWorld) -> tuple[dict[str, bool], dict[str, bool]]:
    """Apply both rules to every row: a card with media and a sequence of the card."""
    with world.own.bound():
        query = (
            CardMediumRow.select(
                CardMediumRow.id, CardMediumRow.card, CardMediumRow.sequence, MediaRow.file_state
            )
            .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
            .tuples()
        )
        # Peewee gives each row as a plain tuple, which its stubs do not say.
        rows = list(cast("_MediumRows", query))
        saved = {
            str(copy.media)
            for copy in VerifiedCopyRow.select()
            .join(BackupPlaceRow, on=BackupPlaceRow.id == VerifiedCopyRow.backup_place)
            .where(VerifiedCopyRow.counts_as_verified & ~BackupPlaceRow.lost)
        }
        left_out = {str(row.media) for row in GoneMediumRow.select() if row.left_out}
        held, kept = _derived(world)
        withdrawn = {str(row.id) for row in SequenceRow.select() if row.withdrawn}
    cards = {
        card: not any(
            state != FileState.ERASED.value and medium not in saved
            for medium, of_card, _, state in rows
            if of_card == card
        )
        for card in held
        if any(of_card == card for _, of_card, _, _ in rows)
    }
    sequences = {
        sequence: sequence not in withdrawn
        and any(
            of == sequence and (state == FileState.LOST.value or medium in left_out)
            for medium, _, of, state in rows
        )
        for sequence in kept
    }
    return cards, sequences


@settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(steps=st.lists(_STEPS, min_size=1, max_size=12))
# A withdrawal that follows a new medium, whose sequence waits for the grouping, still finds a
# sequence to withdraw.
@example(steps=[("new", 0, FileState.AVAILABLE), ("withdraw", 1, False)])
# Each example below fails when one branch of the rule is gone: a lost medium that moves leaves
# its old sequence complete; an older move of a lost medium, which arrives after the lost record;
# a lost file found again; every file erased; a medium that leaves its card; a new file on a card
# whose files were all erased; an erased file that a coordinator marks lost, whose sequence then
# goes without it; the same file, moved afterwards.
@example(steps=[("state", 0, FileState.LOST), ("move", 0, 3)])
@example(steps=[("late", 2, 0)])
@example(steps=[("state", 0, FileState.LOST), ("state", 0, FileState.AVAILABLE)])
@example(steps=[*_ERASE_ALL_BUT_THE_FIRST, ("state", 0, FileState.ERASED)])
@example(steps=[*_ERASE_ALL_BUT_THE_FIRST, ("card", 0, OTHER_CARD)])
@example(
    steps=[*_ERASE_ALL_BUT_THE_FIRST, ("card", 0, OTHER_CARD), ("new", 1, FileState.AVAILABLE)]
)
@example(steps=[("state", 0, FileState.ERASED), ("state", 0, FileState.LOST)])
@example(steps=[("state", 0, FileState.ERASED), ("state", 0, FileState.LOST), ("move", 0, 3)])
def test_both_columns_equal_a_full_derivation_after_every_record(
    tmp_path: Path, steps: list[tuple[str, int, object]]
) -> None:
    # Each example imports its card into a folder of its own, so no history continues another.
    with _imported(tmp_path / f"example-{next(_EXAMPLES)}") as world:
        for step in steps:
            for record in _records(world, step):
                _hand_on(world, record)

                cards, sequences = _derived(world)
                expected_cards, expected_sequences = _derived_from_scratch(world)
                # A card without media keeps the value of its own record, so the rule covers the
                # cards that hold media.
                assert {card: cards[card] for card in expected_cards} == expected_cards, step
                assert sequences == expected_sequences, step
