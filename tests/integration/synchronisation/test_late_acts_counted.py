"""The store counts a late act from the arrival of a coordinator's decision (UC-10 E18, CE-7).

The files land, move and leave straight in ``ExchangeStore``, whose arrival check judges the acts,
and one module hears them through the bus. Olga is the coordinator. She removed the role of Iker,
an annotator, and the coordinator role of Nadia. Iker's answer and Nadia's decision then arrive
too late (the people are invented).
"""

import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import FolderKind, LateActsChoice, Role
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.blankings import Blankings
from pacha.synchronisation.exchange_store import ArrivalHistory
from pacha.synchronisation.late_counts import count_decided, refuse_again
from pacha.synchronisation.records import (
    LATE_ACTS_DECISION,
    ROLE_GRANT,
    LateActsDecisionBody,
    RecordMaker,
    RoleGrantBody,
    read_body,
)
from pacha.synchronisation.restricted_fields import ANSWER
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.witnesses import RoleRows
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.answer_history import copy_body
from tests.support.bus import History, Waiting, stamp_at
from tests.support.clock import FakeClock
from tests.support.exchange_world import SHARED, Computer, world_in
from tests.support.membership import found, grant, person_of, sign_up
from tests.support.store_reading import StoreReading


@dataclass(frozen=True)
class _Team:
    """The files that admit the three members, and the records whose files each test lands.

    Attributes:
        people: The files that admit the members and end the two roles.
        made: The records by a name of the test.
    """

    people: Sequence[Sequence[Record]]
    made: Mapping[str, Record]


def _decision(author: Computer, act: Record, choice: LateActsChoice) -> Record:
    body = LateActsDecisionBody(
        records=(act.identifier,), choice=choice, folder=FolderKind.SHARED_FOLDER
    )
    return author.record(LATE_ACTS_DECISION).model_copy(
        update={"body": body.model_dump(mode="json")}
    )


def _copy(
    author: Computer, answer: Record, *, minute: int, counted_from: int | None = None
) -> Record:
    """Copy an answer of a minute, and the minute of the decision that counted it (UC-10 V7)."""
    since = None if counted_from is None else stamp_at(counted_from)
    body = copy_body(answer, minute).model_copy(update={"counted_from": since})
    return author.record(ANSWER_COPY).model_copy(update={"body": body.model_dump(mode="json")})


def _with_another_body(answer: Record) -> Record:
    return answer.model_copy(update={"body": {**answer.body, "value": "Bebe"}})


@pytest.fixture(scope="module")
def team(tmp_path_factory: pytest.TempPathFactory) -> Iterator[_Team]:
    with world_in(tmp_path_factory.mktemp("team")) as world:
        olga, iker, nadia = (
            world.computer(name, author=person_of(name)) for name in ("olga", "iker", "nadia")
        )
        found(olga)
        sign_up(iker)
        sign_up(nadia)
        now = world.clock.now()
        grant(olga, olga.author, Role.COORDINATOR, now)
        held = ((iker.author, Role.ANNOTATOR), (nadia.author, Role.COORDINATOR))
        roles = [grant(olga, person, role, now) for person, role in held]
        admitted = [tuple(each.outbox.records_for(SHARED)) for each in (olga, iker, nadia)]
        # The two roles end with a later file, so each end arrives after the role that it removes.
        ends = [
            grant(olga, person, role, now, removing=given_role.identifier)
            for (person, role), given_role in zip(held, roles, strict=True)
        ]
        answer = iker.record(ANSWER)
        to_iker = grant(nadia, iker.author, Role.ANNOTATOR, now)
        by_nadia = _decision(nadia, answer, LateActsChoice.COUNT)
        blanking = nadia.record(ANSWER, blanked=True, answer=str(answer.identifier))
        yield _Team(
            [*admitted, ends],
            {
                "answer": answer,
                "count": _decision(olga, answer, LateActsChoice.COUNT),
                "leave": _decision(olga, answer, LateActsChoice.LEAVE),
                "copy": _copy(olga, answer, minute=5, counted_from=8),
                "copy without a decision": _copy(olga, answer, minute=5),
                "copy of a later decision": _copy(olga, answer, minute=5, counted_from=9),
                "of a minute between": iker.record(ANSWER),
                "copy of the last answer": _copy(olga, iker.record(ANSWER), minute=7),
                "counted copy of a second answer": _copy(
                    olga, iker.record(ANSWER), minute=6, counted_from=8
                ),
                "copy of another": _copy(olga, _with_another_body(answer), minute=4),
                "count by nadia": by_nadia,
                "count nadia's": _decision(olga, by_nadia, LateActsChoice.COUNT),
                "blanking by nadia": blanking,
                "count blanking": _decision(olga, blanking, LateActsChoice.COUNT),
                "grant by nadia": to_iker,
                "count grant": _decision(olga, to_iker, LateActsChoice.COUNT),
            },
        )


