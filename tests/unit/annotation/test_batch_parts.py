"""Unit tests of the rule for the parts of a split or a merge of batches (UC-06 V9.1).

The parts must hold the sequences of the old batches exactly once, so no sequence is lost and
none sits in two open batches (I-27, D-493). Boundary examples fix each refusal alone, and
properties state the rule for every cut that Hypothesis draws.
"""

import itertools
import uuid
from collections.abc import Callable, Collection

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.batch_parts import parts_of
from pacha.shared_kernel.dtos import BatchChange, BatchPart
from pacha.shared_kernel.enumerations import ChangeKind
from pacha.shared_kernel.identifiers import SequenceId
from tests.support.domain_batches import annotation_batch, review_batch


def _sequences(count: int) -> list[SequenceId]:
    return [SequenceId(uuid.uuid4()) for _ in range(count)]


def _change(kind: ChangeKind, *parts: Collection[SequenceId]) -> BatchChange:
    return BatchChange(
        kind=kind,
        batches=(),
        parts=tuple(BatchPart(sequences=tuple(part)) for part in parts),
        sequences=(),
        reason=None,
        warning_confirmed=False,
    )


def test_a_split_into_two_parts_gives_each_part_once() -> None:
    """A batch of 3 splits into 2 and 1: the parts come back as the change named them."""
    first, second, third = _sequences(3)
    old = annotation_batch([first, second, third])
    parts = parts_of(_change(ChangeKind.SPLIT, [first, second], [third]), [old])
    assert parts == [(first, second), (third,)]


def test_a_split_into_three_parts_is_as_good_as_two() -> None:
    """More than two parts is no problem, as long as each sequence sits in one of them."""
    held = _sequences(3)
    parts = parts_of(
        _change(ChangeKind.SPLIT, [held[0]], [held[1]], [held[2]]), [annotation_batch(held)]
    )
    assert parts == [(held[0],), (held[1],), (held[2],)]


def test_a_merge_with_no_part_holds_every_sequence_of_the_batches() -> None:
    """A merge that names no part holds the sequences of both batches, each once."""
    first, second, third = _sequences(3)
    old = [annotation_batch([first, second]), annotation_batch([third])]
    (merged,) = parts_of(_change(ChangeKind.MERGE), old)
    assert sorted(merged, key=str) == sorted([first, second, third], key=str)


def test_a_merge_with_one_part_keeps_the_order_she_named() -> None:
    """A merge that names its one part keeps the order of that part."""
    first, second, third = _sequences(3)
    old = [annotation_batch([first, second]), annotation_batch([third])]
    parts = parts_of(_change(ChangeKind.MERGE, [third, first, second]), old)
    assert parts == [(third, first, second)]


@pytest.mark.parametrize(
    "case",
    ["one part", "a part misses a sequence", "a sequence twice", "a stranger", "an empty part"],
)
def test_a_split_that_does_not_cut_the_sequences_once_is_refused(case: str) -> None:
    """Each flaw of a split's parts is refused alone, since each would lose or double a sequence."""
    first, second, third = _sequences(3)
    stranger = SequenceId(uuid.uuid4())
    cuts = {
        "one part": [[first, second, third]],
        "a part misses a sequence": [[first], [second]],
        "a sequence twice": [[first, second], [second, third]],
        "a stranger": [[first, second], [third, stranger]],
        "an empty part": [[first, second, third], []],
    }
    with pytest.raises(ValueError, match="each once"):
        parts_of(_change(ChangeKind.SPLIT, *cuts[case]), [annotation_batch([first, second, third])])


def test_a_split_names_one_batch_only() -> None:
    """A split cuts one batch, so a change that names two batches is no split."""
    first, second = _sequences(2)
    old = [annotation_batch([first]), annotation_batch([second])]
    with pytest.raises(ValueError, match="each once"):
        parts_of(_change(ChangeKind.SPLIT, [first], [second]), old)


