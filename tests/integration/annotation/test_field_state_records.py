"""Three computers that hold the same records derive the same state for every field (QA-4).

The first computer is the one where the answers were made; the second rebuilds its file from
the records in arrival order; the third receives the record files in another order, so late
records make it replay (D-694, C52 of D-1079). The batch asks two fields that the founding gives,
one value per answer and several values per answer (D-688), so the replay rebuilds every row
that the rule reads. A doubt flags one answer, so a computer that lands the answer before its doubt
must judge the field again when the doubt lands (D-246). The digests of the three files must match,
since the consensus rule runs on every computer and stores no state of its own (D-235, D-1044).
The digests cover the rows of the values that each Final field took, so all three computers
keep the same values too.
"""

from pathlib import Path

from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import check_every_landing, replayed_digest
from tests.support.consensus import FoundedBatch


def _vote(batch: FoundedBatch) -> list[Record]:
    """Let four annotators answer, one of them twice, and a fifth flag the observation type.

    Returns:
        Every arrived record, in arrival order.
    """
    voters = [batch.take() for _ in range(5)]
    batch.arrive_waiting()
    batch.answer(voters[0], "Animal", "Camina", "Olfatea")
    batch.arrive_waiting()
    batch.answer(voters[0], "Animal", "Camina")
    for voter, behaviours in zip(
        voters[1:4], (("Camina",), ("Camina",), ("Camina", "Olfatea")), strict=True
    ):
        batch.answer(voter, "Animal", *behaviours)
    batch.flag(voters[4], "Camina")
    batch.arrive_waiting()
    # The world's history holds the founding and the partition's records too, in arrival order.
    history = batch.world.history.arrivals
    return [history[key].record for key in sorted(history)]


def test_three_computers_with_the_same_records_derive_the_same_states(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        records = _vote(batch)
        states = batch.states()
        final_values = world.rows(
            "SELECT f.field, v.field_value FROM field_of_a_sequence_final_values v"
            " JOIN field_of_a_sequence f ON f.id = v.field_of_a_sequence"
        )
        first = database_digest(world.own.connection)

        second = replayed_digest(tmp_path / "second", records, live=world)
        late_first = list(reversed(range(len(records))))
        third = replayed_digest(tmp_path / "third", records, live=world, landing=late_first)

    # The flag holds the observation type Open while no expert answered. Nobody flagged the
    # behaviour, which becomes Final with «Olfatea» absent by four answers to one.
    assert states == [("Open", 5.545176), ("Final", 4.158882)]
    assert final_values == [(str(batch.behaviours[0]), str(batch.behaviours[1]["Camina"]))]
    assert first == second == third


def test_any_order_of_receiving_the_records_gives_the_same_file(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        records = _vote(FoundedBatch.found(world))

        check_every_landing(tmp_path, records, world)
