"""The rules of the list of public models that the import dialog offers (UC-28 main step 1).

The contract test of list_public_models compares one scene of two sources field by field. These
tests add what that scene leaves out: how the texts compare, which rows tie, and the empty table
(C18 of D-1066).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.models.rules import public_order
from pacha.shared_kernel.dtos import ModelToImport
from tests.support.model_files import public_row
from tests.support.models import PRACTITIONER, ModelsWorld


def _in_order(*rows: ModelToImport) -> list[ModelToImport]:
    return sorted(rows, key=public_order)


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[ModelsWorld]:
    with ModelsWorld.open(tmp_path) as world:
        yield world


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (["Zorro Lab", "Águila Lab", "Bear Lab"], ["Águila Lab", "Bear Lab", "Zorro Lab"]),
        (["bear lab", "Aguila Lab", "Cat Lab"], ["Aguila Lab", "bear lab", "Cat Lab"]),
        (["Ñandú Lab", "Nutria Lab", "Oso Lab"], ["Ñandú Lab", "Nutria Lab", "Oso Lab"]),
    ],
    ids=["an accent counts as its letter", "case does not count", "ñ folds to n"],
)
@pytest.mark.parametrize("position", ["public_source", "model_name", "model_version", "model_size"])
def test_each_text_compares_without_case_and_accents(
    position: str, texts: list[str], expected: list[str]
) -> None:
    rows = [public_row().model_copy(update={position: text}) for text in texts]

    assert [getattr(row, position) for row in _in_order(*rows)] == expected


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (public_row("aguila"), public_row("Águila")),
        (public_row(name="aguila"), public_row(name="Águila")),
        (public_row(version="aguila"), public_row(version="Águila")),
        (public_row(size="aguila"), public_row(size="Águila")),
        (public_row("a", "Á"), public_row("Á", "a")),
        (public_row(name="a", version="Á"), public_row(name="Á", version="a")),
        (public_row(version="a", size="Á"), public_row(version="Á", size="a")),
    ],
    ids=[
        "the source decides",
        "the name decides",
        "the version decides",
        "the size decides",
        "the source outranks the name",
        "the name outranks the version",
        "the version outranks the size",
    ],
)
def test_texts_that_fold_alike_keep_the_order_of_their_raw_source_then_name_version_and_size(
    first: ModelToImport, second: ModelToImport
) -> None:
    # The raw «a» comes before the raw «Á», in whichever order the table lists the two.
    assert _in_order(second, first) == [first, second]
    assert _in_order(first, second) == [first, second]


def test_a_row_without_a_public_source_comes_before_every_named_source() -> None:
    unnamed = public_row().model_copy(update={"public_source": None})
    named = public_row("A Lab")

    assert _in_order(named, unnamed) == [unnamed, named]


_TEXTS = st.sampled_from(["a", "A", "á", "Á", "b", "ñ", "n"])
_ROWS = st.builds(public_row, _TEXTS, _TEXTS, _TEXTS, _TEXTS)


@given(rows=st.lists(_ROWS, max_size=8, unique=True), data=st.data())
def test_every_computer_lists_the_same_rows_whatever_the_order_of_its_table(
    rows: list[ModelToImport], data: st.DataObject
) -> None:
    # Two releases may ship the same table in another order, and their computers list alike.
    shuffled = data.draw(st.permutations(rows))

    assert _in_order(*shuffled) == _in_order(*rows)


def test_a_release_without_public_models_lists_none(world: ModelsWorld) -> None:
    assert world.service.list_public_models(PRACTITIONER) == []


def test_the_list_gives_each_row_of_the_table_once_and_leaves_the_table_as_it_was(
    world: ModelsWorld,
) -> None:
    table = [public_row("Zeta Lab"), public_row("Alpha Lab")]
    world.source.public = list(table)

    shown = world.service.list_public_models(PRACTITIONER)

    assert shown == [table[1], table[0]]
    assert world.source.public == table
