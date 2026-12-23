"""The four acts of a conversation: which row a message meets, what they refuse and what they tell.

Each test arranges one sequence with one field and its people, calls the operation and reads the
rows and the records it wrote. The contract tests check each clause of the design once, so these
tests check what the code decides beyond it (UC-45).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.errors import AddresseeCannotRead, MessageCarriesPrivateData
from pacha.annotation.service import Annotation
from pacha.shared_kernel.dtos import MediaReference
from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    MediaId,
    MessageId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import new_record_id
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.bus import stamp_at
from tests.support.conversation import ConversationScene


def _records(scene: ConversationScene) -> int:
    return sum(len(act) for act in scene.world.outbox.appended)


def _add_row(
    scene: ConversationScene, row: int, *, track: bool, arrived: str | None = SEEDED_ARRIVAL
) -> FieldOfASequenceId:
    """Add one more row of the scene's field, for the track of one animal or for the sequence."""
    identifier = uuid.UUID(int=row)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
            " needs_another_expert, final_under_waiver, names_sensitive_species, disputed_blank,"
            " refused, arrived_at, sequence, shown_by, field, track)"
            " VALUES (?, 'Open', 0.0, 1, 0, 0, 0, 0, 0, ?, ?, '[]', ?, ?)",
            (
                str(identifier),
                arrived,
                str(scene.sequence),
                str(scene.field),
                str(uuid.uuid4()) if track else None,
            ),
        )
    return FieldOfASequenceId(identifier)


def _only_animals(scene: ConversationScene) -> None:
    """Give the field one row for each of two animals and none for the whole sequence."""
    with scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM field_of_a_sequence")
    _add_row(scene, 12, track=True)
    _add_row(scene, 11, track=True)


def _row_12() -> FieldOfASequenceId:
    """Give the later of the two rows that _only_animals makes, which no message meets alone."""
    return FieldOfASequenceId(uuid.UUID(int=12))


def _everything_final(scene: ConversationScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute("UPDATE field_of_a_sequence SET state = 'Final'")


def _make_final(scene: ConversationScene, *rows: int) -> None:
    """Make some rows of the field Final, each named by the number that _add_row gave it."""
    with scene.world.own.transaction() as connection:
        for row in rows:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE id = ?",
                (str(uuid.UUID(int=row)),),
            )


def _answer_on(scene: ConversationScene, person: PersonId, row: FieldOfASequenceId) -> None:
    """Seed an answer of a person on one row of the scene's field."""
    answer = scene.scene.seed_answer(
        person, scene.sequence, scene.field, assignment=AssignmentId(uuid.uuid4())
    )
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation SET field_of_a_sequence = ? WHERE id = ?", (str(row), answer)
        )


