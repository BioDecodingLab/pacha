"""Open batches follow the changes of their fields, against the real SQLite file and the bus.

A retired or a deleted field leaves the open batches that ask it, and each sequence whose asked
fields are all Final is complete, so its batch frees it. A change of the fields that a field
depends on asks the new ones and stops asking an old one that only that field led to (UC-43
Update step 4 and Delete step 2, UC-06, D-904, D-805). The tests check that every order of
arrival leaves the same asked fields and the same free sequences, and that a replay of the records
rebuilds the live file (D-370, D-694, C52 of D-1079).
"""

# pylint: disable=too-many-lines  # One scene and its helpers serve every test here.

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.annotation.batch_fields import FieldHistory
from pacha.annotation.batch_recount import AskedFieldRows, CompleteSequences
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.domain import AnnotationBatch, BatchMembership, RemovalRecord
from pacha.annotation.field_records import FieldRows
from pacha.annotation.subscriber import HANDLERS
from pacha.shared_kernel.dtos import ObservationFieldChange
from pacha.shared_kernel.enumerations import (
    AnswerDisposition,
    BatchState,
    FieldReaders,
    MembershipEnd,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import SEEDED_ARRIVAL
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import field_record, replayed_digest
from tests.support.clock import FakeClock
from tests.support.consensus import open_track
from tests.support.field_delete_contract import AnnotatedBatch, value_ids
from tests.support.field_update_contract import change, text
from tests.support.fields import EXPERT, FieldScene, draft, value_row
from tests.support.take import COORDINATOR, Offer, Scene

_FOUNDING: Final = founding_record(FakeClock())
_COMPLETE: Final = MembershipEnd.COMPLETE.value
_STATE: Final = (
    "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed, needs_another_expert,"
    " final_under_waiver, names_sensitive_species, disputed_blank, refused, arrived_at,"
    " sequence, shown_by, field, track, final_blank)"
    " VALUES (?, ?, 0.0, 0, 0, 0, 0, 0, 0, ?, ?, '[]', ?, ?, ?)"
)
_LATER: Final = ArrivalKey(dt.datetime(2030, 1, 1, tzinfo=dt.UTC), RecordId(uuid.uuid4()))


@dataclass
class Fields:
    """The fields of a founded organisation that the tests ask, retire and make depend.

    Attributes:
        species: PACHA's species field, which every other field here depends on at first.
        tail: A created field that depends on the species.
        height: A created field that depends on nothing.
        slope: Another created field that depends on nothing.
        listed: A created list field of two values, which annotators answer.
    """

    species: ObservationFieldId
    tail: ObservationFieldId
    height: ObservationFieldId
    slope: ObservationFieldId
    listed: ObservationFieldId


@dataclass(frozen=True)
class Annotator:
    """A person who took the batch, with her assignment."""

    person: PersonId
    assignment: AssignmentId


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[FieldScene]:
    """A founded organisation whose expert may change the fields."""
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as opened:
        yield opened


@pytest.fixture
def drawing_scene(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[FieldScene]:
    """The same organisation, whose first rule draws every Final sequence for the random check.

    A replay that the test runs founds its fresh file with this rule too.
    """
    drawing = dataclasses.replace(DEFAULT_RULE, random_check_share=1.0)
    monkeypatch.setattr("pacha.annotation.subscriber.DEFAULT_RULE", drawing)
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as opened:
        yield opened


def _fields(scene: FieldScene) -> Fields:
    species = scene.field_named("Especie")
    tail = scene.create(draft("Largo de la cola", depends_on=frozenset({species})))
    height = scene.create(draft("Altura de la vegetación"))
    slope = scene.create(draft("Pendiente"))
    listed = scene.create(draft("Cobertura", values=(value_row("Baja"), value_row("Alta"))))
    scene.world.arrive(*scene.acts_from())
    return Fields(species, tail, height, slope, listed)


def _cut(
    scene: FieldScene, asked: tuple[ObservationFieldId, ...], *, sequences: int
) -> tuple[Offer, list[Record]]:
    """Cut an open batch that asks the fields over some sequences, and land its records."""
    before = len(scene.acts_from())
    batches = Scene(scene.world)
    offer = batches.annotation_batch(sequences=sequences, founded=asked)
    cut = batches.written()[before:]
    scene.world.arrive(*cut)
    return offer, cut


def _save(
    scene: FieldScene, field: ObservationFieldId, changes: ObservationFieldChange
) -> list[Record]:
    before = len(scene.world.outbox.appended)
    scene.world.service.update_observation_field(EXPERT, field, changes)
    return scene.acts_from(before)


def _delete(scene: FieldScene, field: ObservationFieldId) -> list[Record]:
    before = len(scene.world.outbox.appended)
    scene.world.service.delete_observation_field(EXPERT, field)
    return scene.acts_from(before)


def _state(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test names what it needs.
    scene: FieldScene,
    sequence: SequenceId,
    field: ObservationFieldId,
    state: str = "Final",
    track: uuid.UUID | None = None,
    *,
    blank: bool = False,
) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            _STATE,
            (
                str(uuid.uuid4()),
                state,
                SEEDED_ARRIVAL,
                str(sequence),
                str(field),
                None if track is None else str(track),
                blank,
            ),
        )


def _asked(scene: FieldScene, batch: BatchId) -> set[str]:
    rows = scene.world.rows(
        "SELECT observation_field FROM annotation_batch_asked_fields WHERE annotation_batch = ?",
        str(batch),
    )
    return {str(row[0]) for row in rows}


def _free(scene: FieldScene, batch: BatchId) -> set[str]:
    """The sequences that the batch freed as complete."""
    rows = scene.world.rows(
        "SELECT sequence FROM batch_membership WHERE batch = ? AND held = 0 AND freed_because = ?",
        str(batch),
        _COMPLETE,
    )
    return {str(row[0]) for row in rows}


def _held(scene: FieldScene, batch: BatchId) -> set[str]:
    rows = scene.world.rows(
        "SELECT sequence FROM batch_membership WHERE batch = ? AND held = 1", str(batch)
    )
    return {str(row[0]) for row in rows}


def _listed(scene: FieldScene, batch: BatchId) -> set[str]:
    rows = scene.world.rows("SELECT sequences FROM annotation_batch WHERE id = ?", str(batch))
    return {str(each) for each in json.loads(str(rows[0][0]))}


def _stays(scene: FieldScene, batch: BatchId) -> list[tuple[object, ...]]:
    """Every stay of the batch with the rows that say how it ended, in the order of sequences."""
    return scene.world.rows(
        "SELECT sequence, held, freed_because, period FROM batch_membership WHERE batch = ?"
        " ORDER BY sequence",
        str(batch),
    )


# What leaves, and what stays.


def test_thirty_of_a_hundred_sequences_are_freed_when_the_batch_loses_a_field(
    scene: FieldScene,
) -> None:
    # UC-43 V5: an open batch of 100 sequences asks the species and a field that leaves it, and
    # the species of 30 of the sequences is Final.
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=100)
    for sequence in offer.sequences[:30]:
        _state(scene, sequence, fields.species)
    retirement = _save(scene, fields.tail, change(retired=True))

    scene.world.arrive(*retirement)

    assert _asked(scene, offer.batch) == {str(fields.species)}
    assert _free(scene, offer.batch) == {str(each) for each in offer.sequences[:30]}
    assert _held(scene, offer.batch) == {str(each) for each in offer.sequences[30:]}
    assert _listed(scene, offer.batch) == _held(scene, offer.batch)
    assert scene.world.rows("SELECT state FROM batch WHERE id = ?", str(offer.batch)) == [
        (BatchState.OPEN.value,)
    ]


