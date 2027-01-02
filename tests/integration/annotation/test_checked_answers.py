"""Integration tests of which answers an expert checked and what they teach (UC-47 step 2).

Each test writes Final fields and their answers into Annotation's real file, as the judge and
the answers' handlers leave them, and reads what ``CheckedAnswers`` learns from them.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.checked_answers import CheckedAnswers, LearnedCalibration
from pacha.annotation.consensus.audit_models import PeerGroup
from pacha.annotation.consensus.learning import Tally
from pacha.annotation.defaults import FieldRole
from pacha.annotation.rule_records import RuleReads
from pacha.shared_kernel.enumerations import FieldKind, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SpeciesGroupId,
    SpeciesId,
)
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.calibration_contract import foreign_field
from tests.support.rule_contract import RuleScene


@dataclass
class _Checks:
    """A founded organisation into which a test writes Final fields and their answers."""

    rules: RuleScene

    def values(self, role: FieldRole) -> list[FieldValueId]:
        """Give the values of one default field, in the order of their identifiers."""
        rows = self.rules.world.rows(
            "SELECT id FROM field_value WHERE field = ? ORDER BY id", str(self.rules.field(role))
        )
        return [FieldValueId(uuid.UUID(str(value))) for (value,) in rows]

    def field(
        self,
        role: FieldRole | ObservationFieldId,
        *final: FieldValueId,
        state: str = "Final",
        final_kind: str = "value",
        number: float | None = None,
    ) -> FieldOfASequenceId:
        """Write a field of a new sequence in the given state, with its Final values or count.

        The field asks one of the organisation's default fields, or the given observation field.
        """
        asked = self.rules.field(role) if isinstance(role, FieldRole) else role
        field = FieldOfASequenceId(uuid.uuid4())
        with self.rules.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_of_a_sequence (id, state, final_kind, final_number, lead,"
                " answers_still_needed, needs_another_expert, final_under_waiver,"
                " names_sensitive_species, disputed_blank, refused, arrived_at, sequence,"
                " shown_by, field)"
                " VALUES (?, ?, ?, ?, 5.0, 0, 0, 0, 0, 0, 0, ?, ?, '[]', ?)",
                (
                    str(field),
                    state,
                    final_kind,
                    number,
                    SEEDED_ARRIVAL,
                    str(uuid.uuid4()),
                    str(asked),
                ),
            )
            connection.executemany(
                "INSERT INTO field_of_a_sequence_final_values VALUES (?, ?)",
                [(str(field), str(value)) for value in final],
            )
        return field

    def answer(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # One per column.
        self,
        field: FieldOfASequenceId,
        person: PersonId,
        role: Role | None,
        *values: FieldValueId,
        kind: str = "value",
        blind: bool = True,
        minute: int = 0,
        counted: bool = True,
        number: float | None = None,
        arrives: int | None = 60,
        identifier: uuid.UUID | None = None,
    ) -> None:
        """Write one answer on a field, the given minutes after the founding.

        The founding lists the default values, so an answer at minute 0 already votes on them.
        By default the answer arrives an hour after its author wrote it, so a check that read the
        arrival in place of the answer's time would judge it on values added in between. An
        answer with no role is one whose assignment was unknown when it arrived. A test that
        orders two answers by their identifiers gives each one.
        """
        written = self.at(minute)
        arrived = None if arrives is None else to_column(written + dt.timedelta(minutes=arrives))
        kept = None if role is None else role.value
        answer = str(identifier or uuid.uuid4())
        sequence = self.rules.world.rows(
            "SELECT sequence FROM field_of_a_sequence WHERE id = ?", str(field)
        )[0][0]
        with self.rules.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'human', ?, ?, ?, ?, ?, NULL)",
                (
                    answer,
                    to_column(written),
                    arrived,
                    number,
                    str(sequence),
                    str(field),
                ),
            )
            connection.execute(
                "INSERT INTO answer (id, answer_kind, flagged, time_estimated, author_role,"
                " counted, accepted_proposal, locked, not_blind, blanked, state, classified_by,"
                " picked_views, accepted_from) VALUES (?, ?, 0, 0, ?, ?, 0, 0, ?, 0,"
                " 'Current', ?, '[]', '[]')",
                (answer, kind, kept, int(counted), int(not blind), str(person)),
            )
            connection.executemany(
                "INSERT INTO observation_values VALUES (?, ?)",
                [(answer, str(value)) for value in values],
            )

    def at(self, minute: int) -> dt.datetime:
        """Give the time the given minutes after the founding, at which the clock stands still."""
        return self.rules.world.clock.now() + dt.timedelta(minutes=minute)

    def add_value(self, role: FieldRole, *, minute: int) -> FieldValueId:
        """Add a value to one default field's list, the given minutes after the founding."""
        value = FieldValueId(uuid.uuid4())
        added_at = to_column(self.at(minute))
        listed = str(self.rules.field(role))
        with self.rules.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position) SELECT ?, name, definition, 0,"
                " camtrap_term, ?, 0, field, position + 100 FROM field_value WHERE field = ?"
                " ORDER BY position DESC LIMIT 1",
                (str(value), added_at, listed),
            )
        return value

    def retire(self, value: FieldValueId) -> None:
        """Retire a value, as the handler of a retiring version leaves the value's row."""
        with self.rules.world.own.transaction() as connection:
            connection.execute("UPDATE field_value SET retired = 1 WHERE id = ?", (str(value),))

    def individual(self, role: FieldRole) -> None:
        """Turn one default field into an individual field, whose answers name individuals."""
        with self.rules.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?",
                (FieldKind.INDIVIDUAL.value, str(self.rules.field(role))),
            )

    def escalate(self, field: FieldOfASequenceId) -> None:
        """Record that the field reached the experts by escalation."""
        with self.rules.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO escalation_escalated_fields (escalation, field_of_a_sequence)"
                " VALUES (?, ?)",
                (str(uuid.uuid4()), str(field)),
            )

    def species(self, name: str, group: SpeciesGroupId | None) -> FieldValueId:
        """Add an invented species in a group, or in none."""
        species = SpeciesId(uuid.uuid4())
        self.rules.add_species(species, name)
        with self.rules.world.own.transaction() as connection:
            connection.execute(
                'UPDATE species SET "group" = ? WHERE id = ?',
                (None if group is None else str(group), str(species)),
            )
        return FieldValueId(species)

    def genus(self, name: str) -> FieldValueId:
        """Add an invented genus in the scene's species group."""
        genus = self.species(name, self.rules.group)
        with self.rules.world.own.transaction() as connection:
            connection.execute("UPDATE species SET rank = 'genus' WHERE id = ?", (str(genus),))
        return genus

    def final_as(self, *ranks: tuple[str, FieldValueId | None]) -> FieldOfASequenceId:
        """Write a species field Final at Leopardus inventus or its genus, the finest rank first."""
        settled = ranks[0][1]
        field = self.field(FieldRole.SPECIES, *([] if settled is None else [settled]))
        with self.rules.world.own.transaction() as connection:
            connection.executemany(
                "INSERT INTO field_of_a_sequence_final_ranks VALUES (?, ?, ?, ?)",
                [
                    (
                        str(field),
                        rank,
                        "genus leopardus" if rank == "genus" else str(value),
                        None if value is None else str(value),
                    )
                    for rank, value in ranks
                ],
            )
        return field

    def learn(self) -> LearnedCalibration:
        """Learn from every checked answer under the version in force."""
        connection = self.rules.world.own.connection
        rule = RuleReads(connection).in_force(self.rules.world.people.organisation)
        assert rule is not None
        return CheckedAnswers(connection).learn(self.rules.world.people.organisation, rule.values)


