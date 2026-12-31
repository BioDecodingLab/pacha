"""Threat RF-6: a record changes only the rows that its author may change (UC-10 E9, QA-5).

The arrival check counts a record by its type and by the act that its body shows. Some records pass
it although they reach into another person's work or give a value that a coordinator alone sets,
since only the module that keeps the rows can tell (CE-7, D-1114). Each test signs a record as a
changed copy of PACHA would, with its author's own key, lands it, and reads the rows of the module.
"""

import datetime as dt
import functools
import json
import uuid
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

import pytest
from pydantic import JsonValue

from pacha.annotation.species_settings import show_new_species_settings
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.field_register.station_protection import connection_of
from pacha.field_register.subscriber import FieldRegisterSubscriber
from pacha.field_register.survey_records import SurveyHandler
from pacha.field_register.tables import SurveyRow
from pacha.field_register.tables import open_own_file as open_register_file
from pacha.shared_kernel.bus import Arrival, RecordBus
from pacha.shared_kernel.dtos import NumberFieldLimits
from pacha.shared_kernel.enumerations import (
    BatchKind,
    NotCountedReason,
    ReviewReason,
    Role,
    ThreatCategory,
)
from pacha.shared_kernel.files import Module, OwnRows, database_digest, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    RecordId,
    RuleVersionNumber,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import copy_seeded_rows, replayed_digest
from tests.support.bus import History, Waiting, arrival, by_decision, stamp_at
from tests.support.consensus import FoundedBatch, Voter
from tests.support.coordinators import FakeCoordinators
from tests.support.field_register import RegisterWorld
from tests.support.fields import (
    COORDINATOR,
    EXPERT,
    VOLUNTEER,
    FieldScene,
    number_draft,
)
from tests.support.rule_contract import bare_parameters
from tests.support.seeded_escalations import seed_escalation
from tests.support.take import Offer, Scene
from tests.support.value_replacement_contract import ReplacementScene, species_draft, threaten


@dataclass
class _Work:
    """An annotation batch that an annotator holds, and a review batch that nobody took.

    Attributes:
        world: The wired module.
        batch: The annotation batch over one sequence.
        ana: The annotator who holds it, with her assignment.
        review: The review batch over the sequence's observation type.
    """

    world: PartitionWorld
    batch: FoundedBatch
    ana: Voter
    review: Offer

    def expert(self, *roles: Role) -> PersonId:
        """Make a person with the role of expert, or with the roles given."""
        return self.world.people.give(PersonId(uuid.uuid4()), *(roles or (Role.EXPERT,)))

    def take(self, person: PersonId, offer: Offer | None = None) -> Voter:
        """Land a person's own take of the review batch, or of another one."""
        take = Scene(self.world).foreign_take(person, offer or self.review)
        self.world.arrive(take)
        return Voter(person, AssignmentId(take.identifier))

    def answers(self, author: PersonId, assignment: object) -> list[Record]:
        """Make the act in which a person answers the sequence through an assignment."""
        # The act is made for another person, so it never waits here in the annotator's own name.
        with self.world.outbox.held() as act:
            self.batch.answer(self.ana, "Animal", "Camina")
        return [
            _signed(each, author, classified_by=str(author), assignment=str(assignment))
            if each.type == "Answer"
            else _signed(each, author)
            for each in list(act)  # pylint: disable=not-an-iterable  # held() yields a list.
        ]

    def lose(self, person: PersonId, role: Role) -> None:
        """Remove a role of a person before the next record arrives."""
        self.world.people.removals[person, role] = ArrivalKey(
            stamp_at(self.world.minutes), new_record_id(stamp_at(self.world.minutes))
        )

    def verdicts(self, act: Sequence[Record]) -> set[tuple[object, ...]]:
        """Read whether the answers of an act count, with the reason when they do not."""
        return {
            row
            for each in act
            if each.type == "Answer"
            for row in self.world.rows(
                "SELECT counted, not_counted_reason FROM answer WHERE id = ?", str(each.identifier)
            )
        }

    def leads(self) -> set[object]:
        """Read the lead that the answers give each field of the sequence."""
        return {lead for _, lead in self.batch.states()}

    def holders(self) -> set[object]:
        """Read who holds an assignment of either batch."""
        return {holder for (holder,) in self.world.rows("SELECT holder FROM assignment")}


def _text(instant: dt.datetime) -> str:
    return str(to_column(instant))


def _signed(record: Record, author: PersonId, **body: JsonValue) -> Record:
    # Only the keys that the record's body holds take a new value.
    changed = {key: value for key, value in body.items() if key in record.body}
    return record.model_copy(
        update={
            "identifier": new_record_id(record.time),
            "author": author,
            "body": {**record.body, **changed},
        }
    )


@contextmanager
def _another_computer(work: _Work, folder: Path) -> Iterator[PartitionWorld]:
    """Open a computer of the same people, where every record that arrived so far arrives too."""
    with PartitionWorld.open(folder) as computer:
        copy_seeded_rows(work.world.own, computer.own)
        computer.people.readings = work.world.people.readings
        computer.people.organisation = work.world.people.organisation
        computer.people.removals = work.world.people.removals
        computer.history.land(*work.world.history.arrivals.values())
        computer.minutes = work.world.minutes
        computer.bus.catch_up()
        yield computer


