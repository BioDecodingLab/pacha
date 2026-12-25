"""A conversation's records over the real SQLite file, the record file and a replay (UC-45).

Each test writes its records through the real outbox and lands them through the bus, so the rows
come from the subscriber, as on a computer that receives the record files (D-1056, D-370).
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.annotation.answer_records import AnswerHandler, MessageHandler
from pacha.shared_kernel.dtos import MessageDraft
from pacha.shared_kernel.enumerations import AssignmentState, NotCountedReason, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    MessageId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.answers import AnswerScene, given_value
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test
from tests.support.seeded_escalations import seed_escalation
from tests.support.take import Scene

_REASON = "a landowner's phone number"
_CLOSED = "given after her answers closed"
_ROW_QUERIES = (
    "SELECT * FROM message ORDER BY 1",
    "SELECT * FROM message_erasure ORDER BY 1",
    "SELECT * FROM shown_field ORDER BY 1",
    "SELECT * FROM answer_reply_opening ORDER BY 1",
    "SELECT * FROM answer ORDER BY 1",
)


@dataclass
class _Talk:
    """An annotator's flagged answer on the list field, with a coordinator and an expert."""

    answers: AnswerScene
    coordinator: PersonId
    expert: PersonId

    @classmethod
    def begin(cls, world: PartitionWorld, *, sequences: int = 1) -> Self:
        """Take a batch, let the annotator flag the list field, and add the two people."""
        answers = AnswerScene.take(world, sequences=sequences)
        answers.record(answers.answer(answers.flag("two or three?")))
        people = Scene(world)
        return cls(
            answers,
            people.person("coordinator", Role.COORDINATOR),
            people.person("expert", Role.EXPERT),
        )

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.answers.world

    def records(self) -> list[Record]:
        """Give every record that this computer's commands wrote, in order."""
        return [record for act in self.world.outbox.appended for record in act]

    def write(self, author: PersonId) -> Record:
        """Let a person write about the list field, and give the message's record."""
        draft = MessageDraft(
            sequence=self.answers.sequence,
            field=self.answers.listed,
            text="I see two guans in photo 2",
            addressed_to=None,
            reply_to=None,
            reference=None,
        )
        self.world.service.write_message(author, draft)
        return self.records()[-1]

    def erase(self, message: Record) -> Record:
        """Let the coordinator erase a message's text, and give the erasure's record."""
        self.world.service.erase_message_text(
            self.coordinator, MessageId(message.identifier), _REASON
        )
        return self.records()[-1]

    def show(self, coordinator: PersonId) -> Record:
        """Let a coordinator show the list field early, and give the record."""
        self.world.service.open_field_messages(
            coordinator, self.answers.sequence, self.answers.listed
        )
        return self.records()[-1]

    def open_reply(self) -> list[Record]:
        """Let the annotator open the reply, and give the records of the act."""
        before = len(self.records())
        self.world.service.open_reply(self.answers.holder, self.answers.sequence)
        return self.records()[before:]

    def answer_again(self, on: SequenceId | None = None) -> Record:
        """Let the annotator answer a sequence again, and give the new answer's record."""
        before = len(self.records())
        if on is None:
            self.answers.record(self.answers.answer())
        else:
            track = self.answers.add_track(on)
            chosen = (
                self.answers.chose(self.answers.values[0]),
                given_value(self.answers.number, "1"),
            )
            self.answers.record(
                self.answers.answer_tracks({track: chosen}, sequence=on), sequence=on
            )
        listed = str(self.answers.listed)
        [fresh] = [
            record
            for record in self.records()[before:]
            if record.type == "Answer" and record.body["field"] == listed
        ]
        return fresh

    def make_final(self) -> None:
        """Set the list field's row Final, as the consensus rule would."""
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE sequence = ? AND field = ?",
                (str(self.answers.sequence), str(self.answers.listed)),
            )

    def rows(self, statement: str, *parameters: str) -> list[tuple[object, ...]]:
        """Read rows of the module's file."""
        return self.world.rows(statement, *parameters)

    def fields_shown_by(self) -> list[object]:
        """Read the list of coordinators who showed the list field."""
        found = self.world.rows(
            "SELECT shown_by FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(self.answers.sequence),
            str(self.answers.listed),
        )
        return [row[0] for row in found]