@contextmanager
def _checks(folder: Path) -> Iterator[_Checks]:
    with PartitionWorld.open(folder) as world:
        yield _Checks(RuleScene.found(world))


def _people(count: int) -> list[PersonId]:
    return [PersonId(uuid.uuid4()) for _ in range(count)]


def test_an_answer_marked_not_blind_is_never_checked_and_never_confirms(tmp_path: Path) -> None:
    """D-744: an expert who saw others' answers neither checks anyone nor is checked."""
    with _checks(tmp_path) as checks:
        blind, seen, annotator = _people(3)
        (male, *_) = checks.values(FieldRole.SEX)
        field = checks.field(FieldRole.SEX, male)
        checks.answer(field, blind, Role.EXPERT, male)
        checks.answer(field, seen, Role.EXPERT, male, blind=False)
        checks.answer(field, annotator, Role.ANNOTATOR, male)

        learned = checks.learn()

        assert {person for person, _ in learned.records} == {annotator}


@pytest.mark.parametrize("case", ["still open", "final as unknown", "final against the expert"])
def test_a_field_teaches_only_once_final_on_a_value_with_an_expert_who_agrees(
    tmp_path: Path, case: str
) -> None:
    """UC-47 step 2 and D-241: no field here checks the annotator's male.

    The Open field leads on the male; the unknown one became Final as unknown with the
    expert's unknown; the last became Final on the male against the expert's female.
    """
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        male, female, *_ = checks.values(FieldRole.SEX)
        if case == "still open":
            field = checks.field(FieldRole.SEX, male, state="Open")
            checks.answer(field, expert, Role.EXPERT, male)
        elif case == "final as unknown":
            field = checks.field(FieldRole.SEX, final_kind="unknown")
            checks.answer(field, expert, Role.EXPERT, kind="unknown")
        else:
            field = checks.field(FieldRole.SEX, male)
            checks.answer(field, expert, Role.EXPERT, female)
        checks.answer(field, annotator, Role.ANNOTATOR, male)

        assert checks.learn().nothing_to_learn


