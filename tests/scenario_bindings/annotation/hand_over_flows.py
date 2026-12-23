"""The steps of the flows of UC-07 that replace, cancel or discard the work of an assignment.

A coordinator reads the answers of a person beside the others' (UC-07 V1.1, V2.1, V5.1), then
replaces her, cancels her assignment or discards some of her answers. Each flow arranges its
people and answers through the service, as the flows of ``assign_flows`` do, reads the summary and
the list of answers that the queries of task Q-A6 give, and carries out the act through the
commands of the module. The person whose assignment changed reads why through
``get_assignment_notice`` (UC-02 E4.1, E9.1), and the person newly named finds her assignment
through ``get_open_assignment`` (UC-01 main.4). Two kinds of step report their flow pending: a step
that moves the media waits for Media's part of the core, which this world does not hold, and the
step that tells the other authors waits for the audience of the Desktop shell's notice of a
reopened field, which no merged task built.
"""

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Final, NoReturn

from pacha.annotation.service import Annotation
from pacha.shared_kernel.dtos import AnswerSummary, AssignmentNotice, BatchNaming, NamedPerson
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    DiscardSuggestion,
    NoticeKind,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    ObservationFieldId,
    PersonId,
)
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.assign_flows import DAY, MEDIA_WAIT, AssignFlows
from tests.support.answering import chose
from tests.support.answers import given_value
from tests.support.offer_scene import MEDIA_BYTES, OfferScene

_REASON: Final = "does not answer"
"""The reason that Alma gives when she replaces the assignment of a silent person."""
_CANCELLATION: Final = "stopped volunteering without handing the batch back"
"""The reason that Alma gives when she cancels the assignment of Tobias."""
_SILENT_ANSWERS: Final = 2
"""How many of its 3 sequences the silent person of V1 answered."""
_AUDIENCE_WAIT: Final = (
    "the audience of the Desktop shell's notice of a reopened field,"
    " NoticeAudience.reopened_fields, which only NobodyKnown answers until PACHA's start composes"
    " the port from the views (D-943)"
)
"""What the step that tells the other authors of a reopened count waits for."""
_TOBIAS_ANSWERS: Final = 30
"""How many of the 40 sequences of V2 Tobias answered before he stopped volunteering."""
_SEQUENCES_OF_V5: Final = 50
_OTHERS_OF_V5: Final = ("Ana", "Bruno", "Cleo")
"""The people who answered beside Iker in V5; the scenario speaks of «the others» only."""
_DISAGREE_ON_SPECIES: Final = 5
"""On how many sequences Iker names another species than the others' leading one, for 90%."""
_DISAGREE_ON_COUNT: Final = 21
"""On how many sequences Iker gives another count than the others' leading one, for 58%."""
_SPLIT_FROM: Final = 30
"""From which sequence on Cleo answers otherwise than Ana and Bruno, for the others' 92%."""
_CLEO_ANSWERED: Final = 40
"""How many sequences Cleo answered; the batch still waits for her on the others."""


