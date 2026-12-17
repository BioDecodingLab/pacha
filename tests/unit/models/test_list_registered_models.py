"""The rules of the list of models that the screens of UC-27 and UC-28 offer.

The contract test of list_registered_models compares one scene field by field. These tests add
what that scene leaves out: the order of the rows, which models have no row, and whether each row
agrees with its model's summary (C18 of D-1066).
"""

import uuid
from pathlib import Path

import pytest

from pacha.models.rules import STATE_ORDER, listing_order
from pacha.models.store import ModelStore
from pacha.shared_kernel.dtos import RegisteredModelRow
from pacha.shared_kernel.enumerations import ModelKind, ModelState
from pacha.shared_kernel.identifiers import ModelId, ObservationFieldId
from tests.support.model_listing import listing_scene
from tests.support.models import PRACTITIONER, ModelsWorld, declaration


def _row(  # pylint: disable=too-many-arguments  # A test names each part that decides the order.
    name: str = "Net",
    *,
    version: str = "v1",
    size: str | None = "compact",
    state: ModelState = ModelState.REGISTERED,
    model: int = 1,
) -> RegisteredModelRow:
    return RegisteredModelRow(
        model=ModelId(uuid.UUID(int=model)),
        model_name=name,
        model_version=version,
        model_size=size,
        model_kind=ModelKind.DETECTOR,
        jobs=frozenset({ObservationFieldId(uuid.UUID(int=41))}),
        state=state,
        public_source=None,
        trained_here=False,
        dataset_version_name=None,
        weights_retired=False,
        untested=True,
        local_use_only=False,
    )


def _in_order(*rows: RegisteredModelRow) -> list[RegisteredModelRow]:
    return sorted(rows, key=listing_order)


def test_the_states_come_current_accepted_registered_superseded_then_rejected() -> None:
    by_state = {state: _row("Same", state=state, model=n) for n, state in enumerate(ModelState)}

    ordered = _in_order(*reversed(by_state.values()))

    assert [row.state.value for row in ordered] == [
        "Current",
        "Accepted",
        "Registered",
        "Superseded",
        "Rejected",
    ]


def test_the_state_order_names_each_state_once() -> None:
    assert sorted(STATE_ORDER) == sorted(ModelState)


def test_the_state_comes_before_the_name() -> None:
    first = _row("Zorro", state=ModelState.CURRENT, model=1)
    second = _row("Águila", state=ModelState.ACCEPTED, model=2)

    assert _in_order(second, first) == [first, second]


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["Zorro", "Águila", "Bear"], ["Águila", "Bear", "Zorro"]),
        (["bear", "Aguila", "Cat"], ["Aguila", "bear", "Cat"]),
        (["Ñandú", "Nutria", "Oso"], ["Ñandú", "Nutria", "Oso"]),
    ],
    ids=["an accent counts as its letter", "case does not count", "ñ folds to n"],
)
def test_a_name_compares_without_case_and_accents(names: list[str], expected: list[str]) -> None:
    rows = [_row(name, model=n) for n, name in enumerate(names)]

    assert [row.model_name for row in _in_order(*rows)] == expected


def test_a_version_compares_without_case_after_the_name() -> None:
    first = _row("Net", version="a", model=1)
    second = _row("Net", version="B", model=2)
    other_name = _row("Dog", version="z", model=3)

    assert _in_order(second, first, other_name) == [other_name, first, second]


def test_a_size_compares_without_case() -> None:
    first = _row(size="compact", model=1)
    second = _row(size="Large", model=2)

    assert _in_order(second, first) == [first, second]


def test_a_size_decides_only_when_the_name_and_the_version_agree() -> None:
    older_large = _row(version="v1", size="large", model=1)
    newer_compact = _row(version="v2", size="compact", model=2)

    assert _in_order(newer_compact, older_large) == [older_large, newer_compact]