def test_a_specialist_checks_answers_as_an_expert_does(tmp_path: Path) -> None:
    """D-722 pools a specialist with the experts, so her blind answer confirms a field."""
    with _checks(tmp_path) as checks:
        specialist, annotator = _people(2)
        (male, *_) = checks.values(FieldRole.SEX)
        field = checks.field(FieldRole.SEX, male)
        checks.answer(field, specialist, Role.SPECIALIST, male)
        checks.answer(field, annotator, Role.ANNOTATOR, male)

        assert {person for person, _ in checks.learn().records} == {annotator}


def test_an_escalated_field_is_hard_and_a_random_one_easy(tmp_path: Path) -> None:
    """D-738: the escalated checks teach the hard score."""
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        male, female, *_ = checks.values(FieldRole.SEX)
        escalated, random = checks.field(FieldRole.SEX, male), checks.field(FieldRole.SEX, male)
        checks.escalate(escalated)
        for field, given in ((escalated, female), (random, male)):
            checks.answer(field, expert, Role.EXPERT, male)
            checks.answer(field, annotator, Role.ANNOTATOR, given)

        record = checks.learn().records[(annotator, checks.rules.field(FieldRole.SEX))]

        assert (record.easy, record.hard) == (Tally(1, 1), Tally(0, 1))
        assert (record.easy_fields, record.hard_fields) == (1, 1)


def test_a_species_answer_counts_in_the_group_she_named_and_a_blank_in_the_final_one(
    tmp_path: Path,
) -> None:
    """D-715: the puma she named weighs her answer in the felines' group."""
    with _checks(tmp_path) as checks:
        expert, named_puma, named_none = _people(3)
        felines = SpeciesGroupId(uuid.uuid4())
        deer = checks.species("Mazama inventa", checks.rules.group)
        puma = checks.species("Puma inventus", felines)
        nothing = checks.species("Nihil inventum", None)
        field = checks.field(FieldRole.SPECIES, deer)
        checks.answer(field, expert, Role.EXPERT, deer)
        checks.answer(field, named_puma, Role.ANNOTATOR, puma)
        checks.answer(field, named_none, Role.ANNOTATOR, nothing)

        records = checks.learn().records

        assert set(records) == {(named_puma, felines), (named_none, checks.rules.group)}


