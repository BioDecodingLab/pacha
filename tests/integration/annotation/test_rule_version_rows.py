"""A version of the consensus rule judges every field of its organisation again at its arrival.

The subscriber composes the version's handler with the judge, which reads each field again under
every version with its arrival (D-694, D-1095). The states that the judge writes are a read
model: judging the file again changes none of them, and a replay of the records into an empty
file gives the same file in any order of landing (C52 of D-1079).
"""

import datetime as dt
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.annotation.consensus.field_states import FieldStates, versioned_fields
from pacha.annotation.errors import BatchNothingLeftForHolder
from pacha.shared_kernel.dtos import SpeciesThreat
from pacha.shared_kernel.enumerations import Role, ThreatCategory
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    PersonId,
    RuleVersionNumber,
    SpeciesId,
)
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import ORGANISATION
from tests.support.annotation_records import replayed_digest
from tests.support.consensus import FoundedBatch, VoteScene
from tests.support.rule_contract import bare_parameters

_STATES: Final = (
    "SELECT id, state, final_kind, lead, answers_still_needed, final_stamp, final_record"
    " FROM field_of_a_sequence ORDER BY id"
)
_KINDS: Final = ("Animal", "Persona", "Vacía")


@pytest.fixture
def batch(tmp_path: Path) -> Iterator[FoundedBatch]:
    """A founded organisation with a batch of one sequence and no take yet."""
    with PartitionWorld.open(tmp_path / "world") as world:
        yield _found(world)


def _found(world: PartitionWorld) -> FoundedBatch:
    # The founding names the organisation of the shared fixtures, so its coordinators belong
    # to it too. The batch's own records land first, so a replay holds the batch.
    world.people.organisation = ORGANISATION
    batch = FoundedBatch.found(world)
    batch.arrive_waiting()
    return batch


def _answer(batch: FoundedBatch, kind: str) -> None:
    """Let a new annotator take the batch and answer, and land both acts.

    A batch whose every field stands Final takes nobody, so the step then lands nothing.
    """
    try:
        voter = batch.take()
    except BatchNothingLeftForHolder:
        return
    batch.arrive_waiting()
    batch.answer(voter, kind, "Camina")
    batch.arrive_waiting()


def _sign(world: PartitionWorld, replaces: int, **changes: object) -> Record:
    """Sign a version over the given one through the service, without landing it."""
    coordinator = PersonId(uuid.uuid4())
    world.people.give(coordinator, Role.COORDINATOR)
    world.service.update_consensus_rule(
        coordinator, RuleVersionNumber(replaces), bare_parameters(**changes)
    )
    return world.outbox.appended[-1][-1]


def test_a_stricter_version_reopens_the_final_fields_at_its_arrival(batch: FoundedBatch) -> None:
    for _ in range(3):
        _answer(batch, "Animal")
    final = [state for state, _ in batch.states()]

    batch.world.arrive(_sign(batch.world, 1, minimum_agreeing_people=4))

    assert final == ["Final", "Final"]
    assert batch.world.rows(
        "SELECT state, answers_still_needed, final_stamp FROM field_of_a_sequence ORDER BY field"
    ) == [("Open", 1, None), ("Open", 1, None)]


def test_only_a_version_that_keeps_a_row_names_the_fields_of_its_organisation(
    batch: FoundedBatch,
) -> None:
    _answer(batch, "Animal")
    counted, lost = _sign(batch.world, 1), _sign(batch.world, 1)
    connection = batch.world.own.connection
    waiting = versioned_fields(connection, counted, None)
    batch.world.arrive(counted, lost)
    refused = _sign(batch.world, 2)
    batch.world.arrive(refused, verdict=Verdict.NOT_COUNTED)
    fields = sorted(FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in batch.world.rows(_STATES))

    arrivals = {each.record.identifier: key for key, each in batch.world.history.arrivals.items()}

    named = [
        sorted(versioned_fields(connection, record, arrivals[record.identifier]))
        for record in (counted, lost, refused)
    ]

    assert (waiting, named) == ([], [fields, [], []])


def test_an_earlier_version_reads_the_species_that_its_own_settings_marked(
    tmp_path: Path,
) -> None:
    # Version 1 marks the species sensitive, so three annotators wait for the experts; version 2
    # marks no species, and its arrival makes their answers Final.
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = VoteScene.found(world)
        scene.make_species(sensitive=True)
        _mark_in_first_version(scene)
        voters = [scene.first, scene.annotator(), scene.annotator()]
        for voter in voters:
            scene.answer(voter)
        scene.arrive_written()
        waiting = scene.state()[0]
        arrived = _rule_without_marks(scene)

        with world.own.transaction() as connection:
            FieldStates(connection).derive(_field_of(scene.field_row()["id"]))
        row = scene.field_row()

    assert waiting == "Open"
    assert (row["state"], row["final_stamp"]) == ("Final", arrived)