@pytest.fixture
def work(tmp_path: Path) -> Iterator[_Work]:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        ana = batch.take()
        batch.arrive_waiting()
        # The review batch asks for the row of the field, which an earlier annotator's answer made.
        batch.answer(batch.take(), "Animal", "Camina")
        batch.arrive_waiting()
        review = Scene(world).review_batch_over(
            ((batch.sequence, batch.kinds[0]),), ReviewReason.FLAG
        )
        batch.arrive_waiting()
        yield _Work(world, batch, ana, review)


# Cases 1 to 3: an answer weighs as an expert's only when an expert gave it in her own work.


def test_an_annotators_answer_in_an_experts_review_assignment_counts_for_nothing(
    work: _Work,
) -> None:
    irene = work.take(work.expert())
    before = work.leads()

    forged = work.answers(work.ana.person, irene.assignment)
    work.world.arrive(*forged)

    assert work.verdicts(forged) == {(0, None)}
    assert work.leads() == before


def test_an_answer_in_another_annotators_assignment_counts_for_nothing(work: _Work) -> None:
    bea = work.expert(Role.ANNOTATOR)
    before = work.leads()
    last = "SELECT last_answer_at FROM assignment WHERE id = ?"

    forged = work.answers(bea, work.ana.assignment)
    answered = work.world.rows(last, str(work.ana.assignment))
    work.world.clock.advance(dt.timedelta(hours=1))
    later = [
        each.model_copy(
            update={
                "time": work.world.clock.now(),
                "body": {**each.body, "classification_timestamp": _text(work.world.clock.now())},
            }
        )
        if each.type == "Answer"
        else each
        for each in forged
    ]
    work.world.arrive(*later)

    # Her assignment does not look worked on, so its notice of an idle assignment still comes.
    assert work.world.rows(last, str(work.ana.assignment)) == answered
    assert work.verdicts(forged) == {(0, None)}
    assert work.leads() == before


def test_an_annotators_own_take_of_a_review_batch_keeps_no_row_and_no_place(work: _Work) -> None:
    before = work.leads()

    forged = work.take(work.ana.person)
    answers = work.answers(work.ana.person, forged.assignment)
    work.world.arrive(*answers)

    taken = "SELECT COUNT(*) FROM assignment WHERE id = ?"
    assert work.world.rows(taken, str(forged.assignment)) == [(0,)]
    # Without a reason, no coordinator finds the answers in her list and counts them.
    assert work.verdicts(answers) == {(0, None)}
    assert work.leads() == before


@pytest.mark.parametrize(
    ("kind", "roles", "holds"),
    [
        (BatchKind.REVIEW, (Role.COORDINATOR, Role.EXPERT), True),
        # A coordinator may name a specialist, and so herself when she is one (D-504, D-511).
        (BatchKind.REVIEW, (Role.COORDINATOR, Role.SPECIALIST), True),
        (BatchKind.REVIEW, (Role.COORDINATOR, Role.ANNOTATOR), False),
        (BatchKind.REVIEW, (Role.SPECIALIST,), False),
        (BatchKind.ANNOTATION, (Role.ANNOTATOR,), True),
        (BatchKind.ANNOTATION, (Role.EXPERT,), False),
    ],
)
def test_a_person_who_names_herself_on_a_batch_needs_the_role_of_a_holder(
    work: _Work, *, kind: BatchKind, roles: tuple[Role, ...], holds: bool
) -> None:
    person = work.expert(*roles)

    work.take(person, work.review if kind is BatchKind.REVIEW else work.batch.offer)

    assert (str(person) in work.holders()) == holds


def test_an_annotators_own_take_that_names_a_coordinator_as_its_maker_keeps_no_row(
    work: _Work,
) -> None:
    greta = work.expert(Role.COORDINATOR)
    take = Scene(work.world).foreign_take(work.ana.person, work.review)

    work.world.arrive(_signed(take, work.ana.person, assigned_by=str(greta)))

    taken = "SELECT COUNT(*) FROM assignment WHERE kind = 'review'"
    assert work.world.rows(taken) == [(0,)]


def test_a_holder_written_in_capitals_is_the_same_person(work: _Work) -> None:
    greta = work.expert(Role.COORDINATOR)
    take = Scene(work.world).foreign_take(greta, work.review)

    work.world.arrive(_signed(take, greta, holder=str(greta).upper()))

    assert str(greta) not in work.holders()