def test_an_answer_is_right_when_it_agrees_at_the_coarser_of_the_two_ranks(tmp_path: Path) -> None:
    """D-293: on a field Final as Leopardus inventus, whoever answered the genus was right."""
    with _checks(tmp_path) as checks:
        expert, named_genus, named_other = _people(3)
        cat = checks.species("Leopardus inventus", checks.rules.group)
        sister = checks.species("Leopardus fictus", checks.rules.group)
        genus = checks.genus("Leopardus")
        field = checks.final_as(("species", cat), ("genus", genus))
        checks.answer(field, expert, Role.EXPERT, cat)
        checks.answer(field, named_genus, Role.ANNOTATOR, genus)
        checks.answer(field, named_other, Role.ANNOTATOR, sister)

        records = checks.learn().records

        assert {person: record.easy for (person, _), record in records.items()} == {
            named_genus: Tally(1, 1),
            named_other: Tally(0, 1),
        }


@pytest.mark.parametrize("listed", [True, False], ids=["the list has the genus", "it has none"])
def test_a_field_final_at_the_genus_finds_every_species_of_it_right(
    tmp_path: Path, *, listed: bool
) -> None:
    """D-293: the expert's species confirms the genus, which the list may hold no value of."""
    with _checks(tmp_path) as checks:
        expert, named_sister, named_puma = _people(3)
        cat = checks.species("Leopardus inventus", checks.rules.group)
        sister = checks.species("Leopardus fictus", checks.rules.group)
        puma = checks.species("Puma inventus", checks.rules.group)
        field = checks.final_as(("genus", checks.genus("Leopardus") if listed else None))
        checks.answer(field, expert, Role.EXPERT, cat)
        checks.answer(field, named_sister, Role.ANNOTATOR, sister)
        checks.answer(field, named_puma, Role.ANNOTATOR, puma)

        records = checks.learn().records

        assert {person: record.easy for (person, _), record in records.items()} == {
            named_sister: Tally(1, 1),
            named_puma: Tally(0, 1),
        }


def test_an_expert_who_names_only_the_genus_confirms_no_species(tmp_path: Path) -> None:
    """UC-47 pre and D-744: nobody blind and expert has said which Leopardus it is."""
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        cat = checks.species("Leopardus inventus", checks.rules.group)
        genus = checks.genus("Leopardus")
        field = checks.final_as(("species", cat), ("genus", genus))
        checks.answer(field, expert, Role.EXPERT, genus)
        checks.answer(field, annotator, Role.ANNOTATOR, cat)

        assert checks.learn().nothing_to_learn


def test_a_count_agrees_only_when_it_equals_the_final_count(tmp_path: Path) -> None:
    """UC-47 step 2 and D-693: on a count Final at 2, an answer of 2 is right and one of 3 wrong.

    A count field lists no values, so the check reads its number alone.
    """
    with _checks(tmp_path) as checks:
        expert, same, more = _people(3)
        field = checks.field(FieldRole.COUNT, number=2)
        checks.answer(field, expert, Role.EXPERT, number=2)
        checks.answer(field, same, Role.ANNOTATOR, number=2)
        checks.answer(field, more, Role.ANNOTATOR, number=3)

        records = checks.learn().records
        count = checks.rules.field(FieldRole.COUNT)

        assert (records[(same, count)].easy, records[(more, count)].easy) == (
            Tally(1, 1),
            Tally(0, 1),
        )


def test_her_newest_answer_supersedes_her_earlier_one(tmp_path: Path) -> None:
    """UC-47 step 2: superseded answers teach nothing."""
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        male, female, *_ = checks.values(FieldRole.SEX)
        field = checks.field(FieldRole.SEX, male)
        checks.answer(field, expert, Role.EXPERT, male)
        checks.answer(field, annotator, Role.ANNOTATOR, female, minute=1)
        checks.answer(field, annotator, Role.ANNOTATOR, male, minute=5)

        record = checks.learn().records[(annotator, checks.rules.field(FieldRole.SEX))]

        assert record.total == Tally(1, 1)