@pytest.fixture
def computer(tmp_path: Path, team: _Team) -> Iterator[StoreReading]:
    with ExitStack() as stack:
        yield StoreReading(
            tmp_path / "computer", stack, team.people, hears=(ANSWER, LATE_ACTS_DECISION)
        )


def _verdict_on(computer: StoreReading, record: Record) -> tuple[object, ...]:
    """Read the verdict and the reason of a record."""
    (state,) = [row[2:4] for row in computer.verdicts() if row[0] == str(record.identifier)]
    return state


def _land(computer: StoreReading, team: _Team, **minutes: int) -> None:
    """Land the file of each named record at its minute, and let the module hear it."""
    for name, minute in minutes.items():
        computer.land(name, minute, [team.made[name]])
        computer.hear()


def test_a_counted_act_is_heard_again_at_the_arrival_of_the_decision(
    computer: StoreReading, team: _Team
) -> None:
    answer = team.made["answer"]
    _land(computer, team, answer=5)
    refused = _verdict_on(computer, answer)
    computer.heard(answer)

    _land(computer, team, count=8)

    assert refused[0] == Verdict.NOT_COUNTED.value
    assert _verdict_on(computer, answer) == (Verdict.COUNTS.value, None)
    # The module replays without the act at its own place, so no handler undoes a refusal.
    assert computer.heard(answer) == [ArrivalKey(stamp_at(8), answer.identifier)]


def _keep_grants(computer: StoreReading, team: _Team, role_of_nadia: Role) -> None:
    """Keep each grant and removal of the team in the rows of the module, with one role changed."""
    nadia = str(team.made["blanking by nadia"].author)
    with computer.own.transaction() as connection:
        for file in team.people:
            for each in file:
                if each.type != ROLE_GRANT:
                    continue
                body = read_body(RoleGrantBody, each)
                if str(body.person) == nadia:
                    body = body.model_copy(update={"role": role_of_nadia})
                MembershipRows(connection).put_role_grant(
                    each.identifier, body, each.superseded_record
                )


@contextmanager
def _blankings(computer: StoreReading, folder: Path) -> Iterator[Blankings]:
    """Read the acts on texts over the computer's own rows, with an outbox in a folder."""
    waiting, clock = Waiting(History()), FakeClock()
    with RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
        yield Blankings(
            own=computer.own,
            roles=RoleRows(computer.own.connection),
            clock=clock,
            maker=RecordMaker(clock, KEY),
            outbox=outbox,
            bus=RecordBus(waiting.history, waiting),
        )


@pytest.mark.parametrize("held", [Role.COORDINATOR, Role.ANNOTATOR])
def test_a_blanking_that_a_decision_counts_names_its_answer_if_she_was_a_coordinator(
    computer: StoreReading, team: _Team, tmp_path: Path, held: Role
) -> None:
    _keep_grants(computer, team, held)
    with _blankings(computer, tmp_path) as blankings:
        _land(computer, team, answer=4, **{"blanking by nadia": 5})
        before = blankings.named().of_type(ANSWER)

        _land(computer, team, **{"count blanking": 8})
        after = blankings.named().of_type(ANSWER)

    # The text then leaves the shared folder, as after a blanking in time (UC-43 E8).
    assert (before, after) == (
        frozenset(),
        frozenset({team.made["answer"].identifier} if held is Role.COORDINATOR else ()),
    )


def test_a_counted_blanking_names_its_answer_before_a_file_from_the_decision_on(
    computer: StoreReading, team: _Team, tmp_path: Path
) -> None:
    _keep_grants(computer, team, Role.COORDINATOR)
    with _blankings(computer, tmp_path) as blankings:
        _land(computer, team, answer=4, **{"blanking by nadia": 5, "count blanking": 8})

        named = [blankings.named_before(stamp_at(minute)).of_type(ANSWER) for minute in (7, 9)]

    # A file of minute 7 brought no text back, because no act that counted had taken it by then.
    assert named == [frozenset(), frozenset({team.made["answer"].identifier})]


