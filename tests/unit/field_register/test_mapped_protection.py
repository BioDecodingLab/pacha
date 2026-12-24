"""Stations that a model's mapping protects, from the guesses and mappings alone (D-949).

The scene holds one photo at ST22 in sequence 40 and one at ST23 in sequence 41, and its version 2
of the rule marks the paca and leaves the deer unmarked. Minutes count from the world's clock. A
guess is written as the run that made it read the mapping then, so a guess of a category that
names «no species» carries no value (UC-28 V4.2). A mapping names guesses from its record until
any later Model record of the model arrives, which names the species again if the category keeps
it.
"""

import contextlib
import dataclasses
import datetime as dt
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.field_register.tables import SpeciesNamingRow, StationRow
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import RecordId, SpeciesId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import OwnerFile, StationView
from tests.support.field_register import RegisterWorld
from tests.support.field_register_reactions import (
    DEER,
    MODEL,
    PACA,
    Placed,
    Scene,
    answer,
    arrive,
    arrive_waiting,
    at,
    guessed_by,
    hand,
    ident,
    listed,
    mapped,
    medium,
    replaced,
    rule_version,
    setting,
)

_PUDU: Final = "Pudu mephistophiles"
_OTHER_CATEGORY: Final = "Cuniculus"
_OTHER_MODEL: Final = uuid.UUID("0190f2a4-0000-7000-8000-000000009002")
_COATI: Final = SpeciesId(uuid.UUID("0190f2a4-0000-7000-8000-000000008003"))
_ST22: Final = 40
_ST23: Final = 41


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[Scene]:
    with _opened(tmp_path) as scene:
        yield scene


@contextlib.contextmanager
def _opened(folder: Path) -> Iterator[Scene]:
    """Open two stations with one photo each, both landed before the test's acts."""
    with Scene.open(folder) as scene:
        world = scene.world
        hand(
            world,
            medium(world, 1, Placed(scene.first, sequence=_ST22), 0),
            medium(world, 2, Placed(scene.second, sequence=_ST23), 0),
        )
        arrive_waiting(world, minute=1)
        yield scene


def _land(scene: Scene, *records: Record, minute: int) -> None:
    arrive(scene.world, *records, minute=minute)


def _guess(
    scene: Scene, sequence: int, minute: int, category: str = _PUDU, *, model: uuid.UUID = MODEL
) -> None:
    _land(scene, guessed_by(scene.world, sequence, minute, category, model=model), minute=minute)


def _map(scene: Scene, minute: int, species: SpeciesId, *, model: uuid.UUID = MODEL) -> None:
    _land(scene, mapped(scene.world, {_PUDU: species}, minute, model=model), minute=minute)


def _protected(scene: Scene) -> dict[str, dt.datetime]:
    """Give the moment from which each protected station counts as protected, by its code."""
    moments = {row.code: row.protected_since for row in scene.world.rows(StationRow)}
    return {
        code: dt.datetime.fromisoformat(since)
        for code, since in moments.items()
        if since is not None
    }