def test_an_answer_that_has_not_arrived_neither_counts_nor_supersedes_her_earlier_one(
    tmp_path: Path,
) -> None:
    """D-1091: the vote reads an answer once its record arrives, and so does the check.

    Her male of minute 5 still waits for its stamp, so her female of minute 1 stays current.
    """
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        male, female, *_ = checks.values(FieldRole.SEX)
        field = checks.field(FieldRole.SEX, male)
        checks.answer(field, expert, Role.EXPERT, male)
        checks.answer(field, annotator, Role.ANNOTATOR, female, minute=1)
        checks.answer(field, annotator, Role.ANNOTATOR, male, minute=5, arrives=None)

        record = checks.learn().records[(annotator, checks.rules.field(FieldRole.SEX))]

        assert record.total == Tally(0, 1)


def test_of_two_answers_written_at_one_instant_the_last_to_arrive_is_current(
    tmp_path: Path,
) -> None:
    """D-1091: the arrival order that every computer shares breaks a tie of writing times.

    The answer that arrives last has the smaller identifier, so a tie broken by the identifier
    first would keep the other answer.
    """
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        male, female, *_ = checks.values(FieldRole.SEX)
        smaller, larger = sorted((uuid.uuid4(), uuid.uuid4()))
        field = checks.field(FieldRole.SEX, male)
        checks.answer(field, expert, Role.EXPERT, male)
        checks.answer(field, annotator, Role.ANNOTATOR, female, arrives=60, identifier=larger)
        checks.answer(field, annotator, Role.ANNOTATOR, male, arrives=120, identifier=smaller)

        record = checks.learn().records[(annotator, checks.rules.field(FieldRole.SEX))]

        assert record.total == Tally(1, 1)


def test_an_answer_that_does_not_count_teaches_nothing(tmp_path: Path) -> None:
    """UC-47 step 2: discarded, not counted and superseded answers stay out."""
    with _checks(tmp_path) as checks:
        expert, annotator, discarded = _people(3)
        male, female, *_ = checks.values(FieldRole.SEX)
        field = checks.field(FieldRole.SEX, male)
        checks.answer(field, expert, Role.EXPERT, male)
        checks.answer(field, annotator, Role.ANNOTATOR, male)
        checks.answer(field, discarded, Role.ANNOTATOR, female, counted=False)

        assert {person for person, _ in checks.learn().records} == {annotator}


def test_an_individual_field_teaches_nothing(tmp_path: Path) -> None:
    """UC-47 step 2: answers on an individual field name individuals and no value of a list.

    Both answers name nothing that the check compares, so a check of this field would find the
    annotator right.
    """
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        checks.individual(FieldRole.SEX)
        field = checks.field(FieldRole.SEX)
        checks.answer(field, expert, Role.EXPERT)
        checks.answer(field, annotator, Role.ANNOTATOR)

        assert checks.learn().records == {}


def test_an_organisation_learns_only_from_its_own_fields(tmp_path: Path) -> None:
    """UC-47 step 2: each figure and each pull come from the organisation's checked answers.

    Another organisation's sex field, Final as male with an expert who agrees, teaches nothing
    here.
    """
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        (male, *_) = checks.values(FieldRole.SEX)
        field = checks.field(
            foreign_field(checks.rules.world, checks.rules.field(FieldRole.SEX)), male
        )
        checks.answer(field, expert, Role.EXPERT, male)
        checks.answer(field, annotator, Role.ANNOTATOR, male)

        assert checks.learn().records == {}


