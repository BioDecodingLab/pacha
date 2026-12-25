"""The Field register's reactions to the records of Media and Annotation, one rule per test.

Each test arranges two deployments at two stations and hands the records of another module's acts
to the subscriber. The tests check the three facts that follow: a deployment's state after its
backups (D-863, D-913), a station's protection (D-949) and a card's nights worked without data
(D-668).
"""

import datetime as dt
import sqlite3
import typing
from pathlib import Path

import pytest
from pydantic import JsonValue

from pacha.field_register.reactions import WorkedWithoutData, worked_without_data
from pacha.field_register.tables import SpeciesNamingRow
from pacha.shared_kernel.enumerations import CardProblem, DeploymentState, FileState
from pacha.shared_kernel.identifiers import CardId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import Interval
from tests.support.bus import arrival
from tests.support.derived_state import rows_digest
from tests.support.field_register_reactions import (
    DEER,
    PACA,
    Placed,
    Scene,
    at,
    card,
    copy,
    failure,
    guess,
    hand,
    ident,
    ingested,
    land,
    medium,
    place_lost,
    protected_since,
    record,
    sighting,
    state_of,
    station_corrected,
)

if typing.TYPE_CHECKING:
    from collections.abc import Callable

# UC-15 main.4 and D-863: the deployment becomes Archived when its last card is backed up.


def test_ingested_deployment_becomes_archived_once_copies_hold_every_file(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, ingested(world, first), medium(world, 1, Placed(first), 1))
        hand(world, medium(world, 2, Placed(first), 2), copy(world, 1, place=7, minute=3))
        one_held = state_of(world, first)

        hand(world, copy(world, 2, place=7, minute=4))

        assert (one_held, state_of(world, first)) == (
            DeploymentState.INGESTED,
            DeploymentState.ARCHIVED,
        )