@pytest.mark.parametrize(
    ("standing", "decided", "holds"),
    [
        ("still an expert", False, True),
        ("an expert no more", False, False),
        ("an expert no more", True, True),
        ("never an expert", True, False),
    ],
)
@pytest.mark.parametrize("closing_first", [False, True])
def test_a_reassignment_to_herself_needs_the_role_at_the_arrival_or_before_a_decision(
    work: _Work, *, standing: str, decided: bool, holds: bool, closing_first: bool
) -> None:
    irene = work.take(work.expert())
    greta = work.expert(Role.COORDINATOR, Role.EXPERT)
    work.world.service.reassign_assignment(greta, irene.assignment, greta, "travels", set())
    act = sorted(
        work.world.outbox.appended[-1],
        key=lambda each: (each.type == "Reassignment") != closing_first,
    )
    if standing == "an expert no more":
        removal = ArrivalKey(stamp_at(work.world.minutes), RecordId(uuid.UUID(int=1)))
        work.world.people.removals[greta, Role.EXPERT] = removal
    elif standing == "never an expert":
        work.world.people.give(greta, Role.COORDINATOR)

    work.world.arrive(*(by_decision(each) if decided else each for each in act))

    assert (str(greta) in work.holders()) == holds


@pytest.mark.parametrize(
    ("minutes_after", "expected"),
    [(1, (1, None)), (0, (0, NotCountedReason.ROLE_OR_ACCESS_ENDED.value))],
    ids=["the answer arrives first", "the removal arrives first"],
)
def test_the_answer_of_an_expert_who_lost_the_role_counts_only_before_the_removal(
    work: _Work, minutes_after: int, expected: tuple[object, object]
) -> None:
    irene = work.take(work.expert(Role.EXPERT, Role.ANNOTATOR))
    before = work.leads()
    act = work.answers(irene.person, irene.assignment)
    # Each record of the act arrives in a minute of its own. The removal arrives just after the
    # last one, or before the first.
    minute = work.world.minutes + (len(act) + 1 if minutes_after else 0)
    removal = ArrivalKey(stamp_at(minute), new_record_id(stamp_at(minute)))
    work.world.people.removals[irene.person, Role.EXPERT] = removal

    work.world.arrive(*act)

    assert work.verdicts(act) == {expected}
    assert (work.leads() == before) == (not minutes_after)


@pytest.mark.parametrize(
    ("kind", "lost", "kept"),
    [
        (BatchKind.ANNOTATION, Role.ANNOTATOR, Role.EXPERT),
        (BatchKind.REVIEW, Role.EXPERT, Role.COORDINATOR),
    ],
)
def test_an_answer_needs_a_role_of_its_kind_of_work_whatever_other_role_its_author_kept(
    work: _Work, kind: BatchKind, lost: Role, kept: Role
) -> None:
    person = work.expert(lost, kept)
    holder = work.take(person, work.review if kind is BatchKind.REVIEW else work.batch.offer)
    act = work.answers(person, holder.assignment)

    work.lose(person, lost)
    work.world.arrive(*act)

    assert work.verdicts(act) == {(0, NotCountedReason.ROLE_OR_ACCESS_ENDED.value)}


@pytest.mark.parametrize("role", [Role.EXPERT, Role.SPECIALIST])
def test_the_answer_of_an_expert_or_a_named_specialist_counts_in_a_review(
    work: _Work, role: Role
) -> None:
    holder = work.take(work.expert(Role.EXPERT))
    if role is Role.SPECIALIST:
        with work.world.own.transaction() as connection:
            named = work.expert(Role.SPECIALIST)
            connection.execute(
                "UPDATE assignment SET holder = ? WHERE id = ?",
                (str(named), str(holder.assignment)),
            )
        holder = Voter(named, holder.assignment)

    act = work.answers(holder.person, holder.assignment)
    work.world.arrive(*act)

    assert work.verdicts(act) == {(1, None)}


@pytest.mark.parametrize(
    ("role", "counted"), [(Role.EXPERT, 1), (Role.SPECIALIST, 1), (Role.ANNOTATOR, 0)]
)
def test_the_answer_of_an_escalation_needs_an_expert_or_a_specialist(
    work: _Work, role: Role, counted: int
) -> None:
    holder = work.expert(role)
    row = FieldOfASequenceId(work.batch.kind_row)
    escalation = seed_escalation(
        work.world.own, holder=holder, sender=work.expert(Role.COORDINATOR), field=row
    )

    act = work.answers(holder, escalation)
    work.world.arrive(*act)

    assert {counts for counts, _ in work.verdicts(act)} == {counted}


# Case 4: one person's record opens or completes nobody else's assignment.


def test_another_persons_record_completes_no_assignment_and_takes_no_completion_back(
    work: _Work, tmp_path: Path
) -> None:
    bea = work.expert(Role.ANNOTATOR)
    work.batch.answer(work.ana, "Animal", "Camina")
    work.batch.arrive_waiting()
    work.world.service.end_batch(work.ana.person, work.ana.assignment)
    (hers,) = work.world.outbox.appended[-1]
    moments = "SELECT opened_at, completed_at FROM assignment WHERE id = ?"
    of_ana = str(work.ana.assignment)

    # The completion waits on her own computer, so another one receives the two records.
    with _another_computer(work, tmp_path / "other") as other:
        before = other.rows(moments, of_ana)
        other.arrive(_signed(hers, bea))
        forged = other.rows(moments, of_ana)
        other.arrive(hers)
        completed = other.rows(moments, of_ana)
        other.arrive(_signed(hers, bea), verdict=Verdict.NOT_COUNTED)
        refused = other.rows(moments, of_ana)

    assert forged == before
    assert completed != before
    assert refused == completed


