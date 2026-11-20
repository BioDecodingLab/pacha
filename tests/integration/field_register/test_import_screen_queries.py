"""The import screen's queries over the register's real SQLite file, with rows the tests arrange.

The visit of a card, the deployment as it is now and the Epicollect entries of a station come from
the register's own file and the fake Epicollect project, and no query changes either (UC-14 V7,
V11, E17).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.field_register.domain import Visit
from pacha.field_register.records import entity_of
from pacha.field_register.tables import VisitRow
from pacha.shared_kernel.dtos import Period
from pacha.shared_kernel.enumerations import DeploymentState, VisitAction
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import DeploymentId, StationId, VisitId
from pacha.shared_kernel.values import Interval
from tests.support.card_entries import (
    CARD,
    FIRST_PHOTO,
    REVISED_AT,
    entry_id,
    put_entries,
    revision_holding_card,
)
from tests.support.field_register import (
    ANNOTATOR,
    COORDINATOR,
    UTC_MINUS_5,
    RegisterWorld,
    card_record,
    new_visit,
)

RETRIEVED_AT = dt.datetime(2026, 10, 1, 15, 0, tzinfo=dt.UTC)


def test_a_path_and_a_bare_name_find_the_card_at_its_revision(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deployment, revision = revision_holding_card(world)
        by_path = world.service.get_card_visit(COORDINATOR, f"/media/cards/{CARD}")
        by_name = world.service.get_card_visit(COORDINATOR, CARD)
        assert by_path == by_name
        assert (by_path.visit, by_path.deployment) == (revision, deployment)
        assert (by_path.action, by_path.moment) == (VisitAction.REVISION, REVISED_AT)
        assert by_path.deployment_state is DeploymentState.ACTIVE


def test_a_card_that_no_visit_holds_finds_no_visit(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        revision_holding_card(world)
        with pytest.raises(UnknownIdentifierError):
            world.service.get_card_visit(COORDINATOR, "ST22_R6")


def test_the_card_of_the_retrieval_shows_the_deployment_ingested(tmp_path: Path) -> None:
    # A card imported at a revision after the retrieval's card leaves the deployment Ingested
    # (UC-14 V7.2, D-679), and its visit shows that state.
    with RegisterWorld.open(tmp_path) as world:
        deployment, revision = revision_holding_card(world)
        retrieval = _retrieve(world, deployment)
        world.outbox.append(card_record(world, "ST22_R6", retrieval))
        shown = world.service.get_card_visit(COORDINATOR, CARD)
        assert shown.visit == revision
        assert shown.deployment_state is DeploymentState.INGESTED
        assert world.service.get_card_visit(COORDINATOR, "ST22_R6").visit == retrieval


def test_a_card_moved_to_another_visit_is_found_there(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deployment, _ = revision_holding_card(world)
        retrieval = _retrieve(world, deployment)
        world.outbox.append(card_record(world, CARD, retrieval))
        assert world.service.get_card_visit(COORDINATOR, CARD).visit == retrieval


def test_a_deleted_deployment_shows_as_deleted_with_its_dates(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deployment, _ = revision_holding_card(world)
        _retrieve(world, deployment)
        world.service.delete_deployment(
            COORDINATOR, deployment, reopen_replaced_deployment=False, warning_confirmed=True
        )
        status = world.service.get_deployment_status(ANNOTATOR, deployment)
        assert status.deleted
        assert status.state is DeploymentState.ENDED
        assert status.end == RETRIEVED_AT


def test_a_deployment_that_the_register_lacks_is_unknown(tmp_path: Path) -> None:
    # The register holds a deployment, so the refusal comes from the identifier alone (P2).
    with RegisterWorld.open(tmp_path) as world:
        revision_holding_card(world)
        with pytest.raises(UnknownIdentifierError):
            world.service.get_deployment_status(ANNOTATOR, DeploymentId(uuid.uuid4()))


def test_a_station_that_the_register_lacks_is_unknown_to_both_lists(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        put_entries(world)
        missing = StationId(uuid.uuid4())
        period = Period(start=dt.date(2026, 2, 27), end=dt.date(2026, 5, 7))
        with pytest.raises(UnknownIdentifierError):
            world.service.list_card_entries(COORDINATOR, missing, FIRST_PHOTO)
        with pytest.raises(UnknownIdentifierError):
            world.service.list_unregistered_entries(COORDINATOR, missing, period)
        # Both lists check the station first, so an unknown one costs no read of the project.
        assert not world.epicollect.asked


def test_the_entries_already_registered_are_marked_so(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        station = put_entries(world)
        chosen = {entry_id(n) for n in (1, 2, 3, 4)}
        world.service.register_deployment_from_entries(COORDINATOR, station, chosen)
        offers = world.service.list_card_entries(COORDINATOR, station, FIRST_PHOTO)
        assert [(o.entry, o.registered) for o in offers] == [
            (entry_id(n), True) for n in range(1, 5)
        ]
        assert world.epicollect.asked == [(station, FIRST_PHOTO, None)]


def test_an_offer_shows_the_moment_that_registering_it_records(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        station = put_entries(world)
        offers = world.service.list_card_entries(COORDINATOR, station, FIRST_PHOTO)
        world.service.register_deployment_from_entries(
            COORDINATOR, station, {entry_id(1), entry_id(2)}
        )
        (row,) = world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
        with world.own.bound():
            recorded = entity_of(Visit, row).moment
        assert offers[1].moment == recorded
        assert recorded == dt.datetime(2026, 3, 28, 10, 0, tzinfo=dt.timezone(UTC_MINUS_5))


def test_the_period_list_leaves_out_registered_entries_and_reads_its_local_days(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        station = put_entries(world)
        world.service.register_deployment_from_entries(
            COORDINATOR, station, {entry_id(1), entry_id(2)}
        )
        period = Period(start=dt.date(2026, 2, 27), end=dt.date(2026, 5, 7))
        offers = world.service.list_unregistered_entries(COORDINATOR, station, period)
        assert [o.entry for o in offers] == [entry_id(3)]
        assert not any(o.registered for o in offers)
        zone = dt.timezone(UTC_MINUS_5)
        window = Interval(
            dt.datetime(2026, 2, 27, tzinfo=zone), dt.datetime(2026, 5, 8, tzinfo=zone)
        )
        assert world.epicollect.asked == [(station, None, window)]


def _retrieve(world: RegisterWorld, deployment: DeploymentId) -> VisitId:
    """Retrieve the deployment on 1 October 2026 by a visit typed by hand, and give the visit."""
    world.service.add_visit_by_hand(
        COORDINATOR, deployment, new_visit(VisitAction.RETRIEVAL, RETRIEVED_AT)
    )
    (row,) = world.rows(VisitRow, VisitRow.action == VisitAction.RETRIEVAL.value)
    return VisitId(uuid.UUID(row.id))