def _verdict_of(talk: _Talk, answer: Record) -> tuple[object, ...]:
    [row] = talk.rows(
        "SELECT counted, not_counted_reason FROM answer WHERE id = ?", str(answer.identifier)
    )
    return row


def _by(record: Record, person: PersonId) -> Record:
    """Copy a record as if another person had written and signed it, body and signature alike."""
    body = {**record.body, "classified_by": str(person)}
    return record.model_copy(update={"author": person, "body": body})


def _through_his_own_work(talk: _Talk, record: Record) -> Record:
    """Copy the annotator's answer as the expert's, given through an escalation that he holds."""
    row = FieldOfASequenceId(uuid.UUID(str(record.body["field_of_a_sequence"])))
    escalation = seed_escalation(
        talk.world.own, holder=talk.expert, sender=talk.coordinator, field=row
    )
    his = _by(record, talk.expert)
    return his.model_copy(update={"body": {**his.body, "assignment": escalation}})


def _elsewhere(
    folder: Path, *arrivals: Record, verdict: Verdict = Verdict.COUNTS
) -> list[list[tuple[object, ...]]]:
    """Land the records, in this order, on a computer that holds none of them, and read the rows."""
    with PartitionWorld.open(folder) as other:
        other.arrive(*arrivals, verdict=verdict)
        return [
            other.rows("SELECT * FROM message ORDER BY 1"),
            other.rows("SELECT * FROM message_erasure ORDER BY 1"),
        ]


def _forged(record: Record, signer: PersonId, **body: object) -> Record:
    """Copy a record as if another person had signed it, with a body that changes some keys."""
    return record.model_copy(
        update={
            "identifier": new_record_id(record.time),
            "author": signer,
            "body": {**record.body, **body},
        }
    )


def test_the_conversation_leaves_in_a_signed_file_that_the_rust_check_accepts(
    tmp_path: Path,
) -> None:
    """Every record of the four acts reaches the record file whole, and the file passes."""
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        talk = _Talk.begin(world)
        talk.show(talk.coordinator)
        talk.erase(talk.write(talk.expert))
        talk.make_final()
        talk.open_reply()

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    kinds = [record.type for record in checked.waiting]
    assert kinds.count("ShownField") == 1
    assert kinds.count("MessageErasure") == 1
    assert kinds.count("Message") == 2  # The annotator's doubt and the expert's message.
    versions = [r for r in checked.waiting if r.type == "Answer" and r.superseded_record]
    assert len(versions) == 1


def test_a_replay_of_the_arrived_records_rebuilds_the_same_file(tmp_path: Path) -> None:
    """The rows that the author's computer derived equal a replay in arrival order."""
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.show(talk.coordinator)
        talk.erase(talk.write(talk.expert))
        records = talk.records()
        world.arrive(*records)
        live = database_digest(world.own.connection)

        replayed = replayed_digest(tmp_path / "replay", records, live=world)

    assert replayed == live


def test_a_second_handing_of_every_record_leaves_the_same_rows(tmp_path: Path) -> None:
    """Handing the arrived records again changes no row of the conversation (C52 of D-1079)."""
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.show(talk.coordinator)
        talk.erase(talk.write(talk.expert))
        world.arrive(*talk.records())
        talk.make_final()
        world.arrive(*talk.open_reply())
        before = [world.rows(each) for each in _ROW_QUERIES]

        world.arrive(*talk.records())

        after = [world.rows(each) for each in _ROW_QUERIES]
    assert after == before
    assert len(before[1]) == 1  # One erasure.
    assert len(before[3]) == 1  # One opening.


# The erasure of a text -------------------------------------------------------------------------


