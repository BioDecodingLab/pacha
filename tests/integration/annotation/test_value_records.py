"""The values of a table against the real SQLite file, the bus and the record files.

Two worlds stand for two computers of one organisation. Each adds a value of the same name and
lands the other's records as the exchange does, so the tests check what arrival decides: the value
that arrived first counts on both computers, and the other stays in the history marked not counted
(UC-43 E1.1, D-370). The tests then check that the records of one table give the same rows in
every order, that a record handled twice changes nothing, and that a replay of the arrived records
rebuilds the live file (C52 of D-1079, D-694, D-1091).
"""

import datetime as dt
import itertools
import types
import uuid
from pathlib import Path

import pytest

from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_records import FieldRows, FieldValueHandler
from pacha.annotation.field_rules import wording_of
from pacha.shared_kernel import records as record_module
from pacha.shared_kernel.dtos import ValueTable
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ObservationFieldId,
    PersonId,
    ThreatCategoryProposalId,
)
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import replayed_digest
from tests.support.clock import FakeClock
from tests.support.field_update_contract import change, hold_one_file, text, two_computers
from tests.support.fields import COORDINATOR, EXPERT, SPANISH, FieldScene, value_row
from tests.support.value_tables import list_table, species_row, species_table

_FOUNDING = founding_record(FakeClock())
_BEHAVIOUR = "Qué hace"
_SPECIES = "Especie"
_JUDGEMENTS = "SELECT id, counts FROM field_version"


def _add(
    scene: FieldScene, field: str, given: ValueTable, *, member: PersonId = EXPERT
) -> list[Record]:
    before = len(scene.world.outbox.appended)
    scene.world.service.add_field_values(member, scene.field_named(field), given)
    return scene.acts_from(before)


def _counts(scene: FieldScene, records: list[Record]) -> list[int]:
    # The judgement of each version's arrival, in the order of the records: 1 counts, 0 does not.
    judged = {str(row[0]): int(str(row[1])) for row in scene.world.rows(_JUDGEMENTS)}
    return [
        judged[str(each.identifier)] for each in records if each.type in {"FieldValue", "Species"}
    ]


def _shown(scene: FieldScene, field: str) -> list[str]:
    reading = FieldReads(scene.world.own.connection).find(scene.field_named(field))
    assert reading is not None
    return [each.name.original for each in reading.values]


def _pairs() -> list[str]:
    return ["first arrives first", "second arrives first"]


@pytest.mark.parametrize("first_arrives_first", [True, False], ids=_pairs())
def test_of_two_values_with_one_name_the_one_that_arrived_first_counts_on_both_computers(
    tmp_path: Path, *, first_arrives_first: bool
) -> None:
    with two_computers(tmp_path / "live", _FOUNDING) as (first, second):
        written = [
            _add(first, _BEHAVIOUR, list_table(("Se revuelca", "", "", ""))),
            _add(second, _BEHAVIOUR, list_table(("se REVUELCA", "", "", ""))),
        ]
        while_waiting = (_shown(first, _BEHAVIOUR)[-1], _shown(second, _BEHAVIOUR)[-1])
        records = [
            each for act in (written if first_arrives_first else written[::-1]) for each in act
        ]

        for scene in (first, second):
            scene.world.arrive(*records)

        winner, loser = (0, 1) if first_arrives_first else (1, 0)
        assert while_waiting == ("Se revuelca", "se REVUELCA")
        for scene in (first, second):
            assert _counts(scene, written[winner]) == [1]
            assert _counts(scene, written[loser]) == [0]
            assert _shown(scene, _BEHAVIOUR)[-1] in {"Se revuelca", "se REVUELCA"}
            assert _shown(scene, _BEHAVIOUR).count(_shown(scene, _BEHAVIOUR)[-1]) == 1
        assert _shown(first, _BEHAVIOUR) == _shown(second, _BEHAVIOUR)
        assert _shown(first, _BEHAVIOUR)[-1] == ("Se revuelca", "se REVUELCA")[winner]
        assert hold_one_file(first, second)
        replayed = replayed_digest(tmp_path / "replay", [_FOUNDING, *records])
        assert replayed == database_digest(first.world.own.connection)