def test_deployment_without_media_stays_ingested(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        hand(scene.world, ingested(scene.world, scene.first))

        assert state_of(scene.world, scene.first) is DeploymentState.INGESTED


def test_active_deployment_keeps_its_state_when_its_cards_are_backed_up(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, medium(world, 1, Placed(first), 1), copy(world, 1, place=7, minute=2))

        assert state_of(world, first) is DeploymentState.ACTIVE


def test_copy_that_does_not_count_leaves_the_deployment_ingested(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, ingested(world, first), medium(world, 1, Placed(first), 1))

        hand(world, copy(world, 1, place=7, minute=2, counts=0))

        assert state_of(world, first) is DeploymentState.INGESTED


def test_latest_record_of_a_copy_decides_whatever_their_order(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, ingested(world, first), medium(world, 1, Placed(first), 1))
        later, earlier = copy(world, 1, 7, minute=5), copy(world, 1, 7, minute=3, counts=0)

        hand(world, later, earlier)

        assert state_of(world, first) is DeploymentState.ARCHIVED


@pytest.mark.parametrize(
    ("file_state", "expected"),
    [
        (FileState.AVAILABLE, DeploymentState.INGESTED),
        (FileState.UNVERIFIED, DeploymentState.INGESTED),
        (FileState.UNREADABLE, DeploymentState.INGESTED),
        (FileState.IN_THE_RECYCLE_BIN, DeploymentState.INGESTED),
        (FileState.RETAINED, DeploymentState.INGESTED),
        (FileState.ERASED, DeploymentState.ARCHIVED),
        (FileState.LOST, DeploymentState.ARCHIVED),
    ],
)
def test_only_a_file_that_exists_needs_a_copy(
    tmp_path: Path, file_state: FileState, expected: DeploymentState
) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        held = medium(world, 1, Placed(first), 1)
        other = medium(world, 2, Placed(first, file_state=file_state), 2)

        hand(world, ingested(world, first), held, other, copy(world, 1, place=7, minute=3))

        assert state_of(world, first) is expected


def test_restored_file_needs_its_copy_again(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        lost = medium(world, 2, Placed(first, file_state=FileState.LOST), 2)
        hand(world, ingested(world, first), medium(world, 1, Placed(first), 1), lost)
        hand(world, copy(world, 1, place=7, minute=3))
        before = state_of(world, first)

        hand(world, medium(world, 2, Placed(first), 4))

        assert (before, state_of(world, first)) == (
            DeploymentState.ARCHIVED,
            DeploymentState.INGESTED,
        )


# UC-15 V6.2 and D-913: a lost place's copies stop counting as verified.


def test_lost_place_returns_only_the_deployments_it_alone_held(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first, second = scene.world, scene.first, scene.second
        hand(world, ingested(world, first), ingested(world, second))
        hand(world, medium(world, 1, Placed(first), 1), copy(world, 1, place=7, minute=2))
        hand(world, medium(world, 2, Placed(second), 1), copy(world, 2, place=7, minute=2))
        hand(world, copy(world, 2, place=8, minute=3))

        hand(world, place_lost(world, 7, minute=4))

        assert (state_of(world, first), state_of(world, second)) == (
            DeploymentState.INGESTED,
            DeploymentState.ARCHIVED,
        )


def test_other_backup_place_records_change_no_state(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, ingested(world, first), medium(world, 1, Placed(first), 1))
        hand(world, copy(world, 1, place=7, minute=2))
        lost = place_lost(world, 7, minute=3)
        run = lost.model_copy(update={"body": {**lost.body, "act": "back_up_media"}})

        hand(world, run)

        assert state_of(world, first) is DeploymentState.ARCHIVED


def test_lost_place_with_more_copies_than_one_statement_binds(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, ingested(world, first))
        for number in range(1, 7):
            hand(world, medium(world, number, Placed(first), 1), copy(world, number, 7, minute=2))
        archived = state_of(world, first)
        # SQLite binds up to 32,766 values in one statement, and a lost disk can hold 390,000
        # files (QA-6). A limit of 5 lets six copies stand for that disk.
        connection = typing.cast("Callable[[], sqlite3.Connection]", world.own.database.connection)
        connection().setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 5)

        hand(world, place_lost(world, 7, minute=3))

        assert (archived, state_of(world, first)) == (
            DeploymentState.ARCHIVED,
            DeploymentState.INGESTED,
        )


def test_deployment_record_cannot_archive_what_no_copy_holds(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, medium(world, 1, Placed(first), 1))
        archived = ingested(world, first, minute=2)
        archived = archived.model_copy(update={"body": {**archived.body, "state": "Archived"}})

        hand(world, archived)

        assert state_of(world, first) is DeploymentState.INGESTED


# Q2 of update_deployment and D-949: a corrected station takes its deployment's sightings along.


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_corrected_station_takes_the_sightings_of_its_deployment(
    tmp_path: Path, order: tuple[int, int]
) -> None:
    with Scene.open(tmp_path) as scene:
        world, first, second = scene.world, scene.first, scene.second
        named_before, corrected = world.station_of(first), world.station_of(second)
        hand(world, medium(world, 1, Placed(first, sequence=40), 1))
        acts = [sighting(world, 40, 20), station_corrected(world, first, corrected, 60)]

        hand(world, *[acts[i] for i in order])

        protection = (protected_since(world, named_before), protected_since(world, corrected))
        assert protection == (None, at(20))


# UC-14 V3.2: moving media derives the states of both deployments again.


def test_moving_the_one_unheld_medium_archives_the_deployment_it_left(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first, second = scene.world, scene.first, scene.second
        hand(world, ingested(world, first), ingested(world, second))
        hand(world, medium(world, 1, Placed(first), 1), medium(world, 2, Placed(first), 1))
        hand(world, copy(world, 1, place=7, minute=2))

        hand(world, medium(world, 2, Placed(second), 3))

        assert (state_of(world, first), state_of(world, second)) == (
            DeploymentState.ARCHIVED,
            DeploymentState.INGESTED,
        )


# UC-16 post and D-949: a station counts as protected from the first sensitive sighting.


def test_station_is_protected_from_the_first_answer_or_guess(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, medium(world, 1, Placed(first, sequence=40), 1))

        hand(world, sighting(world, 40, 30), sighting(world, 40, 20, kind="Proposal"))

        assert protected_since(world, world.station_of(first)) == at(20)


def test_a_guess_flagged_as_sensitive_protects_whatever_the_rule_marks(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first, second = scene.world, scene.first, scene.second
        hand(world, medium(world, 1, Placed(first, sequence=40), 1))
        hand(world, medium(world, 2, Placed(second, sequence=41), 1))

        hand(world, guess(world, 40, 30, None, flagged=1), guess(world, 40, 20, DEER, flagged=1))
        hand(world, guess(world, 41, 20, DEER))

        stations = (world.station_of(first), world.station_of(second))
        assert tuple(protected_since(world, s) for s in stations) == (at(20), None)


@pytest.mark.parametrize(
    "named", [{"value": str(PACA)}, {"names_sensitive_species": 1}], ids=["value", "flag"]
)
def test_a_guess_protects_by_the_one_key_that_its_writer_gives(
    tmp_path: Path, named: dict[str, JsonValue]
) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, medium(world, 1, Placed(first, sequence=40), 1))

        hand(world, record(world, "Proposal", {"sequence": str(ident(40)), **named}, 20))

        assert protected_since(world, world.station_of(first)) == at(20)


def test_moved_sequence_protects_the_target_station_from_the_move(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first, second = scene.world, scene.first, scene.second
        hand(world, medium(world, 1, Placed(first, sequence=40), 1), sighting(world, 40, 20))

        hand(world, medium(world, 1, Placed(second, sequence=40), 50))

        stations = (world.station_of(first), world.station_of(second))
        assert tuple(protected_since(world, s) for s in stations) == (at(20), at(50))


def test_regrouped_medium_carries_a_guess_to_the_target_station(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first, second = scene.world, scene.first, scene.second
        hand(world, medium(world, 1, Placed(first, sequence=40), 1))
        hand(world, sighting(world, 40, 20, kind="Proposal"))

        hand(world, medium(world, 1, Placed(second, sequence=41), 50))

        assert protected_since(world, world.station_of(second)) == at(50)


def test_regrouped_medium_carries_a_flagged_guess_to_the_target_station(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first, second = scene.world, scene.first, scene.second
        hand(world, medium(world, 1, Placed(first, sequence=40), 1))
        hand(world, guess(world, 40, 20, None, flagged=1))

        hand(world, medium(world, 1, Placed(second, sequence=41), 50))

        stations = (world.station_of(first), world.station_of(second))
        assert tuple(protected_since(world, s) for s in stations) == (at(20), at(50))


def test_sighting_after_a_move_protects_only_the_new_station(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first, second = scene.world, scene.first, scene.second
        hand(world, medium(world, 1, Placed(first, sequence=40), 1))
        hand(world, medium(world, 1, Placed(second, sequence=40), 10))

        hand(world, sighting(world, 40, 20))

        stations = (world.station_of(first), world.station_of(second))
        assert tuple(protected_since(world, s) for s in stations) == (None, at(20))


def test_station_record_leaves_the_protection_in_place(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, medium(world, 1, Placed(first, sequence=40), 1), sighting(world, 40, 20))
        (station,) = [r for r in world.outbox.waiting.made if r.type == "Station"][:1]

        hand(world, station.model_copy(update={"time": at(60)}))

        assert protected_since(world, world.station_of(first)) == at(20)


# UC-13 V12.2 and D-668: only the failed card's period is worked without data.

_FIRST_CARD = Interval(dt.datetime(2026, 5, 15, 19, 30, tzinfo=dt.UTC), at(0))
_SECOND_CARD = Interval(at(0), at(60 * 24 * 3))


def test_failed_card_marks_only_its_own_period(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, card(world, 1, first, _FIRST_CARD), card(world, 2, first, _SECOND_CARD))

        hand(world, failure(world, 2, CardProblem.LOST))

        with world.own.bound():
            periods = worked_without_data(first)
        assert periods == (WorkedWithoutData(CardId(ident(2)), CardProblem.LOST, _SECOND_CARD, 3),)


# The scene's deployments sit at UTC-5, so their local midnight falls at 05:00 UTC. Each period
# starts at 15:00 UTC on 19 October, and each end lies on 20 October in UTC.
@pytest.mark.parametrize(
    ("end", "nights"),
    [
        (dt.datetime(2026, 10, 20, 0, 0, tzinfo=dt.UTC), 0),
        (dt.datetime(2026, 10, 20, 4, 59, tzinfo=dt.UTC), 0),
        (dt.datetime(2026, 10, 20, 5, 0, tzinfo=dt.UTC), 1),
    ],
)
def test_nights_without_data_count_at_the_deployment_offset(
    tmp_path: Path, end: dt.datetime, nights: int
) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        period = Interval(at(0), end)

        hand(world, card(world, 2, first, period), failure(world, 2, CardProblem.LOST))

        with world.own.bound():
            (worked,) = worked_without_data(first)
        assert worked.nights == nights


def test_failed_cards_come_in_the_order_of_their_periods(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        # The cards arrive in the order of their numbers, which gives the middle, the last and
        # the first period: neither that order nor its reverse is the order of the periods.
        last = Interval(at(60 * 24 * 3), at(60 * 24 * 6))
        for number, period in enumerate((_SECOND_CARD, last, _FIRST_CARD), start=1):
            lost = failure(world, number, CardProblem.LOST)
            hand(world, card(world, number, first, period), lost)

        with world.own.bound():
            periods = worked_without_data(first)
        assert [worked.period for worked in periods] == [_FIRST_CARD, _SECOND_CARD, last]


def test_failure_before_its_card_marks_the_same_period(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first

        hand(world, failure(world, 2, CardProblem.UNREADABLE), card(world, 2, first, _SECOND_CARD))

        with world.own.bound():
            (period,) = worked_without_data(first)
        assert (period.kind, period.nights) == (CardProblem.UNREADABLE, 3)


def test_card_moved_to_another_deployment_takes_its_failure_along(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first, second = scene.world, scene.first, scene.second
        moved = card(world, 2, second, _SECOND_CARD).model_copy(update={"time": at(90)})
        hand(world, failure(world, 2, CardProblem.LOST), card(world, 2, first, _SECOND_CARD))

        hand(world, moved)

        with world.own.bound():
            assert (worked_without_data(first), len(worked_without_data(second))) == ((), 1)


# D-370: a record that the arrival check refuses, or a body without the keys, changes nothing.


def test_refused_record_changes_nothing(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        land(world, medium(world, 1, Placed(first, sequence=40), 1))

        world.outbox.waiting.history.land(arrival(sighting(world, 40, 20), 5, Verdict.NOT_COUNTED))
        world.outbox.bus.catch_up()

        assert not world.rows(SpeciesNamingRow)
        assert protected_since(world, world.station_of(first)) is None


def test_body_without_the_keys_changes_nothing(tmp_path: Path) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        hand(world, medium(world, 1, Placed(first, sequence=40), 1))
        with world.own.transaction() as connection:
            before = rows_digest(connection)
        loose = sighting(world, 40, 20)
        loose = loose.model_copy(update={"body": {"sequence": loose.body["sequence"]}})

        world.outbox.bus.hand_on_waiting([loose])

        with world.own.transaction() as connection:
            assert rows_digest(connection) == before


@pytest.mark.parametrize("first_kind", [CardProblem.UNREADABLE, CardProblem.LOST])
def test_two_failures_of_one_card_keep_the_same_kind_in_either_order(
    tmp_path: Path, first_kind: CardProblem
) -> None:
    with Scene.open(tmp_path) as scene:
        world, first = scene.world, scene.first
        other_kind = next(kind for kind in CardProblem if kind is not first_kind)
        hand(world, card(world, 2, first, _SECOND_CARD), failure(world, 2, first_kind))

        hand(world, failure(world, 2, other_kind))

        with world.own.bound():
            (period,) = worked_without_data(first)
        assert period.kind is CardProblem.LOST
