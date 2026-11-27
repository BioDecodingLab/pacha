"""The records of an assignment, a release and a setting against the real SQLite file and files.

The tests run the commands of UC-07 through the real outbox and subscriber, then check that a
replay of the arrived records rebuilds the live rows (C52 of D-1079, D-694), and that the records
leave in a signed record file that the Rust check accepts (D-581, D-1046).
"""

import json
from pathlib import Path

from pydantic import JsonValue

from pacha.shared_kernel.dtos import BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import CalibrationFrequency, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Verdict, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.assign_contract import held_off, hold_off, release_held, release_twice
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


def test_a_setting_that_does_not_count_changes_no_day_in_force(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        alma = Scene(world).person("alma", Role.COORDINATOR)
        world.service.set_assignment_idle_days(alma, 30)
        (counted,) = world.outbox.appended[-1]
        world.arrive(counted)
        world.service.set_assignment_idle_days(alma, 7)
        (refused,) = world.outbox.appended[-1]

        world.arrive(refused, verdict=Verdict.NOT_COUNTED)

        assert world.rows("SELECT id, assignment_idle_days FROM organisation_settings") == [
            (str(counted.identifier), 30)
        ]


def test_a_first_setting_that_does_not_count_leaves_the_organisation_no_row(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        alma = Scene(world).person("alma", Role.COORDINATOR)
        world.service.set_assignment_idle_days(alma, 30)
        (refused,) = world.outbox.appended[-1]

        world.arrive(refused, verdict=Verdict.NOT_COUNTED)

        assert world.rows("SELECT id FROM organisation_settings") == []


def _in_force(world: PartitionWorld) -> list[tuple[object, ...]]:
    return world.rows("SELECT held_off_offer, record FROM annotation_batch")


def test_a_release_that_loses_after_a_later_version_arrived_leaves_that_version_in_force(
    tmp_path: Path,
) -> None:
    # The later release reaches the cloud store first, as when a notary is slow (D-1091). The
    # bus then hands the waiting first release again, and its loss must not undo the second
    # release, here or on a computer that receives both (D-265, D-694).
    with PartitionWorld.open(tmp_path / "live") as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        offer = scene.annotation_batch()
        world.arrive(*scene.written())
        arrived = scene.written()
        first, second = release_twice(world, alma, offer)
        assert second.superseded_record == first.identifier

        world.arrive(second)
        world.arrive(first, verdict=Verdict.NOT_COUNTED)

        assert _in_force(world) == [(0, str(second.identifier))]
        elsewhere = replayed_digest(
            tmp_path / "replay", [*arrived, second, first], refused=[first], live=world
        )
        assert elsewhere == database_digest(world.own.connection)


def test_a_release_that_counts_after_the_release_that_replaced_it_stays_replaced(
    tmp_path: Path,
) -> None:
    # The next release supersedes the batch's last version, whatever order the two earlier
    # releases arrived in (D-580).
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        offer = scene.annotation_batch()
        world.arrive(*scene.written())
        first, second = release_twice(world, alma, offer)
        world.arrive(second)
        world.arrive(first)
        hold_off(world, offer)

        world.service.release_batch(alma, offer.batch)

        (third,) = world.outbox.appended[-1]
        assert third.superseded_record == second.identifier
        assert _in_force(world) == [(0, str(third.identifier))]


def test_a_later_version_that_holds_the_batch_off_keeps_it_off_the_offer(tmp_path: Path) -> None:
    # A version's body carries the whole batch, its hold included (C52.heldOffOffer), so the row
    # shows the hold of the version in force, whichever command wrote it.
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        offer = scene.annotation_batch()
        world.arrive(*scene.written())
        hold_off(world, offer)
        world.service.release_batch(alma, offer.batch)
        (release,) = world.outbox.appended[-1]
        held = release.model_copy(
            update={
                "identifier": new_record_id(world.clock.now()),
                "superseded_record": release.identifier,
                "body": {**release.body, "held_off_offer": True},
            }
        )

        world.arrive(release, held)

        assert _in_force(world) == [(1, str(held.identifier))]


def test_her_lost_release_leaves_another_coordinators_counted_release_in_force(
    tmp_path: Path,
) -> None:
    # Two coordinators release the same hold on two computers. Hers waits and is handed again
    # after the other release arrives, then loses; both computers keep the counted release.
    with PartitionWorld.open(tmp_path / "live") as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        bruno = scene.person("bruno", Role.COORDINATOR)
        offer = scene.annotation_batch()
        world.arrive(*scene.written())
        arrived = scene.written()
        hold_off(world, offer)
        with world.outbox.held() as elsewhere:
            world.service.release_batch(bruno, offer.batch)
        world.service.release_batch(alma, offer.batch)
        (theirs,), (hers,) = elsewhere, world.outbox.appended[-1]
        assert theirs.superseded_record == hers.superseded_record

        world.arrive(theirs)
        world.arrive(hers, verdict=Verdict.NOT_COUNTED)

        assert _in_force(world) == [(0, str(theirs.identifier))]
        replayed = replayed_digest(
            tmp_path / "replay", [*arrived, theirs, hers], refused=[hers], live=world
        )
        assert replayed == database_digest(world.own.connection)


def _weekly_schedule() -> dict[str, JsonValue]:
    # OrganisationSettings.body() writes a schedule's frequency as a CalibrationFrequency, and
    # _find_settings reads only that form, so a body in another form breaks the next change.
    return {"frequency": CalibrationFrequency.EVERY_WEEK.value, "day": 1, "hour": 6}


def test_a_setting_with_a_calibration_schedule_turns_the_clock_on(tmp_path: Path) -> None:
    # The Clock is on while a schedule exists (D-712). Here an idle-days setting gains a schedule
    # in the form that OrganisationSettings.body() writes.
    with PartitionWorld.open(tmp_path) as world:
        alma = Scene(world).person("alma", Role.COORDINATOR)
        world.service.set_assignment_idle_days(alma, 30)
        (setting,) = world.outbox.appended[-1]
        scheduled = setting.model_copy(
            update={
                "identifier": new_record_id(world.clock.now()),
                "body": {**setting.body, "calibration_schedule": _weekly_schedule()},
            }
        )

        world.arrive(scheduled)

        assert world.rows("SELECT calibration_clock_on FROM organisation_settings") == [(1,)]


def test_a_change_of_the_idle_days_carries_every_other_setting_in_force(tmp_path: Path) -> None:
    # Q1 of set_assignment_idle_days changes only the idle days, yet its record carries the whole
    # settings (D-580). Every setting here leaves its starting value, so a wrong read or write of
    # any of them would reach the organisation through the next record.
    with PartitionWorld.open(tmp_path) as world:
        alma = Scene(world).person("alma", Role.COORDINATOR)
        world.service.set_assignment_idle_days(alma, 30)
        (setting,) = world.outbox.appended[-1]
        moved = {
            "reminder_field_count": 70,
            "reminder_wait_days": 5,
            "national_threat_list": "Lista roja de Valdoria",
            "experts_check_size": 200,
            "calibration_schedule": _weekly_schedule(),
        }
        landed = setting.model_copy(
            update={
                "identifier": new_record_id(world.clock.now()),
                "body": {**setting.body, **moved},
            }
        )
        world.arrive(landed)

        world.service.set_assignment_idle_days(alma, 20)
        (changed,) = world.outbox.appended[-1]
        world.arrive(changed)

        assert changed.superseded_record == landed.identifier
        assert changed.body == {**landed.body, "assignment_idle_days": 20}
        (row,) = world.rows(
            "SELECT id, organisation, assignment_idle_days, reminder_field_count,"
            " reminder_wait_days, national_threat_list, experts_check_size, calibration_schedule"
            " FROM organisation_settings"
        )
        body = changed.body
        assert row[:-1] == (
            str(changed.identifier),
            body["organisation"],
            body["assignment_idle_days"],
            body["reminder_field_count"],
            body["reminder_wait_days"],
            body["national_threat_list"],
            body["experts_check_size"],
        )
        assert json.loads(str(row[-1])) == body["calibration_schedule"]


def _rows_by_batch(world: PartitionWorld) -> dict[str, tuple[object, object]]:
    rows = world.rows("SELECT id, held_off_offer, record FROM annotation_batch")
    return {str(row[0]): (row[1], row[2]) for row in rows}


def test_each_batch_s_row_names_the_release_of_that_batch(tmp_path: Path) -> None:
    # A release supersedes the last version of its own batch (Q1 of release_batch, D-580), so a
    # batch's row reads only its own versions, whatever other batches the file keeps.
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        offers = scene.annotation_batch(), scene.annotation_batch()
        world.arrive(*scene.written())
        releases = [release_held(world, alma, offer) for offer in offers]

        world.arrive(*releases)

        assert _rows_by_batch(world) == {
            str(offer.batch): (0, str(release.identifier))
            for offer, release in zip(offers, releases, strict=True)
        }


def test_a_lost_release_holds_its_batch_off_while_another_batch_stays_on_the_offer(
    tmp_path: Path,
) -> None:
    # The hold of one batch follows only the versions of that batch, so the counted release of
    # another batch neither clears it nor names itself on its row (UC-07 V9, D-580).
    with PartitionWorld.open(tmp_path) as world:
        scene = Scene(world)
        alma = scene.person("alma", Role.COORDINATOR)
        lost, kept = scene.annotation_batch(), scene.annotation_batch()
        world.arrive(*scene.written())
        refused, counted = release_held(world, alma, lost), release_held(world, alma, kept)

        world.arrive(counted)
        world.arrive(refused, verdict=Verdict.NOT_COUNTED)

        assert _rows_by_batch(world) == {
            str(lost.batch): (1, None),
            str(kept.batch): (0, str(counted.identifier)),
        }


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
