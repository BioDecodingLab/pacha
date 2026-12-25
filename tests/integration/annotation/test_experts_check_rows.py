"""The experts' check over Annotation's real file, from the records that land (UC-47 V6).

Three annotators' agreeing answers make each field Final through the judge of the consensus rule,
and the check starts at the arrival that brings the Final sequences to the number set. Every
record lands behind the real bus, so a test chooses what arrived, what still waits and in which
order a computer receives it. The experts come from a fake of the people view.
"""

import random
import uuid
from collections.abc import Iterator
from collections.abc import Set as AbstractSet
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

import pytest

from pacha.annotation.experts_check import drawn_for_the_check
from pacha.annotation.experts_check_records import (
    CheckFollower,
    ExpertsChangeHandler,
    after_a_setting,
)
from pacha.annotation.subscriber import OrganisationSettingsHandler
from pacha.shared_kernel.enumerations import ExpertsCheckTrigger, FieldReaders, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId, SequenceId, SurveyId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation_records import created_field
from tests.support.bus import stamp_at
from tests.support.consensus import FakeExperts
from tests.support.experts_check_scene import ANNOTATORS, CheckComputer, CheckRecords

SEX, LIFE_STAGE, KIND = "Sexo", "Etapa de desarrollo", "Tipo de observación"
FIRST, SECOND, THIRD, FOURTH, FIFTH = (SequenceId(uuid.UUID(int=n)) for n in range(501, 506))
SPRING, AUTUMN = (SurveyId(uuid.UUID(int=n)) for n in (601, 602))
JOINS: Final = frozenset({ExpertsCheckTrigger.EXPERT_JOINS_OR_LEAVES})
CAMPAIGNS: Final = frozenset({ExpertsCheckTrigger.EVERY_CAMPAIGN})


@dataclass
class _Organisation:
    """An organisation with two experts, its records and the computer that receives them."""

    computer: CheckComputer
    records: CheckRecords
    experts: FakeExperts
    irene: PersonId
    bea: PersonId
    opening: list[Record]

    def final(self, *sequences: SequenceId) -> None:
        for sequence in sequences:
            self.computer.make_final(self.records, sequence)

    def drawn(self) -> list[AbstractSet[uuid.UUID]]:
        return [check.sequences for check in self.computer.checks()]


@contextmanager
def _founded(folder: Path) -> Iterator[_Organisation]:
    experts = FakeExperts()
    irene, bea = (experts.grant(Role.EXPERT, stamp_at(0)) for _ in range(2))
    records = CheckRecords()
    experts.organisation = records.organisation
    opening = records.opening()
    with CheckComputer.open(folder, experts) as computer:
        computer.land(*opening)
        yield _Organisation(computer, records, experts, irene, bea, opening)


def test_the_answer_that_completes_enough_sequences_starts_one_check_with_a_batch_for_each_expert(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=2, size=2))
        sex = computer.make_final(records, FIRST)
        stage = records.field_row(FIRST, computer.field(LIFE_STAGE))
        computer.land(stage)
        other = computer.make_final(records, SECOND)
        while_a_field_is_open = computer.checks()

        started = computer.land(*records.answers(stage))
        pacha.final(THIRD)

        (check,) = computer.checks()
        batches = computer.world.rows(
            "SELECT r.checked_by, r.is_experts_check, b.computed_difficulty, b.on_offer,"
            " b.coordinators_only, b.survey, substr(b.code, 1, 9) FROM review_batch r"
            " JOIN batch b ON b.id = r.id ORDER BY r.checked_by"
        )
        held = [computer.held_by(expert) for expert in (pacha.irene, pacha.bea)]

    assert while_a_field_is_open == []
    assert (check.whole, check.started, check.sequences) == (True, started, {FIRST, SECOND})
    assert batches == [
        (str(expert), 1, "easy", 0, 0, None, f"EXP-{started:%m%d}-")
        for expert in sorted([pacha.irene, pacha.bea], key=str)
    ]
    # Each expert answers every Final field of the drawn sequences, the first one's two included.
    assert held == [sorted(str(created_field(row)) for row in (sex, stage, other))] * 2