def test_a_sequence_that_is_final_as_blank_is_freed_without_a_row_of_its_species(
    scene: FieldScene,
) -> None:
    # A blank has no animal, so nobody answers the species that the batch asks.
    fields = _fields(scene)
    kind = scene.field_named("Tipo de observación")
    offer, _cut_records = _cut(scene, (fields.tail, fields.species, kind), sequences=2)
    for sequence, blank in zip(offer.sequences, (True, False), strict=True):
        _state(scene, sequence, kind, blank=blank)

    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))

    assert _free(scene, offer.batch) == {str(offer.sequences[0])}


def test_a_deleted_field_frees_the_complete_sequences_as_a_retired_one_does(
    scene: FieldScene,
) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=3)
    _state(scene, offer.sequences[0], fields.species)
    deletion = _delete(scene, fields.tail)

    scene.world.arrive(*deletion)

    assert (_asked(scene, offer.batch), _free(scene, offer.batch)) == (
        {str(fields.species)},
        {str(offer.sequences[0])},
    )


def test_a_freed_stay_ends_at_the_arrival_of_the_record_that_completed_the_sequence(
    scene: FieldScene,
) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=2)
    _state(scene, offer.sequences[0], fields.species)
    retirement = _save(scene, fields.tail, change(retired=True))

    scene.world.arrive(*retirement)

    arrived = scene.world.rows(
        "SELECT arrived_stamp FROM field_version WHERE id = ?", str(retirement[0].identifier)
    )
    freed = scene.world.rows(
        "SELECT json_extract(period, '$.end'), freed_because, freeing FROM batch_membership"
        " WHERE batch = ? AND sequence = ?",
        str(offer.batch),
        str(offer.sequences[0]),
    )
    assert freed == [(arrived[0][0], _COMPLETE, None)]


def test_a_sequence_with_a_field_still_to_answer_stays_in_the_batch(scene: FieldScene) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species, fields.height), sequences=3)
    _state(scene, offer.sequences[0], fields.species)
    _state(scene, offer.sequences[1], fields.species)
    _state(scene, offer.sequences[1], fields.height, "Open")
    retirement = _save(scene, fields.tail, change(retired=True))

    scene.world.arrive(*retirement)

    assert _free(scene, offer.batch) == set()
    assert _asked(scene, offer.batch) == {str(fields.species), str(fields.height)}


def test_a_retirement_that_waits_changes_no_batch(scene: FieldScene) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=2)
    _state(scene, offer.sequences[0], fields.species)

    _save(scene, fields.tail, change(retired=True))

    assert _asked(scene, offer.batch) == {str(fields.tail), str(fields.species)}
    assert _free(scene, offer.batch) == set()


def test_a_batch_that_is_no_longer_open_frees_nothing(scene: FieldScene) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=2)
    _state(scene, offer.sequences[0], fields.species)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch SET state = ? WHERE id = ?",
            (BatchState.CANCELLED.value, str(offer.batch)),
        )

    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))

    assert (_free(scene, offer.batch), _asked(scene, offer.batch)) == (
        set(),
        {str(fields.tail), str(fields.species)},
    )


# A change of the fields that a field depends on.


def test_a_change_of_dependencies_asks_the_new_field_and_drops_the_old_one(
    scene: FieldScene,
) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=2)
    dependencies = _save(scene, fields.tail, change(depends_on=frozenset({fields.height})))

    scene.world.arrive(*dependencies)

    assert _asked(scene, offer.batch) == {str(fields.tail), str(fields.height)}