def test_neither_an_answer_without_a_kept_role_nor_the_one_it_replaced_teaches(
    tmp_path: Path,
) -> None:
    """D-914 and D-241: an answer whose assignment was unknown at its arrival kept no role.

    That answer names no role group to learn her among, and the judge ended her answer of minute
    1 when it arrived, so neither answer teaches.
    """
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        (male, *_) = checks.values(FieldRole.SEX)
        field = checks.field(FieldRole.SEX, male)
        checks.answer(field, expert, Role.EXPERT, male)
        checks.answer(field, annotator, Role.ANNOTATOR, male, minute=1)
        checks.answer(field, annotator, None, male, minute=5)
        with checks.rules.world.by_hand() as rows:
            rows.execute(
                "UPDATE answer SET state = 'Superseded'"
                " WHERE classified_by = ? AND author_role = ?",
                (str(annotator), Role.ANNOTATOR.value),
            )

        assert checks.learn().records == {}


def test_a_field_she_answered_that_no_expert_checked_counts_in_her_share_of_work(
    tmp_path: Path,
) -> None:
    """D-738: her escalated field, still Open, joins her checked random field as hard work."""
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        (male, *_) = checks.values(FieldRole.SEX)
        checked = checks.field(FieldRole.SEX, male)
        checks.answer(checked, expert, Role.EXPERT, male)
        checks.answer(checked, annotator, Role.ANNOTATOR, male)
        waiting = checks.field(FieldRole.SEX, male, state="Open")
        checks.escalate(waiting)
        checks.answer(waiting, annotator, Role.ANNOTATOR, male)

        record = checks.learn().records[(annotator, checks.rules.field(FieldRole.SEX))]

        assert (record.easy_fields, record.hard_fields) == (1, 1)


def test_a_field_without_a_checked_answer_of_hers_gets_no_figure(tmp_path: Path) -> None:
    """Her life stage, which no expert confirmed, keeps her role's starting value (D-695)."""
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        (male, *_) = checks.values(FieldRole.SEX)
        (adult, *_) = checks.values(FieldRole.LIFE_STAGE)
        sex = checks.field(FieldRole.SEX, male)
        checks.answer(sex, expert, Role.EXPERT, male)
        checks.answer(sex, annotator, Role.ANNOTATOR, male)
        checks.answer(checks.field(FieldRole.LIFE_STAGE, adult), annotator, Role.ANNOTATOR, adult)

        learned = checks.learn().learned

        assert set(learned) == {(annotator, checks.rules.field(FieldRole.SEX))}


def test_each_role_learns_its_own_pull_and_only_annotators_are_flagged(tmp_path: Path) -> None:
    """D-722 and D-960: two experts right on 10 fields, two annotators right on half of them.

    Pooled with the annotators, an expert's 10 of 10 at the others' two thirds would have a
    chance of 0.017 and be flagged.
    """
    with _checks(tmp_path) as checks:
        experts, annotators = _people(2), _people(2)
        male, female, *_ = checks.values(FieldRole.SEX)
        for index in range(10):
            field = checks.field(FieldRole.SEX, male)
            for expert in experts:
                checks.answer(field, expert, Role.EXPERT, male)
            for annotator in annotators:
                checks.answer(field, annotator, Role.ANNOTATOR, male if index % 2 else female)

        learned = checks.learn()

        averages = {(each.role, each.average) for each in learned.values().role_averages}
        assert averages == {(Role.ANNOTATOR, 0.5), (Role.EXPERT, 1.0)}
        assert learned.pulls[PeerGroup.EXPERTS].average == 1.0
        assert learned.flagged == frozenset()


def test_an_experts_figure_is_pulled_toward_the_experts_and_held_at_their_bound(
    tmp_path: Path,
) -> None:
    """D-722, D-708 and UC-47 E4: an expert right on 10 of 10 is held at 0.995.

    Pulled toward the annotator's half right, the expert would sit at the bound of 0.51, and the
    annotators' range would hold the expert at 0.99.
    """
    with _checks(tmp_path) as checks:
        experts, (annotator,) = _people(2), _people(1)
        male, female, *_ = checks.values(FieldRole.SEX)
        for index in range(10):
            field = checks.field(FieldRole.SEX, male)
            for expert in experts:
                checks.answer(field, expert, Role.EXPERT, male)
            checks.answer(field, annotator, Role.ANNOTATOR, male if index % 2 else female)

        learned = checks.learn().learned[(experts[0], checks.rules.field(FieldRole.SEX))]

        assert (learned.value, learned.at_bound) == (0.995, True)


