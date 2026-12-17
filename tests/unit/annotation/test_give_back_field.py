"""The rules of a specialist's give-back of an escalated field (UC-19 E8, E4).

Each test arranges an escalation of two doubtful fields to a specialist
(tests/support/give_backs.py), gives a field back, and asserts on the rows, the record or the
refusal; the world's folder goes with the test.
"""

import datetime as dt
import json
import tempfile
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import given as hypothesis_given
from hypothesis import strategies as st

from pacha.annotation import errors
from pacha.annotation.domain import Escalation
from pacha.annotation.escalation_records import settle_escalation
from pacha.annotation.tables import open_own_file
from pacha.desktop_shell.reactions import GiveBackBody
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.give_backs import REASON, GiveBackScene


@pytest.fixture
def given(tmp_path: Path) -> Iterator[GiveBackScene]:
    """Open a world with an escalation of two fields to a specialist, and close it after."""
    with PartitionWorld.open(tmp_path) as world:
        yield GiveBackScene.issued(world)


def test_a_give_back_keeps_the_field_the_escalation_and_her_reason(given: GiveBackScene) -> None:
    """The record carries the keys that the shell's notice reads (UC-19 E8.2)."""
    (record,) = given.give_back(given.fields[0])

    body = GiveBackBody.model_validate_json(json.dumps(record.body))
    assert (record.type, record.author) == ("GiveBack", given.specialist)
    assert (body.escalation, body.field, body.reason) == (
        given.escalation,
        given.fields[0],
        REASON,
    )
    assert given.given_back() == [(str(given.fields[0]), REASON)]


def test_a_field_given_back_leaves_the_escalation_open_for_the_other_fields(
    given: GiveBackScene,
) -> None:
    """The other field stays hers, and the escalation stays Issued (UC-19 E8)."""
    given.give_back(given.fields[0])

    assert given.row() == ("Issued", None)
    given.give_back(given.fields[1])  # She still holds it, so this succeeds.
    assert given.row() == ("Handed back", None)


def test_an_escalation_closes_as_handed_back_when_she_gave_back_every_field(
    given: GiveBackScene,
) -> None:
    """No field is left, and she gave all of them back (UC-19 E8)."""
    given.give_back(given.fields[0])
    given.give_back(given.fields[1], "tampoco se ve")

    assert given.row() == ("Handed back", None)
    assert len(given.given_back()) == 2


def test_an_escalation_with_one_field_closes_as_handed_back_at_once(tmp_path: Path) -> None:
    """The first scenario of E8: the field is the only one of her assignment."""
    with PartitionWorld.open(tmp_path) as world:
        one = GiveBackScene.issued(world, fields=1)

        one.give_back()

        assert one.row() == ("Handed back", None)


def test_the_escalation_closes_as_complete_when_a_field_left_another_way(
    tmp_path: Path,
) -> None:
    """A field that its holder escalated on left too, so the closing is Complete (UC-19 E8)."""
    with PartitionWorld.open(tmp_path) as world:
        one = GiveBackScene.issued(world)
        world.clock.advance(dt.timedelta(minutes=1))
        later = one.scene.escalation_record(
            one.scene.another_expert(), one.fields[1], sender=one.specialist
        )
        world.arrive(later)

        one.give_back(one.fields[0])

        # The last field to leave was the one she gave back, after the other was escalated on.
        state, completed_at = one.row()
        assert state == "Complete"
        assert completed_at == one.world.rows("SELECT given_back_at FROM give_back")[0][0]
        assert completed_at != to_column(later.time)


def test_a_field_she_gave_back_cannot_be_given_back_twice(given: GiveBackScene) -> None:
    """The escalation no longer holds the field for her (UC-19 E4, X1)."""
    given.give_back(given.fields[0])
    before = len(given.world.outbox.appended)

    with pytest.raises(errors.FieldNoLongerHeld):
        given.give_back(given.fields[0])

    assert len(given.world.outbox.appended) == before


