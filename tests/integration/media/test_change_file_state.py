"""«Papelera», a restore and «Borrar el archivo» over Media's own file (UC-10 V7, D-956).

The contract test of the operation checks one restored and one erased photo. These tests add what
two computers and a whole card make of the act, and who sees the file afterwards.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.media.tables import CardMediumRow, SequenceRow
from pacha.shared_kernel.dtos import MediaSelection
from pacha.shared_kernel.enumerations import FileState, LostMediumSequenceDecision, Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import CardId, ComputerKeyId, MediaId, PersonId
from pacha.shared_kernel.records import Record
from tests.support.bus import arrival
from tests.support.media_world import MediaWorld
from tests.support.restores import RestoreScene, restore_scene_in
from tests.support.store_check import StoreScene

PLAIN = "IMG_0002.JPG"
OTHER_KEY = ComputerKeyId("d" * 64)
AVAILABLE, BIN, ERASED = FileState.AVAILABLE, FileState.IN_THE_RECYCLE_BIN, FileState.ERASED


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path / "first") as made:
        yield made


@pytest.fixture
def second(tmp_path: Path, scene: RestoreScene) -> Iterator[MediaWorld]:
    """Open a second coordinator's computer, which received the import of the first."""
    with MediaWorld.open(tmp_path / "second", key=OTHER_KEY) as world:
        _receive(world, scene.world.outbox.appended)
        world.shell.later()
        yield world


def _receive(world: MediaWorld, records: list[Record]) -> None:
    history = world.outbox.waiting.history
    for record in records:
        history.land(arrival(record, len(history.arrivals) + 1))
    world.outbox.bus.catch_up()


def _change(
    world: MediaWorld, selection: MediaSelection, state: FileState, reason: str | None = None
) -> list[Record]:
    before = len(world.outbox.appended)
    world.service.change_file_state(world.coordinator, selection, state, reason)
    world.shell.later()
    return world.outbox.appended[before:]


def _photo(scene: RestoreScene, name: str = PLAIN) -> MediaSelection:
    return MediaSelection(media=frozenset({scene.medium(name)}), card=None, deployment=None)


def _states(world: MediaWorld) -> dict[str, tuple[str, str | None]]:
    return {
        name: (row.file_state, row.file_state_reason) for name, row in world.media_by_name().items()
    }


@pytest.mark.parametrize("by_card", [True, False], ids=["card", "deployment"])
def test_an_act_on_a_card_or_a_deployment_records_every_medium_of_it(
    scene: RestoreScene, *, by_card: bool
) -> None:
    card = CardId(uuid.UUID(scene.world.cards()[0].id))
    selection = MediaSelection(
        media=None,
        card=card if by_card else None,
        deployment=None if by_card else scene.deployment(),
    )

    made = _change(scene.world, selection, BIN, "tarjeta de prueba")

    media = {row.id for row in scene.world.card_media()}
    assert sorted(str(record.body["id"]) for record in made) == sorted(media)
    assert {record.type for record in made} == {"CardMedium"}
    assert set(_states(scene.world).values()) == {(BIN.value, "tarjeta de prueba")}


def test_an_act_whose_state_one_file_forbids_records_nothing(scene: RestoreScene) -> None:
    scene.set_state(PLAIN, FileState.LOST, "tarjeta formateada")
    card = CardId(uuid.UUID(scene.world.cards()[0].id))
    before = len(scene.world.outbox.appended)

    with pytest.raises(ValueError, match="no file goes from lost"):
        scene.world.service.change_file_state(
            scene.world.coordinator,
            MediaSelection(media=None, card=card, deployment=None),
            BIN,
            "borrosa",
        )

    assert len(scene.world.outbox.appended) == before


def test_a_selection_that_names_one_unknown_medium_changes_no_other(scene: RestoreScene) -> None:
    before = scene.snapshot()
    unknown = MediaId(uuid.UUID(int=77))

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.change_file_state(
            scene.world.coordinator,
            MediaSelection(
                media=frozenset({scene.medium(PLAIN), unknown}), card=None, deployment=None
            ),
            BIN,
            "borrosa",
        )

    assert scene.snapshot() == before