def test_the_pull_reads_her_record_on_every_field_together(tmp_path: Path) -> None:
    """D-722: right on the sex and wrong on the life stage, she gives the annotators 0.5."""
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        (male, *_) = checks.values(FieldRole.SEX)
        adult, young, *_ = checks.values(FieldRole.LIFE_STAGE)
        for role, final, given in (
            (FieldRole.SEX, male, male),
            (FieldRole.LIFE_STAGE, adult, young),
        ):
            field = checks.field(role, final)
            checks.answer(field, expert, Role.EXPERT, final)
            checks.answer(field, annotator, Role.ANNOTATOR, given)

        assert checks.learn().pulls[PeerGroup.ANNOTATORS].average == 0.5


def test_her_unchecked_answers_leave_her_in_the_role_of_her_checked_ones(tmp_path: Path) -> None:
    """D-722: two answers as an expert on Open fields keep an annotator among the annotators.

    Her one checked answer is wrong, so the annotators' average reads 0 and not the starting
    0.80. The pull already leaves out a person without a checked answer, so her role among
    the people checked is what her unchecked answers could sway.
    """
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        male, female, *_ = checks.values(FieldRole.SEX)
        field = checks.field(FieldRole.SEX, male)
        checks.answer(field, expert, Role.EXPERT, male)
        checks.answer(field, annotator, Role.ANNOTATOR, female)
        for _ in range(2):
            waiting = checks.field(FieldRole.SEX, male, state="Open")
            checks.answer(waiting, annotator, Role.EXPERT, male)

        assert checks.learn().pulls[PeerGroup.ANNOTATORS].average == 0.0


def test_a_person_checked_as_often_in_each_role_is_learned_among_the_experts(
    tmp_path: Path,
) -> None:
    """Her answer as an expert and her answer as an annotator tie, and the tie goes to the experts.

    The annotators' pull then holds nobody and keeps the starting 0.80.
    """
    with _checks(tmp_path) as checks:
        expert, both = _people(2)
        (male, *_) = checks.values(FieldRole.SEX)
        for role in (Role.EXPERT, Role.ANNOTATOR):
            field = checks.field(FieldRole.SEX, male)
            checks.answer(field, expert, Role.EXPERT, male)
            checks.answer(field, both, role, male)

        pulls = checks.learn().pulls

        assert (pulls[PeerGroup.ANNOTATORS].average, pulls[PeerGroup.EXPERTS].average) == (
            0.80,
            1.0,
        )


def test_a_behaviour_answer_is_judged_value_by_value(tmp_path: Path) -> None:
    """UC-47 step 2 and D-688: walking and feeding on a field Final as walking is 1 right of 2."""
    with _checks(tmp_path) as checks:
        expert, both_values, one_value = _people(3)
        walking, feeding, *_ = checks.values(FieldRole.BEHAVIOUR)
        field = checks.field(FieldRole.BEHAVIOUR, walking)
        checks.answer(field, expert, Role.EXPERT, walking)
        checks.answer(field, both_values, Role.ANNOTATOR, walking, feeding)
        checks.answer(field, one_value, Role.ANNOTATOR, walking)

        records = checks.learn().records
        behaviour = ObservationFieldId(checks.rules.field(FieldRole.BEHAVIOUR))

        assert (records[(both_values, behaviour)].easy, records[(one_value, behaviour)].easy) == (
            Tally(1, 2),
            Tally(2, 2),
        )


