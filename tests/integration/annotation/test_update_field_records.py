"""The changes of an observation field against the real SQLite file, the bus and the record files.

Two worlds stand for two computers of one organisation. Each saves a change of the same version
and lands the other's records as the exchange does, so the tests check what arrival decides: the
change whose record arrived first counts on both computers, and the other stays in the history
marked not counted (UC-43 E10, D-370). The tests then check that a retired field leaves the open
batches that ask it, in every order of arrival, and that a replay of the arrived records rebuilds
the live file (C52 of D-1079, D-694).
"""

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.annotation.field_reads import FieldReads
from pacha.shared_kernel.dtos import ObservationFieldChange
from pacha.shared_kernel.enumerations import BatchState
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import replayed_digest
from tests.support.clock import FakeClock
from tests.support.field_update_contract import change, hold_one_file, text, two_computers
from tests.support.fields import COORDINATOR, EXPERT, FieldScene, draft, value_row
from tests.support.take import Scene

_FOUNDING = founding_record(FakeClock())
_BEHAVIOUR = "Qué hace"


def _save(
    scene: FieldScene, field: ObservationFieldId, changes: ObservationFieldChange, *, expert: bool
) -> list[Record]:
    before = len(scene.world.outbox.appended)
    scene.world.service.update_observation_field(EXPERT if expert else COORDINATOR, field, changes)
    return scene.acts_from(before)


def _counts(scene: FieldScene, records: list[Record]) -> list[int]:
    # The judgement of each record's arrival, in the order of the records: 1 counts, 0 does not.
    return [
        int(
            str(
                scene.world.rows(
                    "SELECT counts FROM field_version WHERE id = ?", str(each.identifier)
                )[0][0]
            )
        )
        for each in records
    ]


def _shown(scene: FieldScene, field: ObservationFieldId) -> tuple[str, bool]:
    reading = FieldReads(scene.world.own.connection).find(field)
    assert reading is not None
    return reading.name.original, reading.retired