def test_an_old_dependency_stays_while_another_asked_field_depends_on_it(
    scene: FieldScene,
) -> None:
    fields = _fields(scene)
    hocico = scene.create(draft("Largo del hocico", depends_on=frozenset({fields.species})))
    scene.world.arrive(*scene.acts_from())
    offer, _cut_records = _cut(scene, (fields.tail, hocico, fields.species), sequences=2)

    scene.world.arrive(*_save(scene, fields.tail, change(depends_on=frozenset({fields.height}))))

    assert _asked(scene, offer.batch) == {
        str(each) for each in (fields.tail, hocico, fields.species, fields.height)
    }


def test_a_sequence_whose_new_dependency_is_not_final_returns_to_the_batch(
    scene: FieldScene,
) -> None:
    # Both sequences are complete once the height leaves. The tail then depends on the slope,
    # which is Final on one sequence only, so the other is not complete and stays in the batch.
    fields = _fields(scene)
    asked = (fields.tail, fields.species, fields.height)
    offer, _cut_records = _cut(scene, asked, sequences=2)
    first, second = offer.sequences
    for sequence in offer.sequences:
        _state(scene, sequence, fields.species)
        _state(scene, sequence, fields.tail)
    _state(scene, first, fields.slope)
    scene.world.arrive(*_save(scene, fields.height, change(retired=True)))
    freed_by_the_end_of_the_height = _free(scene, offer.batch)

    scene.world.arrive(*_save(scene, fields.tail, change(depends_on=frozenset({fields.slope}))))

    assert freed_by_the_end_of_the_height == {str(first), str(second)}
    assert (_free(scene, offer.batch), _held(scene, offer.batch)) == ({str(first)}, {str(second)})
    assert _asked(scene, offer.batch) == {str(fields.tail), str(fields.slope)}
    assert (
        json.loads(
            str(
                scene.world.rows(
                    "SELECT period FROM batch_membership WHERE batch = ? AND sequence = ?",
                    str(offer.batch),
                    str(second),
                )[0][0]
            )
        )["end"]
        is None
    )


@pytest.mark.parametrize("entry", ["the batch", "its sequences", "its fields"])
def test_a_record_that_waits_frees_nothing_until_it_arrives(scene: FieldScene, entry: str) -> None:
    # The retirement of the tail arrived, and then the height of one sequence became Final, so the
    # batch would free it. A record that waits is on its author's computer alone, so judging with
    # it frees nothing, whichever way the judge is called (D-370).
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.height), sequences=2)
    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))
    _state(scene, offer.sequences[0], fields.height)
    rows = scene.world.rows(
        "SELECT id FROM field_of_a_sequence WHERE field = ?", str(fields.height)
    )
    judges: dict[str, Callable[[CompleteSequences, ArrivalKey | None], None]] = {
        "the batch": lambda rule, arrival: rule.judge_batch(offer.batch, arrival),
        "its sequences": lambda rule, arrival: rule.judge_sequences(offer.sequences, arrival),
        "its fields": lambda rule, arrival: rule.judge_fields(
            [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows], arrival
        ),
    }
    judged = judges[entry]

    with scene.world.own.transaction() as connection:
        judged(CompleteSequences(connection), None)
    while_it_waits = _free(scene, offer.batch)
    with scene.world.own.transaction() as connection:
        judged(CompleteSequences(connection), _LATER)

    assert (while_it_waits, _free(scene, offer.batch)) == (set(), {str(offer.sequences[0])})


# A track whose removal arrived holds nothing back, and one whose removal waits still does. A field
# whose record waits holds nothing back yet.


def _removal(scene: FieldScene, track: uuid.UUID, annotator: Annotator) -> Record:
    # The removal that an annotator writes for an animal she drew and no longer needs, through her
    # assignment.
    made = scene.world.clock.now()
    return Record(
        identifier=RecordId(new_record_id(made)),
        type=RemovalRecord.record_type,
        version=1,
        author=annotator.person,
        key=scene.world.key,
        time=made,
        superseded_record=None,
        body={"removed": str(track), "removes": "Track", "assignment": str(annotator.assignment)},
    )


def _batch_with_an_animal_to_remove(scene: FieldScene) -> tuple[Fields, Offer, Record]:
    """Arrange a batch of two sequences whose first one has two animals, and make the removal.

    The height is answered per animal. Its row of the animal that stays is Final and its row of
    the other animal is still Open, so the first sequence is complete only once that animal's
    removal arrived (UC-43 V5, D-269). The removal is written and not landed.
    """
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.height), sequences=2)
    annotator, _taken = _take(scene, offer, "annotator")
    removed = open_track(scene.world, offer.sequences[0])
    _state(scene, offer.sequences[0], fields.height, track=uuid.uuid4())
    _state(scene, offer.sequences[0], fields.height, "Open", track=removed)
    return fields, offer, _removal(scene, removed, annotator)


def _ended_at(scene: FieldScene, batch: BatchId, sequence: SequenceId) -> object:
    rows = scene.world.rows(
        "SELECT json_extract(period, '$.end') FROM batch_membership WHERE batch = ?"
        " AND sequence = ?",
        str(batch),
        str(sequence),
    )
    return rows[0][0]


def test_the_rows_of_a_removed_track_do_not_hold_a_sequence_in_the_batch(
    scene: FieldScene,
) -> None:
    fields, offer, removal = _batch_with_an_animal_to_remove(scene)
    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))
    before = _free(scene, offer.batch)

    scene.world.arrive(removal)

    stamp = scene.world.rows(
        "SELECT arrived_at FROM removal_record WHERE id = ?", str(removal.identifier)
    )[0][0]
    assert (before, _free(scene, offer.batch)) == (set(), {str(offer.sequences[0])})
    assert _ended_at(scene, offer.batch, offer.sequences[0]) == stamp


