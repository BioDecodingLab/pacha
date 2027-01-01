"""The deletions of fields and values against the real SQLite file, the bus and the record files.

An expert deletes a value or a field that her computer shows unused. An annotator's answer may have
reached the cloud first, and then the deletion stays in the history, marked not counted, on every
computer (UC-43 E3, E3.1, D-370). The tests land the records in each order of arrival and check
that a replay of the arrived records rebuilds the live file (C52 of D-1079, D-694). A field or value
that PACHA gave shows until its deletion arrives.
"""

import uuid
from pathlib import Path

import pytest

from pacha.annotation.field_reads import FieldReads
from pacha.annotation.subscriber import FoundingRecordHandler
from pacha.shared_kernel.enumerations import FieldKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import replayed_digest
from tests.support.clock import FakeClock
from tests.support.field_delete_contract import annotate, create_tail_length
from tests.support.field_update_contract import change, hold_one_file, two_computers
from tests.support.fields import EXPERT, FieldScene, draft, value_row
from tests.support.take import Scene

_FOUNDING = founding_record(FakeClock())
_BEHAVIOUR = "Qué hace"


def _counts(scene: FieldScene, records: list[Record]) -> list[int]:
    # The judgement of each record's arrival, in the order of the records: 1 counts, 0 does not.
    judged = scene.world.rows("SELECT id, counts FROM field_version")
    verdicts = {str(row[0]): int(str(row[1])) for row in judged}
    return [verdicts[str(each.identifier)] for each in records]


def _values_of(scene: FieldScene, field: ObservationFieldId) -> list[FieldValueId]:
    # The values that the module's reads show, which hide a value whose deletion waits here.
    reading = FieldReads(scene.world.own.connection).find(field)
    assert reading is not None
    return [each.id for each in reading.values]


def _delete_field(scene: FieldScene, field: ObservationFieldId) -> list[Record]:
    before = len(scene.world.outbox.appended)
    scene.world.service.delete_observation_field(EXPERT, field)
    return scene.acts_from(before)


def _delete_value(
    scene: FieldScene, field: ObservationFieldId, value: FieldValueId
) -> list[Record]:
    before = len(scene.world.outbox.appended)
    scene.world.service.delete_field_value(EXPERT, field, value)
    return scene.acts_from(before)


def _field_shown(scene: FieldScene, field: ObservationFieldId) -> bool:
    return FieldReads(scene.world.own.connection).find(field) is not None


def _asked(scene: FieldScene, batch: object) -> set[str]:
    rows = scene.world.rows(
        "SELECT observation_field FROM annotation_batch_asked_fields WHERE annotation_batch = ?",
        str(batch),
    )
    return {str(row[0]) for row in rows}


def _replays(
    scene: FieldScene, folder: Path, records: list[Record], *, landing: list[int] | None = None
) -> bool:
    # A fresh file that receives the arrived records must equal the live one, whatever order
    # their files came in (QA-4, C52 of D-1079).
    replayed = replayed_digest(folder, [_FOUNDING, *records], live=scene.world, landing=landing)
    return replayed == database_digest(scene.world.own.connection)


# An answer that reached the cloud before the deletion.