def test_an_erasure_takes_the_text_and_keeps_the_mark_s_author_role_and_field(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        message = talk.write(talk.expert)
        other = talk.write(talk.coordinator)

        erasure = talk.erase(message)

        [(text, erased, role, author)] = talk.rows(
            "SELECT text, erased, author_role, author FROM message WHERE id = ?",
            str(message.identifier),
        )
        [(untouched, still)] = talk.rows(
            "SELECT text, erased FROM message WHERE id = ?", str(other.identifier)
        )
        [(row_message, by, reason)] = talk.rows(
            "SELECT message, erased_by, reason FROM message_erasure"
        )
    assert (text, erased, role, author) == (None, 1, "expert", str(talk.expert))
    assert (untouched, still) == ("I see two guans in photo 2", 0)
    assert (row_message, by, reason) == (str(message.identifier), str(talk.coordinator), _REASON)
    assert erasure.type == "MessageErasure"


def test_a_message_and_its_erasure_give_the_same_rows_whichever_reaches_a_computer_first(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        message = talk.write(talk.expert)
        erasure = talk.erase(message)

        in_order = _elsewhere(tmp_path / "in-order", message, erasure)
        reversed_ = _elsewhere(tmp_path / "reversed", erasure, message)

    assert reversed_ == in_order
    assert in_order[0][0][1] is None  # The text is gone, in either order.


def test_an_erasure_that_the_arrival_check_refuses_leaves_the_text_where_it_was(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        message = talk.write(talk.expert)
        erasure = talk.erase(message)

        with PartitionWorld.open(tmp_path / "elsewhere") as other:
            other.arrive(message)
            other.arrive(erasure, verdict=Verdict.NOT_COUNTED)
            [(text,)] = other.rows("SELECT text FROM message")
            erasures = other.rows("SELECT id FROM message_erasure")

    assert (text, erasures) == ("I see two guans in photo 2", [])


def test_an_erasure_that_names_another_person_than_its_signer_changes_nothing(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        erased, kept = talk.write(talk.expert), talk.write(talk.expert)
        genuine = talk.erase(erased)
        forged = _forged(genuine, talk.expert, message=str(kept.identifier))

        world.arrive(forged)

        [(text,)] = talk.rows("SELECT text FROM message WHERE id = ?", str(kept.identifier))
        assert text == "I see two guans in photo 2"
        assert len(talk.rows("SELECT id FROM message_erasure")) == 1


# The verdict of a message's arrival ------------------------------------------------------------


def _counted(talk: _Talk, message: Record) -> list[tuple[object, ...]]:
    return talk.rows("SELECT counted FROM message WHERE id = ?", str(message.identifier))


def test_a_message_that_the_arrival_check_refuses_is_marked_and_one_that_counts_is_not(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        kept, refused = talk.write(talk.coordinator), talk.write(talk.expert)

        with PartitionWorld.open(tmp_path / "elsewhere") as other:
            other.arrive(kept)
            other.arrive(refused, verdict=Verdict.NOT_COUNTED)
            marks = {str(row[0]): row[1] for row in other.rows("SELECT id, counted FROM message")}

    assert marks == {str(kept.identifier): 1, str(refused.identifier): 0}


def test_a_message_counts_while_it_waits_and_a_refusal_is_not_taken_back(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        message = talk.write(talk.expert)
        assert _counted(talk, message) == [(1,)]  # It shows at once on its author's computer.

        world.arrive(message, verdict=Verdict.NOT_COUNTED)
        with world.own.transaction():
            MessageHandler(world.own).handle(message, None)  # The waiting copy, handed again.

        assert _counted(talk, message) == [(0,)]


# The choice to read a field early --------------------------------------------------------------


def test_the_record_of_the_choice_reaches_the_field_s_list(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)

        talk.show(talk.coordinator)

        assert talk.fields_shown_by() == [f'["{talk.coordinator}"]']


# The opening of a reply ------------------------------------------------------------------------


def test_an_answer_that_arrives_after_the_opening_does_not_count(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        opening = talk.open_reply()
        later = talk.answer_again()

        world.arrive(*opening)
        world.arrive(later)

        assert _verdict_of(talk, later) == (0, _CLOSED)
        [(opened,)] = talk.rows("SELECT reply_opened_at FROM answer WHERE flagged = 1")
        assert opened is not None


def test_an_answer_that_arrived_before_the_opening_still_counts(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        opening = talk.open_reply()
        earlier = talk.answer_again()

        world.arrive(earlier)
        world.arrive(*opening)

        assert _verdict_of(talk, earlier) == (1, None)


def test_an_opening_that_still_waits_closes_no_answer(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        talk.open_reply()
        later = talk.answer_again()

        world.arrive(later)  # The opening's record never arrives.

        assert _verdict_of(talk, later) == (1, None)


def test_an_opening_that_the_arrival_check_refuses_closes_no_answer(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        opening = talk.open_reply()
        later = talk.answer_again()

        world.arrive(*opening, verdict=Verdict.NOT_COUNTED)
        world.arrive(later)

        assert _verdict_of(talk, later) == (1, None)
        assert talk.rows("SELECT reply_opened_at FROM answer WHERE flagged = 1") == [(None,)]


def test_an_opening_that_was_refused_stays_refused_when_its_waiting_copy_is_handed_again(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        [opening] = talk.open_reply()
        world.arrive(opening, verdict=Verdict.NOT_COUNTED)

        with world.own.transaction():
            AnswerHandler(world.own).handle(opening, None)

        assert talk.rows("SELECT reply_opened_at FROM answer WHERE flagged = 1") == [(None,)]


def test_the_earliest_opening_that_counts_gives_the_moment(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        [opening] = talk.open_reply()
        later = world.clock.now() + dt.timedelta(hours=1)
        again = _forged(
            opening, talk.answers.holder, reply_opened_at=later.isoformat(timespec="microseconds")
        )

        world.arrive(opening, again)

        [(moment,)] = talk.rows("SELECT reply_opened_at FROM answer WHERE flagged = 1")
        assert moment == to_column(world.clock.now())
        assert len(talk.rows("SELECT id FROM answer_reply_opening")) == 2


def test_an_opening_that_another_person_wrote_opens_nothing_of_hers(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        [opening] = talk.open_reply()
        # The expert signs a version of the annotator's answer that names the expert as its author.
        forged = _forged(opening, talk.expert, classified_by=str(talk.expert))
        world.arrive(
            opening, verdict=Verdict.NOT_COUNTED
        )  # Hers is out, so only his version stands.

        world.arrive(forged)

        assert talk.rows("SELECT reply_opened_at FROM answer WHERE flagged = 1") == [(None,)]


def test_an_opening_signed_by_the_expert_for_an_annotator_s_answer_opens_nothing_for_the_expert(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        [opening] = talk.open_reply()
        # The expert signs a version that still names the annotator as the one who classified.
        forged = _forged(opening, talk.expert)
        later = _through_his_own_work(talk, talk.answer_again())

        world.arrive(forged)
        world.arrive(later)

        openings = {row[0] for row in talk.rows("SELECT author FROM answer_reply_opening")}
        assert openings == {str(talk.answers.holder)}  # Only her own opening is there.
        assert _verdict_of(talk, later) == (1, None)


def test_an_answer_of_hers_on_another_sequence_still_counts_after_the_opening(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world, sequences=2)
        elsewhere = talk.answers.offer.sequences[1]
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        opening = talk.open_reply()
        later = talk.answer_again(elsewhere)

        world.arrive(*opening)
        world.arrive(later)

        assert _verdict_of(talk, later) == (1, None)


def test_an_answer_that_arrives_after_the_opening_on_a_closed_assignment_keeps_that_reason(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        opening = talk.open_reply()
        later = talk.answer_again()
        world.arrive(*opening)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = ? WHERE id = ?",
                (AssignmentState.REASSIGNED.value, str(talk.answers.assignment)),
            )

        world.arrive(later)

        assert _verdict_of(talk, later) == (0, NotCountedReason.ASSIGNMENT_CLOSED.value)


def test_an_answer_of_another_person_on_the_sequence_still_counts_after_the_opening(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        opening = talk.open_reply()
        later = _through_his_own_work(talk, talk.answer_again())

        world.arrive(*opening)
        world.arrive(later)

        assert _verdict_of(talk, later) == (1, None)


# The lock that an opening gives ----------------------------------------------------------------


def _lock_of(talk: _Talk, answer: object) -> object:
    [(locked,)] = talk.rows("SELECT locked FROM answer WHERE id = ?", str(answer))
    return locked


def _flagged_answer(talk: _Talk) -> str:
    [(identifier,)] = talk.rows("SELECT id FROM answer WHERE flagged = 1")
    return str(identifier)


def test_the_opening_locks_her_answers_on_that_sequence_and_no_other_answer(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world, sequences=2)
        here = talk.answer_again()
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()

        talk.open_reply()

        # The answer on another sequence and the expert's answer come after the opening.
        there = talk.answer_again(talk.answers.offer.sequences[1])
        his = _forged(here, talk.expert, classified_by=str(talk.expert))
        world.arrive(his)
        flagged = _flagged_answer(talk)
        assert [_lock_of(talk, each) for each in (flagged, here.identifier)] == [1, 1]
        assert [_lock_of(talk, each) for each in (there.identifier, his.identifier)] == [0, 0]


def test_an_answer_of_hers_that_is_written_after_the_opening_is_locked(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        talk.open_reply()

        later = talk.answer_again()

        assert _lock_of(talk, later.identifier) == 1


def test_an_opening_that_the_arrival_check_refuses_takes_the_lock_back(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        opening = talk.open_reply()
        flagged = _flagged_answer(talk)
        assert _lock_of(talk, flagged) == 1  # It locks at once, while the record waits.

        world.arrive(*opening, verdict=Verdict.NOT_COUNTED)

        assert _lock_of(talk, flagged) == 0


def test_an_opening_that_comes_before_the_answer_it_opens_locks_her_answers_at_its_arrival(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        [version] = talk.open_reply()
        other = talk.answer_again()
        [first] = [each for each in talk.records() if str(each.identifier) == _flagged_answer(talk)]

    with PartitionWorld.open(tmp_path / "other") as elsewhere:
        elsewhere.arrive(other)
        elsewhere.arrive(version)
        assert elsewhere.rows("SELECT locked FROM answer") == [(0,)]  # No answer to open yet.

        elsewhere.arrive(first)

        assert elsewhere.rows("SELECT locked FROM answer") == [(1,), (1,)]
        assert elsewhere.rows("SELECT reply_opened_at FROM answer WHERE flagged = 1") != [(None,)]


def test_a_shown_sequence_that_arrives_refused_leaves_the_locks_that_the_opening_gave(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        talk = _Talk.begin(world)
        herself = talk.answers.holder
        world.people.give(herself, Role.ANNOTATOR, Role.COORDINATOR)
        talk.write(talk.coordinator)
        world.arrive(*talk.records())
        talk.make_final()
        world.arrive(*talk.open_reply())
        before = len(talk.records())
        world.service.open_sequence_answers(herself, talk.answers.sequence)
        shown = talk.records()[before:]

        world.arrive(*shown, verdict=Verdict.NOT_COUNTED)

        # Another computer receives the shown sequence already refused, so it never closes by it.
        with PartitionWorld.open(tmp_path / "other") as elsewhere:
            elsewhere.arrive(*talk.records()[:before])
            elsewhere.arrive(*shown, verdict=Verdict.NOT_COUNTED)
            there = elsewhere.rows("SELECT id, locked FROM answer ORDER BY id")
        here = talk.rows("SELECT id, locked FROM answer ORDER BY id")
    assert here == there
    assert {row[1] for row in here} == {1}
