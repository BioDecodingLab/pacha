"""The report of an exchange lists the fields that it changed, over running cores (#1091).

Teo answers the three sequences of a batch while his computer exchanges nothing, and Iker and Nadia
answer the same ones on their own computers. Each person has a running core, which reaches the
organisation's folder on a network drive through rclone's local-folder remote. The cores' clocks
start no exchange, so the test decides which records each one brings (UC-10 main.2). The people are
invented.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.dtos import (
    ExchangeReport,
    ExchangeStatus,
    FieldStateChange,
)
from pacha.shared_kernel.enumerations import ExchangeOutcome, FieldState, Role
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from tests.support.core_without_ticks import break_second_download
from tests.support.main_journey import (
    ANIMAL,
    ANNOTATORS,
    CARD,
    ObservationType,
    answer_each_sequence,
    answer_next_sequence,
    offer_the_card,
    take_the_batch,
)
from tests.support.organisation_members import (
    NOTARY_LISTINGS,
    Member,
    found_organisation,
    sign_up_members,
)
from tests.support.running_cores import Computers, playing

_SEQUENCES: Final = 3


@dataclass(frozen=True)
class _Team:
    """Three annotators who took one batch, whose computers exchange only when the test says.

    Attributes:
        nadia: The annotator who answers last.
        iker: The annotator who answers first and draws the box of each animal.
        teo: The annotator whose reports the test reads.
        field: The observation type, the one field that the batch asks.
        taken: The assignment of each annotator.
    """

    nadia: Member
    iker: Member
    teo: Member
    field: ObservationType
    taken: Mapping[PersonId, AssignmentId]

    def answer_as(self, annotator: Member) -> None:
        """Let an annotator say that each sequence shows an animal; the answers wait there."""
        animals = (self.field.chosen(ANIMAL),) * _SEQUENCES
        answer_each_sequence(annotator, self.taken[annotator.person], animals)


def _taken_batch(computers: Computers, folder: Path) -> _Team:
    founder = found_organisation(computers)
    members = sign_up_members(computers, founder, folder, dict.fromkeys(ANNOTATORS, Role.ANNOTATOR))
    nadia, iker, teo = (members[name] for name in ANNOTATORS)
    _, field = offer_the_card(founder, folder / "cards" / CARD)
    founder.computer.finished_work(founder.person)
    taken = {member.person: take_the_batch(member) for member in (nadia, iker, teo)}
    return _Team(nadia, iker, teo, field, taken)


def _changed_fields(member: Member) -> tuple[FieldStateChange, ...]:
    report = member.call("get_exchange_report", member=member.person)
    assert isinstance(report, ExchangeReport)
    return report.fields_changed


def test_the_next_exchange_of_an_annotator_lists_each_field_that_became_final(
    tmp_path: Path,
) -> None:
    with playing(tmp_path, listings=NOTARY_LISTINGS, ticks=False) as computers:
        team = _taken_batch(computers, tmp_path)
        nadia, iker, teo = team.nadia, team.iker, team.teo
        team.answer_as(iker)
        iker.synchronise()
        teo.synchronise()
        after_one_answer = _changed_fields(teo)
        needed = [
            teo.call("list_field_needs", annotator=teo.person, sequence=change.sequence)
            for change in after_one_answer
        ]

        team.answer_as(teo)
        nadia.synchronise()
        team.answer_as(nadia)
        nadia.synchronise()
        teo.synchronise()
        after_three = _changed_fields(teo)
        teo.synchronise()
        after_nothing_new = _changed_fields(teo)

    assert [(change.state, change.final_value) for change in after_one_answer] == [
        (FieldState.OPEN, None)
    ] * _SEQUENCES
    # The report says what each Open field still needs, as her batch does (UC-02 main.1).
    assert [[change.still_needed] for change in after_one_answer] == needed
    assert len({change.sequence for change in after_three}) == _SEQUENCES
    assert [
        (change.observation_field, change.state, change.final_value) for change in after_three
    ] == [(team.field.field, FieldState.FINAL, "Animal")] * _SEQUENCES
    assert after_nothing_new == ()


def test_the_exchange_after_a_stopped_one_lists_the_fields_that_both_made_final(
    tmp_path: Path,
) -> None:
    with playing(tmp_path, listings=NOTARY_LISTINGS, ticks=False) as computers:
        team = _taken_batch(computers, tmp_path)
        nadia, iker, teo = team.nadia, team.iker, team.teo
        team.answer_as(iker)
        iker.synchronise()
        team.answer_as(teo)
        teo.synchronise()
        nadia.synchronise()
        # Nadia's first file holds two answers, and her second file the third one.
        for answers in (_SEQUENCES - 1, 1):
            for _ in range(answers):
                answer_next_sequence(nadia, team.taken[nadia.person], team.field.chosen(ANIMAL))
            nadia.synchronise()

        # Her first file reaches Teo's computer, and the connection drops before the second does.
        break_second_download(teo.computer.folder)
        teo.synchronise()
        stopped = teo.call("get_exchange_status", member=teo.person)
        teo.synchronise()
        after_the_next = _changed_fields(teo)

    assert isinstance(stopped, ExchangeStatus)
    assert stopped.outcome is ExchangeOutcome.STOPPED_HALFWAY
    assert [
        (change.observation_field, change.state, change.final_value) for change in after_the_next
    ] == [(team.field.field, FieldState.FINAL, "Animal")] * _SEQUENCES