def test_she_cannot_answer_a_field_she_gave_back_so_no_vote_of_hers_counts_on_it(
    given: GiveBackScene,
) -> None:
    """No escalation holds the field for her any more, so her answer finds no open hold (E8)."""
    given.give_back(given.fields[0])
    before = len(given.world.outbox.appended)

    with pytest.raises(errors.AssignmentNoLongerOpen):
        given.world.service.record_answer(
            given.specialist, given.fields[0], given.scene.value_answer()
        )

    assert len(given.world.outbox.appended) == before
    assert not given.world.rows(
        "SELECT id FROM answer WHERE classified_by = ?", str(given.specialist)
    )


def test_a_field_of_another_escalation_is_refused_and_writes_nothing(given: GiveBackScene) -> None:
    """Another person's escalation does not hold the field for her."""
    stranger = given.scene.another_expert()
    before = len(given.world.outbox.appended)

    with pytest.raises(errors.FieldNoLongerHeld):
        given.world.service.give_back_field(stranger, given.fields[0], REASON)

    assert len(given.world.outbox.appended) == before


@pytest.mark.parametrize("state", ["Handed back", "Cancelled", "Reassigned"])
def test_a_closed_escalation_holds_no_field_for_her(given: GiveBackScene, state: str) -> None:
    """A closing by a coordinator or by PACHA ends her hold (UC-19 E5, E10)."""
    given.scene.close(given.escalation, state)

    with pytest.raises(errors.FieldNoLongerHeld):
        given.give_back()


def test_a_field_of_a_second_escalation_is_given_back_through_the_one_that_holds_it(
    given: GiveBackScene,
) -> None:
    """A field that she gave back and that comes to her again is hers again, by the new one."""
    given.give_back(given.fields[0])
    given.world.clock.advance(dt.timedelta(minutes=1))
    again = given.scene.escalate_to(given.specialist, given.fields[0])

    given.give_back(given.fields[0], "sigue sin verse")

    assert given.world.rows("SELECT escalation FROM give_back ORDER BY given_back_at") == [
        (str(given.escalation),),
        (str(again),),
    ]


def _record_of(given: GiveBackScene, *, author: PersonId | None = None) -> Record:
    # The record that the service writes, with its author changed, as another computer sends it.
    (written,) = given.give_back(given.fields[0], land=False)
    return written.model_copy(update={"author": author or written.author})


def test_a_give_back_of_another_author_changes_no_row(given: GiveBackScene) -> None:
    """The role matrix admits any specialist to write the type, so the holder is checked."""
    other = given.scene.another_expert()
    given.world.arrive(_record_of(given, author=other))

    assert not given.given_back()
    assert given.row() == ("Issued", None)


def test_a_give_back_that_waits_for_its_stamp_changes_no_row(given: GiveBackScene) -> None:
    """The give-back counts only when its record reaches the cloud store (UC-19 E8)."""
    (record,) = given.give_back(given.fields[0], land=False)

    assert not given.given_back()
    assert record.type == "GiveBack"


def test_a_give_back_that_the_arrival_check_refused_changes_no_row(given: GiveBackScene) -> None:
    """A record that does not count leaves the field with her (D-370)."""
    (record,) = given.give_back(given.fields[0], land=False)

    given.world.arrive(record, verdict=Verdict.NOT_COUNTED)

    assert not given.given_back()
    assert given.row() == ("Issued", None)


def test_a_give_back_that_arrives_after_the_escalation_closed_stays_in_the_history(
    given: GiveBackScene,
) -> None:
    """The first closing to arrive wins on every computer (UC-19 E10, D-370)."""
    (record,) = given.give_back(given.fields[0], land=False)
    given.scene.close(given.escalation, "Cancelled")

    given.world.arrive(record)

    assert not given.given_back()
    assert given.row()[0] == "Cancelled"


def test_a_second_handing_of_the_give_back_leaves_the_same_rows(given: GiveBackScene) -> None:
    """The handler writes once for each record (C52 of D-1079)."""
    written = given.give_back(given.fields[0])
    before = (given.given_back(), given.row())

    given.world.arrive(*written)

    assert (given.given_back(), given.row()) == before


def test_a_give_back_body_without_its_keys_changes_no_row(given: GiveBackScene) -> None:
    """One wrong body must not hold back every record behind it (D-370)."""
    (record,) = given.give_back(given.fields[0], land=False)
    broken = record.model_copy(update={"body": {"escalation": str(given.escalation)}})

    given.world.arrive(broken)

    assert not given.given_back()