def test_a_new_mapping_protects_the_earlier_guesses_of_the_category(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    assert not _protected(scene)

    _map(scene, 20, PACA)

    assert _protected(scene) == {"ST22": at(20)}


def test_a_guess_after_the_mapping_protects_from_the_guess(scene: Scene) -> None:
    _map(scene, 20, PACA)

    _guess(scene, _ST22, 30)

    assert _protected(scene) == {"ST22": at(30)}


def test_a_category_that_names_no_sensitive_species_protects_nothing(scene: Scene) -> None:
    _guess(scene, _ST22, 10)

    _map(scene, 20, DEER)

    assert not _protected(scene)


def test_only_the_guesses_of_the_model_and_category_are_named(scene: Scene) -> None:
    _guess(scene, _ST22, 10, _OTHER_CATEGORY)
    _guess(scene, _ST23, 11, model=_OTHER_MODEL)

    _map(scene, 20, PACA)

    assert not _protected(scene)


def test_a_later_mapping_unprotects_nothing_and_names_no_later_guess(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 20, PACA)

    _map(scene, 30, DEER)
    _guess(scene, _ST23, 40)

    assert _protected(scene) == {"ST22": at(20)}


def test_a_species_marked_after_the_category_left_it_protects_nothing(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 20, DEER)
    _map(scene, 30, PACA)
    version_2 = RecordId(scene.marks[-1].identifier)

    _land(scene, setting(scene.world, version_2, DEER, 40), minute=40)

    # Version 2 marks the paca, and the setting marks the deer from minute 40, when the category
    # no longer mapped to it.
    assert _protected(scene) == {"ST22": at(30)}


def test_the_first_replacing_record_ends_a_naming(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 20, DEER)
    _map(scene, 30, _COATI)
    version_2 = RecordId(scene.marks[-1].identifier)
    _land(scene, setting(scene.world, version_2, DEER, 40), minute=40)

    _map(scene, 50, _COATI)

    assert not _protected(scene)


@pytest.mark.parametrize(
    ("of_lower", "of_greater", "protected"),
    [
        pytest.param(PACA, DEER, {}, id="the greater names the deer"),
        pytest.param(DEER, PACA, {"ST22": at(20)}, id="the greater names the paca"),
    ],
)
def test_of_two_records_of_one_time_the_greater_identifier_replaces_the_other(
    scene: Scene,
    of_lower: SpeciesId,
    of_greater: SpeciesId,
    protected: dict[str, dt.datetime],
) -> None:
    _guess(scene, _ST22, 10)
    lower, greater = (RecordId(ident(number)) for number in (9101, 9102))
    first = mapped(scene.world, {_PUDU: of_lower}, 20).model_copy(update={"identifier": lower})
    second = mapped(scene.world, {_PUDU: of_greater}, 20).model_copy(update={"identifier": greater})

    _land(scene, first, second, minute=20)

    assert _protected(scene) == protected


def test_a_later_mapping_that_keeps_the_species_keeps_the_first_moment(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 20, PACA)

    _map(scene, 30, PACA)

    assert _protected(scene) == {"ST22": at(20)}


def test_a_mark_that_ended_before_the_mapping_protects_nothing(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    # Version 3 takes the paca's mark away as the mapping is signed.
    _land(scene, rule_version(scene.world, 2, minute=20), minute=20)

    _map(scene, 20, PACA)

    assert not _protected(scene)


def test_a_mark_that_starts_as_a_mapping_is_replaced_protects_nothing(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 20, DEER)
    _map(scene, 30, _COATI)
    version_2 = RecordId(scene.marks[-1].identifier)

    _land(scene, setting(scene.world, version_2, DEER, 30), minute=30)

    assert not _protected(scene)


def test_a_merge_after_the_category_left_the_species_protects_nothing(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 20, DEER)
    _map(scene, 30, _COATI)

    _land(scene, replaced(scene.world, DEER, PACA, minute=40), minute=40)

    assert not _protected(scene)


def test_a_record_of_another_model_ends_no_naming(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 30, _COATI, model=_OTHER_MODEL)
    # The classifier's mapping, signed at minute 20, arrives after the other model's later one.
    _land(scene, mapped(scene.world, {_PUDU: DEER}, 20), minute=35)
    version_2 = RecordId(scene.marks[-1].identifier)

    _land(scene, setting(scene.world, version_2, DEER, 40), minute=40)

    assert _protected(scene) == {"ST22": at(40)}


def test_the_earliest_guess_of_a_category_decides_which_photos_carry_it(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _land(scene, medium(scene.world, 1, Placed(scene.second, sequence=42), 15), minute=15)
    _guess(scene, _ST22, 25)

    _map(scene, 30, PACA)

    # The photo left sequence 40 between the two guesses.
    assert _protected(scene) == {"ST23": at(30)}


def test_an_earlier_guess_that_arrives_after_the_mapping_reaches_the_moved_photo(
    scene: Scene,
) -> None:
    _land(scene, medium(scene.world, 1, Placed(scene.second, sequence=42), 15), minute=15)
    _guess(scene, _ST22, 25)
    _map(scene, 30, PACA)

    _land(scene, guessed_by(scene.world, _ST22, 10, _PUDU), minute=35)

    # The naming still holds from the mapping, and its guess now reaches the photo that left.
    assert _protected(scene) == {"ST23": at(30)}


def test_the_earliest_guess_of_a_category_decides_even_when_it_arrives_last(scene: Scene) -> None:
    _map(scene, 5, PACA)
    _land(scene, medium(scene.world, 1, Placed(scene.second, sequence=42), 15), minute=15)
    _guess(scene, _ST22, 25)

    _land(scene, guessed_by(scene.world, _ST22, 10, _PUDU), minute=35)

    # The photo left sequence 40 between the two guesses. It sat there at the earlier one, so it
    # protects its first station from then, and its second one from the move.
    assert _protected(scene) == {"ST22": at(10), "ST23": at(15)}


def test_a_species_marked_while_the_category_names_it_protects(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 20, DEER)
    version_2 = RecordId(scene.marks[-1].identifier)

    _land(scene, setting(scene.world, version_2, DEER, 40), minute=40)

    assert _protected(scene) == {"ST22": at(40)}


@pytest.mark.parametrize(("earlier", "later"), [(_PUDU, _OTHER_CATEGORY), (_OTHER_CATEGORY, _PUDU)])
def test_each_category_that_gives_a_species_names_the_sequence_from_its_own_guess(
    scene: Scene, earlier: str, later: str
) -> None:
    _guess(scene, _ST22, 10, earlier)
    _land(scene, medium(scene.world, 1, Placed(scene.second, sequence=42), 15), minute=15)
    _guess(scene, _ST22, 25, later)

    both = {_PUDU: PACA, _OTHER_CATEGORY: PACA}
    _land(scene, mapped(scene.world, both, 30), minute=30)

    # Only the earlier guess reaches the photo, which left sequence 40 before the later one.
    assert _protected(scene) == {"ST23": at(30)}


def test_an_answer_keeps_its_own_naming_beside_a_mapping(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 20, DEER)
    _land(scene, answer(scene.world, _ST22, 25, DEER), minute=25)
    _map(scene, 30, _COATI)
    version_2 = RecordId(scene.marks[-1].identifier)

    _land(scene, setting(scene.world, version_2, DEER, 40), minute=40)

    # The mapping stopped naming the deer at minute 30, and the answer still does.
    assert _protected(scene) == {"ST22": at(40)}


def test_a_value_that_is_no_species_of_the_list_names_nothing(scene: Scene) -> None:
    _guess(scene, _ST22, 10)

    _map(scene, 20, _COATI)

    assert not scene.world.rows(SpeciesNamingRow)


def test_the_rule_page_lists_no_station_of_a_mapping_that_was_replaced(scene: Scene) -> None:
    view = StationView(OwnerFile.of(scene.world.folder, Module.FIELD_REGISTER))
    _guess(scene, _ST22, 10)
    _map(scene, 20, DEER)
    listed_while_mapped = [each.station for each in view.positions_under(DEER)]

    _map(scene, 30, PACA)

    assert (listed_while_mapped, view.positions_under(DEER)) == (["ST22"], [])


def test_the_rule_page_keeps_a_station_that_a_replaced_mapping_protected(scene: Scene) -> None:
    view = StationView(OwnerFile.of(scene.world.folder, Module.FIELD_REGISTER))
    _guess(scene, _ST22, 10)
    _map(scene, 20, PACA)

    _map(scene, 30, DEER)

    # The page names the stations that stay at about 11 km when the paca leaves the rule.
    stays = [(each.station, each.from_km) for each in view.positions_under(PACA)]
    assert stays == [("ST22", 11)]


@pytest.mark.parametrize("missing", ["proposed_by", "model_category"])
def test_a_guess_without_its_model_or_category_is_named_by_its_value(
    scene: Scene, missing: str
) -> None:
    whole = guessed_by(scene.world, _ST22, 10, _PUDU, value=PACA)
    body = {key: value for key, value in whole.body.items() if key != missing}

    _land(scene, whole.model_copy(update={"body": body}), minute=10)

    assert _protected(scene) == {"ST22": at(10)}


def test_records_handled_while_they_wait_and_then_arrived_name_once(scene: Scene) -> None:
    guess = guessed_by(scene.world, _ST22, 10, _PUDU)
    mapping = mapped(scene.world, {_PUDU: PACA}, 20)

    hand(scene.world, guess, mapping)
    waited = _protected(scene)
    _land(scene, guess, mapping, minute=20)

    assert waited == _protected(scene) == {"ST22": at(20)}
    assert len(scene.world.rows(SpeciesNamingRow)) == 1


def test_a_photo_moved_before_the_mapping_protects_only_where_it_went(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    moved = medium(scene.world, 1, Placed(scene.second, sequence=42), 15)
    _land(scene, moved, minute=15)

    _map(scene, 20, PACA)

    # The photo sat in sequence 40 when the program guessed, and stands at ST23 at the mapping.
    assert _protected(scene) == {"ST23": at(20)}


def test_an_answer_and_a_guess_of_one_sequence_reach_their_own_photos(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _land(scene, medium(scene.world, 1, Placed(scene.second, sequence=42), 15), minute=15)
    _land(scene, medium(scene.world, 3, Placed(scene.first, sequence=_ST22), 17), minute=17)
    _land(scene, answer(scene.world, _ST22, 20, PACA), minute=20)

    _map(scene, 30, PACA)

    # The answer protects the photo in the sequence at minute 20. The guess, older, also reaches
    # the photo that left before the answer, from the mapping.
    assert _protected(scene) == {"ST22": at(20), "ST23": at(30)}


def test_a_species_listed_after_the_mapping_is_still_named(scene: Scene) -> None:
    _guess(scene, _ST22, 10)
    _map(scene, 20, _COATI)

    _land(scene, listed(scene.world, _COATI, minute=25), minute=25)
    version_2 = RecordId(scene.marks[-1].identifier)
    _land(scene, setting(scene.world, version_2, _COATI, 30), minute=30)

    assert _protected(scene) == {"ST22": at(30)}


@dataclasses.dataclass(frozen=True)
class _Guess:
    """A guess of a category, with the value that its run read, at a minute."""

    model: uuid.UUID
    category: str
    sequence: int
    minute: int
    value: SpeciesId | None


@dataclasses.dataclass(frozen=True)
class _Mapping:
    """A record of a model's mapping of both categories to species, at a minute."""

    model: uuid.UUID
    pudu: SpeciesId
    other: SpeciesId
    minute: int

    def of(self, category: str) -> SpeciesId:
        """Give the species that the record maps a category to."""
        return self.pudu if category == _PUDU else self.other


@dataclasses.dataclass(frozen=True)
class _Arriving:
    """A record's act, how long after its signature it arrived, and whether it first waited."""

    act: _Guess | _Mapping
    delay: int
    waited: bool

    @property
    def arrived(self) -> int:
        """The minute of its arrival, which every computer shares."""
        return self.act.minute + self.delay


_models = st.sampled_from([MODEL, _OTHER_MODEL])
_categories = st.sampled_from([_PUDU, _OTHER_CATEGORY])
_minutes = st.integers(2, 30)
_guesses = st.builds(
    _Guess,
    _models,
    _categories,
    st.sampled_from([_ST22, _ST23]),
    _minutes,
    st.sampled_from([None, DEER, PACA]),
)
_species = st.sampled_from([DEER, PACA])
_mappings = st.builds(_Mapping, _models, _species, _species, _minutes)
_histories = st.tuples(
    st.lists(st.builds(_Arriving, _guesses, st.integers(0, 20), st.booleans()), max_size=4),
    # Each mapping takes a minute of its own, so their order does not rest on the records' ids.
    st.lists(
        st.builds(_Arriving, _mappings, st.integers(0, 20), st.booleans()),
        max_size=4,
        unique_by=lambda each: each.act.minute,
    ),
).map(lambda lists: [*lists[0], *lists[1]])


def _record(world: RegisterWorld, act: _Guess | _Mapping) -> Record:
    if isinstance(act, _Mapping):
        both = {_PUDU: act.pudu, _OTHER_CATEGORY: act.other}
        return mapped(world, both, act.minute, model=act.model)
    return guessed_by(
        world, act.sequence, act.minute, act.category, value=act.value, model=act.model
    )


def _replaced_at(mapping: _Mapping, arriving: list[_Arriving]) -> int | None:
    """Give the arrival of the first later record of the model, which carries its mapping."""
    later = [
        each.arrived
        for each in arriving
        if isinstance(each.act, _Mapping)
        and each.act.model == mapping.model
        and each.act.minute > mapping.minute
    ]
    return min(later, default=None)


def _expected(arriving: list[_Arriving]) -> dict[str, dt.datetime]:
    """Work out by hand since when the paca, marked before every act, protects each station."""
    mappings = [each.act for each in arriving if isinstance(each.act, _Mapping)]
    moments: dict[str, list[int]] = {}
    for guess in (each.act for each in arriving if isinstance(each.act, _Guess)):
        found = [guess.minute] if guess.value == PACA else []
        for mapping in mappings:
            if mapping.model != guess.model or mapping.of(guess.category) != PACA:
                continue
            since, until = max(guess.minute, mapping.minute), _replaced_at(mapping, arriving)
            if until is None or until > since:
                found.append(since)
        if found:
            moments.setdefault("ST22" if guess.sequence == _ST22 else "ST23", []).extend(found)
    return {code: at(min(found)) for code, found in moments.items()}


def _run(arriving: list[_Arriving], order: list[int]) -> tuple[dict[str, dt.datetime], object]:
    """Hand a register of its own the records in one order, each with its own arrival."""
    with tempfile.TemporaryDirectory() as name, _opened(Path(name)) as scene:
        records = [_record(scene.world, each.act) for each in arriving]
        hand(scene.world, *(records[at_] for at_ in order if arriving[at_].waited))
        for position in order:
            _land(scene, records[position], minute=arriving[position].arrived)
        namings = sorted(
            str((row.species, row.sequence, row.named_at, row.held_from, row.held_until))
            for row in scene.world.rows(SpeciesNamingRow)
        )
        return _protected(scene), namings


@settings(max_examples=25)  # Each example lands its records over two real files.
@given(history=_histories, data=st.data())
def test_every_order_of_arrival_protects_from_the_same_moments(
    history: list[_Arriving], data: st.DataObject
) -> None:
    orders = [list(data.draw(st.permutations(range(len(history))))) for _ in range(2)]

    first, second = (_run(history, order) for order in orders)

    assert first == second
    assert first[0] == _expected(history)