def test_a_blanking_of_a_former_coordinator_who_still_annotates_names_nothing(
    computer: StoreReading, team: _Team, tmp_path: Path
) -> None:
    # An annotator signs answers, and a blanking is an answer, so the arrival check counts hers.
    blanking = team.made["blanking by nadia"]
    _keep_grants(computer, team, Role.COORDINATOR)
    with _blankings(computer, tmp_path) as blankings:
        _land(computer, team, answer=4, **{"blanking by nadia": 5})
        with computer.own.transaction() as connection:
            connection.execute(
                "UPDATE record SET verdict = ?, reason = NULL WHERE id = ?",
                (Verdict.COUNTS.value, str(blanking.identifier)),
            )

        named = blankings.named().of_type(ANSWER)

    assert _verdict_on(computer, blanking) == (Verdict.COUNTS.value, None)
    assert named == frozenset()


def test_a_counted_act_keeps_its_place_when_another_file_loses_its_text(
    computer: StoreReading, team: _Team
) -> None:
    answer = team.made["answer"]
    _land(computer, team, answer=5, count=8)
    computer.land("again", 9, [answer, team.made["grant by nadia"]])
    before = (computer.places_of(answer), computer.arrivals_through(8))

    # An act takes the text out of the second file alone, since that file lies in a wider folder.
    with computer.own.transaction() as connection:
        connection.execute(
            "INSERT INTO blanked_record (line, file) SELECT line, ? FROM record WHERE id = ?",
            (computer.file("again").fingerprint, str(answer.identifier)),
        )

    assert (computer.places_of(answer), computer.arrivals_through(8)) == before
    assert before[0] == [(ArrivalKey(stamp_at(8), answer.identifier), True)]


def test_a_decision_to_leave_an_act_changes_nothing(computer: StoreReading, team: _Team) -> None:
    answer = team.made["answer"]
    _land(computer, team, answer=5)
    refused = _verdict_on(computer, answer)

    _land(computer, team, leave=8)

    assert _verdict_on(computer, answer) == refused


def test_a_grant_counted_before_the_pass_admits_the_person_in_it(
    computer: StoreReading, team: _Team
) -> None:
    # Each file starts a pass of its own, so the last pass knows the grant from the file alone.
    _land(computer, team, **{"grant by nadia": 5, "count grant": 6})

    _land(computer, team, answer=8)

    assert _verdict_on(computer, team.made["answer"]) == (Verdict.COUNTS.value, None)


def test_the_history_holds_a_counted_act_back_while_an_earlier_record_waits_for_its_verdict(
    computer: StoreReading, team: _Team
) -> None:
    answer = team.made["answer"]
    _land(computer, team, answer=5, count=8)
    before = answer.identifier in computer.history()

    computer.land("leave", 6, [team.made["leave"]])

    assert (before, answer.identifier in computer.history()) == (True, False)


def test_an_act_that_loses_its_count_raises_the_count_of_the_arrivals(
    computer: StoreReading, team: _Team
) -> None:
    # The modules compare that count alone, so one that stayed the same would start no replay.
    _land(computer, team, answer=5, count=8)
    before = computer.arrivals_through(8)

    with computer.own.transaction() as connection:
        connection.execute(
            "UPDATE record SET verdict = ? WHERE id = ?",
            (Verdict.NOT_COUNTED.value, str(team.made["count"].identifier)),
        )
        refuse_again(connection)
        count_decided(connection)

    assert computer.arrivals_through(8) > before


def test_a_decision_that_arrives_first_waits_for_the_act(
    computer: StoreReading, team: _Team
) -> None:
    answer = team.made["answer"]

    _land(computer, team, count=5, answer=8)

    assert _verdict_on(computer, answer) == (Verdict.COUNTS.value, None)
    assert computer.heard(answer) == [ArrivalKey(stamp_at(8), answer.identifier)]


