"""Unit and property tests of the import plan, the rebuilt dates and the import's values."""

import dataclasses
import datetime as dt
import types
import uuid
from typing import cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import (
    Carcass,
    Deployment,
    Entry,
    EpicollectConnection,
    KeptAnswer,
    Visit,
)
from pacha.field_register.imports import doubt_id, plan_import, planned_id, rebuilt_period
from pacha.shared_kernel.enumerations import DoubtKind, EpicollectConnectionState, VisitAction
from pacha.shared_kernel.identifiers import CardId, DeploymentId, OrganisationId
from pacha.shared_kernel.values import Interval
from tests.support.field_register import entry, typed_time

OFFSET = dt.timedelta(hours=-5)
START = dt.datetime(2026, 3, 2, 14, 0, tzinfo=dt.UTC)
END = dt.datetime(2026, 4, 15, 16, 0, tzinfo=dt.UTC)
DAY = dt.timedelta(days=1)


def _season(first: int, month: int, *, retrieved: bool = True) -> list[Entry]:
    entries = [
        entry(first, VisitAction.PLACEMENT, typed_time(2026, month, 2, 9, 0)),
        entry(first + 1, VisitAction.REVISION, typed_time(2026, month, 12, 9, 0)),
    ]
    if retrieved:
        entries.append(entry(first + 2, VisitAction.RETRIEVAL, typed_time(2026, month, 22, 9, 0)))
    return entries


@given(st.permutations(_season(1, 3) + _season(4, 5) + _season(7, 7, retrieved=False)))
def test_the_plan_gives_each_entry_one_deployment_whatever_their_order(
    entries: list[Entry],
) -> None:
    plan = plan_import(entries, OFFSET)

    planned = [v.entry.identifier for b in plan for v in b.built.visits]
    assert sorted(planned) == sorted(e.identifier for e in entries)
    runs = (_season(1, 3), _season(4, 5), _season(7, 7, retrieved=False))
    assert [b.id for b in plan] == [planned_id(run) for run in runs]


def test_the_typed_times_order_the_visits_whatever_their_arrival_in_epicollect() -> None:
    # The placement reached Epicollect last, a month after the retrieval (rule 1 of D-652).
    typed = _season(1, 3)
    late = dataclasses.replace(typed[0], created_at=typed[2].created_at + 30 * DAY)

    plan = plan_import([typed[1], typed[2], late], OFFSET)

    assert len(plan) == 1
    assert [v.entry.identifier for v in plan[0].built.visits] == [e.identifier for e in typed]
    assert plan[0].built.end is not None


def test_the_plan_names_a_deployment_by_its_entries_alone() -> None:
    entries = _season(1, 3)

    plan = plan_import(list(reversed(entries)), OFFSET)

    assert [b.id for b in plan] == [planned_id(entries)]
    assert plan[0].built.end is not None


def test_a_placement_after_an_open_deployment_gives_it_a_missing_retrieval_doubt() -> None:
    entries = _season(1, 3, retrieved=False) + _season(4, 5, retrieved=False)

    plan = plan_import(entries, OFFSET)
    first, second = plan[0], plan[-1]

    assert first.missing_retrieval
    assert first.doubt() == doubt_id(DoubtKind.MISSING_RETRIEVAL, first.id)
    # The camera's last open deployment still runs, which is no doubt.
    assert second.doubt() is None


def test_the_plan_leaves_out_visits_that_no_placement_opens_and_swaps() -> None:
    revision = entry(1, VisitAction.REVISION, typed_time(2026, 2, 1, 9, 0))
    swap = entry(2, VisitAction.SWAP, typed_time(2026, 3, 30, 9, 0))

    plan = plan_import([revision, *_season(3, 3), swap], OFFSET)

    assert [v.entry.identifier for v in plan[0].built.visits] == [
        e.identifier for e in _season(3, 3)
    ]


def test_a_doubt_identifier_differs_by_kind_and_by_deployment() -> None:
    one, other = DeploymentId(uuid.UUID(int=1)), DeploymentId(uuid.UUID(int=2))

    names = {
        doubt_id(DoubtKind.MISSING_RETRIEVAL, one),
        doubt_id(DoubtKind.MISSING_RETRIEVAL, other),
        doubt_id(DoubtKind.MOVE_TO_NEW_STATION, one),
    }

    assert len(names) == 3


@pytest.mark.parametrize(
    ("visits", "end_date", "gave_end", "expected"),
    [
        ([(VisitAction.PLACEMENT, START), (VisitAction.RETRIEVAL, END)], None, True, (START, END)),
        # A retrieval that remains wins over the date she gave.
        ([(VisitAction.RETRIEVAL, END)], END + DAY, True, (START - DAY, END)),
        ([(VisitAction.PLACEMENT, START), (VisitAction.SWAP, END)], None, True, (START, END)),
        ([(VisitAction.PLACEMENT, START + DAY)], END + DAY, True, (START + DAY, END + DAY)),
        # A deployment whose retrieval became a revision runs on; a theft's end stays.
        ([(VisitAction.REVISION, START + DAY)], None, True, (START - DAY, None)),
        ([(VisitAction.REVISION, START + DAY)], None, False, (START - DAY, END - DAY)),
    ],
)
def test_a_rebuilt_deployment_runs_from_its_placement_to_the_visit_that_takes_its_camera_out(
    *,
    visits: list[tuple[VisitAction, dt.datetime]],
    end_date: dt.datetime | None,
    gave_end: bool,
    expected: tuple[dt.datetime, dt.datetime | None],
) -> None:
    before = Interval(START - DAY, END - DAY)

    period = rebuilt_period(before, visits, end_date, visit_gave_end=gave_end)

    assert (period.start, period.end) == expected


def _visit() -> Visit:
    # Visit.create reads only the deployment's identifier, so a stand-in carries just that.
    stand_in: Deployment = cast(
        "Deployment", types.SimpleNamespace(id=DeploymentId(uuid.UUID(int=9)))
    )
    return Visit.create(START, VisitAction.REVISION, stand_in, camera_on=False)


def test_a_kept_answer_and_a_carcass_need_their_visit() -> None:
    with pytest.raises(ValueError, match="one question and one visit"):
        KeptAnswer.create("14_Notes", None, "Rain")
    with pytest.raises(ValueError, match="whether the team supplied it"):
        Carcass.create(supplied=None, visit=_visit(), animal=None, weight=None, state=None)


def test_a_revision_of_a_visit_changes_only_what_it_names() -> None:
    visit = _visit()
    card = CardId(uuid.UUID(int=41))

    revised = visit.revise(card_taken_out=card)

    assert revised == dataclasses.replace(visit, card_taken_out=card)


def test_a_connection_changes_only_its_state() -> None:
    connection = EpicollectConnection.create(
        OrganisationId(uuid.UUID(int=7)), "Register", EpicollectConnectionState.CONNECTED
    )

    disconnected = connection.change_state(EpicollectConnectionState.DISCONNECTED)

    assert disconnected == dataclasses.replace(
        connection, state=EpicollectConnectionState.DISCONNECTED
    )