def _escalate_on(scene: ConversationScene, holder: PersonId, row: FieldOfASequenceId) -> None:
    """Seed an escalation of one row to its holder, as the task of the escalations writes it."""
    escalation = str(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO assignment (id, issued_at, opened_at, time_limit, kind, last_answer_at,"
            " completed_at, state, holder, assigned_by)"
            " VALUES (?, '2030-01-07T09:30:00.000000+00:00', NULL, NULL, 'escalation', NULL, NULL,"
            " 'Issued', ?, ?)",
            (escalation, str(holder), str(scene.expert)),
        )
        connection.execute("INSERT INTO escalation (id, arrived) VALUES (?, 1)", (escalation,))
        connection.execute(
            "INSERT INTO escalation_escalated_fields (escalation, field_of_a_sequence)"
            " VALUES (?, ?)",
            (escalation, str(row)),
        )


def _row_of(scene: ConversationScene, message: MessageId) -> str:
    return str(
        scene.world.rows("SELECT field_of_a_sequence FROM message WHERE id = ?", str(message))[0][0]
    )


def _row_of_last_message(scene: ConversationScene) -> str:
    return _row_of(scene, scene.last_message())


# The row that a message meets ------------------------------------------------------------------


def test_a_message_about_a_field_answered_per_animal_meets_the_earliest_row_of_an_animal(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)

        scene.write(scene.coordinator)

        assert _row_of_last_message(scene) == str(uuid.UUID(int=11))


@pytest.mark.parametrize(
    ("track", "arrived"),
    [(True, str(to_column(stamp_at(1)))), (False, str(to_column(stamp_at(1)))), (True, None)],
    ids=["another animal", "the whole sequence", "another animal that waits"],
)
def test_the_messages_about_a_field_meet_at_one_row_whatever_row_comes_after_the_first(
    tmp_path: Path,
    track: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
    arrived: str | None,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)
        before = scene.write(scene.coordinator)
        # The new row has the lowest identifier of the three.
        _add_row(scene, 10, track=track, arrived=arrived)

        after = scene.write(scene.coordinator)

        assert (_row_of(scene, before), _row_of(scene, after)) == (str(uuid.UUID(int=11)),) * 2


def test_a_message_meets_a_row_that_waits_while_none_of_the_field_arrived(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        with world.own.transaction() as connection:
            connection.execute("DELETE FROM field_of_a_sequence")
        waiting = _add_row(scene, 11, track=True, arrived=None)

        scene.write(scene.coordinator)

        assert _row_of_last_message(scene) == str(waiting)


def test_a_message_meets_the_row_of_the_whole_sequence_before_any_row_of_an_animal(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)
        _add_row(scene, 13, track=False)

        scene.write(scene.coordinator)

        assert _row_of_last_message(scene) == str(uuid.UUID(int=13))


def test_a_reply_meets_the_row_of_the_message_it_answers_whichever_row_sorts_first(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)
        answered = scene.write(scene.coordinator)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE message SET field_of_a_sequence = ? WHERE id = ?",
                (str(uuid.UUID(int=12)), str(answered)),
            )

        scene.write(scene.expert, scene.draft(reply_to=answered))

        assert _row_of_last_message(scene) == str(uuid.UUID(int=12))


@pytest.mark.parametrize("elsewhere", ["field", "sequence"])
def test_a_reply_that_names_another_field_or_sequence_than_the_message_it_answers_is_refused(
    tmp_path: Path, elsewhere: str
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        answered = scene.write(scene.coordinator)
        other_field = ObservationFieldId(uuid.uuid4())
        other_sequence = SequenceId(uuid.uuid4())
        world.give_field(other_field, FieldReaders.EVERY_MEMBER)
        world.give_field_of_a_sequence(scene.sequence, other_field)
        # The second sequence holds the answered message's own observation field, so only the
        # sequence tells the reply apart from its message.
        world.give_field_of_a_sequence(other_sequence, scene.field)
        named = {"field": other_field} if elsewhere == "field" else {"sequence": other_sequence}
        before = _records(scene)
        elsewhere_draft = scene.draft(reply_to=answered).model_copy(update=named)

        with pytest.raises(InvalidInputError, match="takes the field of message"):
            world.service.write_message(scene.expert, elsewhere_draft)

        assert _records(scene) == before


@pytest.mark.parametrize("missing", ["addressee", "reply", "field"])
def test_a_message_that_names_what_does_not_exist_is_refused_and_writes_nothing(
    tmp_path: Path, missing: str
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        draft = scene.draft()
        changes: dict[str, dict[str, uuid.UUID]] = {
            "addressee": {"addressed_to": PersonId(uuid.uuid4())},
            "reply": {"reply_to": MessageId(uuid.uuid4())},
            "field": {"field": ObservationFieldId(uuid.uuid4())},
        }
        named = changes[missing]

        with pytest.raises(UnknownIdentifierError):
            world.service.write_message(scene.coordinator, draft.model_copy(update=named))

        assert _records(scene) == 0


def test_a_message_that_cites_a_medium_the_sequence_does_not_hold_is_refused(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        foreign = MediaReference(medium=MediaId(uuid.uuid4()), instant=None)
        draft = scene.draft().model_copy(update={"reference": foreign})

        with pytest.raises(InvalidInputError, match="is no medium of sequence"):
            world.service.write_message(scene.coordinator, draft)

        assert _records(scene) == 0


def test_the_person_named_is_checked_before_the_text(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        draft = scene.draft("write to ana@example.org", addressed_to=scene.annotator)

        with pytest.raises(AddresseeCannotRead):
            world.service.write_message(scene.coordinator, draft)


def test_a_text_with_private_data_is_refused_and_writes_nothing(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)

        with pytest.raises(MessageCarriesPrivateData):
            world.service.write_message(scene.coordinator, scene.draft("call 0991234567"))

        assert _records(scene) == 0


# The role in which one writes ------------------------------------------------------------------


def test_a_message_keeps_the_role_of_its_author_and_not_the_one_of_the_person_it_names(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)

        scene.write(scene.coordinator, scene.draft(addressed_to=scene.expert))

        assert world.rows("SELECT author_role FROM message") == [("coordinator",)]


def test_a_coordinator_who_answered_the_field_as_an_expert_writes_as_an_expert(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        both = scene.scene.person("both", Role.COORDINATOR, Role.EXPERT)
        scene.scene.seed_answer(both, scene.sequence, scene.field)

        scene.write(both)

        assert world.rows("SELECT author_role FROM message") == [("expert",)]


def test_an_expert_who_answered_another_animal_s_row_writes_as_an_expert(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)
        both = scene.scene.person("both", Role.COORDINATOR, Role.EXPERT)
        _answer_on(scene, both, _row_12())

        written = scene.write(both)

        assert _row_of(scene, written) == str(uuid.UUID(int=11))
        assert world.rows("SELECT author_role FROM message") == [("expert",)]


def test_a_reply_counts_the_answers_of_every_row_of_the_field_for_the_role_it_is_written_in(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)
        both = scene.scene.person("both", Role.COORDINATOR, Role.EXPERT)
        answered = scene.write(scene.coordinator)  # It meets row 11.
        _answer_on(scene, both, _row_12())

        written = scene.write(both, scene.draft(reply_to=answered))

        assert world.rows("SELECT author_role FROM message WHERE id = ?", str(written)) == [
            ("expert",)
        ]


# Each animal's row reaches Final on its own, and a message about the field meets row 11. The rows
# that she flagged decide, since she may still answer a flagged animal whose row is Open while
# another animal's row is Final (UC-45 V3, D-717).
_FLAGGED_ROW_STILL_OPEN = [
    pytest.param((12,), (11,), id="flagged-open-row-beside-a-final-row"),
    pytest.param((11, 12), (11,), id="two-flagged-rows-one-of-them-open"),
]
_EVERY_FLAGGED_ROW_FINAL = [
    pytest.param((12,), (12,), id="flagged-final-row-beside-an-open-row"),
    pytest.param((11, 12), (11, 12), id="two-flagged-rows-both-final"),
]


def _flag_rows(scene: ConversationScene, flagged: tuple[int, ...], final: tuple[int, ...]) -> None:
    """Let her answer both animals and flag some, a coordinator write and some rows turn Final."""
    _only_animals(scene)
    for row in (11, 12):
        where = FieldOfASequenceId(uuid.UUID(int=row))
        if row in flagged:
            scene.flag(row=where)
        else:
            _answer_on(scene, scene.annotator, where)
    scene.write(scene.coordinator)
    _make_final(scene, *final)


@pytest.mark.parametrize(("flagged", "final"), _FLAGGED_ROW_STILL_OPEN)
def test_a_message_to_an_annotator_is_refused_while_a_row_she_flagged_is_not_final(
    tmp_path: Path, flagged: tuple[int, ...], final: tuple[int, ...]
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _flag_rows(scene, flagged, final)
        messages = world.rows("SELECT id FROM message")
        before = _records(scene)

        with pytest.raises(AddresseeCannotRead):
            world.service.write_message(
                scene.coordinator, scene.draft(addressed_to=scene.annotator)
            )

        assert world.rows("SELECT id FROM message") == messages
        assert _records(scene) == before


@pytest.mark.parametrize(("flagged", "final"), _EVERY_FLAGGED_ROW_FINAL)
def test_a_message_to_an_annotator_is_written_once_every_row_she_flagged_is_final(
    tmp_path: Path, flagged: tuple[int, ...], final: tuple[int, ...]
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _flag_rows(scene, flagged, final)

        written = scene.write(scene.coordinator, scene.draft(addressed_to=scene.annotator))

        assert _row_of(scene, written) == str(uuid.UUID(int=11))


@pytest.mark.parametrize(
    ("flagged", "final", "opens"),
    [
        pytest.param((12,), (11,), 0, id="flagged-open-row-beside-a-final-row"),
        pytest.param((11, 12), (11,), 0, id="two-flagged-rows-one-of-them-open"),
        pytest.param((12,), (12,), 1, id="flagged-final-row-beside-an-open-row"),
        pytest.param((11, 12), (11, 12), 2, id="two-flagged-rows-both-final"),
    ],
)
def test_her_reply_opens_only_once_every_row_she_flagged_is_final(
    tmp_path: Path, flagged: tuple[int, ...], final: tuple[int, ...], opens: int
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _flag_rows(scene, flagged, final)
        before = _records(scene)

        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == before + opens


def test_a_flagged_answer_that_a_coordinator_discarded_holds_back_neither_reading_nor_opening(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)
        discarded = scene.flag(row=FieldOfASequenceId(uuid.UUID(int=11)))
        scene.flag(row=_row_12())
        scene.write(scene.coordinator)
        _make_final(scene, 12)
        scene.scene.seed_discard(discarded)
        before = _records(scene)

        written = scene.write(scene.coordinator, scene.draft(addressed_to=scene.annotator))
        world.service.open_reply(scene.annotator, scene.sequence)

        assert _row_of(scene, written) == str(uuid.UUID(int=11))
        # The coordinator's message, and the annotator's answer on row 12 opened.
        assert _records(scene) == before + 2


@pytest.mark.parametrize("open_flag", ["another field", "another sequence", "another person"])
def test_a_flag_on_an_open_row_of_another_field_sequence_or_person_holds_back_no_reply(
    tmp_path: Path, open_flag: str
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)
        scene.flag(row=_row_12())
        scene.write(scene.coordinator)
        _make_final(scene, 12)
        other_field = ObservationFieldId(uuid.uuid4())
        other_sequence = SequenceId(uuid.uuid4())
        world.give_field(other_field, FieldReaders.EVERY_MEMBER)
        world.give_field_of_a_sequence(scene.sequence, other_field)
        world.give_field_of_a_sequence(other_sequence, scene.field)
        if open_flag == "another field":
            scene.flag(field=other_field)
        elif open_flag == "another sequence":
            answer = scene.scene.seed_answer(
                scene.annotator, other_sequence, scene.field, assignment=AssignmentId(uuid.uuid4())
            )
            with world.own.transaction() as connection:
                connection.execute("UPDATE answer SET flagged = 1 WHERE id = ?", (answer,))
        else:
            second = scene.scene.person("second annotator", Role.ANNOTATOR)
            scene.flag(second, row=FieldOfASequenceId(uuid.UUID(int=11)))
        before = _records(scene)

        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == before + 1


@pytest.mark.parametrize("lies_on", ["another field", "another sequence"])
def test_a_final_flag_on_another_field_or_sequence_lets_her_read_nothing_of_this_field(
    tmp_path: Path, lies_on: str
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        other_field = ObservationFieldId(uuid.uuid4())
        other_sequence = SequenceId(uuid.uuid4())
        world.give_field(other_field, FieldReaders.EVERY_MEMBER)
        world.give_field_of_a_sequence(scene.sequence, other_field)
        world.give_field_of_a_sequence(other_sequence, scene.field)
        if lies_on == "another field":
            scene.flag(field=other_field)
        else:
            answer = scene.scene.seed_answer(scene.annotator, other_sequence, scene.field)
            with world.own.transaction() as connection:
                connection.execute("UPDATE answer SET flagged = 1 WHERE id = ?", (answer,))
        _everything_final(scene)
        messages = world.rows("SELECT id FROM message")

        with pytest.raises(AddresseeCannotRead):
            world.service.write_message(
                scene.coordinator, scene.draft(addressed_to=scene.annotator)
            )

        assert world.rows("SELECT id FROM message") == messages
        assert _records(scene) == 0


def test_a_specialist_who_holds_another_animal_s_row_reads_a_message_addressed_to_her(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)
        specialist = scene.scene.person("specialist", Role.SPECIALIST)
        _escalate_on(scene, specialist, _row_12())

        written = scene.write(scene.coordinator, scene.draft(addressed_to=specialist))

        assert _row_of(scene, written) == str(uuid.UUID(int=11))


def test_a_person_who_holds_no_role_that_writes_in_a_conversation_writes_nothing(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)

        with pytest.raises(InvalidInputError, match="no role that writes"):
            world.service.write_message(scene.annotator, scene.draft())

        assert _records(scene) == 0


# The erasure of a text -------------------------------------------------------------------------


def test_an_erasure_drops_the_text_from_the_store_and_tells_the_backups_once(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        message = scene.write(scene.expert)

        world.service.erase_message_text(scene.coordinator, message, "a phone number")

        assert world.store.dropped == [message]
        assert world.backups.noted == [message]


@pytest.mark.parametrize("counted", [True, False], ids=["counted", "refused"])
def test_an_erasure_says_whether_the_arrival_check_let_its_message_count(
    tmp_path: Path, *, counted: bool
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        message = scene.write(scene.expert)
        with world.own.transaction() as connection:
            connection.execute("UPDATE message SET counted = ?", (int(counted),))

        world.service.erase_message_text(scene.coordinator, message, "a phone number")

        ((erasure,),) = [act for act in world.outbox.appended if act[0].type == "MessageErasure"]
        place = erasure.body["place"]
        assert isinstance(place, dict)
        assert place["counted"] is counted


def test_a_text_erased_twice_is_refused_and_the_second_call_writes_and_tells_nothing(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        message = scene.write(scene.expert)
        world.service.erase_message_text(scene.coordinator, message, "a phone number")
        before = _records(scene)

        with pytest.raises(InvalidInputError, match="already erased"):
            world.service.erase_message_text(scene.coordinator, message, "once more")

        assert _records(scene) == before
        assert (world.store.dropped, world.backups.noted) == ([message], [message])


def test_an_erasure_with_a_blank_reason_is_refused_and_writes_and_tells_nothing(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        message = scene.write(scene.expert)
        before = _records(scene)

        with pytest.raises(InvalidInputError, match="gives no reason"):
            world.service.erase_message_text(scene.coordinator, message, "  ")

        assert _records(scene) == before
        assert (world.store.dropped, world.backups.noted) == ([], [])


def test_the_erasure_of_a_message_the_file_lacks_is_refused(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)

        with pytest.raises(UnknownIdentifierError):
            world.service.erase_message_text(
                scene.coordinator, MessageId(uuid.uuid4()), "a phone number"
            )


@pytest.mark.parametrize("missing", ["store", "backups"])
def test_a_core_that_lacks_a_part_of_the_erasure_refuses_before_it_writes_a_record(
    tmp_path: Path, missing: str
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        message = scene.write(scene.expert)
        before = _records(scene)
        parts = {"store": world.store, "backups": world.backups, missing: None}
        service = Annotation(
            world.own,
            outbox=world.outbox,
            clock=world.clock,
            key=world.key,
            reads=world.reads,
            heartbeats=world.heartbeats,
            work=world.work,
            people=world.people,
            media=world.media,
            **parts,  # type: ignore[arg-type]  # Each part is a fake of its port or None.
        )

        with pytest.raises(NotImplementedError, match=missing):
            service.erase_message_text(scene.coordinator, message, "a phone number")

        assert _records(scene) == before


# The choice to read a field early --------------------------------------------------------------


def test_a_coordinator_shows_the_row_that_the_messages_of_the_field_meet(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _only_animals(scene)
        scene.write(scene.expert)

        world.service.open_field_messages(scene.coordinator, scene.sequence, scene.field)

        # The act shows the messages of one field only, so it closes none of her answers (D-1018).
        assert world.rows("SELECT field_of_a_sequence, closes_answers FROM shown_field") == [
            (_row_of_last_message(scene), 0)
        ]


def test_a_field_shown_twice_by_one_coordinator_is_refused_and_the_second_call_writes_nothing(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        world.service.open_field_messages(scene.coordinator, scene.sequence, scene.field)
        before = _records(scene)

        with pytest.raises(InvalidInputError, match="already shown"):
            world.service.open_field_messages(scene.coordinator, scene.sequence, scene.field)

        assert _records(scene) == before


def test_a_field_that_the_sequence_lacks_is_not_shown(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)

        with pytest.raises(UnknownIdentifierError):
            world.service.open_field_messages(
                scene.coordinator, scene.sequence, ObservationFieldId(uuid.uuid4())
            )


# The opening of a reply ------------------------------------------------------------------------


def _ready(scene: ConversationScene) -> str:
    """Let the annotator flag the field, a coordinator reply and the field become Final."""
    answer = scene.flag()
    scene.write(scene.coordinator)
    scene.become_final()
    return answer


def test_a_flagged_field_that_became_final_without_a_reply_leaves_her_answers_open(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        scene.flag()
        scene.become_final()

        world.service.open_reply(scene.annotator, scene.sequence)

        assert not world.outbox.appended  # Not even an empty act.


@pytest.mark.parametrize("about", ["another field", "another sequence"])
def test_a_message_about_another_field_or_sequence_is_no_reply_to_her_doubt(
    tmp_path: Path, about: str
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        scene.flag()
        other_field = ObservationFieldId(uuid.uuid4())
        other_sequence = SequenceId(uuid.uuid4())
        world.give_field(other_field, FieldReaders.EVERY_MEMBER)
        world.give_field_of_a_sequence(scene.sequence, other_field)
        world.give_field_of_a_sequence(other_sequence, scene.field)
        named = {"field": other_field} if about == "another field" else {"sequence": other_sequence}
        scene.write(scene.coordinator, scene.draft().model_copy(update=named))
        scene.become_final()
        before = _records(scene)

        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == before


def test_a_reply_that_the_arrival_check_refused_is_no_reply_to_her_doubt(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        scene.flag()
        scene.write(scene.coordinator)
        with world.own.transaction() as connection:
            connection.execute("UPDATE message SET counted = 0 WHERE flagged_answer IS NULL")
        scene.become_final()
        before = _records(scene)

        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == before


def test_a_message_that_explains_an_escalation_is_no_reply_to_her_doubt(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        scene.flag()
        scene.write(scene.expert)
        with world.own.transaction() as connection:
            connection.execute("UPDATE message SET escalation = ?", (str(uuid.uuid4()),))
        scene.become_final()

        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == 1  # The expert's message alone.


def test_a_field_that_is_not_final_has_no_reply_to_open(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        scene.flag()
        scene.write(scene.coordinator)

        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == 1  # The coordinator's message alone.


def test_an_answer_of_hers_that_flags_nothing_has_no_reply_to_open(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        scene.scene.seed_answer(
            scene.annotator,
            scene.sequence,
            scene.field,
            assignment=AssignmentId(uuid.uuid4()),
            identifier=new_record_id(world.clock.now()),
        )
        scene.write(scene.coordinator)
        scene.become_final()

        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == 1  # The coordinator's message alone.


def test_only_the_reply_to_her_own_flag_is_opened(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        other = scene.scene.person("another annotator", Role.ANNOTATOR)
        scene.flag(other)
        scene.write(scene.coordinator)
        scene.become_final()

        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == 1  # The coordinator's message alone.


@pytest.mark.parametrize("change", ["superseded", "discarded"])
def test_an_answer_that_no_longer_stands_has_no_reply_to_open(tmp_path: Path, change: str) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        answer = _ready(scene)
        if change == "superseded":
            with world.own.transaction() as connection:
                connection.execute("UPDATE answer SET state = 'Superseded' WHERE id = ?", (answer,))
        else:
            scene.scene.seed_discard(answer)
        before = _records(scene)

        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == before


def test_each_flagged_answer_of_hers_gets_one_version_with_one_moment(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        second = ObservationFieldId(uuid.uuid4())
        world.give_field(second, FieldReaders.EVERY_MEMBER)
        world.give_field_of_a_sequence(scene.sequence, second)
        scene.flag()
        scene.flag(field=second)
        scene.write(scene.coordinator)
        scene.write(scene.coordinator, scene.draft().model_copy(update={"field": second}))
        with world.own.transaction() as connection:
            connection.execute("UPDATE field_of_a_sequence SET state = 'Final'")
        before = _records(scene)

        world.service.open_reply(scene.annotator, scene.sequence)

        versions = [r for act in world.outbox.appended for r in act][before:]
        assert [record.type for record in versions] == ["Answer", "Answer"]
        assert len({record.body["reply_opened_at"] for record in versions}) == 1
        assert {str(record.superseded_record) for record in versions} == {
            str(row[0]) for row in world.rows("SELECT id FROM answer WHERE flagged = 1")
        }


@pytest.mark.parametrize("earlier", ["first", "second"])
def test_the_versions_of_one_act_follow_the_order_in_which_she_wrote_the_answers(
    tmp_path: Path, earlier: str
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        second = ObservationFieldId(uuid.uuid4())
        world.give_field(second, FieldReaders.EVERY_MEMBER)
        world.give_field_of_a_sequence(scene.sequence, second)
        answers = {"first": scene.flag(), "second": scene.flag(field=second)}
        with world.own.transaction() as connection:
            # Either answer may be the earlier one, so one of the two runs puts the time against
            # the order of the identifiers, which are not a sign of when she wrote.
            connection.execute(
                "UPDATE observation SET classification_timestamp = ? WHERE id = ?",
                ("2030-01-07T08:00:00.000000+00:00", answers[earlier]),
            )
            connection.execute("UPDATE field_of_a_sequence SET state = 'Final'")
        scene.write(scene.coordinator)
        scene.write(scene.coordinator, scene.draft().model_copy(update={"field": second}))
        before = _records(scene)

        world.service.open_reply(scene.annotator, scene.sequence)

        versions = [r for act in world.outbox.appended for r in act][before:]
        later = "second" if earlier == "first" else "first"
        assert [str(record.superseded_record) for record in versions] == [
            answers[earlier],
            answers[later],
        ]


def test_a_reply_that_she_opened_is_not_opened_again(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = ConversationScene.open(world)
        _ready(scene)
        world.service.open_reply(scene.annotator, scene.sequence)
        before = _records(scene)

        world.clock.advance(dt.timedelta(hours=1))
        world.service.open_reply(scene.annotator, scene.sequence)

        assert _records(scene) == before