def test_of_two_changes_of_one_field_version_the_one_that_arrived_first_counts(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        sex = first.field_named("Sexo")
        rename = _save(first, sex, change(texts=(text("name", "Sexo biológico"),)), expert=False)
        retire = _save(second, sex, change(retired=True), expert=True)
        waiting = (_shown(first, sex), _shown(second, sex))

        for scene in (first, second):
            scene.world.arrive(*rename, *retire)

        assert waiting == (("Sexo biológico", False), ("Sexo", True))
        for scene in (first, second):
            assert _shown(scene, sex) == ("Sexo biológico", False)
            assert _counts(scene, rename) == [1]
            assert _counts(scene, retire) == [0]
        assert hold_one_file(first, second)


def test_of_two_changes_of_one_value_the_one_that_arrived_first_counts(tmp_path: Path) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        behaviour = first.field_named(_BEHAVIOUR)
        reading = FieldReads(first.world.own.connection).find(behaviour)
        assert reading is not None
        walks = reading.values[0].id
        rename = _save(
            first, behaviour, change(texts=(text("name", "Come algo", value=walks),)), expert=False
        )
        retire = _save(second, behaviour, change(retired_values=frozenset({walks})), expert=True)

        for scene in (second, first):
            scene.world.arrive(*retire, *rename)

        for scene in (first, second):
            shown = FieldReads(scene.world.own.connection).find(behaviour)
            assert shown is not None
            assert (shown.values[0].name.original, shown.values[0].retired) == ("Camina", True)
            assert _counts(scene, retire) == [1]
            assert _counts(scene, rename) == [0]
        assert hold_one_file(first, second)


def test_a_change_over_a_version_that_lost_does_not_count_either(tmp_path: Path) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        sex = first.field_named("Sexo")
        lost = _save(first, sex, change(texts=(text("name", "Sexo biológico"),)), expert=False)
        over_lost = _save(
            first, sex, change(texts=(text("description", "Del animal"),)), expert=False
        )
        rival = _save(second, sex, change(retired=True), expert=True)

        # The rival arrives first, so the first change lost, and the second replaces that change.
        # No rival replaced the lost version, yet the chain leaves the second change out, and the
        # history says so, since she makes both changes again (UC-43 E10.2).
        for scene in (first, second):
            scene.world.arrive(*rival, *lost, *over_lost)

        for scene in (first, second):
            assert _counts(scene, rival + lost + over_lost) == [1, 0, 0]
            assert _shown(scene, sex) == ("Sexo", True)
        assert hold_one_file(first, second)


# What two experts may do to one version of a field and of one of its values (UC-43 E10).
_CHANGES: dict[str, Callable[[FieldScene, FieldValueId], ObservationFieldChange]] = {
    "rename the field": lambda _scene, _value: change(texts=(text("name", "Otro nombre"),)),
    "describe the field": lambda _scene, _value: change(texts=(text("description", "Algo"),)),
    "retire the field": lambda _scene, _value: change(retired=True),
    "depend on the species": lambda scene, _value: change(
        depends_on=frozenset({scene.field_named("Especie")})
    ),
    "rename a value": lambda _scene, value: change(texts=(text("name", "Muy baja", value=value),)),
    "retire a value": lambda _scene, value: change(retired_values=frozenset({value})),
}


@settings(
    max_examples=30, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    kinds=st.tuples(st.sampled_from(sorted(_CHANGES)), st.sampled_from(sorted(_CHANGES))),
    second_arrives_first=st.booleans(),
    one_file=st.booleans(),
)
def test_of_two_changes_of_one_version_every_computer_counts_the_same_one(
    tmp_path: Path, kinds: tuple[str, str], *, second_arrives_first: bool, one_file: bool
) -> None:
    folder = tmp_path / str(uuid.uuid4())
    with two_computers(folder, _FOUNDING) as (first, second):
        field = first.create(draft("Altura", values=(value_row("Baja"), value_row("Alta"))))
        created = first.acts_from()
        for scene in (first, second):
            scene.world.arrive(*created)
        reading = FieldReads(first.world.own.connection).find(field)
        assert reading is not None
        low = reading.values[0].id
        written = [
            _save(first, field, _CHANGES[kinds[0]](first, low), expert=True),
            _save(second, field, _CHANGES[kinds[1]](second, low), expert=False),
        ]
        records = [
            record for act in (written[::-1] if second_arrives_first else written) for record in act
        ]

        for scene in (first, second):
            if one_file:
                scene.world.arrive_in_one_file(*records)
            else:
                scene.world.arrive(*records)

        # Changes that replace one version rival each other, and the first to arrive counts. The
        # records of one file share a stamp, so their identifiers order them (D-1091).
        for scene in (first, second):
            assert [_counts(scene, [each])[0] for each in records] == [
                int(each is _winner_among(records, each, one_file=one_file)) for each in records
            ]
        assert hold_one_file(first, second)
        replayed = replayed_digest(
            folder / "replay",
            [_FOUNDING, *created, *records],
            one_file=records if one_file else (),
        )
        assert replayed == database_digest(first.world.own.connection)
        if not one_file:
            assert _replayed_late(folder / "late", created, records) == replayed


@pytest.mark.parametrize(
    ("kept", "overtaking"),
    [("rename the field", "retire the field"), ("rename a value", "retire a value")],
)
def test_a_change_that_waits_is_judged_when_its_own_record_arrives_and_not_before(
    tmp_path: Path, kept: str, overtaking: str
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        behaviour = first.field_named(_BEHAVIOUR)
        reading = FieldReads(first.world.own.connection).find(behaviour)
        assert reading is not None
        walks = reading.values[0].id
        waiting = _save(first, behaviour, _CHANGES[kept](first, walks), expert=False)
        rival = _save(second, behaviour, _CHANGES[overtaking](second, walks), expert=True)

        # Every catch-up hands the waiting records again. A record that waits has no place in the
        # order of arrival, so only its own arrival judges it against the rival (UC-43 E10, D-370).
        first.world.arrive(*rival)
        while_waiting = _counts(first, waiting)
        first.world.arrive(*waiting)

        assert while_waiting == [1]
        assert (_counts(first, waiting), _counts(first, rival)) == ([0], [1])


def _replayed_late(folder: Path, created: list[Record], records: list[Record]) -> str:
    # The files reach a computer in the opposite order of their stamps. A file that comes late
    # with an earlier stamp makes the bus replay the records after it, so the winner is the same
    # whatever order the files arrive in (C52 of D-1079, D-1091).
    behind = 1 + len(created)
    landing = [*range(behind), *reversed(range(behind, behind + len(records)))]
    return replayed_digest(folder, [_FOUNDING, *created, *records], landing=landing)


def _winner_among(records: list[Record], record: Record, *, one_file: bool) -> Record:
    # Of the records that replace the version that this one replaces, the one that arrived first.
    rivals = [each for each in records if each.superseded_record == record.superseded_record]
    return min(rivals, key=lambda each: each.identifier.bytes) if one_file else rivals[0]


def _asked(scene: FieldScene, batch: object) -> set[str]:
    rows = scene.world.rows(
        "SELECT observation_field FROM annotation_batch_asked_fields WHERE annotation_batch = ?",
        str(batch),
    )
    return {str(row[0]) for row in rows}


@pytest.mark.parametrize("created", [False, True], ids=["given field", "created field"])
def test_a_retired_field_leaves_the_open_batch_that_asks_it_once_its_retirement_arrives(
    tmp_path: Path, *, created: bool
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        world = scene.world
        # A created field holds two versions once retired, and a field that PACHA gave holds one.
        behaviour = scene.create(draft("Altura")) if created else scene.field_named(_BEHAVIOUR)
        creation = scene.acts_from()
        world.arrive(*creation)
        species = scene.field_named("Especie")
        batches = Scene(world)
        offer = batches.annotation_batch(founded=(behaviour, species))
        cut = batches.written()
        world.arrive(*cut)
        asked = _asked(scene, offer.batch)

        retire = _save(scene, behaviour, change(retired=True), expert=True)
        while_waiting = _asked(scene, offer.batch)
        world.arrive(*retire)
        scene.hand_again()

        assert asked == {str(behaviour), str(species)}
        assert while_waiting == asked
        assert _asked(scene, offer.batch) == {str(species)}
        assert world.rows("SELECT state FROM batch WHERE id = ?", str(offer.batch)) == [
            (BatchState.OPEN.value,)
        ]
        replayed = replayed_digest(
            tmp_path / "replay", [_FOUNDING, *creation, *cut, *retire], live=world
        )
        assert replayed == database_digest(world.own.connection)


def test_a_batch_that_arrives_after_the_retirement_does_not_ask_the_retired_field(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        behaviour, species = first.field_named(_BEHAVIOUR), first.field_named("Especie")
        batches = Scene(first.world)
        offer = batches.annotation_batch(founded=(behaviour, species))
        cut = batches.written()
        retire = _save(second, behaviour, change(retired=True), expert=True)
        waiting = _asked(first, offer.batch)

        first.world.arrive(*retire, *cut)

        assert waiting == {str(behaviour), str(species)}
        assert _asked(first, offer.batch) == {str(species)}


def test_a_batch_that_is_no_longer_open_keeps_the_field_that_its_answers_were_given_to(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        world = scene.world
        behaviour, species = scene.field_named(_BEHAVIOUR), scene.field_named("Especie")
        batches = Scene(world)
        offer = batches.annotation_batch(founded=(behaviour, species))
        world.arrive(*batches.written())
        # No operation of this task ends a batch (task A3's end_batch does), so the test sets the
        # state that it leaves.
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch SET state = ? WHERE id = ?",
                (BatchState.COMPLETE.value, str(offer.batch)),
            )

        world.arrive(*_save(scene, behaviour, change(retired=True), expert=True))

        assert _asked(scene, offer.batch) == {str(behaviour), str(species)}


def test_a_change_that_does_not_retire_leaves_the_asked_fields_of_the_open_batch(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        world = scene.world
        behaviour, species = scene.field_named(_BEHAVIOUR), scene.field_named("Especie")
        batches = Scene(world)
        offer = batches.annotation_batch(founded=(behaviour, species))
        world.arrive(*batches.written())

        world.arrive(
            *_save(scene, behaviour, change(texts=(text("name", "Conducta"),)), expert=True)
        )

        assert _asked(scene, offer.batch) == {str(behaviour), str(species)}


def test_a_batch_that_arrives_while_the_retirement_waits_still_asks_the_field(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        world = scene.world
        behaviour, species = scene.field_named(_BEHAVIOUR), scene.field_named("Especie")
        batches = Scene(world)
        offer = batches.annotation_batch(founded=(behaviour, species))
        cut = batches.written()
        _save(scene, behaviour, change(retired=True), expert=True)

        world.arrive(*cut)

        assert _asked(scene, offer.batch) == {str(behaviour), str(species)}


def test_a_species_whose_record_does_not_count_leaves_no_row(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        species = scene.field_named("Especie")
        row = value_row("Zorro andino").model_copy(update={"scientific_name": "Lycalopex culpaeus"})
        added = _save(scene, species, change(added=(row,)), expert=True)
        shown = scene.world.rows("SELECT scientific_name FROM species")

        scene.world.arrive(*added, verdict=Verdict.NOT_COUNTED)

        assert shown == [("Lycalopex culpaeus",)]
        assert scene.world.rows("SELECT id FROM species") == []
        assert scene.world.rows("SELECT id FROM field_value WHERE field = ?", str(species)) == []