@pytest.mark.parametrize(
    ("exchanges", "counted_in"),
    [
        pytest.param([{"answer": 5}, {"count": 8}], 1, id="the decision comes later"),
        pytest.param([{"count": 5}, {"answer": 8}], 1, id="the decision comes first"),
        pytest.param([{"count": 8}, {"answer": 5}], 1, id="the act comes late"),
        pytest.param(
            [{"answer": 5}, {"count by nadia": 6}, {"count nadia's": 8}],
            2,
            id="a decision that came too late itself",
        ),
        pytest.param(
            [{"answer": 5}, {"count": 8}, {"count by nadia": 9, "count nadia's": 10}],
            1,
            id="a second decision",
        ),
        pytest.param(
            [{"copy without a decision": 10}, {"copy": 11}, {"copy of a later decision": 12}],
            1,
            id="copies alone",
        ),
        pytest.param(
            [{"counted copy of a second answer": 10}, {"copy": 11}],
            1,
            id="a copy of a second act before",
        ),
    ],
)
def test_a_late_act_counts_since_the_exchange_that_brings_the_last_record_it_needs(
    computer: StoreReading, team: _Team, exchanges: Sequence[Mapping[str, int]], counted_in: int
) -> None:
    begun = []
    for number, brought in enumerate(exchanges):
        begun.append(computer.begin_exchange(20 + number))
        _land(computer, team, **brought)

    # The report of the exchange lists the fields that the answer changed by counting (UC-10
    # main.2).
    assert computer.exchanges.that_counted(team.made["answer"].identifier) == begun[counted_in]


def test_a_late_act_that_no_decision_counts_has_no_exchange_since_which_it_counts(
    computer: StoreReading, team: _Team
) -> None:
    brought_in = computer.begin_exchange(20)
    _land(computer, team, answer=5, leave=8)

    answer = team.made["answer"].identifier
    assert computer.exchanges.that_brought(answer) == brought_in
    assert computer.exchanges.that_counted(answer) is None


def test_an_act_loses_its_count_with_the_file_of_the_decision(
    computer: StoreReading, team: _Team
) -> None:
    answer = team.made["answer"]
    _land(computer, team, answer=5)
    refused = _verdict_on(computer, answer)
    _land(computer, team, count=8)
    computer.heard(answer)

    computer.withdraw("count")
    computer.hear()

    assert _verdict_on(computer, answer) == refused
    assert computer.heard(answer) == [ArrivalKey(stamp_at(5), answer.identifier)]


@pytest.mark.parametrize("moved", [True, False], ids=["answer and copy", "copy alone"])
def test_a_counted_answer_that_moved_counts_from_the_decision(
    computer: StoreReading, team: _Team, *, moved: bool
) -> None:
    answer = team.made["answer"]
    if moved:
        _land(computer, team, answer=5, count=8)

    _land(computer, team, copy=10)

    beside = computer.places_of(answer)
    computer.blank(answer)
    computer.hear()
    counted = (ArrivalKey(stamp_at(8), answer.identifier), True)
    assert (beside, computer.places_of(answer)) == ([counted], [counted])


def test_a_module_that_went_past_a_late_answer_hears_its_copy_at_the_decision(
    computer: StoreReading, team: _Team
) -> None:
    # A computer in use handled a record between the answer's arrival and the decision's.
    _land(computer, team, **{"of a minute between": 6})
    computer.ledger.handings.clear()

    # Both copies land before the module hears again, so nothing makes it start over.
    for name, minute in (("copy", 10), ("copy of the last answer", 11)):
        computer.land(name, minute, [team.made[name]])
    computer.hear()

    heard = [key.stamp for _, key in computer.ledger.handings if key is not None]
    assert heard == [stamp_at(7), stamp_at(8)]
    listed = [each.key.stamp for each in ArrivalHistory(computer.own).after(None)]
    assert listed == sorted(listed)
    assert [computer.arrivals_through(minute) for minute in range(12)] == [
        sum(stamp <= stamp_at(minute) for stamp in listed) for minute in range(12)
    ]


@pytest.mark.parametrize(
    ("copies", "counted"),
    [
        (("copy without a decision", "copy"), 8),
        (("copy", "copy without a decision"), 8),
        (("copy", "copy of a later decision"), 9),
        (("copy of a later decision", "copy"), 8),
    ],
)
def test_the_last_copy_that_states_a_decision_places_the_answer(
    computer: StoreReading, team: _Team, copies: tuple[str, str], counted: int
) -> None:
    # The first copy left before the decision reached the answer, or a further decision moved it.
    _land(computer, team, **{copies[0]: 10, copies[1]: 11})

    place = ArrivalKey(stamp_at(counted), team.made["answer"].identifier)
    assert computer.places_of(team.made["answer"]) == [(place, True)]