def test_a_value_deletion_that_an_answer_beat_to_the_cloud_does_not_count(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short, long = _values_of(scene, field)
        deletion = _delete_value(scene, field, short)
        while_waiting = _values_of(scene, field)
        answer = batch.answer(scene, short, at=scene.world.clock.now())

        scene.world.arrive(answer, *deletion)

        assert while_waiting == [long]
        assert _counts(scene, deletion) == [0]
        assert _values_of(scene, field) == [short, long]
        assert _replays(scene, tmp_path / "replay", [*batch.records, answer, *deletion])


def test_a_field_deletion_that_an_answer_beat_to_the_cloud_does_not_count(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short = _values_of(scene, field)[0]
        deletion = _delete_field(scene, field)
        while_waiting = _field_shown(scene, field)
        answer = batch.answer(scene, short, at=scene.world.clock.now())

        scene.world.arrive(answer, *deletion)

        assert not while_waiting
        assert _counts(scene, deletion) == [0]
        assert _field_shown(scene, field)
        assert len(_values_of(scene, field)) == 2
        assert _asked(scene, batch.batch) == {str(field)}
        assert _replays(scene, tmp_path / "replay", [*batch.records, answer, *deletion])


def test_an_answer_that_waits_for_its_species_beats_the_deletion_of_the_individual_field(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = scene.create(draft("Qué oso es", kind=FieldKind.INDIVIDUAL))
        batch = annotate(scene, field)
        deletion = _delete_field(scene, field)
        made = batch.answer(scene, FieldValueId(uuid.uuid4()), at=scene.world.clock.now())
        # She answers «not identifiable», and nobody answered the species of the animal yet.
        answer = made.model_copy(
            update={"body": {**made.body, "answer_kind": "unknown", "values": []}}
        )

        scene.world.arrive(answer, *deletion)

        assert scene.world.rows("SELECT counted, stopped_by_species FROM answer") == [(0, 1)]
        assert _counts(scene, deletion) == [0]
        assert _field_shown(scene, field)


def test_a_late_file_that_holds_the_answer_gives_the_same_rows(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short = _values_of(scene, field)[0]
        deletion = _delete_value(scene, field, short)
        answer = batch.answer(scene, short, at=scene.world.clock.now())
        scene.world.arrive(answer, *deletion)
        records = [*batch.records, answer, *deletion]
        # The founding record takes the first place, so the answer is the second to last and
        # the deletion the last. The answer's file reaches the other computer after the
        # deletion's file (D-694).
        last = len(records)
        landing = [*range(last - 1), last, last - 1]

        assert _replays(scene, tmp_path / "replay", records, landing=landing)


def test_a_deletion_that_reached_the_cloud_before_the_answer_counts_and_the_answer_stays(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short, long = _values_of(scene, field)
        deletion = _delete_value(scene, field, short)
        answer = batch.answer(scene, short, at=scene.world.clock.now())

        scene.world.arrive(*deletion, answer)

        assert _counts(scene, deletion) == [1]
        assert _values_of(scene, field) == [long]
        assert scene.world.rows("SELECT COUNT(*) FROM answer WHERE counted = 1") == [(1,)]
        assert _replays(scene, tmp_path / "replay", [*batch.records, *deletion, answer])


def test_an_answer_that_only_waits_on_this_computer_does_not_beat_the_deletion(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short = _values_of(scene, field)[0]
        deletion = _delete_value(scene, field, short)
        scene.world.outbox.append(batch.answer(scene, short, at=scene.world.clock.now()))

        scene.world.arrive(*deletion)

        assert _counts(scene, deletion) == [1]


def test_an_answer_that_the_arrival_check_did_not_count_does_not_beat_the_deletion(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short = _values_of(scene, field)[0]
        deletion = _delete_value(scene, field, short)
        answer = batch.answer(scene, short, at=scene.world.clock.now())

        scene.world.arrive(answer, verdict=Verdict.NOT_COUNTED)
        scene.world.arrive(*deletion)

        assert scene.world.rows("SELECT counted FROM answer") == [(0,)]
        assert _counts(scene, deletion) == [1]


def test_an_answer_to_another_value_of_the_field_does_not_beat_a_value_deletion(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short, long = _values_of(scene, field)
        deletion = _delete_value(scene, field, short)

        scene.world.arrive(batch.answer(scene, long, at=scene.world.clock.now()), *deletion)

        assert _counts(scene, deletion) == [1]
        assert _values_of(scene, field) == [long]


def test_an_answer_that_only_waits_on_this_computer_does_not_beat_a_field_deletion(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short = _values_of(scene, field)[0]
        deletion = _delete_field(scene, field)
        scene.world.outbox.append(batch.answer(scene, short, at=scene.world.clock.now()))

        scene.world.arrive(*deletion)

        assert _counts(scene, deletion) == [1]
        assert not _field_shown(scene, field)


def test_an_answer_that_the_arrival_check_did_not_count_does_not_beat_a_field_deletion(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short = _values_of(scene, field)[0]
        deletion = _delete_field(scene, field)
        answer = batch.answer(scene, short, at=scene.world.clock.now())

        scene.world.arrive(answer, verdict=Verdict.NOT_COUNTED)
        scene.world.arrive(*deletion)

        assert scene.world.rows("SELECT counted FROM answer") == [(0,)]
        assert _counts(scene, deletion) == [1]


def test_a_change_that_is_no_deletion_never_loses_to_an_answer(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        batch = annotate(scene, field)
        short = _values_of(scene, field)[0]
        scene.world.arrive(batch.answer(scene, short, at=scene.world.clock.now()))
        before = len(scene.world.outbox.appended)
        scene.world.service.update_observation_field(EXPERT, field, change(retired=True))
        retirement = scene.acts_from(before)

        scene.world.arrive(*retirement)

        assert _counts(scene, retirement) == [1]
        reading = FieldReads(scene.world.own.connection).find(field)
        assert reading is not None
        assert reading.retired


# The two writers of one version.


@pytest.mark.parametrize(
    "deletion_first", [True, False], ids=["deletion first", "retirement first"]
)
def test_of_a_deletion_and_a_retirement_of_one_version_the_first_to_arrive_counts(
    tmp_path: Path, *, deletion_first: bool
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        field = create_tail_length(first)
        creation = first.acts_from()
        second.world.arrive(*creation)
        first.world.arrive(*creation)
        deletion = _delete_field(first, field)
        second.world.service.update_observation_field(EXPERT, field, change(retired=True))
        retirement = second.acts_from()
        order = [*deletion, *retirement] if deletion_first else [*retirement, *deletion]

        for scene in (first, second):
            scene.world.arrive(*order)

        assert hold_one_file(first, second)
        assert _counts(first, deletion) == [int(deletion_first)]
        assert _counts(first, retirement) == [int(not deletion_first)]
        assert _field_shown(first, field) is not deletion_first


def test_a_retirement_of_a_dependent_that_arrives_after_the_deletion_links_no_deleted_field(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        carries = scene.create(draft("Lleva cría", depends_on=frozenset({field})))
        scene.world.service.update_observation_field(EXPERT, carries, change(retired=True))
        deletion = _delete_field(scene, field)
        creations, retirement = scene.acts_from()[:-2], scene.acts_from()[-2:-1]
        assert retirement[0].type == "ObservationField"

        # The retirement's file reaches the cloud after the deletion's file.
        scene.world.arrive(*creations, *deletion, *retirement)

        links = scene.world.rows(
            "SELECT * FROM observation_field_dependents WHERE depends_on = ?", str(field)
        )
        assert links == []
        assert _counts(scene, [*deletion, *retirement]) == [1, 1]
        assert _replays(scene, tmp_path / "replay", [*creations, *deletion, *retirement])


def test_a_deletion_that_waits_and_then_loses_to_an_answer_leaves_the_link_of_a_retired_dependent(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        carries = scene.create(draft("Lleva cría", depends_on=frozenset({field})))
        batch = annotate(scene, field)
        short = _values_of(scene, field)[0]
        before = len(scene.world.outbox.appended)
        scene.world.service.update_observation_field(EXPERT, carries, change(retired=True))
        retirement = scene.acts_from(before)
        deletion = _delete_field(scene, field)

        # The retirement arrives while the deletion of its parent still waits on this computer
        # alone, so the handler rebuilds the dependent's rows without a deletion that no other
        # computer holds. An answer then reaches the cloud before the deletion does.
        scene.world.arrive(*retirement)
        answer = batch.answer(scene, short, at=scene.world.clock.now())
        scene.world.arrive(answer, *deletion)

        links = scene.world.rows(
            "SELECT * FROM observation_field_dependents WHERE depends_on = ?", str(field)
        )
        assert _counts(scene, deletion) == [0]
        assert links == [(str(field), str(carries))]
        assert _replays(
            scene, tmp_path / "replay", [*batch.records, *retirement, answer, *deletion]
        )


# The open batches and the second handing.


def test_a_deleted_field_leaves_the_open_batch_that_asks_it_once_its_deletion_arrives(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        world = scene.world
        field = create_tail_length(scene)
        species = scene.field_named("Especie")
        batches = Scene(world)
        offer = batches.annotation_batch(founded=(field, species))
        cut = batches.written()
        world.arrive(*cut)
        asked = _asked(scene, offer.batch)

        deletion = _delete_field(scene, field)
        while_waiting = _asked(scene, offer.batch)
        world.arrive(*deletion)
        scene.hand_again()

        assert asked == {str(field), str(species)}
        assert while_waiting == asked
        assert _asked(scene, offer.batch) == {str(species)}
        assert _replays(scene, tmp_path / "replay", [*cut, *deletion])


def test_a_batch_that_arrives_after_the_deletion_does_not_ask_the_deleted_field(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        world = scene.world
        field = create_tail_length(scene)
        species = scene.field_named("Especie")
        batches = Scene(world)
        creation = scene.acts_from()
        offer = batches.annotation_batch(founded=(field, species))
        cut = batches.written()[len(creation) :]
        deletion = _delete_field(scene, field)

        world.arrive(*creation, *deletion)
        world.arrive(*cut)

        assert _asked(scene, offer.batch) == {str(species)}


def test_a_second_handing_of_every_record_leaves_a_deleted_field_and_value_deleted(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_tail_length(scene)
        other = scene.create(
            draft("Largo del hocico", values=(value_row("Corto"), value_row("Largo")))
        )
        short = _values_of(scene, other)[0]
        scene.world.arrive(
            *scene.acts_from(), *_delete_field(scene, field), *_delete_value(scene, other, short)
        )
        before = database_digest(scene.world.own.connection)

        scene.hand_again()

        assert database_digest(scene.world.own.connection) == before
        assert not _field_shown(scene, field)
        assert short not in _values_of(scene, other)


# What PACHA gave.


def test_a_given_value_whose_deletion_an_answer_beat_stays_and_the_replay_agrees(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        behaviour = scene.field_named(_BEHAVIOUR)
        batch = annotate(scene, behaviour)
        names = _values_of(scene, behaviour)
        deletion = _delete_value(scene, behaviour, names[0])
        answer = batch.answer(scene, names[0], at=scene.world.clock.now())

        scene.world.arrive(answer, *deletion)

        assert _counts(scene, deletion) == [0]
        assert _values_of(scene, behaviour) == names
        assert _replays(scene, tmp_path / "replay", [*batch.records, answer, *deletion])


def test_a_deleted_given_field_and_value_stay_deleted_when_the_founding_record_is_handed_again(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        sex = scene.field_named("Sexo")
        behaviour = scene.field_named(_BEHAVIOUR)
        value = _values_of(scene, behaviour)[0]
        deletions = [*_delete_field(scene, sex), *_delete_value(scene, behaviour, value)]
        scene.world.arrive(*deletions)
        before = database_digest(scene.world.own.connection)

        with scene.world.own.transaction():
            for arrived in scene.world.history.arrivals.values():
                if arrived.record.type == _FOUNDING.type:
                    FoundingRecordHandler(scene.world.own).handle(arrived.record, arrived.key)

        assert database_digest(scene.world.own.connection) == before
        assert not _field_shown(scene, sex)
        assert value not in _values_of(scene, behaviour)
        links = scene.world.rows(
            "SELECT * FROM observation_field_dependents WHERE depends_on = ? OR dependents = ?",
            str(sex),
            str(sex),
        )
        assert links == []
        assert _replays(scene, tmp_path / "replay", deletions)