def test_the_draw_hashes_the_arrival_of_the_setting_and_of_the_answer_that_started_it(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer = pacha.computer
        set_at = computer.land(pacha.records.settings(needed=5, size=2))
        five = (FIRST, SECOND, THIRD, FOURTH, FIFTH)
        pacha.final(*five)
        started = stamp_at(computer.world.minutes)

        drawn = pacha.drawn()

    assert drawn == [frozenset(drawn_for_the_check(five, set_at, started, 2))]


def test_without_a_setting_the_check_waits_for_100_sequences_and_a_joining_starts_another(
    tmp_path: Path,
) -> None:
    # The rows of 99 Final sequences stand in the file, and the hundredth lands. One more
    # belongs to another organisation, which neither counts nor enters the draw.
    ready = [SequenceId(uuid.UUID(int=n)) for n in range(1001, 1100)]
    with _founded(tmp_path) as pacha:
        computer = pacha.computer
        founded = stamp_at(1)
        with computer.world.own.transaction() as connection:
            connection.executemany(
                "INSERT INTO final_sequence (sequence, organisation) VALUES (?, ?)",
                [(str(each), str(pacha.records.organisation)) for each in ready[:98]]
                + [(str(uuid.UUID(int=1200)), str(uuid.UUID(int=4)))],
            )
        pacha.final(ready[98])
        at_99 = computer.checks()
        pacha.final(FIRST, SECOND)

        # Other idle days leave the starting check in force, with the founding's arrival.
        computer.land(pacha.records.other_idle_days())
        ana = computer.join(pacha.records, pacha.experts)
        joined = stamp_at(computer.world.minutes)

        start, joining = computer.checks()

    assert at_99 == []
    assert start.sequences == {*ready, FIRST}
    assert joining.experts == {pacha.irene, pacha.bea, ana}
    assert joining.sequences == set(
        drawn_for_the_check([*ready, FIRST, SECOND], founded, joined, 100)
    )


def test_the_draw_leaves_out_the_sequences_whose_answers_someone_taking_part_showed(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=3, size=3))
        by_irene, by_other = (computer.make_final(records, each) for each in (FIRST, SECOND))
        outsider = PersonId(uuid.UUID(int=300))
        computer.land(records.shown(by_irene, pacha.irene), records.shown(by_other, outsider))

        pacha.final(THIRD)

        drawn = pacha.drawn()

    assert drawn == [{SECOND, THIRD}]


def test_a_removed_tracks_fields_neither_hold_the_sequence_back_nor_enter_a_batch(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=1))
        track = records.track(FIRST)
        on_track = records.field_row(FIRST, computer.field(SEX), track=track)
        open_on_track = records.field_row(FIRST, computer.field(LIFE_STAGE), track=track)
        computer.land(track, on_track, open_on_track, *records.answers(on_track))
        whole_sequence = computer.make_final(records, FIRST, KIND)
        while_the_track_stood = computer.checks()

        removed = computer.land(records.track_removal(track))

        starts = [check.started for check in computer.checks()]
        held = computer.held_by(pacha.irene)

    assert while_the_track_stood == []
    assert starts == [removed]
    assert held == [str(created_field(whole_sequence))]


def test_a_withdrawn_sequence_neither_counts_nor_enters_the_draw(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=2, size=5))
        pacha.final(FIRST)
        computer.land(records.withdrawal(FIRST), records.withdrawal(SECOND))
        pacha.final(SECOND, THIRD)
        with_one_left = computer.checks()

        pacha.final(FOURTH)

        drawn = pacha.drawn()

    assert (with_one_left, drawn) == ([], [{THIRD, FOURTH}])


def test_a_field_kept_to_fewer_readers_neither_counts_nor_enters_a_batch(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=5))
        for name, readers in (
            (SEX, FieldReaders.COORDINATORS_ONLY),
            (KIND, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS),
        ):
            computer.land(records.restriction(computer.field_columns(name), readers))
        computer.make_final(records, FIRST, SEX)
        restricted = records.field_row(SECOND, computer.field(KIND))
        # Irene showed answers that the check never asks, so she still answers the rest blind.
        computer.land(restricted, records.shown(restricted, pacha.irene))
        with_restricted_fields_alone = computer.checks()

        read_by_all = computer.make_final(records, SECOND, LIFE_STAGE)

        drawn, held = pacha.drawn(), computer.held_by(pacha.irene)

    assert with_restricted_fields_alone == []
    assert (drawn, held) == ([{SECOND}], [str(created_field(read_by_all))])


