"""The record of a take against the real SQLite file, the bus and the record files.

The tests run the command of UC-01 through the real outbox and subscriber, then check what arrival
does with the records: which takes hold the places that the batch's limit allows (D-370), that a
replay of the arrived records rebuilds the live rows (C52 of D-1079, D-694), and that the record
of a take leaves in a signed record file that the Rust check accepts (D-581, D-1046).
"""

import tempfile
import uuid
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.subscriber import BatchAssignmentHandler
from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import BatchId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.bus import arrival
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test
from tests.support.take import Offer, Scene


def _arrived(world: PartitionWorld, record: Record) -> Arrival:
    return next(
        item
        for item in world.history.arrivals.values()
        if item.record.identifier == record.identifier
    )


def _holders(scene: Scene) -> set[str]:
    return {str(row[0]) for row in scene.world.rows("SELECT holder FROM assignment")}


def test_the_first_arrivals_hold_the_places_whatever_order_computers_handled_them() -> None:
    @given(limit=st.integers(min_value=1, max_value=3), order=st.permutations([0, 1, 2, 3]))
    def check(limit: int, order: list[int]) -> None:
        with (
            tempfile.TemporaryDirectory() as folder,
            PartitionWorld.open(Path(folder) / "live") as world,
        ):
            scene = Scene(world)
            people = [scene.person(f"p{number}", Role.ANNOTATOR) for number in range(4)]
            offer = scene.annotation_batch()
            world.limits.allowed[offer.batch] = limit
            batch_records = scene.written()
            world.arrive(*batch_records)
            takes = [scene.foreign_take(person, offer) for person in people]

            world.arrive(*[takes[number] for number in order])

            # The cloud store received the takes in this order, and the first ones hold the
            # places that the limit allows; the rest never counted (UC-01 E8).
            expected = {str(takes[number].author) for number in order[:limit]}
            replay = Path(folder) / "replay"
            replayed = replayed_digest(
                replay, [*batch_records, *[takes[number] for number in order]], live=world
            )
            assert _holders(scene) == expected
            assert replayed == database_digest(world.own.connection)

    check()  # pylint: disable=no-value-for-parameter  # Hypothesis supplies the cases.


def test_a_take_that_waits_on_this_computer_never_counts_against_an_arrival(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "live") as world:
        scene = Scene(world)
        nadia = scene.person("nadia", Role.ANNOTATOR)
        kurt = scene.person("kurt", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.limits.allowed[offer.batch] = 1
        batch_records = scene.written()
        world.arrive(*batch_records)
        world.service.take_batch(nadia, offer.batch)
        (own_take,) = world.outbox.appended[-1]
        others = scene.foreign_take(kurt, offer)

        # Kurt's take reached the cloud store first, while Nadia's still waited on her computer.
        world.arrive(others)
        assert _holders(scene) == {str(nadia), str(kurt)}
        world.arrive(own_take)

        replayed = replayed_digest(
            tmp_path / "replay", [*batch_records, others, own_take], live=world
        )
        assert _holders(scene) == {str(kurt)}
        assert replayed == database_digest(world.own.connection)


def test_a_take_that_does_not_count_loses_its_rows_and_frees_the_place(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "live") as world:
        scene = Scene(world)
        nadia = scene.person("nadia", Role.ANNOTATOR)
        kurt = scene.person("kurt", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.limits.allowed[offer.batch] = 1
        batch_records = scene.written()
        world.arrive(*batch_records)
        world.service.take_batch(nadia, offer.batch)
        (own_take,) = world.outbox.appended[-1]
        others = scene.foreign_take(kurt, offer)

        # The arrival check refused Nadia's take, since her role ended before it arrived (UC-01
        # E4), so the only place goes to the take that arrived next.
        world.arrive(own_take, verdict=Verdict.NOT_COUNTED)
        assert _holders(scene) == set()
        world.arrive(others)

        replayed = replayed_digest(
            tmp_path / "replay",
            [*batch_records, own_take, others],
            refused=(own_take,),
            live=world,
        )
        assert _holders(scene) == {str(kurt)}
        assert replayed == database_digest(world.own.connection)


def test_a_record_that_lands_before_the_checkpoint_gives_the_place_to_the_earlier_arrival(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        nadia = scene.person("nadia", Role.ANNOTATOR)
        kurt = scene.person("kurt", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.limits.allowed[offer.batch] = 1
        world.arrive(*scene.written())
        late, early = scene.foreign_take(nadia, offer), scene.foreign_take(kurt, offer)
        world.minutes = 9
        world.arrive(late)
        assert _holders(scene) == {str(nadia)}

        # Kurt's file carries an earlier stamp but reached this computer later (D-597).
        world.history.land(arrival(early, 3))
        world.bus.catch_up()

        assert _holders(scene) == {str(kurt)}


def test_a_second_handing_of_an_arrived_take_leaves_the_same_rows(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        people = [scene.person(name, Role.ANNOTATOR) for name in ("a", "b")]
        offer = scene.annotation_batch()
        world.limits.allowed[offer.batch] = 1
        world.arrive(*scene.written())
        first, second = (scene.foreign_take(person, offer) for person in people)
        world.arrive(first, second)
        before = database_digest(world.own.connection)
        handler = BatchAssignmentHandler(world.own, world.limits)

        # The bus hands each arrived record once, so a restart that read it twice is simulated
        # by handing both again, the later one first.
        with world.own.transaction():
            for record in (second, first):
                judged = _arrived(world, record)
                handler.handle(judged.record, judged.key)

        assert database_digest(world.own.connection) == before
        assert _holders(scene) == {str(people[0])}


@pytest.mark.parametrize(
    ("state", "counts"),
    [("Being worked", False), ("Complete", False), ("Handed back", True)],
)
def test_an_earlier_take_holds_its_place_at_arrival_until_it_is_handed_back(
    tmp_path: Path, *, state: str, counts: bool
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        nadia = scene.person("nadia", Role.ANNOTATOR)
        kurt = scene.person("kurt", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.limits.allowed[offer.batch] = 1
        world.arrive(*scene.written())
        world.arrive(scene.foreign_take(kurt, offer))
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = ? WHERE holder = ?", (state, str(kurt))
            )

        # Kurt works or finished the batch, or handed it back, before Nadia's take arrives; only
        # an assignment that ended otherwise gives its place back (UC-05).
        world.arrive(scene.foreign_take(nadia, offer))

        assert (str(nadia) in _holders(scene)) is counts


@pytest.mark.parametrize("state", ["Cancelled", "Deleted"])
def test_a_take_of_a_batch_that_a_coordinator_cancelled_or_deleted_does_not_count(
    tmp_path: Path, state: str
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        nadia = scene.person("nadia", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.arrive(*scene.written())
        take = scene.foreign_take(nadia, offer)
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch SET state = ? WHERE id = ?", (state, str(offer.batch)))

        world.arrive(take)

        assert _holders(scene) == set()


def test_a_take_of_a_batch_that_the_file_holds_no_row_of_gets_no_row(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        nadia = scene.person("nadia", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        stray = Offer(
            BatchId(uuid.uuid4()), offer.kind, offer.sequences, offer.fields, offer.station
        )

        world.arrive(scene.foreign_take(nadia, stray))

        assert _holders(scene) == set()


def test_the_record_of_a_take_leaves_in_a_signed_file_that_the_rust_check_accepts(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scene = Scene(world)
        nadia = scene.person("nadia", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.service.take_batch(nadia, offer.batch)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    assert checked.waiting[-1].type == "BatchAssignment"