@pytest.mark.parametrize("case", ["one batch", "two parts", "a sequence missing", "a stranger"])
def test_a_merge_that_does_not_join_the_batches_into_one_is_refused(case: str) -> None:
    """Each flaw of a merge is refused alone: it joins two batches or more into one part."""
    first, second, third = _sequences(3)
    stranger = SequenceId(uuid.uuid4())
    two = [annotation_batch([first, second]), annotation_batch([third])]
    changes = {
        "one batch": (_change(ChangeKind.MERGE), [annotation_batch([first, second])]),
        "two parts": (_change(ChangeKind.MERGE, [first, second], [third]), two),
        "a sequence missing": (_change(ChangeKind.MERGE, [first, second]), two),
        "a stranger": (_change(ChangeKind.MERGE, [first, second, third, stranger]), two),
    }
    change, old = changes[case]
    with pytest.raises(ValueError, match="each once"):
        parts_of(change, old)


@pytest.mark.parametrize("kind", [ChangeKind.SPLIT, ChangeKind.MERGE])
def test_batches_of_two_kinds_are_not_changed_together(kind: ChangeKind) -> None:
    """An annotation batch holds sequences and a review batch doubtful fields, so none joins."""
    first, second = _sequences(2)
    old = [annotation_batch([first]), review_batch([second])]
    with pytest.raises(ValueError, match="each once"):
        parts_of(_change(kind, [first, second]), old)


@st.composite
def _cuts(draw: st.DrawFn) -> tuple[list[SequenceId], list[list[SequenceId]]]:
    # Two sequences or more, cut at some places into two parts or more, none of them empty.
    held = [
        SequenceId(identifier) for identifier in draw(st.sets(st.uuids(), min_size=2, max_size=8))
    ]
    places = draw(st.sets(st.integers(1, len(held) - 1), min_size=1))
    bounds = [0, *sorted(places), len(held)]
    return held, [held[start:end] for start, end in itertools.pairwise(bounds)]


@given(cut=_cuts())
def test_any_cut_of_the_sequences_into_parts_is_accepted(
    cut: tuple[list[SequenceId], list[list[SequenceId]]],
) -> None:
    """Parts that hold each sequence of the batch once come back as they were named."""
    held, parts = cut
    assert parts_of(_change(ChangeKind.SPLIT, *parts), [annotation_batch(held)]) == [
        tuple(part) for part in parts
    ]


def _drop_one(parts: list[list[SequenceId]]) -> list[list[SequenceId]]:
    return [*parts[:-1], parts[-1][:-1]]


def _name_one_twice(parts: list[list[SequenceId]]) -> list[list[SequenceId]]:
    return [[*parts[0], parts[-1][-1]], *parts[1:]]


def _add_a_stranger(parts: list[list[SequenceId]]) -> list[list[SequenceId]]:
    return [[*parts[0], SequenceId(uuid.uuid4())], *parts[1:]]


def _join_in_one(parts: list[list[SequenceId]]) -> list[list[SequenceId]]:
    return [[sequence for part in parts for sequence in part]]


@pytest.mark.parametrize(
    "flaw", [_drop_one, _name_one_twice, _add_a_stranger, _join_in_one], ids=lambda f: f.__name__
)
@given(cut=_cuts())
def test_any_cut_that_loses_or_doubles_a_sequence_is_refused(
    cut: tuple[list[SequenceId], list[list[SequenceId]]],
    flaw: Callable[[list[list[SequenceId]]], list[list[SequenceId]]],
) -> None:
    """A part list that drops, doubles or adds a sequence, or makes one part, is refused."""
    held, parts = cut
    with pytest.raises(ValueError, match="each once"):
        parts_of(_change(ChangeKind.SPLIT, *flaw(parts)), [annotation_batch(held)])


@given(sizes=st.lists(st.integers(1, 4), min_size=2, max_size=4))
def test_a_merge_of_any_batches_holds_every_sequence_once(sizes: list[int]) -> None:
    """However many batches merge, the one part holds all their sequences, each once."""
    old = [annotation_batch(_sequences(size)) for size in sizes]
    (merged,) = parts_of(_change(ChangeKind.MERGE), old)
    assert len(merged) == sum(sizes)
    assert set(merged) == {s for batch in old for s in batch.held_sequences}