def test_a_restriction_that_arrives_takes_the_fields_final_sequences_out(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=2, size=5))
        computer.make_final(records, FIRST, SEX)
        computer.land(
            records.restriction(computer.field_columns(SEX), FieldReaders.COORDINATORS_ONLY)
        )

        for sequence in (SECOND, THIRD):
            computer.make_final(records, sequence, LIFE_STAGE)

        drawn = pacha.drawn()

    assert drawn == [{SECOND, THIRD}]


def test_a_restriction_that_makes_its_own_field_final_starts_no_check(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=2, size=5))
        computer.make_final(records, FIRST, LIFE_STAGE)
        sex = records.field_row(SECOND, computer.field(SEX))
        computer.land(sex, records.answers(sex)[0])

        # One agreeing answer makes the restricted sex Final (D-955), and a field that the check
        # never asks brings no second Final sequence to it (UC-47 V6).
        computer.land(
            records.restriction(computer.field_columns(SEX), FieldReaders.COORDINATORS_ONLY)
        )

        checks = computer.checks()
        ((state,),) = computer.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE sequence = ?", str(SECOND)
        )

    assert (state, checks) == ("Final", [])


def test_a_lifted_restriction_brings_the_field_back_into_the_check(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=2, size=5))
        sex = computer.field_columns(SEX)
        open_to_all = records.restriction(sex, FieldReaders.EVERY_MEMBER)
        kept = records.restriction(sex, FieldReaders.COORDINATORS_ONLY, after=open_to_all)
        computer.land(open_to_all, kept)
        # Only an answer from a person who may answer the restricted field counts (UC-02 E15),
        # so the three who answer it are coordinators too.
        for person in ANNOTATORS:
            computer.world.people.give(person, Role.ANNOTATOR, Role.COORDINATOR)
        computer.world.people.organisation = records.organisation
        for sequence in (FIRST, SECOND):
            computer.make_final(records, sequence, SEX)
        # The third sequence is Final only while the restriction leaves its open field out.
        computer.make_final(records, THIRD, LIFE_STAGE)
        computer.land(records.field_row(THIRD, computer.field(SEX)))
        while_restricted = computer.checks()

        lifted = computer.land(records.restriction(sex, FieldReaders.EVERY_MEMBER, after=kept))

        starts = [(check.started, check.sequences) for check in computer.checks()]

    assert (while_restricted, starts) == ([], [(lifted, {FIRST, SECOND})])


def test_an_expert_who_joins_or_leaves_after_the_start_starts_a_check(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records, experts = pacha.computer, pacha.records, pacha.experts
        computer.land(records.settings(needed=1, size=1, when=JOINS))
        computer.join(records, experts)
        before_the_start = computer.checks()
        pacha.final(FIRST)

        ana = computer.join(records, experts)
        computer.join(records, experts, Role.SPECIALIST)
        computer.leave(records, experts, pacha.irene)

        starts = [check.experts for check in computer.checks()]

    assert before_the_start == []
    # A specialist is no expert, so her grant between the two starts nothing.
    assert [pacha.irene in part for part in starts] == [True, True, False]
    assert [ana in part for part in starts] == [False, True, True]


def test_a_grant_starts_nothing_while_it_waits_on_its_authors_computer(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=5, when=JOINS))
        pacha.final(FIRST)
        _, grant = computer.grant(records, pacha.experts)

        computer.wait(grant)

        while_it_waits = pacha.drawn()
        computer.land(grant)
        once_it_arrived = pacha.drawn()

    assert (while_it_waits, once_it_arrived) == ([{FIRST}], [{FIRST}, {FIRST}])


def test_the_grants_of_one_file_handed_again_leave_its_check_as_it_was(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=5, when=JOINS))
        pacha.final(FIRST)
        joinings = [computer.grant(records, pacha.experts)[1] for _ in range(2)]
        joined = computer.land_in_one_file(*joinings)
        # A check that started again would draw the second sequence too.
        pacha.final(SECOND)
        before = database_digest(computer.world.own.connection)

        handler = ExpertsChangeHandler(computer.world.own, pacha.experts)
        with computer.world.own.transaction():
            for grant in joinings:
                handler.handle(grant, ArrivalKey(joined, grant.identifier))

        after = database_digest(computer.world.own.connection)

    assert after == before