def test_a_removal_that_waits_frees_nothing_until_it_arrives(scene: FieldScene) -> None:
    # A waiting removal is on its author's computer alone. The computers that do not hold it free
    # the sequence at the removal's arrival, so hiding the row while it waits would end the stay
    # at the retirement's stamp on this computer only (D-370, C52 of D-1079).
    fields, offer, removal = _batch_with_an_animal_to_remove(scene)
    scene.world.outbox.append(removal)

    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))
    while_it_waits = _free(scene, offer.batch)
    scene.world.arrive(removal)

    stamp = scene.world.rows(
        "SELECT arrived_at FROM removal_record WHERE id = ?", str(removal.identifier)
    )[0][0]
    assert (while_it_waits, _free(scene, offer.batch)) == (set(), {str(offer.sequences[0])})
    assert _ended_at(scene, offer.batch, offer.sequences[0]) == stamp


def test_a_field_that_waits_holds_no_sequence_in_the_batch_until_it_arrives(
    scene: FieldScene,
) -> None:
    # An annotator's first answer to another animal created its height, and the record waits on
    # her computer. Every other computer frees the sequence at the retirement's stamp.
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.height), sequences=2)
    sequence = offer.sequences[0]
    _state(scene, sequence, fields.height, track=uuid.uuid4())
    created = field_record(scene.world, sequence, fields.height, open_track(scene.world, sequence))
    scene.world.outbox.append(created)

    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))
    while_it_waits = _free(scene, offer.batch)
    scene.world.arrive(created)

    assert (while_it_waits, _free(scene, offer.batch)) == ({str(sequence)}, set())


def test_a_freed_sequence_returns_when_the_judge_leaves_one_of_its_fields_open(
    scene: FieldScene,
) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=2)
    _state(scene, offer.sequences[0], fields.species)
    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))
    freed = _free(scene, offer.batch)

    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = 'Open' WHERE field = ?", (str(fields.species),)
        )
        rows = connection.execute(
            "SELECT id FROM field_of_a_sequence WHERE field = ?", (str(fields.species),)
        ).fetchall()
        CompleteSequences(connection).judge_fields(
            (FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows), _LATER
        )

    assert (freed, _free(scene, offer.batch)) == ({str(offer.sequences[0])}, set())
    assert _held(scene, offer.batch) == {str(each) for each in offer.sequences}


def test_a_stay_that_a_coordinator_or_a_withdrawal_ended_stays_ended_when_a_field_leaves(
    scene: FieldScene,
) -> None:
    # The second and third sequences are not complete. A coordinator moved the second one out of
    # the batch and the third was withdrawn, so the batch must not hold them again, while it
    # frees the first one, which is complete (UC-06 V8, D-537).
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=3)
    first, moved, withdrawn = offer.sequences
    _state(scene, first, fields.species)
    reasons = {
        moved: MembershipEnd.MOVED_OUT_BY_A_COORDINATOR,
        withdrawn: MembershipEnd.WITHDRAWN_FROM_ANNOTATION,
    }
    with scene.world.own.transaction() as connection:
        for sequence, reason in reasons.items():
            connection.execute(
                "UPDATE batch_membership SET held = 0, freed_because = ?"
                " WHERE batch = ? AND sequence = ?",
                (reason.value, str(offer.batch), str(sequence)),
            )

    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))

    stays = scene.world.rows(
        "SELECT sequence, held, freed_because FROM batch_membership WHERE batch = ?"
        " ORDER BY sequence",
        str(offer.batch),
    )
    assert {(str(row[0]), row[1], row[2]) for row in stays} == {
        (str(first), 0, _COMPLETE),
        (str(moved), 0, MembershipEnd.MOVED_OUT_BY_A_COORDINATOR.value),
        (str(withdrawn), 0, MembershipEnd.WITHDRAWN_FROM_ANNOTATION.value),
    }


# The dependencies that PACHA gave a field.


def test_a_change_of_the_dependencies_of_a_field_that_pacha_gave_drops_the_default_one(
    scene: FieldScene,
) -> None:
    # The sex depends on the species until a version says otherwise, so the batch that asked the
    # species for the sex stops asking it once the sex depends on the height (D-805).
    fields = _fields(scene)
    sex = scene.field_named("Sexo")
    offer, _cut_records = _cut(scene, (sex, fields.species), sequences=2)

    scene.world.arrive(*_save(scene, sex, change(depends_on=frozenset({fields.height}))))

    assert _asked(scene, offer.batch) == {str(sex), str(fields.height)}


def test_the_fields_that_pacha_gave_depend_on_the_fields_of_their_own_organisation(
    scene: FieldScene,
) -> None:
    fields = _fields(scene)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO observation_field (id, name, description, kind, several_values,"
            " answer_granularity, level_of_measurement, fixed, retired, readers, model_on,"
            " camtrap_column, has_standard_column, models, organisation)"
            " SELECT ?, name, description, kind, several_values, answer_granularity,"
            " level_of_measurement, fixed, retired, readers, model_on, camtrap_column,"
            " has_standard_column, models, ? FROM observation_field WHERE id = ?",
            (str(uuid.uuid4()), str(uuid.uuid4()), str(fields.species)),
        )

        history = FieldRows(connection).history(scene.field_named("Sexo"))

    assert history.first == {fields.species}


def test_a_given_field_whose_row_is_not_handled_yet_depends_on_nothing_known(
    scene: FieldScene,
) -> None:
    given = uuid.uuid5(uuid.NAMESPACE_URL, "a field that no founding record made")

    with scene.world.own.transaction() as connection:
        history = FieldRows(connection).history(given)

    assert (history.ended, history.first, history.now) == (False, frozenset(), frozenset())