def test_a_module_starts_over_once_a_copy_moves_an_answer_that_it_heard(
    computer: StoreReading, team: _Team
) -> None:
    # The module stopped at minute 6, before the decision of minute 8, when the first copy landed.
    first = team.made["of a minute between"]
    _land(computer, team, **{"copy without a decision": 6, "of a minute between": 6})
    computer.ledger.handings.clear()

    _land(computer, team, copy=10)

    # Without the new start, the module would keep the answer from minute 5 as well.
    assert computer.heard(first) == [ArrivalKey(stamp_at(6), first.identifier)]


def test_a_decision_notes_the_fields_again_each_time_that_the_check_judges_it(
    computer: StoreReading, team: _Team
) -> None:
    # A decision may count or stop counting by a record that arrived before it and landed later.
    with computer.own.transaction() as connection:
        connection.execute(
            "INSERT INTO field_readers (record, field, number, author, computer_key)"
            " VALUES ('version', 'nest', 1, 'olga', 'key')"
        )
    noted = []

    for name, minute in (("count", 8), ("answer", 5), ("of a minute between", 9)):
        _land(computer, team, **{name: minute})
        with computer.own.transaction() as connection:
            noted.append(connection.execute("DELETE FROM field_to_move RETURNING field").fetchall())

    assert noted == [[("nest",)], [("nest",)], []]


def test_a_counted_answer_gives_way_to_a_copy_of_an_answer_that_came_first(
    computer: StoreReading, team: _Team
) -> None:
    # Two answers carry one identifier, and the one that arrived first counts (UC-10 E17.2).
    answer = team.made["answer"]
    _land(computer, team, answer=5, count=8)

    _land(computer, team, **{"copy of another": 10})

    first = ArrivalKey(stamp_at(4), answer.identifier)
    assert computer.places_of(answer) == [(first, False)]


def test_a_counted_act_whose_body_was_blanked_leaves_the_module(
    computer: StoreReading, team: _Team
) -> None:
    answer, count = team.made["answer"], team.made["count"]
    _land(computer, team, answer=5, count=8)
    before = {row[0] for row in computer.ledger.rows()}

    computer.blank(answer)
    computer.hear()

    # The act leaves its own place and the place of the decision, so the module must replay.
    assert before == {str(answer.identifier), str(count.identifier)}
    assert {row[0] for row in computer.ledger.rows()} == {str(count.identifier)}
    # Each of the two arrivals that left counts twice for good, so the count never falls (C52).
    assert computer.arrivals_through(9) == computer.listed() + 2 * len(before)


_NAMES: Final = ("answer", "count", "leave", "count by nadia", "count nadia's")
_MINUTES: Final = st.integers(min_value=4, max_value=9)


@example(
    # Nadia's decision counts from minute 7, once Olga counts it, and the answer counts with it.
    minutes={"answer": 4, "count by nadia": 5, "count nadia's": 7},
    order=("count nadia's", "count by nadia", "answer", "count", "leave"),
    later=None,
)
@example(
    # Olga's first decision leaves with its file, so the answer counts from the second one.
    minutes={"answer": 4, "count": 5, "count by nadia": 6, "count nadia's": 7},
    order=_NAMES,
    later=("count", None),
)
@example(
    # The decision moves to an earlier arrival, and the answer counts from there.
    minutes={"answer": 4, "count": 8},
    order=_NAMES,
    later=("count", 6),
)
@given(
    minutes=st.dictionaries(st.sampled_from(_NAMES), _MINUTES, min_size=2),
    order=st.permutations(_NAMES),
    later=st.none() | st.tuples(st.sampled_from(_NAMES), st.none() | _MINUTES),
)
def test_late_acts_and_decisions_in_any_order_end_as_one_reading_of_what_stayed(
    team: _Team,
    minutes: dict[str, int],
    order: Sequence[str],
    later: tuple[str, int | None] | None,
) -> None:
    stayed = dict(minutes)
    with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
        any_order, at_once = (
            StoreReading(
                Path(folder) / name, stack, team.people, hears=(ANSWER, LATE_ACTS_DECISION)
            )
            for name in ("any", "once")
        )

        for name in order:
            if name in minutes:
                any_order.land(name, minutes[name], [team.made[name]])
                any_order.hear()
        if later is not None and later[0] in minutes:
            name, minute = later
            if minute is None:
                del stayed[name]
                any_order.withdraw(name)
            else:
                stayed[name] = minute
                any_order.move(name, minute, [team.made[name]])
            any_order.hear()
        for name, minute in stayed.items():
            at_once.land(name, minute, [team.made[name]])
        at_once.hear()

        assert any_order.verdicts() == at_once.verdicts()
        assert any_order.ledger.rows() == at_once.ledger.rows()