def test_two_joinings_of_one_file_start_one_check_that_asks_each_expert_once(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        set_at = computer.land(records.settings(needed=5, size=2, when=JOINS))
        five = (FIRST, SECOND, THIRD, FOURTH, FIFTH)
        pacha.final(*five)
        (ana, first), (sol, second) = (computer.grant(records, pacha.experts) for _ in range(2))

        joined = computer.land_in_one_file(first, second)

        _, joining = computer.checks()
        batches = [len(computer.batches_of(each)) for each in (pacha.irene, pacha.bea, ana, sol)]

    assert joining.experts == {pacha.irene, pacha.bea, ana, sol}
    assert joining.sequences == set(drawn_for_the_check(five, set_at, joined, 2))
    # The two experts of the start hold its batch and one batch of the joinings' check.
    assert batches == [2, 2, 1, 1]


def test_a_later_answer_of_the_starts_file_leaves_the_check_as_it_stands(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=5))
        rows = [records.field_row(each, computer.field(SEX)) for each in (FIRST, SECOND)]
        answers = [records.answers(row) for row in rows]
        computer.land(*rows, *(answer for three in answers for answer in three[:2]))

        computer.land_in_one_file(*(three[2] for three in answers))

        drawn = pacha.drawn()

    # The second answer adds a Final sequence, which neither is a cause nor changes the experts.
    assert drawn == [{FIRST}]


def test_an_expert_who_leaves_in_the_file_of_the_start_receives_no_batch(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        ana = computer.join(records, pacha.experts)
        # The setting names no other cause, and the start still asks who stays after its file.
        computer.land(records.settings(needed=1, size=1))
        row = records.field_row(FIRST, computer.field(SEX))
        *earlier, last = records.answers(row)
        computer.land(row, *earlier)

        computer.land_in_one_file(last, computer.removal(records, pacha.experts, pacha.bea))

        (check,) = computer.checks()
        batches = [len(computer.batches_of(each)) for each in (pacha.irene, ana, pacha.bea)]

    assert (check.whole, check.experts, check.sequences) == (True, {pacha.irene, ana}, {FIRST})
    assert batches == [1, 1, 0]


@pytest.mark.parametrize("joining_first", [True, False])
def test_a_joining_and_a_campaign_of_one_file_share_one_check(
    tmp_path: Path, *, joining_first: bool
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        spring = records.batch(SPRING)
        computer.land(records.settings(needed=1, size=5, when=JOINS | CAMPAIGNS), spring)
        pacha.final(FIRST, SECOND)
        # The bus hands the records of one file in the order in which their author made them.
        if joining_first:
            ana, grant = computer.grant(records, pacha.experts)
            file = [grant, records.membership(spring, FIRST)]
        else:
            in_spring = records.membership(spring, FIRST)
            ana, grant = computer.grant(records, pacha.experts)
            file = [in_spring, grant]

        computer.land_in_one_file(*file)

        _, shared = computer.checks()

    assert (shared.whole, shared.surveys) == (True, {SPRING})
    assert (shared.sequences, ana in shared.experts) == ({FIRST, SECOND}, True)


def test_refused_records_hold_back_no_check(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=1))
        computer.land(
            records.make("OrganisationSettings", {}),
            records.field_row(FIRST, computer.field(LIFE_STAGE)),
            verdict=Verdict.NOT_COUNTED,
        )

        pacha.final(FIRST)

        drawn = pacha.drawn()

    assert drawn == [{FIRST}]


def test_a_joining_waits_until_the_final_sequences_reach_the_number_set(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=5, when=JOINS))
        pacha.final(FIRST)
        computer.land(records.settings(needed=3, size=5, when=JOINS))
        ana = computer.join(records, pacha.experts)
        pacha.final(SECOND)
        with_two = computer.checks()

        pacha.final(THIRD, FOURTH)

        checks = computer.checks()

    assert len(with_two) == 1
    assert [check.sequences for check in checks] == [{FIRST}, {FIRST, SECOND, THIRD}]
    assert ana in checks[1].experts