def test_a_given_field_whose_row_names_no_default_column_depends_on_nothing_known(
    scene: FieldScene,
) -> None:
    # The id says that PACHA gave the field, and the row of a field that the tests keep by hand
    # carries no Camtrap DP column to find its defaults by.
    given = uuid.uuid5(uuid.NAMESPACE_URL, "a field that a test keeps by hand")
    scene.world.give_field(ObservationFieldId(given), FieldReaders.EVERY_MEMBER)

    with scene.world.own.transaction() as connection:
        history = FieldRows(connection).history(given)

    assert (history.first, history.now) == (frozenset(), frozenset())


def test_a_second_handing_of_the_field_records_changes_nothing(scene: FieldScene) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=2)
    _state(scene, offer.sequences[0], fields.species)
    retirement = _save(scene, fields.tail, change(retired=True))
    scene.world.arrive(*retirement)
    before = database_digest(scene.world.own.connection)

    scene.hand_again()

    assert database_digest(scene.world.own.connection) == before
    assert _free(scene, offer.batch) == {str(offer.sequences[0])}


def _cancel(scene: FieldScene, batch: BatchId) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch SET state = ? WHERE id = ?", (BatchState.CANCELLED.value, str(batch))
        )


def _hand_again(scene: FieldScene, *record_types: str) -> None:
    """Hand every arrived record of the given types to its handler once more, in arrival order.

    The bus hands a record again after a crash between the handler and the checkpoint, and it
    replays every later record when a file lands before the checkpoint, so each handler must
    leave the rows as they are (C52 of D-1079).
    """
    with scene.world.own.transaction():
        for arrived in scene.world.history.arrivals.values():
            if arrived.record.type in record_types:
                HANDLERS[arrived.record.type](scene.world.own).handle(arrived.record, arrived.key)


@pytest.mark.parametrize(
    "history",
    ["still open", "cancelled, then the retirement", "the retirement, then cancelled"],
)
def test_a_second_handing_of_the_batch_and_its_memberships_changes_nothing(
    scene: FieldScene, history: str
) -> None:
    # A batch that is no longer open keeps the fields that its answers were given to, so handing
    # its record again must neither take the tail from it nor free a sequence of it (UC-43 Update
    # step 4). A batch that dropped the tail while open must not ask it again either.
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=2)
    _state(scene, offer.sequences[0], fields.species)
    if history == "cancelled, then the retirement":
        _cancel(scene, offer.batch)
    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))
    if history == "the retirement, then cancelled":
        _cancel(scene, offer.batch)
        # The species of the second sequence becomes Final in the cancelled batch, which frees
        # nothing there, and handing the batch's record again must not free it either.
        _state(scene, offer.sequences[1], fields.species)
    before = database_digest(scene.world.own.connection)

    _hand_again(scene, AnnotationBatch.record_type, BatchMembership.record_type)

    assert database_digest(scene.world.own.connection) == before
    kept, freed = {
        "still open": ({fields.species}, {offer.sequences[0]}),
        "cancelled, then the retirement": ({fields.tail, fields.species}, set()),
        "the retirement, then cancelled": ({fields.species}, {offer.sequences[0]}),
    }[history]
    assert _asked(scene, offer.batch) == {str(each) for each in kept}
    assert _free(scene, offer.batch) == {str(each) for each in freed}


def test_a_second_handing_of_the_answers_that_completed_a_sequence_changes_nothing(
    scene: FieldScene,
) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.listed, fields.height), sequences=2)
    _agree(scene, offer, offer.sequences[0], fields.listed)
    scene.world.arrive(*_save(scene, fields.height, change(retired=True)))
    before = database_digest(scene.world.own.connection)

    _hand_again(scene, *HANDLERS)

    assert database_digest(scene.world.own.connection) == before
    assert _free(scene, offer.batch) == {str(offer.sequences[0])}


# The order of arrival.


@pytest.mark.parametrize(
    "memberships_first", [False, True], ids=["memberships after the batch", "memberships first"]
)
def test_a_batch_that_arrives_after_the_retirement_frees_the_complete_sequences_at_once(
    tmp_path: Path, *, memberships_first: bool
) -> None:
    # A second computer receives the retirement, then the batch's records in either order, and the
    # record that arrives last frees the sequence: the batch's own, or a membership (C52 of D-1079).
    with (
        FieldScene.open(tmp_path / "author", founding=_FOUNDING) as author,
        FieldScene.open(tmp_path / "reader", founding=_FOUNDING) as reader,
    ):
        fields = _fields(author)
        _save(author, fields.tail, change(retired=True))
        before = len(author.acts_from())
        offer = Scene(author.world).annotation_batch(
            sequences=2, founded=(fields.tail, fields.species)
        )
        cut = author.acts_from()[before:]
        stays = [each for each in cut if each.type == BatchMembership.record_type]
        rest = [each for each in cut if each.type != BatchMembership.record_type]
        _state(reader, offer.sequences[0], fields.species)

        reader.world.arrive(*author.acts_from()[:before])
        reader.world.arrive(*(stays + rest if memberships_first else rest + stays))

        assert (_asked(reader, offer.batch), _free(reader, offer.batch)) == (
            {str(fields.species)},
            {str(offer.sequences[0])},
        )