# Every computer keeps the same rows, whatever order the files take.


def test_computers_that_receive_the_records_in_other_files_keep_the_same_rows(
    work: _Work, tmp_path: Path
) -> None:
    irene = work.expert(Role.EXPERT, Role.ANNOTATOR)
    own_take = Scene(work.world).foreign_take(irene, work.review)
    forged_take = Scene(work.world).foreign_take(work.ana.person, work.review)
    acts: Sequence[list[Record]] = [
        [own_take, forged_take],
        work.answers(irene, own_take.identifier),
        work.answers(work.ana.person, own_take.identifier),
        work.answers(irene, own_take.identifier),
    ]
    last = work.world.minutes + 4
    lost = ArrivalKey(stamp_at(last), new_record_id(dt.datetime(2020, 1, 1, tzinfo=dt.UTC)))
    work.world.people.removals[irene, Role.EXPERT] = lost
    files = [
        [arrival(each, work.world.minutes + place) for each in act]
        for place, act in enumerate(acts, start=1)
    ]

    digests = set()
    counted: list[tuple[object, ...]] = []
    for name, order in (("in order", (0, 1, 2, 3)), ("late", (3, 1, 0, 2)), ("replay", None)):
        with _another_computer(work, tmp_path / name) as computer:
            if order is None:
                computer.history.land(*(each for file in files for each in file))
            for place in order or ():
                computer.history.land(*files[place])
                computer.bus.catch_up()
            computer.bus.catch_up()
            digests.add(database_digest(computer.own.connection))
            counted = computer.rows(
                "SELECT counted FROM answer WHERE classified_by = ? ORDER BY 1", str(irene)
            )

    assert len(digests) == 1
    # Her first act arrived before the removal of her role and her second one after it.
    assert counted == [(0,), (0,), (1,), (1,)]


def _digests(work: _Work, folder: Path, records: Sequence[Record]) -> set[str]:
    """Land the records on three computers, and give the digest of each one's file.

    The first is the work's own computer, where some of the records may wait. The second receives
    them in files that come in the reverse order, and the third one reads them all at once.
    """
    with _another_computer(work, folder / "late") as late:
        late.receive(records, list(reversed(range(len(records)))))
        reversed_order = database_digest(late.own.connection)
    work.world.arrive(*records)
    with _another_computer(work, folder / "replay") as replay:
        replayed = database_digest(replay.own.connection)
    return {database_digest(work.world.own.connection), reversed_order, replayed}


@pytest.mark.parametrize("taken", [False, True], ids=["the take waits too", "the answers wait"])
def test_a_refusal_leaves_the_same_locks_on_the_computer_that_wrote_the_answers(
    work: _Work, tmp_path: Path, *, taken: bool
) -> None:
    irene = work.expert(Role.EXPERT, Role.ANNOTATOR)
    take = Scene(work.world).foreign_take(irene, work.review)
    if taken:
        work.world.arrive(take)
    act = [*(() if taken else (take,)), *work.answers(irene, take.identifier)]
    work.world.outbox.append(*act)
    locked = "SELECT DISTINCT locked FROM answer WHERE classified_by = ?"
    waiting = work.world.rows(locked, str(irene))

    work.lose(irene, Role.EXPERT)
    digests = _digests(work, tmp_path, act)

    # Her review answers locked as she saved them (D-737). A take that the role refuses keeps no
    # row, so its answers belong to no review and lock nowhere.
    assert waiting == [(1,)]
    assert work.world.rows(locked, str(irene)) == [(int(taken),)]
    assert len(digests) == 1


def test_a_change_of_an_assignment_gives_the_same_rows_on_the_computer_where_it_waited(
    work: _Work, tmp_path: Path
) -> None:
    bea = work.expert(Role.ANNOTATOR)
    work.batch.answer(work.ana, "Animal", "Camina")
    work.batch.arrive_waiting()
    work.world.service.end_batch(work.ana.person, work.ana.assignment)
    (hers,) = work.world.outbox.appended[-1]
    completed = "SELECT completed_at FROM assignment WHERE id = ?"
    waiting = work.world.rows(completed, str(work.ana.assignment))

    digests = _digests(work, tmp_path, [_signed(hers, bea), hers, _signed(hers, bea)])

    assert waiting != [(None,)]
    assert work.world.rows(completed, str(work.ana.assignment)) == waiting
    assert len(digests) == 1


# Case 5: an expert's merge or split takes no mark and no category away (D-946).

_SETTINGS: Final = (
    "SELECT c.iucn_category, c.national_category, c.sensitive, s.sensitive"
    " FROM species_consensus_setting AS c JOIN species AS s ON s.id = c.species WHERE s.id = ?"
)