def test_a_joining_starts_nothing_once_a_coordinator_turned_that_cause_off(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=5, when=JOINS))
        pacha.final(FIRST)
        computer.land(records.settings(needed=2, size=5, when=JOINS))
        computer.join(records, pacha.experts)
        computer.land(records.settings(needed=2, size=5))
        computer.join(records, pacha.experts)

        pacha.final(SECOND)

        drawn = pacha.drawn()

    assert drawn == [{FIRST}]


def test_a_setting_starts_the_check_that_its_lower_number_makes_due(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        pacha.final(FIRST, SECOND, THIRD)
        spring = records.batch(SPRING)
        computer.land(spring, *(records.membership(spring, each) for each in (FIRST, SECOND)))
        computer.land(records.settings(needed=4))
        above_the_sequences = computer.checks()

        lowered = computer.land(records.settings(needed=2, when=CAMPAIGNS))

        (check,) = computer.checks()
        surveys = computer.batches_of(pacha.irene)

    assert above_the_sequences == []
    assert (check.whole, check.started, check.surveys) == (True, lowered, {SPRING})
    # The start serves the survey too, and still draws the sequence that the survey lacks.
    assert (check.sequences, surveys) == ({FIRST, SECOND, THIRD}, [None])


def test_a_setting_that_asks_each_campaign_checks_the_surveys_that_reached_the_number(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=2, size=5))
        pacha.final(FIRST, SECOND, THIRD)
        spring, autumn = records.batch(SPRING), records.batch(AUTUMN)
        computer.land(spring, autumn, records.membership(autumn, THIRD))
        computer.land(*(records.membership(spring, each) for each in (FIRST, SECOND)))
        foreign = SurveyId(uuid.UUID(int=603))
        with computer.world.own.transaction() as connection:
            for number in (1201, 1202):
                sequence = str(uuid.UUID(int=number))
                connection.execute(
                    "INSERT INTO final_sequence (sequence, organisation) VALUES (?, ?)",
                    (sequence, str(uuid.UUID(int=4))),
                )
                connection.execute(
                    "INSERT INTO final_sequence_surveys (survey, sequence) VALUES (?, ?)",
                    (str(foreign), sequence),
                )

        chosen = computer.land(records.settings(needed=2, size=5, when=CAMPAIGNS))

        checks = computer.checks()
        surveys = computer.world.rows(
            "SELECT DISTINCT b.survey FROM batch b JOIN review_batch r ON r.id = b.id"
            " WHERE b.code LIKE ? AND b.survey IS NOT NULL",
            f"EXP-{chosen:%m%d}-%",
        )

    # Another organisation's survey reached the number too, and it is no campaign of this one.
    campaign = checks[-1]
    assert (len(checks), campaign.whole, campaign.started) == (2, False, chosen)
    assert (campaign.surveys, campaign.sequences) == ({SPRING}, {FIRST, SECOND})
    assert surveys == [(str(SPRING),)]


def test_one_setting_starts_one_check_for_every_survey_that_reached_the_number(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=5))
        pacha.final(FIRST, SECOND, THIRD)
        spring, autumn = records.batch(SPRING), records.batch(AUTUMN)
        computer.land(spring, autumn)
        computer.land(records.membership(spring, FIRST), records.membership(autumn, SECOND))

        computer.land(records.settings(needed=1, size=5, when=CAMPAIGNS))

        _, campaigns = computer.checks()
        surveys = computer.batches_of(pacha.irene)

    assert (campaigns.whole, campaigns.surveys) == (False, {SPRING, AUTUMN})
    assert (campaigns.sequences, surveys) == ({FIRST, SECOND}, [None, None])


def test_one_file_that_completes_two_campaigns_starts_one_check_for_both(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=5, when=CAMPAIGNS))
        pacha.final(FIRST, SECOND, THIRD)
        spring, autumn = records.batch(SPRING), records.batch(AUTUMN)
        computer.land(spring, autumn)

        computer.land_in_one_file(
            records.membership(spring, FIRST), records.membership(autumn, SECOND)
        )

        _, campaigns = computer.checks()

    assert (campaigns.whole, campaigns.surveys) == (False, {SPRING, AUTUMN})
    assert campaigns.sequences == {FIRST, SECOND}