@pytest.mark.parametrize("waiting", ["the batch and its stays", "only the batch", "only its stays"])
def test_a_batch_whose_records_wait_frees_a_sequence_at_the_stamp_every_computer_gives(
    tmp_path: Path, waiting: str
) -> None:
    # The coordinator cuts the batch offline, so her computer holds it open with its stays while
    # its records wait. The retirement of the tail arrives meanwhile. Another computer receives the
    # same records in the same order and frees the complete sequence at the arrival of the batch's
    # records, never at the retirement's, so hers must free it there too (UC-43 Update step 4,
    # D-370, C52 of D-1079).
    with (
        FieldScene.open(tmp_path / "author", founding=_FOUNDING) as author,
        FieldScene.open(tmp_path / "reader", founding=_FOUNDING) as reader,
    ):
        fields = _fields(author)
        creation = author.acts_from()
        offer = Scene(author.world).annotation_batch(
            sequences=2, founded=(fields.tail, fields.species)
        )
        cut = author.acts_from()[len(creation) :]
        stays = [each for each in cut if each.type == BatchMembership.record_type]
        rest = [each for each in cut if each.type != BatchMembership.record_type]
        retirement = _save(author, fields.tail, change(retired=True))
        reader.world.arrive(*creation)
        for computer in (author, reader):
            _state(computer, offer.sequences[0], fields.species)
        author_freed: list[set[str]] = []
        reader_freed: list[set[str]] = []

        for landing in {
            "the batch and its stays": [retirement, rest + stays],
            "only the batch": [stays, retirement, rest],
            "only its stays": [rest, retirement, stays],
        }[waiting]:
            author.world.arrive(*landing)
            reader.world.arrive(*landing)
            author_freed.append(_free(author, offer.batch))
            reader_freed.append(_free(reader, offer.batch))

        assert author_freed == reader_freed
        assert _free(author, offer.batch) == {str(offer.sequences[0])}
        assert _stays(author, offer.batch) == _stays(reader, offer.batch)
        assert _asked(author, offer.batch) == _asked(reader, offer.batch) == {str(fields.species)}
        assert _listed(author, offer.batch) == _listed(reader, offer.batch)


def test_a_version_that_keeps_a_dependency_does_not_ask_it_of_a_batch_that_left_it_out(
    scene: FieldScene,
) -> None:
    # The species was Final everywhere when the batch was cut, so the batch asks the tail only.
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail,), sequences=2)

    scene.world.arrive(*_save(scene, fields.tail, change(texts=(text("name", "Largo"),))))

    assert _asked(scene, offer.batch) == {str(fields.tail)}


def test_following_the_open_batches_names_the_batches_whose_rows_changed_and_no_other(
    scene: FieldScene,
) -> None:
    # The asked rows of an open batch and of a cancelled batch are deleted by hand. Following the
    # open batches restores and names the open one. It names neither the cancelled batch, which
    # keeps what it has, nor the third batch, whose rows are right.
    fields = _fields(scene)
    open_one, _first_cut = _cut(scene, (fields.tail, fields.species), sequences=1)
    cancelled, _second_cut = _cut(scene, (fields.tail,), sequences=1)
    in_step, _third_cut = _cut(scene, (fields.height,), sequences=1)
    _cancel(scene, cancelled.batch)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "DELETE FROM annotation_batch_asked_fields WHERE annotation_batch IN (?, ?)",
            (str(open_one.batch), str(cancelled.batch)),
        )
        followed = AskedFieldRows(connection, FieldRows(connection).history).follow_open_batches()

    assert followed == [open_one.batch]
    assert _asked(scene, open_one.batch) == {str(fields.tail), str(fields.species)}
    assert _asked(scene, cancelled.batch) == set()
    assert _asked(scene, in_step.batch) == {str(fields.height)}


@pytest.mark.parametrize(
    "order", [(0, 1, 2), (1, 0, 2), (1, 2, 0)], ids=["v1 first", "v1 between", "v1 last"]
)
def test_a_field_that_the_batch_no_longer_asks_changes_its_dependencies_in_any_order(
    scene: FieldScene, order: tuple[int, ...]
) -> None:
    # The first field depends on the second, the second on the third, and the batch records all
    # three. Version 1 drops the first field's dependency, version 2 drops the second's, and
    # version 3 gives the second its dependency back. In every order of arrival, the batch ends
    # asking the first and the third field (UC-43 Update step 4, D-805, D-694). Version 2 always
    # arrives before version 3, which replaces it.
    _fields(scene)
    before = len(scene.world.outbox.appended)
    third = scene.create(draft("Tercer campo"))
    second = scene.create(draft("Segundo campo", depends_on=frozenset({third})))
    first = scene.create(draft("Primer campo", depends_on=frozenset({second})))
    scene.world.arrive(*scene.acts_from(before))
    offer, _cut_records = _cut(scene, (first, second, third), sequences=1)
    versions = [
        _save(scene, first, change(depends_on=frozenset())),
        _save(scene, second, change(depends_on=frozenset())),
        _save(scene, second, change(depends_on=frozenset({third}))),
    ]

    for position in order:
        scene.world.arrive(*versions[position])

    assert _asked(scene, offer.batch) == {str(first), str(third)}


def test_judging_one_sequence_leaves_the_stays_of_the_others_as_they_are(
    scene: FieldScene,
) -> None:
    # Both sequences are complete, yet no judge ran for the second one, since the test seeds its
    # state by hand. Judging the first one must not end the stay of the second.
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.tail, fields.species), sequences=2)
    scene.world.arrive(*_save(scene, fields.tail, change(retired=True)))
    for sequence in offer.sequences:
        _state(scene, sequence, fields.species)

    with scene.world.own.transaction() as connection:
        CompleteSequences(connection).judge_sequences([offer.sequences[0]], _LATER)

    assert _free(scene, offer.batch) == {str(offer.sequences[0])}


def test_the_open_batches_read_each_field_once_between_them(scene: FieldScene) -> None:
    fields = _fields(scene)
    for _ in range(3):
        _cut(scene, (fields.tail, fields.species), sequences=1)
    reads: list[ObservationFieldId] = []

    with scene.world.own.transaction() as connection:
        rows = FieldRows(connection)

        def history(field: ObservationFieldId) -> FieldHistory:
            reads.append(field)
            return rows.history(field)

        AskedFieldRows(connection, history).follow_open_batches()

    assert reads
    assert len(reads) == len(set(reads))