def test_a_behaviour_value_is_judged_only_for_answers_given_once_it_joined_the_list(
    tmp_path: Path,
) -> None:
    """D-688 and D-886: grooming joins the list at minute 5, and walking at minute 0 is 1 of 1.

    The vote gives the answer of minute 0 no vote on grooming. The answer given at minute 5
    votes on it, so her walking alone is 1 right of 2.
    """
    with _checks(tmp_path) as checks:
        expert, before, at_addition = _people(3)
        (walking, *_) = checks.values(FieldRole.BEHAVIOUR)
        grooming = checks.add_value(FieldRole.BEHAVIOUR, minute=5)
        field = checks.field(FieldRole.BEHAVIOUR, walking, grooming)
        checks.answer(field, before, Role.ANNOTATOR, walking)
        checks.answer(field, at_addition, Role.ANNOTATOR, walking, minute=5)
        checks.answer(field, expert, Role.EXPERT, walking, grooming, minute=10)

        records = checks.learn().records
        behaviour = checks.rules.field(FieldRole.BEHAVIOUR)

        assert (records[(before, behaviour)].easy, records[(at_addition, behaviour)].easy) == (
            Tally(1, 1),
            Tally(1, 2),
        )


def test_a_retired_behaviour_value_still_judges_the_answers_given_to_it(tmp_path: Path) -> None:
    """UC-43 step 4 and D-241: feeding, retired once the field is Final, keeps counting.

    The vote still counts feeding, on which the field is Final, so the annotator's walking alone
    stays 1 right of 2.
    """
    with _checks(tmp_path) as checks:
        expert, annotator = _people(2)
        walking, feeding, *_ = checks.values(FieldRole.BEHAVIOUR)
        field = checks.field(FieldRole.BEHAVIOUR, walking, feeding)
        checks.answer(field, expert, Role.EXPERT, walking, feeding)
        checks.answer(field, annotator, Role.ANNOTATOR, walking)
        checks.retire(feeding)

        record = checks.learn().records[(annotator, checks.rules.field(FieldRole.BEHAVIOUR))]

        assert record.easy == Tally(1, 2)


@pytest.mark.parametrize("case", ["walking on not visible", "not visible on walking"])
def test_an_answer_of_another_kind_than_the_final_field_is_one_wrong_check(
    tmp_path: Path, case: str
) -> None:
    """UC-47 step 2: values against a behaviour Final as not visible, or the reverse, are 0 of 1.

    A third person names feeding, so a check value by value would find the annotator right on
    feeding.
    """
    with _checks(tmp_path) as checks:
        expert, annotator, other = _people(3)
        walking, feeding, *_ = checks.values(FieldRole.BEHAVIOUR)
        if case == "walking on not visible":
            field = checks.field(FieldRole.BEHAVIOUR, final_kind="not visible")
            checks.answer(field, expert, Role.EXPERT, kind="not visible")
            checks.answer(field, annotator, Role.ANNOTATOR, walking)
        else:
            field = checks.field(FieldRole.BEHAVIOUR, walking)
            checks.answer(field, expert, Role.EXPERT, walking)
            checks.answer(field, annotator, Role.ANNOTATOR, kind="not visible")
        checks.answer(field, other, Role.ANNOTATOR, feeding)

        record = checks.learn().records[(annotator, checks.rules.field(FieldRole.BEHAVIOUR))]

        assert record.easy == Tally(0, 1)


def test_a_value_named_only_by_an_answer_marked_not_blind_is_still_judged(tmp_path: Path) -> None:
    """D-744 and D-688: the not-blind answer checks nobody yet votes, so feeding takes part.

    The annotator left feeding out, as the Final field does, so she is right on 2 of 2.
    """
    with _checks(tmp_path) as checks:
        expert, seen, annotator = _people(3)
        walking, feeding, *_ = checks.values(FieldRole.BEHAVIOUR)
        field = checks.field(FieldRole.BEHAVIOUR, walking)
        checks.answer(field, expert, Role.EXPERT, walking)
        checks.answer(field, seen, Role.EXPERT, walking, feeding, blind=False)
        checks.answer(field, annotator, Role.ANNOTATOR, walking)

        record = checks.learn().records[(annotator, checks.rules.field(FieldRole.BEHAVIOUR))]

        assert record.easy == Tally(2, 2)