def test_one_arrival_starts_one_check_for_the_start_and_every_campaign_due(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        spring, autumn = records.batch(SPRING), records.batch(AUTUMN)
        computer.land(records.settings(needed=2, size=5, when=CAMPAIGNS), spring, autumn)
        # Batches of both surveys hold both sequences, so each survey counts both (D-609).
        for batch in (spring, autumn):
            computer.land(*(records.membership(batch, each) for each in (FIRST, SECOND)))

        pacha.final(FIRST, SECOND)
        computer.land(records.membership(spring, THIRD))
        pacha.final(THIRD)

        (check,) = computer.checks()
        batches = computer.world.rows(
            "SELECT b.survey FROM review_batch r JOIN batch b ON b.id = r.id"
        )

    assert (check.whole, check.surveys) == (True, {SPRING, AUTUMN})
    assert batches == [(None,)] * 2


def test_a_campaign_counts_a_final_sequence_from_the_arrival_that_puts_it_in_the_survey(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=5, when=CAMPAIGNS))
        pacha.final(FIRST, SECOND)
        spring, autumn = records.batch(SPRING), records.batch(AUTUMN)

        # One batch arrives before its membership, and the other after it.
        in_spring = computer.land(spring, records.membership(spring, FIRST))
        in_autumn = computer.land(records.membership(autumn, SECOND), autumn)

        campaigns = [(check.surveys, check.started) for check in computer.checks()[1:]]

    assert campaigns == [({SPRING}, in_spring), ({AUTUMN}, in_autumn)]