# Answers that arrive as records, and the replay of every record in a fresh file.


def _take(scene: FieldScene, offer: Offer, name: str) -> tuple[Annotator, list[Record]]:
    """Let a new annotator take the batch and land her take; give her and the records."""
    batches = Scene(scene.world)
    person = batches.person(name, Role.ANNOTATOR)
    scene.world.media.sizes[offer.batch] = 1_000
    before = len(batches.written())
    scene.world.service.take_batch(person, offer.batch)
    taken = batches.written()[before:]
    scene.world.arrive(*taken)
    return Annotator(person, AssignmentId(taken[-1].identifier)), taken


def _answer(
    scene: FieldScene,
    offer: Offer,
    annotator: Annotator,
    sequence: SequenceId,
    field: ObservationFieldId,
) -> Record:
    """Make the record of her answer that chooses the field's first value, without landing it."""
    taken = AnnotatedBatch(
        offer.batch, annotator.person, annotator.assignment, sequence, field, records=[]
    )
    return taken.answer(scene, value_ids(scene, field)[0], at=scene.world.clock.now())


def _agree(
    scene: FieldScene, offer: Offer, sequence: SequenceId, field: ObservationFieldId
) -> list[Record]:
    """Let three annotators take the batch and answer one field of a sequence alike.

    Three agreeing answers make the field Final under the rule's first version. The records of
    the field, the takes and the answers arrive, and the function gives them in arrival order.
    """
    arrived = [field_record(scene.world, sequence, field)]
    scene.world.arrive(*arrived)
    answers: list[Record] = []
    for number in range(3):
        annotator, taken = _take(scene, offer, f"annotator {number}")
        arrived += taken
        answers.append(_answer(scene, offer, annotator, sequence, field))
    scene.world.arrive(*answers)
    return [*arrived, *answers]


def test_a_batch_that_asks_what_its_record_named_keeps_the_sequence_that_answers_completed(
    scene: FieldScene,
) -> None:
    fields = _fields(scene)
    offer, _cut_records = _cut(scene, (fields.listed,), sequences=2)

    _agree(scene, offer, offer.sequences[0], fields.listed)

    states = scene.world.rows(
        "SELECT state FROM field_of_a_sequence WHERE field = ?", str(fields.listed)
    )
    assert states == [("Final",)]
    assert (_free(scene, offer.batch), _held(scene, offer.batch)) == (
        set(),
        {str(each) for each in offer.sequences},
    )


def test_a_replay_of_the_arrived_records_frees_the_same_sequences(
    scene: FieldScene, tmp_path: Path
) -> None:
    fields = _fields(scene)
    creation = scene.acts_from()
    offer, cut = _cut(scene, (fields.listed, fields.height), sequences=2)
    answered = _agree(scene, offer, offer.sequences[0], fields.listed)
    retirement = _save(scene, fields.height, change(retired=True))
    scene.world.arrive(*retirement)

    replayed = replayed_digest(
        tmp_path / "replay", [_FOUNDING, *creation, *cut, *answered, *retirement], live=scene.world
    )

    assert (_free(scene, offer.batch), _held(scene, offer.batch)) == (
        {str(offer.sequences[0])},
        {str(offer.sequences[1])},
    )
    assert replayed == database_digest(scene.world.own.connection)


def _drawn(scene: FieldScene) -> set[tuple[object, ...]]:
    """Read the sequence, the field, the reason and the entry of each row of the review queue."""
    return set(
        scene.world.rows(
            "SELECT f.sequence, f.field, q.reason, q.entered_queue_at FROM review_queue_entry q"
            " JOIN field_of_a_sequence f ON f.id = q.field_of_a_sequence"
        )
    )


def test_a_field_that_leaves_the_batch_draws_every_sequence_that_it_completes(
    drawing_scene: FieldScene, tmp_path: Path
) -> None:
    scene = drawing_scene
    fields = _fields(scene)
    records = [_FOUNDING, *scene.acts_from()]
    offer, cut = _cut(scene, (fields.listed, fields.height), sequences=3)
    records += cut
    # The draw reads the sequences by identifier, and nobody answers the middle one. A draw that
    # stops after the first sequence or skips the last one then misses an answered sequence.
    in_order = sorted(offer.sequences, key=str)
    answered = (in_order[0], in_order[-1])
    for sequence in answered:
        records += _agree(scene, offer, sequence, fields.listed)
    # Nobody answered the height, so the two others still have work and wait for their draw.
    drawn_before = _drawn(scene)
    retirement = _save(scene, fields.height, change(retired=True))
    records += retirement

    scene.world.arrive(*retirement)

    # The fields enter the queue at the retirement's arrival, when nothing was left to answer.
    ((retired_at,),) = scene.world.rows(
        "SELECT arrived_stamp FROM field_version WHERE id = ?", str(retirement[0].identifier)
    )
    in_reverse = list(reversed(range(len(records))))
    replayed = replayed_digest(tmp_path / "replay", records, live=scene.world, landing=in_reverse)
    assert drawn_before == set()
    assert _drawn(scene) == {
        (str(sequence), str(fields.listed), ReviewReason.RANDOM_CHECK.value, retired_at)
        for sequence in answered
    }
    assert replayed == database_digest(scene.world.own.connection)