def test_a_decision_that_arrives_after_a_later_record_leaves_the_sequence_incomplete(
    scene: RestoreScene, second: MediaWorld
) -> None:
    _receive(second, _change(scene.world, _photo(scene), BIN, "borrosa"))
    scene.world.service.mark_medium_lost(
        scene.world.coordinator,
        scene.medium(PLAIN),
        "borrosa",
        LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA,
    )
    scene.world.shell.later()
    decision = scene.world.outbox.appended[-1]
    # A clock correction made after the decision reaches the second computer first (UC-14 E19).
    row = scene.row(PLAIN)
    scene.set_state(PLAIN, BIN, row.file_state_reason, since=row.file_state_since)
    _receive(second, scene.world.outbox.appended[-1:])

    _receive(second, [decision])

    with second.own.bound():
        medium = CardMediumRow.get(CardMediumRow.id == str(scene.medium(PLAIN)))
        assert SequenceRow.get(SequenceRow.id == medium.sequence).incomplete


def test_a_photo_that_an_expert_brought_is_none_of_the_media_of_this_act(
    scene: RestoreScene,
) -> None:
    # The act records a «CardMedium», and a brought photo has no card (UC-49 removes the photo).
    brought = StoreScene.over(scene.world).bring_photo()

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.change_file_state(
            scene.world.coordinator,
            MediaSelection(media=frozenset({brought}), card=None, deployment=None),
            ERASED,
            "muestra una cara",
        )


@pytest.mark.parametrize(
    ("state", "readers"), [(BIN, {Role.COORDINATOR}), (ERASED, set())], ids=["bin", "erased"]
)
def test_only_the_coordinators_open_a_file_in_papelera_and_nobody_an_erased_one(
    scene: RestoreScene, state: FileState, readers: set[Role]
) -> None:
    people = {role: scene.world.people.give(PersonId(uuid.uuid4()), role) for role in Role}
    _change(scene.world, _photo(scene), state, "muestra una cara")

    shown = {
        role: scene.world.service.get_medium(person, scene.medium(PLAIN))
        for role, person in people.items()
    }

    assert {role for role, file in shown.items() if file.content is not None} == readers


@pytest.mark.parametrize("erased_first", [True, False], ids=["erased first", "erased last"])
def test_an_erasure_stands_beside_another_coordinators_act_in_either_order(
    scene: RestoreScene, second: MediaWorld, *, erased_first: bool
) -> None:
    # Both coordinators see the photo in «Papelera». One restores it and the other erases it
    # before either computer receives the other's act (UC-10 V7, D-956).
    _receive(second, _change(scene.world, _photo(scene), BIN, "borrosa"))
    second.shell.later()
    eraser, restorer = (scene.world, second) if erased_first else (second, scene.world)
    if erased_first:
        restorer.shell.later()
    else:
        eraser.shell.later()
    erasure = _change(eraser, _photo(scene), ERASED, "pedido de la persona")
    restore = _change(restorer, _photo(scene), AVAILABLE)

    _receive(eraser, restore)
    _receive(restorer, erasure)

    assert (erasure[0].time < restore[0].time) is erased_first
    assert _states(eraser)[PLAIN] == (ERASED.value, "pedido de la persona")
    assert _states(restorer) == _states(eraser)


def test_an_act_that_arrives_late_undoes_no_later_act(
    scene: RestoreScene, second: MediaWorld
) -> None:
    binned = _change(scene.world, _photo(scene), BIN, "borrosa")
    _receive(second, binned)
    second.shell.later()
    again = [
        *_change(second, _photo(scene), AVAILABLE),
        *_change(second, _photo(scene), BIN, "muestra una cara"),
    ]
    # The first computer restored the photo before the second one's two acts reached it.
    restored = _change(scene.world, _photo(scene), AVAILABLE)

    _receive(second, restored)
    _receive(scene.world, again)

    assert restored[0].time < again[-1].time
    assert _states(second)[PLAIN] == (BIN.value, "muestra una cara")
    assert _states(scene.world) == _states(second)


def test_an_erasure_that_arrives_after_a_later_act_still_shows(
    scene: RestoreScene, second: MediaWorld, tmp_path: Path
) -> None:
    # A third computer receives the restore, made later, before the erasure (D-371, D-956).
    _receive(second, _change(scene.world, _photo(scene), BIN, "borrosa"))
    second.shell.later()
    second.shell.later()
    erasure = _change(scene.world, _photo(scene), ERASED, "pedido de la persona")
    restore = _change(second, _photo(scene), AVAILABLE)
    with MediaWorld.open(tmp_path / "third", key=ComputerKeyId("e" * 64)) as third:
        _receive(third, scene.world.outbox.appended[:-1])
        _receive(third, restore)
        assert _states(third)[PLAIN] == (AVAILABLE.value, None)

        _receive(third, erasure)

        assert _states(third)[PLAIN] == (ERASED.value, "pedido de la persona")