def test_a_change_of_another_setting_keeps_who_takes_part_and_what_the_draw_hashes(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records, experts = pacha.computer, pacha.records, pacha.experts
        ana = computer.join(records, experts)
        chosen = frozenset({pacha.irene, pacha.bea, ana})
        setting = records.settings(needed=5, size=2, experts=chosen)
        set_at = computer.land(setting)
        joiner = computer.join(records, experts)
        computer.land(records.settings(idle_days=20, after=setting))
        five = (FIRST, SECOND, THIRD, FOURTH, FIFTH)
        pacha.final(*five)
        started = stamp_at(computer.world.minutes)

        (check,) = computer.checks()

    assert check.experts == {*chosen, joiner}
    assert check.sequences == set(drawn_for_the_check(five, set_at, started, 2))


def test_the_same_check_set_again_leaves_out_the_expert_whom_the_coordinator_could_choose(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as pacha:
        computer, records, experts = pacha.computer, pacha.records, pacha.experts
        chosen = frozenset({pacha.irene, pacha.bea, computer.join(records, experts)})
        computer.land(records.settings(needed=1, size=1, experts=chosen))
        computer.join(records, experts)
        computer.land(records.settings(needed=1, size=1, experts=chosen))

        pacha.final(FIRST)

        (check,) = computer.checks()

    assert check.experts == chosen


def test_one_expert_alone_starts_a_check_that_draws_nothing(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        computer, records = pacha.computer, pacha.records
        computer.land(records.settings(needed=1, size=1))
        computer.leave(records, pacha.experts, pacha.bea)

        pacha.final(FIRST)

        (check,) = computer.checks()

    assert (check.experts, check.sequences) == ({pacha.irene}, set())


def test_the_reaction_names_the_follow_up_beside_the_handler(tmp_path: Path) -> None:
    with _founded(tmp_path) as pacha:
        own = pacha.computer.world.own
        followed = CheckFollower.over(OrganisationSettingsHandler, after_a_setting, own)

        reaction = followed.reaction

    # A file kept by a release without the follow-up replays every record once, by this name.
    assert reaction == (
        "pacha.annotation.subscriber.OrganisationSettingsHandler followed by after_a_setting"
    )


@dataclass(frozen=True)
class _Common:
    """The records of a check over two sequences that one survey asks, by name.

    Attributes:
        named: Each record, in arrival order; the last answer of the first sequence comes last.
    """

    named: dict[str, Record]

    @classmethod
    def of(cls, pacha: _Organisation) -> Self:
        computer, records = pacha.computer, pacha.records
        spring, track = records.batch(SPRING), records.track(FIRST)
        first, second = (records.field_row(each, computer.field(SEX)) for each in (FIRST, SECOND))
        answers = [*records.answers(second), *records.answers(first)]
        named = {
            "settings": records.settings(needed=2, size=5, when=CAMPAIGNS | JOINS),
            "batch": spring,
            "first in the batch": records.membership(spring, FIRST),
            "second in the batch": records.membership(spring, SECOND),
            "first in a batch without a survey": records.membership(pacha.opening[1], FIRST),
            "first": first,
            "second": second,
            "track": track,
            "field on the track": records.field_row(FIRST, computer.field(LIFE_STAGE), track=track),
            "removal": records.track_removal(track),
            "shown": records.shown(first, pacha.irene),
            "restriction": records.restriction(
                computer.field_columns(SEX), FieldReaders.COORDINATORS_ONLY
            ),
            **{f"answer {place}": answer for place, answer in enumerate(answers)},
        }
        return cls(named)

    def without(self, *names: str) -> list[Record]:
        return [record for name, record in self.named.items() if name not in names]


_ALTERING: Final = ("field on the track", "removal", "shown", "restriction")


@pytest.mark.parametrize(
    ("waiting", "arrived_too", "starts"),
    [
        ("shown", (), [({FIRST, SECOND}, {SPRING})]),
        ("restriction", (), [({FIRST, SECOND}, {SPRING})]),
        ("field on the track", (), [({FIRST, SECOND}, {SPRING})]),
        ("batch", (), [({FIRST, SECOND}, set())]),
        ("first in the batch", (), [({FIRST, SECOND}, set())]),
        # The track's open field holds the first sequence back until the removal arrives.
        ("removal", ("field on the track",), []),
    ],
)
def test_a_record_that_waits_on_one_computer_changes_no_check_there(
    tmp_path: Path,
    waiting: str,
    arrived_too: tuple[str, ...],
    starts: list[tuple[set[uuid.UUID], set[uuid.UUID]]],
) -> None:
    with (
        _founded(tmp_path / "author") as pacha,
        CheckComputer.open(tmp_path / "other", pacha.experts) as other,
    ):
        author = pacha.computer
        other.land(*pacha.opening)
        common = _Common.of(pacha)
        left_out = set(_ALTERING) - set(arrived_too) | {waiting}
        *arrived, last = common.without(*left_out)
        author.wait(common.named[waiting])
        for computer in (author, other):
            computer.land(*arrived)
        for computer in (author, other):
            computer.land(last)
        while_it_waits = [computer.checks() for computer in (author, other)]

        for computer in (author, other):
            computer.land(common.named[waiting])

        digests = {database_digest(each.world.own.connection) for each in (author, other)}

    assert [[(each.sequences, each.surveys) for each in found] for found in while_it_waits] == [
        starts,
        starts,
    ]
    assert len(digests) == 1


@pytest.mark.parametrize("seed", [None, 1, 2])
def test_records_that_come_in_another_order_leave_the_same_checks(
    tmp_path: Path, seed: int | None
) -> None:
    with (
        _founded(tmp_path / "live") as pacha,
        CheckComputer.open(tmp_path / "late", pacha.experts) as late,
    ):
        live, records = pacha.computer, pacha.records
        common = _Common.of(pacha)
        third = records.field_row(THIRD, live.field(LIFE_STAGE))
        # The removal starts the first check, of the whole organisation and the survey, and a
        # joining starts the second. The records after them take every sequence out of the Final
        # ones, one of them by a field that is still open.
        live.land(*common.without("removal", "shown", "restriction"))
        live.land(common.named["shown"], common.named["removal"])
        live.join(records, pacha.experts)
        live.land(
            third,
            *records.answers(third),
            records.withdrawal(THIRD),
            records.field_row(SECOND, live.field(LIFE_STAGE)),
            common.named["restriction"],
        )
        received = [
            pacha_arrival.record for _, pacha_arrival in sorted(live.world.history.arrivals.items())
        ]
        order = list(reversed(range(len(received))))
        if seed is not None:
            random.Random(seed).shuffle(order)  # noqa: S311  # nosec B311  # An order, not a secret.
        late.world.receive(received, order)

        drawn = pacha.drawn()
        digests = {database_digest(each.world.own.connection) for each in (live, late)}

    assert drawn == [{SECOND}, {SECOND}]
    assert len(digests) == 1