@pytest.mark.parametrize("sent", ["another setting", "no setting"])
def test_a_new_species_takes_its_setting_from_the_species_replaced_whatever_the_expert_sends(
    tmp_path: Path, sent: str
) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        old = ReplacementScene.species_field(scene)
        scene.world.service.split_value(EXPERT, old.field, old.old[0], old.drafts(count=2))
        act = scene.last_act()
        species = [each for each in act if each.type != "SpeciesConsensusSetting"]
        clean = {"iucn_category": None, "national_category": None, "sensitive": False}
        forged = [
            each.model_copy(update={"body": {**each.body, **clean}})
            for each in act
            if each.type == "SpeciesConsensusSetting"
        ]

        scene.world.arrive(*species, *(forged if sent == "another setting" else ()))

        made = [str(each.body["value"]) for each in act if each.type == "Species"]
        assert len(made) == len(forged) == 2
        # The rule in force holds the species replaced as Vulnerable and sensitive.
        assert [scene.world.rows(_SETTINGS, each) for each in made] == [
            [(ThreatCategory.VULNERABLE.value, None, 1, 1)]
        ] * 2


def test_a_species_made_from_a_new_species_keeps_the_setting_and_another_person_changes_none(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        old = ReplacementScene.species_field(scene)
        first, second = old.drafts(count=2)
        scene.world.service.split_value(EXPERT, old.field, old.old[0], [first])
        (made,) = (each for each in scene.last_act() if each.type == "Species")
        scene.world.arrive(*scene.last_act())
        new = FieldValueId(uuid.UUID(str(made.body["value"])))

        scene.world.service.split_value(EXPERT, old.field, new, [second])
        chained = scene.last_act()
        (last,) = (str(each.body["value"]) for each in chained if each.type == "Species")
        scene.world.arrive(*(each for each in chained if each.type != "SpeciesConsensusSetting"))
        # Another expert retires the more threatened species, which is not sensitive, and names
        # the first expert's new species as what replaces it.
        (retirement,) = (each for each in chained if each.body.get("value") == str(new))
        scene.world.arrive(
            _signed(retirement, COORDINATOR, value=str(old.old[1]), replaced_by=[last]).model_copy(
                update={"superseded_record": RecordId(old.old[1])}
            )
        )

        assert scene.world.rows(_SETTINGS, last) == [(ThreatCategory.VULNERABLE.value, None, 1, 1)]


@pytest.mark.parametrize(
    "forgery",
    ["a second creation", "a creation that lost its name", "a later version that arrives first"],
)
def test_a_person_who_did_not_make_a_new_species_changes_its_setting_with_no_version_of_it(
    tmp_path: Path, forgery: str
) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        old = ReplacementScene.species_field(scene)
        scene.world.arrive(*scene.acts_from())
        scene.world.service.split_value(EXPERT, old.field, old.old[0], old.drafts(count=1))
        act = scene.last_act()
        (creation,) = (each for each in act if each.type == "Species")
        (split,) = (each for each in act if each.body.get("value") == str(old.old[0]))
        new = str(creation.body["value"])
        hers = _signed(creation, VOLUNTEER)
        if forgery == "a later version that arrives first":
            hers = hers.model_copy(update={"superseded_record": creation.identifier})
        # The more threatened species is not sensitive, so its setting would take the mark away.
        retirement = _signed(split, VOLUNTEER, value=str(old.old[1]), replaced_by=[new])
        retirement = retirement.model_copy(update={"superseded_record": RecordId(old.old[1])})

        if forgery == "a creation that lost its name":
            ((taken,),) = scene.world.rows(
                "SELECT name FROM field_value WHERE id = ?", str(old.old[1])
            )
            hers = _signed(hers, VOLUNTEER, name=json.loads(str(taken)))
        first = forgery != "a second creation"
        scene.world.arrive(*((hers, *act) if first else (*act, hers)), retirement)

        assert scene.world.rows(_SETTINGS, new) == [(ThreatCategory.VULNERABLE.value, None, 1, 1)]


def test_the_setting_of_a_new_species_stays_with_the_rule_of_its_act_and_yields_to_a_coordinators(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        old = ReplacementScene.species_field(scene)
        first_rule = str(scene.rule_in_force())
        scene.world.arrive(*scene.acts_from())
        scene.world.service.split_value(EXPERT, old.field, old.old[0], old.drafts(count=2))
        scene.world.arrive(*scene.last_act())
        kept, listed = (str(each.body["value"]) for each in scene.last_act()[:2])
        with scene.world.by_hand() as rows:
            rows.execute("CREATE TEMP TABLE later AS SELECT * FROM consensus_rule")
            rows.execute(
                "UPDATE later SET id = ?, organisation_ruled = NULL, arrived_at = ?",
                (str(uuid.uuid4()), _text(dt.datetime(2031, 1, 1, tzinfo=dt.UTC))),
            )
            rows.execute("INSERT INTO consensus_rule SELECT * FROM later")
            # Later still, the same expert changes the retired species, whose record names the new
            # species again and belongs to no split.
            rows.execute(
                "INSERT INTO field_version SELECT ?, entity, record_type, number + 1, id, author,"
                " body, ?, counts FROM field_version"
                " WHERE entity = ? AND json_array_length(body, '$.replaced_by') = 2",
                (
                    str(uuid.uuid4()),
                    _text(dt.datetime(2032, 1, 1, tzinfo=dt.UTC)),
                    str(old.old[0]),
                ),
            )
        threaten(scene, FieldValueId(uuid.UUID(listed)), None, None, sensitive=False)

        with scene.world.own.transaction() as connection:
            show_new_species_settings(connection, old.field)

        settings = "SELECT consensus_rule, sensitive FROM species_consensus_setting"
        by_species = f"{settings} WHERE species = ?"
        assert scene.world.rows(by_species, kept) == [(first_rule, 1)]
        assert scene.world.rows(by_species, listed) == [(first_rule, 0)]


def test_a_merge_takes_the_rule_in_force_when_its_last_record_arrives(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        old = ReplacementScene.species_field(scene)
        scene.world.arrive(*scene.acts_from())
        with scene.world.outbox.held() as version_2:
            scene.world.service.update_consensus_rule(
                COORDINATOR,
                RuleVersionNumber(1),
                bare_parameters(sensitive_species=frozenset(old.old)),
            )
        merged = species_draft("Venado unido", "Mazama unida")
        scene.world.service.merge_values(EXPERT, old.field, set(old.old), merged)
        creation, first, last, _setting = scene.last_act()
        in_force = "SELECT consensus_rule FROM species_consensus_setting WHERE species = ?"

        scene.world.arrive(creation, first)
        rules = [str(scene.rule_in_force())]
        # Version 2 arrives while the last record of the merge still waits.
        scene.world.arrive(*list(version_2))
        rules.append(str(scene.rule_in_force()))
        waiting = scene.world.rows(in_force, str(creation.identifier))
        scene.world.arrive(last)

        assert rules[0] != rules[1]
        assert waiting == scene.world.rows(in_force, str(creation.identifier)) == [(rules[1],)]


# Case 6: a number field keeps the first setting that the author of the field gave it (D-932).


@pytest.mark.parametrize("before", [True, False], ids=["another person's first", "hers first"])
def test_only_the_first_setting_of_the_fields_author_gives_a_number_field_its_range(
    tmp_path: Path, *, before: bool
) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        field, given = scene.written_elsewhere(number_draft("Largo de la cola"))
        wide = {**given.body, "lowest": 0.0, "highest": 999.0, "tolerance": 50.0}
        second = _signed(given, EXPERT).model_copy(update={"body": wide})
        others = _signed(given, COORDINATOR).model_copy(update={"body": wide})

        scene.world.arrive(field, *((others, given) if before else (given, others)), second)

        kept = scene.world.rows("SELECT id, tolerance FROM number_field_setting")
        assert kept == [(str(given.identifier), given.body["tolerance"])]


@pytest.mark.parametrize("held_back", [True, False])
def test_a_fields_own_setting_counts_only_before_a_version_of_the_rule_gives_one(
    tmp_path: Path, *, held_back: bool
) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        field, given = scene.written_elsewhere(number_draft("Largo de la cola", tolerance=500.0))
        scene.world.arrive(*((field,) if held_back else (field, given)))
        number = ObservationFieldId(uuid.UUID(str(field.identifier)))
        limits = NumberFieldLimits(field=number, range_low=0.0, range_high=20.0, tolerance=2.0)
        scene.world.service.update_consensus_rule(
            COORDINATOR, RuleVersionNumber(1), bare_parameters(number_field_limits=(limits,))
        )
        scene.world.arrive(*scene.last_act(), *((given,) if held_back else ()))
        scene.hand_again()

        # A setting that came first stays with version 1 of the rule, and version 2 has its own.
        kept = scene.world.rows("SELECT tolerance FROM number_field_setting ORDER BY 1")
        assert kept == ([(2.0,)] if held_back else [(2.0,), (500.0,)])


def test_the_author_of_a_later_version_of_a_number_field_gives_it_no_setting(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        field, given = scene.written_elsewhere(number_draft("Largo de la cola"))
        scene.world.arrive(field)
        later = scene.later_version(
            ObservationFieldId(uuid.UUID(str(field.identifier))),
            at=scene.world.clock.now(),
            becoming=lambda reading: reading,
            author=COORDINATOR,
        )

        scene.world.arrive(later, _signed(given, COORDINATOR))

        assert not scene.world.rows("SELECT id FROM number_field_setting")


# Case 5 and case 6 on several computers, of which the first is the author's own.


def _digests_of_the_fields(scene: FieldScene, folder: Path) -> set[str]:
    """Give the digest of the scene's file, of a replay, and of a file filled in reverse order."""
    records = [each.record for each in scene.world.history.arrivals.values()]
    backwards = list(reversed(range(len(records))))
    return {
        database_digest(scene.world.own.connection),
        replayed_digest(folder / "replay", records, live=scene.world),
        replayed_digest(folder / "late", records, live=scene.world, landing=backwards),
    }


def test_new_species_keep_the_same_settings_on_the_computer_where_their_act_waited(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        old = ReplacementScene.species_field(scene)
        with scene.world.own.transaction() as connection:
            # Records mark the species here, since another computer has no row written by hand.
            connection.execute("DELETE FROM species_consensus_setting")
        marked = bare_parameters(sensitive_species=frozenset(old.old))
        scene.world.service.update_consensus_rule(COORDINATOR, RuleVersionNumber(1), marked)
        scene.world.arrive(*scene.acts_from())
        with scene.world.outbox.held() as version_3:
            scene.world.service.update_consensus_rule(COORDINATOR, RuleVersionNumber(2), marked)
        start = len(scene.world.outbox.appended)
        first, second = old.drafts(count=2)
        merged = species_draft("Venado unido", "Mazama unida")
        scene.world.service.split_value(EXPERT, old.field, old.old[0], [first, second])
        scene.world.service.merge_values(EXPERT, old.field, {old.old[1]}, merged)

        # Version 3 arrives while the split and the merge still wait.
        later = list(version_3)  # pylint: disable=not-an-iterable  # held() yields a list.
        scene.world.arrive(*later, *scene.acts_from(start))

        added = old.added({each.name for each in (first, second, merged)})
        assert [scene.world.rows(_SETTINGS, str(each.id)) for each in added] == [
            [(None, None, 1, 1)]
        ] * 3
        assert len(_digests_of_the_fields(scene, tmp_path)) == 1


def test_a_number_field_keeps_the_same_setting_on_the_computer_where_it_waited(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "world") as scene:
        with scene.world.outbox.held() as version_2:
            scene.world.service.update_consensus_rule(
                COORDINATOR, RuleVersionNumber(1), bare_parameters()
            )
        scene.create(number_draft("Largo de la cola"))
        field, given = scene.last_act()
        wide = {**given.body, "highest": 999.0, "tolerance": 50.0}
        others = _signed(given, COORDINATOR).model_copy(update={"body": wide})
        second = _signed(given, EXPERT).model_copy(update={"body": wide})

        # Version 2 arrives while the field and its setting still wait, and carries neither.
        earlier = list(version_2)  # pylint: disable=not-an-iterable  # held() yields a list.
        scene.world.arrive(*earlier, others, field, given, second)

        kept = scene.world.rows("SELECT id, tolerance FROM number_field_setting")
        assert kept == [(str(given.identifier), given.body["tolerance"])]
        assert len(_digests_of_the_fields(scene, tmp_path)) == 1


# Case 7: an expert changes the design of a survey and nothing else (D-606).


@dataclass
class _Register:
    """One computer's file of the Field register, wired to the real bus.

    Attributes:
        own: The module's file.
        history: The records that arrived there.
        waiting: The records that the computer made and that wait there.
        bus: The bus with the register's subscriber.
        replays: One entry for each time that the subscriber started over.
    """

    own: OwnRows
    history: History
    waiting: Waiting
    bus: RecordBus
    replays: list[History]

    @classmethod
    @contextmanager
    def open(
        cls, folder: Path, *coordinators: PersonId, former: AbstractSet[PersonId] = frozenset()
    ) -> Iterator[Self]:
        """Open an empty file, for which the given people were coordinators at every arrival.

        The people in ``former`` lost the role before every arrival.
        """
        folder.mkdir()
        with open_register_file(folder) as own:
            history, replays = History(), list[History]()
            history.at_replay = functools.partial(replays.append, history)
            waiting = Waiting(history)
            bus = RecordBus(history, waiting)
            roles = FakeCoordinators(set(coordinators), set(former))
            bus.subscribe(FieldRegisterSubscriber(own, roles).subscriber)
            yield cls(own, history, waiting, bus, replays)

    def write(self, record: Record) -> None:
        """Keep a record made here, which waits until it arrives."""
        self.waiting.made.append(record)
        self.bus.hand_on_waiting([record])

    def land(self, *arrivals: Arrival) -> None:
        """Land arrivals as one download."""
        self.history.land(*arrivals)
        self.bus.catch_up()

    def digest(self) -> str:
        """Give the digest of every row of the file."""
        return database_digest(connection_of(self.own.database))


def test_a_survey_that_waits_shows_whole_on_its_authors_computer(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        author.survey()
        waiting = author.outbox.waiting.made[0]
    (tmp_path / "other").mkdir()
    with open_register_file(tmp_path / "other") as own, own.transaction():
        SurveyHandler(own, FakeCoordinators()).handle(waiting, None)

        shown = connection_of(own.database).execute("SELECT id FROM survey").fetchall()

    assert shown == [(waiting.body["id"],)]


def _survey_acts(folder: Path) -> list[Record]:
    """Make a coordinator's survey, then what a changed copy of PACHA signs as an expert."""
    with RegisterWorld.open(folder) as author:
        author.survey("Monitoring 2026")
        created = author.outbox.waiting.made[0]
    renamed = {"name": "Renamed", "sampling_design": "opportunistic"}
    forged = _signed(created, EXPERT, **renamed)
    forged = forged.model_copy(update={"superseded_record": created.identifier})
    invented = _signed(created, EXPERT, id=str(uuid.uuid4()))
    whole = _signed(forged, EXPERT).model_copy(update={"type": "SurveyForCoordinators"})
    return [created, forged, invented, whole, _signed(forged, EXPERT, sampling_design="random")]


def test_an_experts_record_of_a_survey_changes_its_design_alone_on_every_computer(
    tmp_path: Path,
) -> None:
    created, forged, *others = _survey_acts(tmp_path / "author")
    landed = [arrival(each, at) for at, each in enumerate([created, forged, *others], 1)]
    landed[-1] = arrival(others[-1], len(landed), Verdict.NOT_COUNTED)
    columns = [each for each in created.body if each in SurveyRow.__dict__]
    # An undo of a restored survey reads the record superseded, to see whether anyone changed it.
    kept_of = ", ".join(("record", "superseded_record", *columns))
    whole_row = f"SELECT {kept_of} FROM survey"  # noqa: S608  # The columns of the model.
    kept = []
    for name, order in (("in order", (0, 1, 2, 3, 4)), ("late", (1, 3, 2, 4, 0))):
        with _Register.open(tmp_path / name, created.author) as computer:
            for place in order:
                computer.land(landed[place])
            kept.append(connection_of(computer.own.database).execute(whole_row).fetchall())

    expected = {**created.body, "sampling_design": "opportunistic"}
    assert "name" in columns
    names = (str(forged.identifier), str(created.identifier))
    assert kept == [[(*names, *(expected[each] for each in columns))]] * 2


@pytest.mark.parametrize(("former", "name"), [({EXPERT}, "Renamed"), (set(), "Monitoring 2026")])
def test_a_survey_that_a_decision_counts_changes_what_its_author_could_change_before(
    tmp_path: Path, former: set[PersonId], name: str
) -> None:
    created, change, *_ = _survey_acts(tmp_path / "author")
    with _Register.open(tmp_path / "computer", created.author, former=former) as computer:
        computer.land(arrival(created, 1), arrival(by_decision(change), 2))
        file = connection_of(computer.own.database)
        rows = file.execute("SELECT name, sampling_design FROM survey").fetchall()

    # The author was a coordinator or an expert, who changes the design alone (D-606).
    assert rows == [(name, "opportunistic")]


@pytest.mark.parametrize(
    ("change", "coordinator", "replays"),
    [
        ({"name": "Renamed", "sampling_design": "random"}, False, 1),
        ({"added_deployments": [str(uuid.UUID(int=7))], "removed_deployments": []}, False, 1),
        ({"sampling_design": "random"}, False, 0),
        ({"name": "Renamed"}, True, 0),
    ],
    ids=["a name", "a link", "the design alone", "a name by a coordinator"],
)
def test_the_computer_where_a_survey_waited_ends_with_the_rows_of_the_others(
    tmp_path: Path, *, change: dict[str, JsonValue], coordinator: bool, replays: int
) -> None:
    with RegisterWorld.open(tmp_path / "founder") as founder:
        founder.survey("Monitoring 2026")
        created = founder.outbox.waiting.made[0]
    # She was a coordinator as she signed, and she may lose that role before her record arrives.
    coordinators = {created.author, *({EXPERT} if coordinator else ())}
    body = {**created.body, **change}
    hers = _signed(created, EXPERT).model_copy(
        update={"body": body, "superseded_record": created.identifier}
    )
    with (
        _Register.open(tmp_path / "her own", *coordinators) as own,
        _Register.open(tmp_path / "another", *coordinators) as another,
        _Register.open(tmp_path / "a replay", *coordinators) as rebuilt,
    ):
        for computer in (own, another):
            computer.land(arrival(created, 1))
        own.write(hers)
        waited = own.digest() != another.digest()

        for computer in (own, another):
            computer.land(arrival(hers, 2))
        rebuilt.land(arrival(created, 1), arrival(hers, 2))

        assert waited
        assert own.digest() == another.digest() == rebuilt.digest()
        # A replay reads every record again, so a change that needs none starts none.
        assert [len(each.replays) for each in (own, another)] == [replays, 0]


# An update of PACHA reaches the rows that the earlier rules wrote.


@pytest.mark.parametrize(
    ("module", "kind", "rule"),
    [
        (Module.ANNOTATION, "Answer", "by the holder and her role at the arrival"),
        (Module.ANNOTATION, "BatchAssignment", "by the holder's records"),
        (
            Module.ANNOTATION,
            "FieldValue",
            "with show_new_species_settings and has_species_form, by lineage",
        ),
        (Module.ANNOTATION, "NumberFieldSetting", "before any version of the rule gives one"),
        (
            Module.FIELD_REGISTER,
            "FieldValue",
            "with the mark of what a species replaces, in any order",
        ),
        (Module.FIELD_REGISTER, "Species", "with its arrival and with what replaces it"),
        (Module.FIELD_REGISTER, "Answer", "with each value of the species field"),
        (Module.FIELD_REGISTER, "Proposal", "with each value of the species field"),
    ],
)
def test_a_file_kept_under_an_earlier_rule_replays_because_its_reaction_names_the_new_one(
    tmp_path: Path, module: Module, kind: str, rule: str
) -> None:
    with open_annotation_file(tmp_path) as own, open_register_file(tmp_path) as register:
        subscriber = (
            AnnotationSubscriber(own).subscriber
            if module is Module.ANNOTATION
            else FieldRegisterSubscriber(register).subscriber
        )

        assert rule in subscriber.reactions.handlers[kind]