def test_a_setting_without_the_mark_leaves_the_species_out_of_its_version(
    tmp_path: Path,
) -> None:
    # Version 2 marks the deer sensitive by hand, and version 3 lists it as Least Concern without
    # the mark. Under version 3, three annotators therefore make the field Final at the third
    # answer, and neither version 3's unmarked setting nor version 2's mark holds it for the
    # experts. Version 4 keeps that arrival, which the draw of the random check reads (D-1085).
    with PartitionWorld.open(tmp_path / "world") as world:
        # The coordinators who sign join the organisation that the shared founding names.
        world.people.organisation = ORGANISATION
        scene = VoteScene.found(world)
        scene.make_species(sensitive=False)
        deer = SpeciesId(scene.answers.values[0])
        unmarked = SpeciesThreat(
            species=deer, iucn=ThreatCategory.LEAST_CONCERN, national=None, sensitive=False
        )
        world.arrive(_sign(world, 1, sensitive_species=frozenset({deer})))
        world.arrive(_sign(world, 2, threat_categories=(unmarked,)))
        for voter in (scene.first, scene.annotator(), scene.annotator()):
            scene.answer(voter)
        scene.arrive_written()
        third = scene.field_row()

        world.arrive(_sign(world, 3))
        row = scene.field_row()

    assert (third["state"], row["state"], row["final_stamp"]) == (
        "Final",
        "Final",
        third["final_stamp"],
    )


def _mark_in_first_version(scene: VoteScene) -> None:
    """Give version 1 the setting that marks the species sensitive, which its row follows."""
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO species_consensus_setting (id, iucn_category, national_category,"
            " sensitive, consensus_rule, species)"
            " SELECT ?, NULL, NULL, 1, id, ? FROM consensus_rule WHERE number = 1",
            (str(uuid.uuid4()), str(scene.answers.values[0])),
        )


def _rule_without_marks(scene: VoteScene) -> str:
    """Put a version 2 that marks no species in force after every answer, as its handler would.

    The file keeps version 2's row before version 1's, so only the arrival keys give the order
    of the versions (D-1091).

    Returns:
        Its arrival stamp, as the file keeps it.
    """
    arrived = str(to_column(dt.datetime(2031, 1, 6, 12, 0, tzinfo=dt.UTC)))
    with scene.world.own.transaction() as connection:
        connection.execute(
            "CREATE TEMP TABLE copied AS SELECT * FROM consensus_rule WHERE number = 1"
        )
        connection.execute("UPDATE consensus_rule SET organisation_ruled = NULL")
        connection.execute(
            "UPDATE copied SET id = ?, number = 2, arrived_at = ?, arrived_record = ?,"
            " replaces = id",
            (str(uuid.uuid4()), arrived, str(uuid.uuid4())),
        )
        connection.execute("INSERT INTO consensus_rule SELECT * FROM copied")
        connection.execute("UPDATE consensus_rule SET rowid = -rowid WHERE number = 2")
        connection.execute("DROP TABLE copied")
        connection.execute("UPDATE species SET sensitive = 0")
    return arrived


def _field_of(text: object) -> FieldOfASequenceId:
    return FieldOfASequenceId(uuid.UUID(str(text)))


@settings(
    max_examples=30, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    steps=st.lists(
        st.one_of(
            st.sampled_from(_KINDS),
            st.tuples(st.integers(min_value=1, max_value=4), st.sampled_from((0.7, 0.8, 0.9))),
        ),
        min_size=1,
        max_size=7,
    ),
    data=st.data(),
)
def test_the_arrivals_in_order_give_the_rows_of_a_replay_in_any_order(
    steps: list[str | tuple[int, float]], data: st.DataObject
) -> None:
    with tempfile.TemporaryDirectory() as folder, PartitionWorld.open(Path(folder) / "w") as world:
        _land(_found(world), steps)
        live = world.rows(_STATES)
        records = [arrived.record for _, arrived in sorted(world.history.arrivals.items())]
        landing = data.draw(st.permutations(range(len(records))))

        _judge_again(world)
        replayed = replayed_digest(Path(folder) / "replay", records, live=world, landing=landing)

        assert world.rows(_STATES) == live
        assert replayed == database_digest(world.own.connection)


def _land(batch: FoundedBatch, steps: list[str | tuple[int, float]]) -> None:
    """Land each step in turn: an annotator's answer, or a version over the one in force."""
    number = 1
    for step in steps:
        if isinstance(step, str):
            _answer(batch, step)
            continue
        people, reliability = step
        batch.world.arrive(
            _sign(
                batch.world,
                number,
                minimum_agreeing_people=people,
                annotator_starting_reliability=reliability,
            )
        )
        number += 1


def _judge_again(world: PartitionWorld) -> None:
    """Judge every field of a sequence again from the file, as a fresh reading would."""
    with world.own.transaction() as connection:
        states = FieldStates(connection)
        for field, *_ in world.rows(_STATES):
            states.derive(FieldOfASequenceId(uuid.UUID(str(field))))