def test_a_record_that_waits_draws_no_sequence_that_the_end_of_its_batch_completes(
    drawing_scene: FieldScene, tmp_path: Path
) -> None:
    scene = drawing_scene
    fields = _fields(scene)
    records = [_FOUNDING, *scene.acts_from()]
    offer, cut = _cut(scene, (fields.listed, fields.height), sequences=1)
    records += [*cut, *_agree(scene, offer, offer.sequences[0], fields.listed)]
    # Somebody answers the height offline on this computer, so the record of that field waits.
    waiting = field_record(scene.world, offer.sequences[0], fields.height)
    scene.world.outbox.append(waiting)
    with scene.world.outbox.held() as cancellation:
        scene.world.service.cancel_batch(
            COORDINATOR, offer.batch, "se repite", AnswerDisposition.KEEP
        )
    records += [*cancellation, waiting]

    # The bus hands the waiting record again after the cancellation, which ends the batch's asks.
    scene.world.arrive(*cancellation)
    drawn_while_it_waits = _drawn(scene)
    scene.world.arrive(waiting)

    # Another computer holds no record that waits, and both must draw the same (D-1085).
    replayed = replayed_digest(tmp_path / "replay", records, live=scene.world)
    assert drawn_while_it_waits == set()
    assert replayed == database_digest(scene.world.own.connection)


@settings(
    max_examples=10, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(data=st.data())
def test_a_file_that_comes_late_gives_the_same_rows_as_the_live_file(
    data: st.DataObject, tmp_path_factory: pytest.TempPathFactory
) -> None:
    folder = tmp_path_factory.mktemp("late")
    with FieldScene.open(folder / "live", founding=_FOUNDING) as scene:
        fields = _fields(scene)
        records = [_FOUNDING, *scene.acts_from()]
        offer, cut = _cut(scene, (fields.listed, fields.height), sequences=2)
        records += [*cut, *_agree(scene, offer, offer.sequences[0], fields.listed)]
        other, other_cut = _cut(scene, (fields.tail, fields.species), sequences=2)
        records += other_cut
        for act in (
            _save(scene, fields.tail, change(depends_on=frozenset({fields.slope}))),
            _save(scene, fields.height, change(retired=True)),
        ):
            scene.world.arrive(*act)
            records += act
        landing = data.draw(st.permutations(range(len(records))))

        replayed = replayed_digest(folder / "replay", records, live=scene.world, landing=landing)

        assert _free(scene, offer.batch) == {str(offer.sequences[0])}
        assert _asked(scene, other.batch) == {str(fields.tail), str(fields.slope)}
        assert replayed == database_digest(scene.world.own.connection)


def test_a_batch_that_is_no_longer_open_frees_nothing_when_an_answer_completes_a_sequence(
    scene: FieldScene,
) -> None:
    fields = _fields(scene)
    _cover, offer, events = _four_records(scene, fields)
    scene.world.arrive(*events[0])
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch SET state = ? WHERE id = ?",
            (BatchState.COMPLETE.value, str(offer.batch)),
        )

    scene.world.arrive(*events[2], *events[3])

    assert (_free(scene, offer.batch), _held(scene, offer.batch)) == (
        set(),
        {str(each) for each in offer.sequences},
    )


# Any order of arrival of the field records and the answers.


def _four_records(
    scene: FieldScene, fields: Fields
) -> tuple[ObservationFieldId, Offer, list[list[Record]]]:
    """Arrange the batch of the order test and write its four records without landing them.

    The batch asks the cover (the field that annotators answer), the height that the cover
    depends on, and the tail. The height is Final on both sequences and the slope on the first
    one only. One answer makes a field Final, since the rule's first version is lowered here.

    Returns:
        The cover, the batch, and the four records: the end of the tail, a change of the cover's
        dependency from the height to the slope, and the annotator's answers to the cover of
        each of the two sequences.
    """
    before = len(scene.acts_from())
    cover = scene.create(
        draft(
            "Copa",
            values=(value_row("Baja"), value_row("Alta")),
            depends_on=frozenset({fields.height}),
        )
    )
    scene.world.arrive(*scene.acts_from()[before:])
    offer, _cut_records = _cut(scene, (cover, fields.height, fields.tail), sequences=2)
    for sequence in offer.sequences:
        _state(scene, sequence, fields.height)
        scene.world.give_field_of_a_sequence(sequence, cover)
    _state(scene, offer.sequences[0], fields.slope)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE consensus_rule SET ordinary_target = 0.1, minimum_agreeing_people = 1"
        )
    annotator, _taken = _take(scene, offer, "annotator")
    return (
        cover,
        offer,
        [
            _save(scene, fields.tail, change(retired=True)),
            _save(scene, cover, change(depends_on=frozenset({fields.slope}))),
            *([_answer(scene, offer, annotator, sequence, cover)] for sequence in offer.sequences),
        ],
    )


@settings(
    max_examples=24, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(order=st.permutations(range(4)))
def test_any_order_of_arrival_asks_the_same_fields_and_frees_the_same_sequences(
    order: list[int], tmp_path_factory: pytest.TempPathFactory
) -> None:
    # Only the first sequence is complete in the end, though the second is complete for a while
    # in some orders, and the cover is Final on both once the answers arrived.
    with FieldScene.open(tmp_path_factory.mktemp("order"), founding=_FOUNDING) as scene:
        fields = _fields(scene)
        cover, offer, events = _four_records(scene, fields)
        first, second = offer.sequences

        scene.world.arrive(*(record for position in order for record in events[position]))

        states = scene.world.rows(
            "SELECT DISTINCT state FROM field_of_a_sequence WHERE field = ?", str(cover)
        )
        assert states == [("Final",)]
        assert _asked(scene, offer.batch) == {str(cover), str(fields.slope)}
        assert (_free(scene, offer.batch), _held(scene, offer.batch)) == (
            {str(first)},
            {str(second)},
        )
        assert _listed(scene, offer.batch) == {str(second)}