def test_a_value_that_waits_is_judged_again_when_the_rival_arrives_and_again_at_its_own_arrival(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        waiting = _add(first, _BEHAVIOUR, list_table(("Se revuelca", "", "", "")))
        rival = _add(second, _BEHAVIOUR, list_table(("Se revuelca", "", "", "")))
        shown_before = _shown(first, _BEHAVIOUR)[-1]

        first.world.arrive(*rival)
        while_waiting = (_counts(first, waiting), _shown(first, _BEHAVIOUR).count("Se revuelca"))
        first.world.arrive(*waiting)

        # Her own act shows at once (D-577). The rival arrived first, so the next handing hides
        # it, and its own arrival leaves it hidden (UC-43 E1.1, D-370).
        assert shown_before == "Se revuelca"
        assert while_waiting == ([0], 1)
        assert _counts(first, waiting) == [0]
        assert _counts(first, rival) == [1]


def _elsewhere(scene: FieldScene, field: str, name: str) -> list[Record]:
    # The record that another computer wrote for a value that its own file held no name for. It
    # does not pass this world's checks, which would refuse the name, and lands as the exchange
    # lands it (D-370).
    reading = FieldReads(scene.world.own.connection).find(scene.field_named(field))
    assert reading is not None
    value = reading.add_values([value_row(name)], added_at=scene.world.clock.now())[0]
    return [
        Record(
            identifier=value.record,
            type=value.record_type,
            version=1,
            author=COORDINATOR,
            key=scene.world.key,
            time=scene.world.clock.now(),
            superseded_record=None,
            body=value.body(),
        )
    ]


def _walks(scene: FieldScene) -> tuple[ObservationFieldId, FieldValueId]:
    # «Camina» is the first starting value of «Qué hace», which PACHA gave and no record created.
    behaviour = scene.field_named(_BEHAVIOUR)
    reading = FieldReads(scene.world.own.connection).find(behaviour)
    assert reading is not None
    assert reading.values[0].name.original == "Camina"
    return behaviour, reading.values[0].id


def test_a_starting_value_holds_its_own_name_for_a_rename_that_only_waits(tmp_path: Path) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        behaviour, walks = _walks(first)
        first.world.service.update_observation_field(
            EXPERT, behaviour, change(texts=(text("name", "Anda", value=walks),))
        )
        rival = _elsewhere(second, _BEHAVIOUR, "Camina")

        for scene in (first, second):
            scene.world.arrive(*rival)

        # The rename waits on the first computer, which shows «Anda». The second never saw it, and
        # the rival is judged by what both hold: «Camina» (D-370, D-1091).
        assert [_counts(scene, rival) for scene in (first, second)] == [[0], [0]]
        assert _shown(first, _BEHAVIOUR)[0] == "Anda"
        assert _shown(second, _BEHAVIOUR)[0] == "Camina"


def test_a_starting_value_whose_rename_arrived_no_longer_holds_its_old_name(tmp_path: Path) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        behaviour, walks = _walks(first)
        rename = _save_rename(first, behaviour, walks)
        rival = _elsewhere(second, _BEHAVIOUR, "Camina")

        for scene in (first, second):
            scene.world.arrive(*rename, *rival)

        assert [_counts(scene, rival) for scene in (first, second)] == [[1], [1]]
        assert hold_one_file(first, second)


def _save_rename(scene: FieldScene, field: ObservationFieldId, value: FieldValueId) -> list[Record]:
    before = len(scene.world.outbox.appended)
    scene.world.service.update_observation_field(
        EXPERT,
        field,
        change(texts=(text("name", "Anda", value=value),)),
    )
    return scene.acts_from(before)


@pytest.mark.parametrize("first_arrives_first", [True, False], ids=_pairs())
def test_of_two_species_with_one_scientific_name_the_first_to_arrive_counts_with_its_proposals(
    tmp_path: Path, *, first_arrives_first: bool
) -> None:
    with two_computers(tmp_path / "live", _FOUNDING) as (first, second):
        written = [
            _add(
                first,
                _SPECIES,
                species_table(species_row("Puma", "Puma concolor", family="Felidae", iucn="VU")),
            ),
            _add(
                second,
                _SPECIES,
                species_table(
                    species_row(
                        "Cougar", "puma  CONCOLOR", family="Felidae", iucn="EN", national="CR"
                    )
                ),
            ),
        ]
        records = [
            each for act in (written if first_arrives_first else written[::-1]) for each in act
        ]

        for scene in (first, second):
            scene.world.arrive(*records)

        winner = "Puma" if first_arrives_first else "Cougar"
        for scene in (first, second):
            assert _shown(scene, _SPECIES) == [winner]
            assert scene.world.rows("SELECT COUNT(*) FROM threat_category_proposal") == [
                (1 if first_arrives_first else 2,)
            ]
            assert scene.world.rows("SELECT COUNT(*) FROM species") == [(1,)]
        assert hold_one_file(first, second)
        replayed = replayed_digest(tmp_path / "replay", [_FOUNDING, *records])
        assert replayed == database_digest(first.world.own.connection)


def test_a_species_that_lost_its_name_keeps_the_group_that_its_table_added(tmp_path: Path) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        won = _add(first, _SPECIES, species_table(species_row("Puma", "Puma concolor")))
        lost = _add(
            second,
            _SPECIES,
            species_table(species_row("Cougar", "Puma concolor", family="Felidae")),
        )

        first.world.arrive(*won, *lost)

        # A group stands alone: another table may name the family, and the list keeps it (D-768).
        assert first.world.rows("SELECT name FROM taxonomic_group") == [("Felidae",)]
        assert _shown(first, _SPECIES) == ["Puma"]


@pytest.mark.parametrize("first_arrives_first", [True, False], ids=_pairs())
def test_two_values_whose_names_meet_only_through_a_translation_hold_one_name_at_arrival(
    tmp_path: Path, *, first_arrives_first: bool
) -> None:
    # «Se revuelca» with its translation «Wallows» meets the value «Wallows» in the English names
    # only, whichever of the two arrives second (UC-43 E1.1, I-72).
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        written = [
            _add(first, _BEHAVIOUR, list_table(("Se revuelca", "Wallows", "", ""))),
            _add(second, _BEHAVIOUR, list_table(("", "Wallows", "", ""))),
        ]
        records = [
            each for act in (written if first_arrives_first else written[::-1]) for each in act
        ]

        for scene in (first, second):
            scene.world.arrive(*records)

        winner, loser = (0, 1) if first_arrives_first else (1, 0)
        for scene in (first, second):
            assert (_counts(scene, written[winner]), _counts(scene, written[loser])) == ([1], [0])
        assert hold_one_file(first, second)


def test_a_species_that_lost_on_its_common_name_holds_no_scientific_name_for_a_later_species(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        puma = _add(first, _SPECIES, species_table(species_row("Puma", "Puma concolor")))
        gato = _add(first, _SPECIES, species_table(species_row("Gato", "Felis concolor")))
        lost = _add(second, _SPECIES, species_table(species_row("puma", "Felis concolor")))

        # «puma» arrives second and loses on its common name, so only «Gato», which arrives last,
        # carries a scientific name that nobody who counts holds (UC-43 E1.1).
        for scene in (first, second):
            scene.world.arrive(*puma, *lost, *gato)

        for scene in (first, second):
            assert [_counts(scene, each) for each in (puma, lost, gato)] == [[1], [0], [1]]
            assert sorted(_shown(scene, _SPECIES)) == ["Gato", "Puma"]
        assert hold_one_file(first, second)


def _delete(scene: FieldScene, field: str, name: str) -> list[Record]:
    # The record of the deletion of the value that the scene shows under this name (UC-43 Delete).
    reading = FieldReads(scene.world.own.connection).find(scene.field_named(field))
    assert reading is not None
    value = next(each.id for each in reading.values if each.name.original == name)
    before = len(scene.world.outbox.appended)
    scene.world.service.delete_field_value(EXPERT, scene.field_named(field), value)
    return scene.acts_from(before)


def test_a_value_whose_deletion_arrived_holds_no_name_for_a_value_that_arrives_after_it(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        deletion = _delete(first, _BEHAVIOUR, "Camina")
        rival = _elsewhere(second, _BEHAVIOUR, "Camina")

        for scene in (first, second):
            scene.world.arrive(*deletion, *rival)

        for scene in (first, second):
            assert _counts(scene, rival) == [1]
            assert _shown(scene, _BEHAVIOUR).count("Camina") == 1
        assert hold_one_file(first, second)


def test_a_species_whose_deletion_arrived_holds_neither_of_its_names_for_a_species_after_it(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        puma = _add(first, _SPECIES, species_table(species_row("Puma", "Puma concolor")))
        deletion = _delete(first, _SPECIES, "Puma")
        # The species added the value, so its chain keeps a creation, and the rival takes both of
        # its names: the common name that the creation gave and the scientific name (UC-43 Delete).
        later = _add(second, _SPECIES, species_table(species_row("Puma", "Puma concolor")))

        for scene in (first, second):
            scene.world.arrive(*puma, *deletion, *later)

        for scene in (first, second):
            assert _counts(scene, later) == [1]
            assert _shown(scene, _SPECIES) == ["Puma"]
        assert hold_one_file(first, second)


def test_a_value_whose_deletion_only_waits_holds_its_name_for_a_value_that_arrives(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        deletion = _delete(first, _BEHAVIOUR, "Camina")
        rival = _elsewhere(second, _BEHAVIOUR, "Camina")

        for scene in (first, second):
            scene.world.arrive(*rival)
        while_waiting = [_counts(scene, rival) for scene in (first, second)]
        for scene in (first, second):
            scene.world.arrive(*deletion)

        # An arrival is judged by what every computer holds, and the deletion has not reached the
        # cloud yet, so the rival loses on both computers, as it would if no deletion existed
        # (D-370, D-1091). The deletion then arrives and removes the old value.
        assert while_waiting == [[0], [0]]
        for scene in (first, second):
            assert _counts(scene, rival) == [0]
            assert "Camina" not in _shown(scene, _BEHAVIOUR)
        assert hold_one_file(first, second)


def test_a_creation_that_waits_holds_no_name_against_another_creation_that_waits(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        mine = _add(scene, _BEHAVIOUR, list_table(("Se revuelca", "", "", "")))
        other = _elsewhere(scene, _BEHAVIOUR, "Se revuelca")

        # A creation that waits may still lose to a rival, so it holds no name against another
        # creation that waits, and only the arrivals decide between the two (D-370).
        with scene.world.own.transaction():
            FieldValueHandler(scene.world.own).handle(other[0], None)

        assert (_counts(scene, mine), _counts(scene, other)) == ([1], [1])


def _value_named(scene: FieldScene, field: str, name: str) -> FieldValueId:
    reading = FieldReads(scene.world.own.connection).find(scene.field_named(field))
    assert reading is not None
    return next(each.id for each in reading.values if each.name.original == name)


def _free(scene: FieldScene, act: str, name: str) -> list[Record]:
    # Her deletion of the value that shows this name, or her rename of it to «Anda», each of
    # which frees the name for the reads of her computer while its record waits.
    if act == "deletes it":
        return _delete(scene, _BEHAVIOUR, name)
    return _save_rename(scene, scene.field_named(_BEHAVIOUR), _value_named(scene, _BEHAVIOUR, name))


def _give_again(scene: FieldScene, command: str, name: str) -> list[Record]:
    # The name through each command that adds a value, which refuse a held name alike (UC-43 V2,
    # Update), so the guard of each reads the names that her computer shows.
    before = len(scene.world.outbox.appended)
    behaviour = scene.field_named(_BEHAVIOUR)
    if command == "table":
        scene.world.service.add_field_values(EXPERT, behaviour, list_table((name, "", "", "")))
    else:
        scene.world.service.update_observation_field(
            EXPERT, behaviour, change(added=(value_row(name),))
        )
    return scene.acts_from(before)


@pytest.mark.parametrize("command", ["table", "update"])
@pytest.mark.parametrize("act", ["deletes it", "renames it"])
@pytest.mark.parametrize("name", ["Camina", "Se revuelca"], ids=["given", "added"])
def test_a_name_that_her_own_waiting_deletion_or_rename_frees_shows_when_she_gives_it_again(
    tmp_path: Path, name: str, act: str, command: str
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        # «Camina» is a starting value that no record created, and «Se revuelca» a value that a
        # table added, so the two have different chains (D-580).
        added = _add(scene, _BEHAVIOUR, list_table(("Se revuelca", "", "", "")))
        scene.world.arrive(*added)
        freed = _free(scene, act, name)
        # The clock moves between the two acts, so the identifier of the deletion or the rename
        # comes first and the bus hands it first, even when both records share one file (D-1091).
        scene.world.clock.advance(dt.timedelta(seconds=1))
        again = _give_again(scene, command, name)
        while_waiting = (_counts(scene, again), _shown(scene, _BEHAVIOUR).count(name))

        scene.world.arrive_in_one_file(*freed, *again)

        # Her act shows at once (D-577), and its arrival keeps it, since the deletion or the rename
        # arrived first and the old value no longer holds the name (D-370).
        assert while_waiting == ([1], 1)
        assert (_counts(scene, again), _shown(scene, _BEHAVIOUR).count(name)) == ([1], 1)
        records = [_FOUNDING, *added, *freed, *again]
        replayed = replayed_digest(tmp_path / "replay", records, one_file=[*freed, *again])
        assert replayed == database_digest(scene.world.own.connection)


def _make_identifiers_in_the_order_of_their_making(
    monkeypatch: pytest.MonkeyPatch, *, ascending: bool
) -> None:
    # The random bits of an identifier decide the order of two records of one instant, so a test
    # that pins the order replaces the source of those bits with a counter that only goes up, or
    # only goes down, and monkeypatch puts the source back at the end of the test (D-1091).
    steps = itertools.count(1)

    def randbits(bits: int) -> int:
        step = next(steps)
        return step if ascending else (1 << bits) - 1 - step

    monkeypatch.setattr(record_module, "secrets", types.SimpleNamespace(randbits=randbits))


@pytest.mark.parametrize("creation_first", [True, False], ids=["creation first", "rename first"])
@pytest.mark.parametrize("name", ["Camina", "Se revuelca"], ids=["given", "added"])
def test_a_value_that_takes_the_name_that_a_rename_of_its_own_change_leaves_shows_in_every_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, *, creation_first: bool
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        # «Camina» is a starting value that no record created, and «Se revuelca» a value that a
        # table added and whose file arrived, so the renamed values have different chains (D-580).
        added = _add(scene, _BEHAVIOUR, list_table(("Se revuelca", "", "", "")))
        scene.world.arrive(*added)
        behaviour = scene.field_named(_BEHAVIOUR)
        renamed = _value_named(scene, _BEHAVIOUR, name)
        _make_identifiers_in_the_order_of_their_making(monkeypatch, ascending=creation_first)

        # One change renames the value and adds a value under its old name, which the guard
        # accepts since the name is free once the change is saved (UC-43 Update step 4).
        expected = sorted(
            [*(each for each in _shown(scene, _BEHAVIOUR) if each != name), "Anda", name]
        )
        before = len(scene.world.outbox.appended)
        scene.world.service.update_observation_field(
            EXPERT,
            behaviour,
            change(added=(value_row(name),), texts=(text("name", "Anda", value=renamed),)),
        )
        saved = scene.acts_from(before)
        new_value = next(each for each in saved if each.body["value"] != str(renamed))
        rename = next(each for each in saved if each.body["value"] == str(renamed))
        while_waiting = (_counts(scene, saved), sorted(_shown(scene, _BEHAVIOUR)))

        scene.world.arrive_in_one_file(*saved)

        # The outbox hands the creation first, whichever identifier is lower, and the bus hands
        # the file by identifier. Her act shows at once (D-577), and both values count at its
        # arrival, as they do when the rename is handed first (D-370, D-1091).
        assert (new_value.identifier < rename.identifier) is creation_first
        assert while_waiting == ([1, 1], expected)
        assert (_counts(scene, saved), sorted(_shown(scene, _BEHAVIOUR))) == ([1, 1], expected)
        replayed = replayed_digest(tmp_path / "replay", [_FOUNDING, *added, *saved], one_file=saved)
        assert replayed == database_digest(scene.world.own.connection)


@pytest.mark.parametrize("creation_first", [True, False], ids=["creation first", "rename first"])
def test_a_species_that_takes_the_common_name_that_a_rename_of_its_own_change_leaves_shows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, creation_first: bool
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        cat = _add(scene, _SPECIES, species_table(species_row("Gato", "Felis catus")))
        scene.world.arrive(*cat)
        species = scene.field_named(_SPECIES)
        _make_identifiers_in_the_order_of_their_making(monkeypatch, ascending=creation_first)

        # The new species has a scientific name of its own, and only the common name is held
        # until the rename of its own change frees it (UC-43 Update step 4).
        row = value_row("Gato").model_copy(update={"scientific_name": "Felis silvestris"})
        renaming = text("name", "Gato casero", value=_value_named(scene, _SPECIES, "Gato"))
        before = len(scene.world.outbox.appended)
        scene.world.service.update_observation_field(
            EXPERT, species, change(added=(row,), texts=(renaming,))
        )
        saved = scene.acts_from(before)
        while_waiting = (_counts(scene, saved), sorted(_shown(scene, _SPECIES)))

        scene.world.arrive_in_one_file(*saved)

        assert (saved[0].identifier < saved[1].identifier) is creation_first
        assert while_waiting == ([1, 1], ["Gato", "Gato casero"])
        assert (_counts(scene, saved), sorted(_shown(scene, _SPECIES))) == (
            [1, 1],
            ["Gato", "Gato casero"],
        )
        replayed = replayed_digest(tmp_path / "replay", [_FOUNDING, *cat, *saved], one_file=saved)
        assert replayed == database_digest(scene.world.own.connection)


def test_a_creation_that_lost_at_its_arrival_stays_lost_when_a_later_file_frees_the_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with two_computers(tmp_path / "live", _FOUNDING) as (first, second):
        behaviour, walks = _walks(first)
        # The creation is made first, so its identifier is lower and the bus hands it before the
        # rename of its file (D-1091).
        _make_identifiers_in_the_order_of_their_making(monkeypatch, ascending=True)
        before = len(first.world.outbox.appended)
        first.world.service.update_observation_field(
            EXPERT,
            behaviour,
            change(added=(value_row("Se revuelca"),), texts=(text("name", "Anda", value=walks),)),
        )
        changed = first.acts_from(before)
        rival = _elsewhere(second, _BEHAVIOUR, "Se revuelca")
        first.world.arrive(*rival)
        # Her creation is hidden now, so her screen offers the rival's value, which she deletes.
        deletion = _delete(first, _BEHAVIOUR, "Se revuelca")

        first.world.arrive_in_one_file(*changed)
        second.world.arrive(*rival)
        second.world.arrive_in_one_file(*changed)
        at_first = (_counts(first, changed), _counts(second, changed))
        for scene in (first, second):
            scene.world.arrive(*deletion)
        first.hand_again()

        # Her creation lost to the rival at its arrival, while her deletion of the rival still
        # waited, so only the arrived versions decided. The deletion of a later file, and a second
        # handing of the rename, leave that judgement alone (D-370, C52 of D-1079).
        assert changed[0].identifier < changed[1].identifier
        assert at_first == ([0, 1], [0, 1])
        for scene in (first, second):
            assert _counts(scene, changed) == [0, 1]
            assert _shown(scene, _BEHAVIOUR).count("Se revuelca") == 0
        assert hold_one_file(first, second)


def test_a_species_that_lost_on_its_scientific_name_stays_lost_when_its_file_renames_a_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with two_computers(tmp_path / "live", _FOUNDING) as (first, second):
        cat = _add(first, _SPECIES, species_table(species_row("Gato", "Felis catus")))
        first.world.arrive(*cat)
        second.world.arrive(*cat)
        _make_identifiers_in_the_order_of_their_making(monkeypatch, ascending=True)
        before = len(first.world.outbox.appended)
        species = first.field_named(_SPECIES)
        row = value_row("Cougar").model_copy(update={"scientific_name": "Puma concolor"})
        first.world.service.update_observation_field(
            EXPERT,
            species,
            change(
                added=(row,),
                texts=(text("name", "Gato casero", value=_value_named(first, _SPECIES, "Gato")),),
            ),
        )
        changed = first.acts_from(before)
        rival = _add(second, _SPECIES, species_table(species_row("Puma", "puma  CONCOLOR")))

        for scene in (first, second):
            scene.world.arrive(*rival)
            scene.world.arrive_in_one_file(*changed)

        # Her species shares no common name with the rival, and the rename of its file frees none
        # of the scientific name that the rival holds (UC-43 E1.1, D-370).
        assert changed[0].identifier < changed[1].identifier
        for scene in (first, second):
            assert _counts(scene, changed) == [0, 1]
            assert sorted(_shown(scene, _SPECIES)) == ["Gato casero", "Puma"]
        assert hold_one_file(first, second)


@pytest.mark.parametrize(
    ("renamed", "other", "ascending"),
    [("Camina", "Corre", True), ("Se revuelca", "Camina", False)],
    ids=["given", "added"],
)
def test_a_rename_that_lost_to_a_rival_stays_lost_when_another_version_of_its_file_is_kept(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    renamed: str,
    other: str,
    *,
    ascending: bool,
) -> None:
    with two_computers(tmp_path / "live", _FOUNDING) as (first, second):
        added = _add(first, _BEHAVIOUR, list_table(("Se revuelca", "", "", "")))
        for scene in (first, second):
            scene.world.arrive(*added)
        value = _value_named(first, _BEHAVIOUR, renamed)
        rival = _save_rename(first, first.field_named(_BEHAVIOUR), value)
        # The change makes the versions in the order of the field's list. «Camina» comes first and
        # «Se revuelca» last, so the counter runs up in the first case and down in the second,
        # and the lost rename gets the lower identifier in both, which the bus hands first
        # (D-1091).
        _make_identifiers_in_the_order_of_their_making(monkeypatch, ascending=ascending)
        before = len(second.world.outbox.appended)
        second.world.service.update_observation_field(
            EXPERT,
            second.field_named(_BEHAVIOUR),
            change(
                texts=(
                    text("name", "Marcha", value=value),
                    text("name", "Otro", value=_value_named(second, _BEHAVIOUR, other)),
                )
            ),
        )
        changed = second.acts_from(before)
        lost = next(each for each in changed if each.body["value"] == str(value))
        kept = next(each for each in changed if each is not lost)
        for scene in (first, second):
            scene.world.arrive(*rival)
            scene.world.arrive_in_one_file(*changed)

        # Her rename replaced the version that the rival's rename replaced, and the rival arrived
        # first, so only the rival's counts. The other rename of her file frees no name, and it
        # leaves that judgement alone, since only creations are judged again (UC-43 E10, D-370).
        assert lost.identifier < kept.identifier
        for scene in (first, second):
            assert _counts(scene, [lost, kept]) == [0, 1]
            assert "Marcha" not in _shown(scene, _BEHAVIOUR)
            assert {"Anda", "Otro"} <= set(_shown(scene, _BEHAVIOUR))
        assert hold_one_file(first, second)


@pytest.mark.parametrize("command", ["table", "update"])
def test_a_species_that_she_deleted_frees_both_its_names_while_the_deletion_waits(
    tmp_path: Path, command: str
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        puma = _add(scene, _SPECIES, species_table(species_row("Puma", "Puma concolor")))
        scene.world.arrive(*puma)
        deletion = _delete(scene, _SPECIES, "Puma")
        scene.world.clock.advance(dt.timedelta(seconds=1))
        before = len(scene.world.outbox.appended)
        species = scene.field_named(_SPECIES)
        if command == "table":
            given = species_table(species_row("Puma", "Puma concolor"))
            scene.world.service.add_field_values(EXPERT, species, given)
        else:
            row = value_row("Puma").model_copy(update={"scientific_name": "Puma concolor"})
            scene.world.service.update_observation_field(EXPERT, species, change(added=(row,)))
        again = scene.acts_from(before)
        while_waiting = (_counts(scene, again), _shown(scene, _SPECIES))

        scene.world.arrive(*deletion)
        scene.world.arrive(*again)

        # The common name and the scientific name each belong to the species whose deletion waits,
        # and her reads show both free (D-577, D-1091).
        assert while_waiting == ([1], ["Puma"])
        assert (_counts(scene, again), _shown(scene, _SPECIES)) == ([1], ["Puma"])
        records = [_FOUNDING, *puma, *deletion, *again]
        assert replayed_digest(tmp_path / "replay", records) == database_digest(
            scene.world.own.connection
        )


def test_two_species_that_name_no_scientific_name_hold_none_and_both_count(tmp_path: Path) -> None:
    # No command adds a species without its scientific name, yet the arrival judges any record that
    # passes its check. An empty text holds no name, so such species clash on their common names
    # only (UC-43 E1).
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        one = _elsewhere(first, _SPECIES, "Dasyprocta")
        other = _elsewhere(second, _SPECIES, "Cuniculus")

        for scene in (first, second):
            scene.world.arrive(*one, *other)

        for scene in (first, second):
            assert (_counts(scene, one), _counts(scene, other)) == ([1], [1])
        assert hold_one_file(first, second)


_TABLE = species_table(
    species_row(
        "Zorro andino",
        "Lycalopex culpaeus",
        taxon_class="Mammalia",
        order="Carnivora",
        family="Canidae",
        iucn="VU",
        national="EN",
    ),
    species_row("Puma", "Puma concolor", family="Felidae", iucn="LC"),
)


def _rows_of_a_table(scene: FieldScene) -> list[list[tuple[object, ...]]]:
    return [
        scene.world.rows("SELECT name, rank FROM taxonomic_group ORDER BY name"),
        scene.world.rows(
            "SELECT scientific_name, taxonomic_group IS NOT NULL FROM species ORDER BY id"
        ),
        scene.world.rows(
            "SELECT threat_list, category, state FROM threat_category_proposal ORDER BY 1, 2"
        ),
    ]


def test_the_records_of_one_table_give_the_same_rows_in_every_order_of_arrival(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        records = _add(scene, _SPECIES, _TABLE)
        scene.world.arrive(*records)
        expected = _rows_of_a_table(scene)
    assert [len(each) for each in expected] == [4, 2, 3]

    # Nine records have too many orders to try, so the test tries each turn of the records, as the
    # act wrote them and in reverse, which puts every record first once.
    turns = range(len(records))
    orders = [
        *(records[turn:] + records[:turn] for turn in turns),
        *(records[::-1][turn:] + records[::-1][:turn] for turn in turns),
    ]
    for number, order in enumerate(orders):
        with FieldScene.open(tmp_path / f"order{number}", founding=_FOUNDING) as other:
            other.world.arrive(*order)
            assert _rows_of_a_table(other) == expected


def test_the_records_of_one_file_give_the_same_rows_as_records_that_arrive_one_by_one(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        records = _add(scene, _SPECIES, _TABLE)
        scene.world.arrive_in_one_file(*records)
        live = database_digest(scene.world.own.connection)

    replayed = replayed_digest(tmp_path / "replay", [_FOUNDING, *records], one_file=records)

    assert replayed == live


def test_a_record_handled_twice_leaves_the_rows_as_they_are(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        records = _add(scene, _SPECIES, _TABLE)
        scene.world.arrive(*records)
        once = database_digest(scene.world.own.connection)

        scene.hand_again()

        assert database_digest(scene.world.own.connection) == once


def test_a_group_and_a_proposal_whose_record_does_not_count_show_nothing(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        records = _add(scene, _SPECIES, _TABLE)
        species = [each for each in records if each.type == "Species"]
        refused = [each for each in records if each.type != "Species"]

        scene.world.arrive(*species)
        scene.world.arrive(*refused, verdict=Verdict.NOT_COUNTED)

        assert _rows_of_a_table(scene)[0] == []
        assert _rows_of_a_table(scene)[2] == []
        assert len(_rows_of_a_table(scene)[1]) == 2


def test_a_record_that_arrives_late_with_an_earlier_stamp_gives_the_rows_of_a_fresh_file(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path / "live", _FOUNDING) as (first, second):
        written = [
            _add(
                first,
                _SPECIES,
                species_table(species_row("Puma", "Puma concolor", family="Felidae")),
            ),
            _add(
                second, _SPECIES, species_table(species_row("Cougar", "Puma concolor", iucn="VU"))
            ),
        ]
        records = [each for act in written for each in act]
        for scene in (first, second):
            scene.world.arrive(*records)
        live = database_digest(first.world.own.connection)

    # The second act's file reaches a third computer before the first one's, which carries the
    # earlier stamp. The bus replays what follows it, and the winner is the same (C52 of D-1079).
    behind = 1
    landing = [*range(behind), *reversed(range(behind, behind + len(records)))]
    late = replayed_digest(tmp_path / "late", [_FOUNDING, *records], landing=landing)

    assert late == live


def test_a_value_never_holds_its_own_name_against_itself(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        written = _add(scene, _SPECIES, species_table(species_row("Puma", "Puma concolor")))
        scene.world.arrive(*written)
        value = next(each for each in written if each.type == "Species")
        reads = FieldRows(scene.world.own.connection)

        taken = reads.is_value_taken(
            uuid.UUID(str(value.body["field"])),
            uuid.UUID(str(value.body["value"])),
            wording_of("Puma", SPANISH, ()),
            "Puma concolor",
        )

        assert taken is False


def test_a_proposal_that_a_coordinator_judged_keeps_its_state_when_its_record_is_handled_again(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        records = _add(
            scene, _SPECIES, species_table(species_row("Puma", "Puma concolor", iucn="VU"))
        )
        scene.world.arrive(*records)
        (proposal,) = (each for each in records if each.type == "ThreatCategoryProposal")
        scene.world.service.reject_threat_category_proposal(
            COORDINATOR, ThreatCategoryProposalId(proposal.identifier), "no"
        )
        scene.world.arrive(*scene.acts_from(len(scene.world.outbox.appended) - 1))

        scene.hand_again()

        assert scene.world.rows("SELECT state, rejection_reason FROM threat_category_proposal") == [
            ("Rejected", "no")
        ]


def test_a_proposal_whose_record_stops_counting_does_not_come_back_with_the_next_handing(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        records = _add(
            scene, _SPECIES, species_table(species_row("Puma", "Puma concolor", iucn="VU"))
        )
        scene.world.arrive(*(each for each in records if each.type == "Species"))
        scene.world.arrive(
            *(each for each in records if each.type == "ThreatCategoryProposal"),
            verdict=Verdict.NOT_COUNTED,
        )

        scene.hand_again()

        assert scene.world.rows("SELECT id FROM threat_category_proposal") == []
        assert (
            scene.world.rows(
                "SELECT id FROM field_version WHERE record_type = 'ThreatCategoryProposal'"
            )
            == []
        )


def test_two_groups_of_one_name_give_each_new_species_the_one_that_came_first(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        # The second computer adds a minute later, so its group has the higher identifier. Its
        # spelling «Felidae» sorts before «felidae», so an order by name would pick the group that
        # came second, where the order by identifier picks the one that came first (D-768). Its
        # own group stands first in its file, so an order by arrival would differ there.
        second.world.clock.advance(dt.timedelta(minutes=1))
        written = [
            _add(
                first,
                _SPECIES,
                species_table(species_row("Puma", "Puma concolor", family="felidae")),
            ),
            _add(
                second, _SPECIES, species_table(species_row("Gato", "Leopardus", family="Felidae"))
            ),
        ]
        for scene in (first, second):
            scene.world.arrive(*(each for act in written for each in act))
        lowest = min(str(row[0]) for row in first.world.rows("SELECT id FROM taxonomic_group"))

        listed = [scene.world.service.list_taxonomic_groups(EXPERT) for scene in (first, second)]
        _add(
            first,
            _SPECIES,
            species_table(species_row("Ocelote", "Leopardus pardalis", family="Felidae")),
        )

        assert [[(str(each.group), each.name) for each in groups] for groups in listed] == [
            [(lowest, "felidae")]
        ] * 2
        assert first.world.rows("SELECT COUNT(*) FROM taxonomic_group") == [(2,)]
        assert first.world.rows(
            "SELECT s.taxonomic_group FROM species s JOIN field_value v ON v.id = s.id"
            " WHERE json_extract(v.name, '$.original') = 'Ocelote'"
        ) == [(lowest,)]