def test_a_model_without_a_size_comes_before_the_sizes_of_its_name_and_version() -> None:
    without = _row(size=None, model=1)
    small = _row(size="a", model=2)

    assert _in_order(small, without) == [without, small]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (("aguila", "v", "x"), ("Águila", "V", "X")),
        (("Net", "aguila", "x"), ("Net", "Águila", "X")),
        (("Net", "v", "aguila"), ("Net", "v", "Águila")),
    ],
    ids=["the name decides", "the version decides", "the size decides"],
)
def test_texts_that_fold_alike_keep_the_order_of_their_raw_name_then_version_then_size(
    first: tuple[str, str, str], second: tuple[str, str, str]
) -> None:
    low = _row(first[0], version=first[1], size=first[2], model=2)
    high = _row(second[0], version=second[1], size=second[2], model=1)

    assert _in_order(high, low) == [low, high]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (("Águila", "v1", "x"), ("aguila", "v2", "x")),
        (("Águila", "v", "a"), ("aguila", "v", "b")),
        (("Net", "Águila", "a"), ("Net", "aguila", "b")),
    ],
    ids=[
        "a name leaves the order to the version",
        "a name leaves the order to the size",
        "a version leaves the order to the size",
    ],
)
def test_a_text_that_differs_only_in_case_and_accents_leaves_the_order_to_the_later_parts(
    first: tuple[str, str, str], second: tuple[str, str, str]
) -> None:
    low = _row(first[0], version=first[1], size=first[2], model=2)
    high = _row(second[0], version=second[1], size=second[2], model=1)

    assert _in_order(high, low) == [low, high]


def test_two_models_with_the_same_texts_keep_the_order_of_their_identifiers() -> None:
    rows = [_row(model=number) for number in (3, 1, 2)]

    ordered = [row.model for row in _in_order(*rows)]

    assert ordered == [ModelId(uuid.UUID(int=number)) for number in (1, 2, 3)]


def test_the_service_lists_the_rows_in_the_order_of_the_rule(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        for name in ("Zorro", "Águila", "Bear"):
            world.import_model(declaration(name))

        listed = world.service.list_registered_models(PRACTITIONER)

    assert [row.model_name for row in listed] == ["Águila", "Bear", "Zorro"]


def test_a_world_without_models_lists_nothing(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        assert world.service.list_registered_models(PRACTITIONER) == []


def test_a_model_without_a_size_keeps_its_row_and_shows_no_size(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        model = world.detector()
        with world.own.transaction() as connection:
            connection.execute("UPDATE model SET model_size = NULL WHERE id = ?", (str(model),))

        (row,) = world.service.list_registered_models(PRACTITIONER)

    assert (row.model, row.model_size) == (model, None)


def test_a_model_whose_removal_counts_has_no_row(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        kept = world.detector("Kept")
        removed = world.detector("Removed")
        world.service.delete_model(PRACTITIONER, removed)

        listed = world.service.list_registered_models(PRACTITIONER)

    assert [row.model for row in listed] == [kept]


def test_a_model_whose_removal_has_not_arrived_keeps_its_row(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        waiting = world.detector()
        world.service.delete_model(PRACTITIONER, waiting)

        before = [row.model for row in world.service.list_registered_models(PRACTITIONER)]
        world.arrive()
        after = [row.model for row in world.service.list_registered_models(PRACTITIONER)]

    assert (before, after) == ([waiting], [])


def test_a_model_whose_weights_were_deleted_keeps_its_row_with_retired_weights(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path, accepting=True) as world:
        detector = world.detector()
        world.set_state(detector, ModelState.SUPERSEDED)
        world.service.delete_model_weights(PRACTITIONER, detector)

        (row,) = world.service.list_registered_models(PRACTITIONER)

    assert (row.model, row.state, row.weights_retired) == (
        detector,
        ModelState.SUPERSEDED,
        True,
    )


def test_the_state_and_the_untested_mark_agree_with_the_summary_and_the_facts_of_each_model(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        listing_scene(world)
        store = ModelStore(world.own)
        listed = world.service.list_registered_models(PRACTITIONER)

        assert {row.state for row in listed} == set(ModelState)
        for row in listed:
            summary = world.service.get_model_summary(
                PRACTITIONER, row.model_name, row.model_version, row.model_size or ""
            )
            assert (row.model, row.state) == (summary.model, summary.state)
            assert row.untested == store.facts(row.model).untested
