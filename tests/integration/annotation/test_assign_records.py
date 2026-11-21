"""The records of an assignment, a release and a setting against the real SQLite file and files.

The tests run the commands of UC-07 through the real outbox and subscriber, then check that a
replay of the arrived records rebuilds the live rows (C52 of D-1079, D-694), and that the records
leave in a signed record file that the Rust check accepts (D-581, D-1046).
"""

from pathlib import Path

from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.assign_contract import held_off, hold_off
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test
from tests.support.take import Offer, Scene


def _naming(offer: Offer, *people: PersonId) -> set[BatchNaming]:
    named = frozenset(NamedPerson(person=person, time_limit=None) for person in people)
    return {BatchNaming(batch=offer.batch, people=named)}


def test_a_replay_of_the_arrived_assignments_and_setting_rebuilds_the_live_rows(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "live") as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        wanda = scene.person("wanda", Role.ANNOTATOR)
        iker = scene.person("iker", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        world.service.assign_batch(alma, _naming(offer, wanda, iker))
        world.service.set_assignment_idle_days(alma, 30)
        written = scene.written()
        world.arrive(*written)

        replayed = replayed_digest(tmp_path / "replay", written, live=world)

        holders = {str(row[0]) for row in world.rows("SELECT holder FROM assignment")}
        assert holders == {str(wanda), str(iker)}
        assert world.rows("SELECT assignment_idle_days FROM organisation_settings") == [(30,)]
        assert replayed == database_digest(world.own.connection)


def test_a_release_that_does_not_count_holds_the_batch_off_the_offer_again(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "live") as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        offer = scene.annotation_batch()
        world.arrive(*scene.written())
        hold_off(world, offer)
        world.service.release_batch(alma, offer.batch)
        (release,) = world.outbox.appended[-1]
        assert held_off(world, offer) is False

        world.arrive(release, verdict=Verdict.NOT_COUNTED)

        assert held_off(world, offer) is True
        assert world.rows("SELECT record FROM annotation_batch") == [(None,)]


def test_the_records_of_uc_07_leave_in_a_signed_file_that_the_rust_check_accepts(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        wanda = scene.person("wanda", Role.ANNOTATOR)
        offer = scene.annotation_batch()
        hold_off(world, offer)
        world.service.release_batch(alma, offer.batch)
        world.service.assign_batch(alma, _naming(offer, wanda))
        world.service.set_assignment_idle_days(alma, 21)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    kinds = [record.type for record in checked.waiting[-3:]]
    assert kinds == ["AnnotationBatch", "BatchAssignment", "OrganisationSettings"]