def test_the_class_refuses_a_field_that_the_escalation_never_held(given: GiveBackScene) -> None:
    """The domain method repeats the service's guard, so no caller skips it (C9 of D-1066)."""
    held = Escalation(
        AssignmentId(given.escalation),
        given.specialist,
        given.scene.expert,
        given.world.clock.now(),
        escalated_fields=frozenset({given.fields[0]}),
    )

    with pytest.raises(errors.FieldNoLongerHeld):
        held.give_back(given.fields[1], REASON, given_back_at=given.world.clock.now())


@hypothesis_given(left=st.lists(st.booleans(), min_size=1, max_size=5))
def test_the_closing_is_handed_back_exactly_when_every_field_was_given_back(
    left: list[bool],
) -> None:
    """Each field leaves by a give-back or by a later escalation of its holder (UC-19 E8)."""
    with tempfile.TemporaryDirectory() as folder, open_own_file(Path(folder)) as own:
        holder, sender = str(uuid.uuid4()), str(uuid.uuid4())
        escalation = _insert_escalation(own, holder, sender, "2030-01-07T09:30:00+00:00", len(left))
        for position, given_back in enumerate(left):
            if given_back:
                _give_back(own, escalation, position)
            else:
                _escalate_on(own, holder, position)

        settle_escalation(own.connection, escalation)

        state, completed_at = own.connection.execute(
            "SELECT state, completed_at FROM assignment WHERE id = ?", (escalation,)
        ).fetchone()
        assert state == ("Handed back" if all(left) else "Complete")
        assert (completed_at is None) == all(left)


def test_a_field_that_left_twice_closes_the_escalation_at_its_first_leaving() -> None:
    """A field that came back to its holder and went on again had left already (UC-19 E3)."""
    with tempfile.TemporaryDirectory() as folder, open_own_file(Path(folder)) as own:
        holder, sender = str(uuid.uuid4()), str(uuid.uuid4())
        escalation = _insert_escalation(own, holder, sender, "2030-01-07T09:30:00+00:00", 2)
        _escalate_on(own, holder, 0, "2030-01-07T09:35:00+00:00")
        _escalate_on(own, holder, 1, "2030-01-07T09:40:00+00:00")
        _escalate_on(own, holder, 0, "2030-01-07T09:50:00+00:00")

        settle_escalation(own.connection, escalation)

        assert own.connection.execute(
            "SELECT state, completed_at FROM assignment WHERE id = ?", (escalation,)
        ).fetchone() == ("Complete", "2030-01-07T09:40:00+00:00")


def _field(position: int) -> str:
    return str(uuid.UUID(int=position + 1))


def _insert_escalation(own: OwnFile, holder: str, sender: str, issued: str, fields: int) -> str:
    identifier = str(uuid.uuid4())
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO assignment (id, issued_at, opened_at, time_limit, kind, last_answer_at,"
            " completed_at, state, holder, assigned_by)"
            " VALUES (?, ?, NULL, NULL, 'escalation', NULL, NULL, 'Issued', ?, ?)",
            (identifier, issued, holder, sender),
        )
        connection.execute("INSERT INTO escalation (id, arrived) VALUES (?, 1)", (identifier,))
        connection.executemany(
            "INSERT INTO escalation_escalated_fields (escalation, field_of_a_sequence)"
            " VALUES (?, ?)",
            [(identifier, _field(each)) for each in range(fields)],
        )
    return identifier


def _give_back(own: OwnFile, escalation: str, position: int) -> None:
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO give_back (id, given_back_at, reason, escalation, field)"
            " VALUES (?, '2030-01-07T09:31:00+00:00', 'razón', ?, ?)",
            (str(uuid.uuid4()), escalation, _field(position)),
        )


def _escalate_on(
    own: OwnFile, holder: str, position: int, issued: str = "2030-01-07T09:32:00+00:00"
) -> None:
    later = _insert_escalation(own, str(uuid.uuid4()), holder, issued, 0)
    with own.transaction() as connection:
        connection.execute(
            "INSERT INTO escalation_escalated_fields (escalation, field_of_a_sequence)"
            " VALUES (?, ?)",
            (later, _field(position)),
        )