@dataclass
class HandOverFlows:  # pylint: disable=too-many-public-methods  # One method for each step.
    """The world of the flows that replace, cancel or discard an assignment.

    Attributes:
        flows: The world of the flows that assign batches, whose people and batches it shares.
        shown: What the last When step read, by what it read.
        answered_at: When the person under review last answered.
    """

    flows: AssignFlows
    shown: dict[str, Any] = field(default_factory=dict)
    answered_at: Any = None

    @property
    def _service(self) -> Annotation:
        return self.flows.world.service

    def _alma(self) -> PersonId:
        return self.flows.scene.people["Alma"]

    def _person(self, name: str) -> PersonId:
        return self.flows.scene.people[name]

    def _code(self, name: str) -> str:
        return next(key[1] for key in self.flows.assignments if key[0] == name)

    def _held(self, name: str) -> AssignmentId:
        return self.flows.assignments[(name, self._code(name))]

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of {step.use_case} has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def _dispatch(self, table: tuple[tuple[re.Pattern[str], str], ...], step: Step) -> bool:
        for pattern, handler in table:
            if (found := pattern.fullmatch(step.text)) is not None:
                return bool(getattr(self, handler)(found, step))
        return self._unknown(step)

    # --- Given

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        if not step.text.startswith(("an organisation", "coordinator")):
            self._dispatch(_GIVEN, step)
        else:
            self.flows.given(step)

    def _silent_holder(self, found: re.Match[str], step: Step) -> None:
        # The person and two others hold the batch and answer its first two sequences, and the
        # others answer the third one too. The scenario speaks of «the others» without naming
        # them, so the scene gives the batch two annotators who answered as she did.
        del step
        name, code = found[1], found[2]
        self.flows.batch(code, sequences=3)
        for each in (name, "Ana", "Bruno"):
            self.flows.hold(each, code)
        for index in range(3):
            for each in ("Ana", "Bruno"):
                self.flows.answer(each, code, index, "tapir", land=False)
        for index in range(_SILENT_ANSWERS):
            self.flows.answer(name, code, index, "tapir", land=False)
        self.flows.answering.land_all()
        self.answered_at = self.flows.world.clock.now()

    def _told_silent(self, found: re.Match[str], step: Step) -> None:
        del step
        # The notice counts the days since her last answer, so the clock moves by the days of the
        # notice in force (UC-07 V6, V7).
        self.flows.world.clock.advance(14 * DAY)
        silent = self._service.list_silent_assignments(self._alma())
        assert self._held(found[1]) in {each.assignment for each in silent}, "no notice for her"

    def _batch_of(self, found: re.Match[str], step: Step) -> None:
        del step
        self.flows.batch(found[1], sequences=int(found[2]))

    def _three_hold_the_batch(self, found: re.Match[str], step: Step) -> None:
        del step
        code = next(iter(self.flows.batches))
        for name in found.groups():
            self.flows.hold(name, code)

    def _stopped(self, found: re.Match[str], step: Step) -> None:
        # Tobias answered the first 30 sequences, and so did the two others, who then went on.
        del step
        code = next(iter(self.flows.batches))
        for name in (found[1], "Wanda", "Iker"):
            for index in range(_TOBIAS_ANSWERS):
                self.flows.answer(name, code, index, "tapir", land=False)
        self.flows.answering.land_all()

    def _completed(self, found: re.Match[str], step: Step) -> None:
        # Iker, Ana and Bruno answered the 50 sequences of a batch that asks a species and a
        # count, and Cleo the first 40. Cleo parts from Ana and Bruno on 10 of them, so the
        # others match each other in 92% of their comparisons. Iker gives another species on 5
        # sequences and another count on 21, which gives his 90% and 58%. On the 10 sequences
        # that Cleo has not answered, only Iker's answer makes three that agree.
        del step
        scene = self.flows.scene
        offer = scene.annotation_batch(sequences=_SEQUENCES_OF_V5, fields=2)
        self.flows.batches[found[2]] = offer
        self.flows.world.media.sizes[offer.batch] = MEDIA_BYTES
        OfferScene(scene).describe(offer.sequences)
        species, count = offer.fields
        with self.flows.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = 'number' WHERE id = ?", (str(count),)
            )
        for name in (found[1], *_OTHERS_OF_V5):
            self.flows.hold(name, found[2])
        for index in range(_SEQUENCES_OF_V5):
            for name in (found[1], *_OTHERS_OF_V5):
                if name == _OTHERS_OF_V5[-1] and index >= _CLEO_ANSWERED:
                    continue
                kind, number = self._answer_of(name, index, found[1])
                self.flows.answering.answer(
                    self._person(name),
                    self.flows.assignments[(name, found[2])],
                    offer.sequences[index],
                    chose(species, self.flows.value(offer, kind)),
                    given_value(count, number),
                    land=False,
                )
        self.flows.answering.land_all()
        self._service.end_batch(
            self._person(found[1]), self.flows.assignments[(found[1], found[2])]
        )
        self.flows.answering.land_all()

    @staticmethod
    def _answer_of(name: str, index: int, person: str) -> tuple[str, str]:
        if name == person:
            return (
                "fox" if index < _DISAGREE_ON_SPECIES else "tapir",
                "1" if index < _DISAGREE_ON_COUNT else "2",
            )
        if name == _OTHERS_OF_V5[-1] and index >= _SPLIT_FROM:
            return "deer", "3"
        return "tapir", "2"

    def _still_wait(self, found: re.Match[str], step: Step) -> None:
        del found, step
        batch = next(iter(self.flows.batches.values())).batch
        (need,) = self._service.list_batch_needs(self._alma(), {batch})
        assert need.answers_needed > 0, "every field of the batch is Final"

    def _learns(self, found: re.Match[str], step: Step) -> None:
        del found, step  # What Alma learns happens outside PACHA.

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self._dispatch(_WHEN, step)

    def _reads(self, name: str, *, replacement: str | None) -> None:
        # The screen of the replacement reads the last answer, the summary and the answers of
        # the person, then opens the answers of the first sequence and of one field of the second,
        # which the coordinator reads on purpose (UC-52 step 4, D-1018).
        service, held, alma = self._service, self._held(name), self._alma()
        offer = self.flows.batches[self._code(name)]
        self.shown = {
            "summary": service.get_answer_summary(alma, held),
            "answers": service.list_person_answers(alma, self._person(name), held),
        }
        if replacement is not None:
            named = NamedPerson(person=self._person(replacement), time_limit=None)
            naming = BatchNaming(batch=offer.batch, people=frozenset({named}))
            self.shown["last"] = service.get_last_answer(alma, held)
            self.shown["refused"] = service.list_refused_people(alma, {naming}, held)
        flows = self.flows
        row = flows.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? LIMIT 1",
            str(offer.sequences[1]),
        )
        service.open_sequence_answers(alma, offer.sequences[0])
        service.open_field_answers(alma, {FieldOfASequenceId(uuid.UUID(str(row[0][0])))})
        flows.answering.land_all()

    def _selects_to_replace(self, found: re.Match[str], step: Step) -> None:
        del step
        self.flows.scene.person(found[3], Role.ANNOTATOR)
        self._reads(found[1], replacement=found[3])

    def _selects_to_cancel(self, found: re.Match[str], step: Step) -> None:
        del step
        self._reads(found[1], replacement=None)

    def _selects_to_discard(self, found: re.Match[str], step: Step) -> None:
        del step
        self._reads(found[1], replacement=None)

    def _keeps_and_confirms(self, found: re.Match[str], step: Step) -> None:
        del found
        name = "Oscar" if step.flow == "V1" else "Tobias"
        held = self._held(name)
        if step.flow == "V1":
            self._service.reassign_assignment(
                self._alma(), held, self._person("Greta"), _REASON, set()
            )
        else:
            self._service.cancel_assignment(self._alma(), held, _CANCELLATION, set())
        self.flows.answering.land_all()

    def _discards_counts(self, found: re.Match[str], step: Step) -> None:
        del found, step
        self.shown["final_counts"] = self._final_counts()
        offer = next(iter(self.flows.batches.values()))
        self._service.discard_assignment_answers(
            self._alma(),
            self._held("Iker"),
            "Iker counted from the wrong photos",
            {offer.fields[1]},
        )
        self.flows.answering.land_all()

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        return self._dispatch(_THEN, step)

    def _last_answer_shown(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        last = self.shown["last"]
        return bool(last.answered_at == self.answered_at and not last.within_notice_days)

    def _summary(self) -> AnswerSummary:
        summary: AnswerSummary = self.shown["summary"]
        return summary

    def _as_often(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        fields = self._summary().fields
        return bool(fields) and all(each.person_match == each.others_match for each in fields)

    def _suggests_keeping(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        fields = self._summary().fields
        return bool(fields) and all(each.suggestion is DiscardSuggestion.KEEP for each in fields)

    def _state_of(self, name: str) -> list[tuple[object, ...]]:
        return self.flows.world.rows(
            "SELECT state FROM assignment WHERE id = ?", str(self._held(name))
        )

    def _closes_as(self, found: re.Match[str], step: Step) -> bool:
        del step
        return self._state_of(found[1]) == [(AssignmentState.REASSIGNED.value,)]

    def _closes_as_cancelled(self, found: re.Match[str], step: Step) -> bool:
        del step
        return self._state_of(found[1]) == [(AssignmentState.CANCELLED.value,)]

    def _receives(self, found: re.Match[str], step: Step) -> bool:
        del step
        offer = self.flows.batches[self._code("Oscar")]
        rows = self.flows.world.rows(
            "SELECT a.state FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " WHERE a.holder = ? AND b.batch = ?",
            str(self._person(found[1])),
            str(offer.batch),
        )
        return rows == [(AssignmentState.ISSUED.value,)]

    def _notice_of(self, name: str) -> AssignmentNotice:
        # The screen of a person whose assignment changed asks for its notice (UC-02 E4.1, E9.1).
        return self._service.get_assignment_notice(self._person(name), self._held(name))

    def _tells_replacement(self, found: re.Match[str], step: Step) -> bool:
        # Oscar reads that his assignment was replaced and why, and Greta finds her new one on her
        # own screen (UC-02 E4.1, UC-01 main.4).
        del step
        notice = self._notice_of(found[1])
        offer = self.flows.batches[self._code(found[1])]
        return (
            notice.kind is NoticeKind.REPLACED
            and notice.reason == _REASON
            and self.flows.finds_issued(found[2], offer.batch)
        )

    def _tells_cancelled(self, found: re.Match[str], step: Step) -> bool:
        # Tobias reads that Alma cancelled his assignment, with her reason (UC-02 E9.1).
        del step
        notice = self._notice_of(found[1])
        return notice.kind is NoticeKind.ASSIGNMENT_CANCELLED and notice.reason == _CANCELLATION

    def _answers_stay(self, found: re.Match[str], step: Step) -> bool:
        # The answers of the person still count after her assignment closed, and the summary
        # counts one for each of the sequences she answered.
        del step
        held = self._held(found[1])
        summary = self._service.get_answer_summary(self._alma(), held)
        listed = self._service.list_person_answers(self._alma(), self._person(found[1]), held)
        return summary.answer_count == _SILENT_ANSWERS == len(listed)

    def _media_move(self, found: re.Match[str], step: Step) -> NoReturn:
        code = self._code(found[1])
        assert not self.flows.wanted(found[1], code), "the module still wants the media for him"
        assert self.flows.wanted(found[2], code), "the module does not want the media for her"
        self.flows.pend(step, MEDIA_WAIT)

    def _media_leave(self, found: re.Match[str], step: Step) -> NoReturn:
        assert not self.flows.wanted(found[1], self._code(found[1])), "the module still wants it"
        self.flows.pend(step, MEDIA_WAIT)

    def _answered_figure(self, found: re.Match[str], step: Step) -> bool:
        del step
        summary = self._summary()
        sequences = {each.sequence_field for each in self.shown["answers"]}
        return summary.answer_count == 2 * int(found[1]) and len(sequences) == 2 * int(found[1])

    def _figures(self, observation_field: ObservationFieldId, own: int, others: int) -> bool:
        (agreement,) = (each for each in self._summary().fields if each.field == observation_field)
        return (
            round(100 * agreement.person_match),
            round(100 * (agreement.others_match or 0)),
        ) == (
            own,
            others,
        )

    def _species_figures(self, found: re.Match[str], step: Step) -> bool:
        del step
        offer = next(iter(self.flows.batches.values()))
        return self._figures(offer.fields[0], int(found[1]), int(found[2]))

    def _count_figures(self, found: re.Match[str], step: Step) -> bool:
        del step
        offer = next(iter(self.flows.batches.values()))
        return self._figures(offer.fields[1], int(found[1]), int(found[2]))

    def _suggests_counts(self, found: re.Match[str], step: Step) -> bool:
        del found, step
        offer = next(iter(self.flows.batches.values()))
        found_suggestions = {each.field: each.suggestion for each in self._summary().fields}
        return found_suggestions == {
            offer.fields[0]: DiscardSuggestion.KEEP,
            offer.fields[1]: DiscardSuggestion.DISCARD,
        }

    def _final_counts(self) -> set[str]:
        # The count of each sequence of the batch that is Final now, by the row of the field.
        offer = next(iter(self.flows.batches.values()))
        rows = self.flows.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ? AND state = 'Final'",
            str(offer.fields[1]),
        )
        return {str(row[0]) for row in rows}

    def _counts_discarded(self, found: re.Match[str], step: Step) -> bool:
        # Iker reads that the counts of his Complete assignment no longer count (UC-02 E4.1, C89).
        del found, step
        offer = next(iter(self.flows.batches.values()))
        held = str(self._held("Iker"))
        rows = self.flows.world.rows(
            "SELECT f.field, COUNT(*) FROM discard_discarded_answers d"
            " JOIN answer a ON a.id = d.answer JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE a.assignment = ? GROUP BY f.field",
            held,
        )
        assert rows == [(str(offer.fields[1]), _SEQUENCES_OF_V5)], (
            "the counts are not all discarded"
        )
        notice = self._notice_of("Iker")
        return notice.kind is NoticeKind.COMPLETED and not notice.answers_counted

    def _count_stops_being_final(self, found: re.Match[str], step: Step) -> bool:
        # The counts that Final needed the answer of Iker for are those of the sequences that
        # Cleo has not answered, since only Iker's agreement gave them three answers.
        del found, step
        offer = next(iter(self.flows.batches.values()))
        unanswered = {str(each) for each in offer.sequences[_CLEO_ANSWERED:]}
        rows = self.flows.world.rows(
            "SELECT id, sequence FROM field_of_a_sequence WHERE field = ?", str(offer.fields[1])
        )
        needed = {str(row[0]) for row in rows if str(row[1]) in unanswered}
        stopped = self.shown["final_counts"] - self._final_counts()
        return bool(stopped) and stopped == needed

    def _others_told(self, found: re.Match[str], step: Step) -> NoReturn:
        del found
        self.flows.pend(step, _AUDIENCE_WAIT)

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return self.flows.snapshot()


def _table(*rows: tuple[str, str]) -> tuple[tuple[re.Pattern[str], str], ...]:
    return tuple((re.compile(pattern), handler) for pattern, handler in rows)


_AS_OFTEN: Final = (
    r"the summary shows that, on every field, the answers of (\w+) match the others' leading"
    r" answer (?:about )?as often as the others match each other"
)
_STOPPED: Final = (
    r"(\w+) stopped volunteering without handing the batch back, after answering 30 of the 40"
    r" sequences"
)
_GIVEN: Final = _table(
    (
        r'annotator "(\w+)" holds batch "([\w-]+)" and has not answered since 28 September',
        "_silent_holder",
    ),
    (
        r"PACHA has told the coordinators that the assignment of (\w+) has had no answer",
        "_told_silent",
    ),
    (r'batch "([\w-]+)" has (\d+) sequences', "_batch_of"),
    (r'annotators "(\w+)", "(\w+)" and "(\w+)" hold the batch', "_three_hold_the_batch"),
    (_STOPPED, "_stopped"),
    (r'annotator "(\w+)" completed the assignment on batch "([\w-]+)"', "_completed"),
    ("the sequences of the batch still wait for other people's answers", "_still_wait"),
    (r"Alma learns that (\w+) counted from the wrong photos", "_learns"),
)
_WHEN: Final = _table(
    (
        (
            r'Alma selects the assignment of (\w+) to replace (\w+) with annotator "(\w+)",'
            r" with the reason that .*"
        ),
        "_selects_to_replace",
    ),
    (r"Alma cancels the assignment of (\w+) with that reason", "_selects_to_cancel"),
    (
        r"Alma selects the Complete assignment of (\w+) and asks to discard its answers",
        "_selects_to_discard",
    ),
    ("Alma keeps every field and confirms", "_keeps_and_confirms"),
    (
        (
            r"Alma discards the counts across all 50 sequences of the assignment, with that reason,"
            r" and keeps the species answers"
        ),
        "_discards_counts",
    ),
)
_THEN: Final = _table(
    (r"PACHA shows when (\w+) last answered", "_last_answer_shown"),
    (_AS_OFTEN, "_as_often"),
    ("PACHA suggests keeping every field", "_suggests_keeping"),
    (r"the assignment of (\w+) closes as Reassigned", "_closes_as"),
    (r"the assignment of (\w+) closes as Cancelled", "_closes_as_cancelled"),
    (r"(\w+) receives a new assignment, Issued", "_receives"),
    (r"PACHA tells (\w+) and (\w+)", "_tells_replacement"),
    (r"PACHA tells (\w+) at once, with the reason", "_tells_cancelled"),
    (r"the answers of (\w+) stay and count", "_answers_stay"),
    (
        (
            r"the media of the batch leave the computer of (\w+) and start arriving on the computer"
            r" of (\w+)"
        ),
        "_media_move",
    ),
    (r"the media of the batch leave the computer of (\w+)", "_media_leave"),
    (r"the summary shows that (?:\w+) answered (\d+) sequences", "_answered_figure"),
    (
        (
            r"the species answers of \w+ match the others' leading answer in (\d+)% of them,"
            r" while the others match each other in (\d+)%"
        ),
        "_species_figures",
    ),
    (
        r"the counts of \w+ match in (\d+)%, while the others match each other in (\d+)%",
        "_count_figures",
    ),
    (
        r"PACHA suggests keeping the species answers of \w+ and discarding the counts",
        "_suggests_counts",
    ),
    (
        r"the counts of \w+ stay in the history, not counted, and PACHA tells \w+",
        "_counts_discarded",
    ),
    (
        r"a count that was Final only with the answer of \w+ stops being Final",
        "_count_stops_being_final",
    ),
    (
        (
            r"PACHA tells the other authors of that count and the coordinators, and the count"
            r" shows what it still needs"
        ),
        "_others_told",
    ),
)
