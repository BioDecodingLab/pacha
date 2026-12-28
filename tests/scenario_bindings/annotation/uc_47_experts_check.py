"""The steps of UC-47 V6: the experts check the same sequences, and the report compares them.

Three annotators make 120 sequences Final through real records. The subscriber starts the first
check at the hundredth sequence and another when Beatriz Lozano joins, and each expert then answers
the review batch that this second check gave to her. On four of its sequences the experts agree
that the annotators erred, and on five others Beatriz Lozano alone differs. The rule is therefore
right on 96 of the 100 sequences, and Beatriz Lozano agrees with the two others on 95.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.dtos import RoleGrantData
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    ReviewReason,
    Role,
    ValidationMethod,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    FieldValueId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import Record
from tests.support.annotation import SEEDED_ARRIVAL
from tests.support.annotation_records import created_field
from tests.support.answers import give_facts
from tests.support.calibration_page import VALERIA, Act, FlowSteps
from tests.support.experts_check_scene import ANNOTATORS, CheckComputer, CheckRecords
from tests.support.founding import DETAILS, PLACE, access, founding_world
from tests.support.people import founder_of
from tests.support.people_beside import PeopleBeside

_IRENE: Final = "Irene Vásquez"
_BEATRIZ: Final = "Beatriz Lozano"
_FINAL: Final = 120
"""The Final sequences: the 12 that Valeria opened, the 100 of the check and 8 more."""

_OPENED: Final = 12
_CHECKED: Final = 100
_ANNOTATORS_ERR: Final = 4
_BEATRIZ_DIFFERS: Final = 5
_AS_EXPERT: Final = RoleGrantData(
    role=Role.EXPERT,
    ends_on=None,
    specialty=frozenset(),
    escalation_days=None,
    review_batch_days=None,
)


@dataclass
class ExpertsCheckSteps(FlowSteps):
    """Flow V6: the coordinator sets how experts check the same sequences.

    Attributes:
        opened: The sequences whose answers Valeria opened as coordinator.
        rows: The records that gave each sequence the row of its field, by sequence.
    """

    opened: frozenset[SequenceId] = frozenset()
    rows: dict[SequenceId, Record] = field(default_factory=dict)

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        return {
            "Valeria Montes is a coordinator and an expert": self._she_is_both,
            "Valeria Montes keeps the defaults": self._keeps_the_defaults,
            "PACHA says that 100 sequences measure": self._says_how_precise,
            "PACHA shows the setting in force": self._shows_the_setting,
            "Valeria Montes opened as coordinator": self._opens_the_answers,
            "Beatriz Lozano joins as an expert": self._joins_and_everyone_checks,
            "PACHA draws 100 sequences at random": self._draws_the_others,
            "PACHA places their Final fields": self._gives_each_expert_a_batch,
            "no expert sees the others' answers": self._keeps_the_check_blind,
            "the validation report compares": self._compares_the_experts,
            "the 100 sequences count": self._counts_among_the_random_checks,
        }

    @property
    def _computer(self) -> CheckComputer:
        return CheckComputer(self.page.world)

    def _experts(self) -> list[PersonId]:
        return [self.page.people[name] for name in (VALERIA, _IRENE, _BEATRIZ)]

    def _she_is_both(self) -> bool:
        self.page.make_expert(VALERIA, self.page.valeria)
        self.page.make_expert(_IRENE, self.page.scene.expert)
        return True

    def _precision(self, sequences: int) -> float:
        return self.page.world.service.get_check_precision(self.page.valeria, sequences).margin

    def _keeps_the_defaults(self) -> bool:
        page = self.page
        kept = page.world.service.get_experts_check_setting(page.valeria)
        page.world.service.set_experts_check(page.valeria, kept)
        page.scene.land_written()
        return (
            kept.experts == {page.valeria, page.scene.expert}
            and self._precision(kept.sequences) > 0
        )

    def _says_how_precise(self) -> bool:
        # The scenario rounds both margins to whole points.
        return [round(self._precision(size) * 100) for size in (100, 460)] == [4, 2]

    def _shows_the_setting(self) -> bool:
        shown = self.page.world.service.get_experts_check_setting(self.page.valeria)
        signed = [record.author for record in self.page.world.outbox.appended[-1]]
        return (shown.final_sequences_needed, shown.sequences) == (100, 100) and signed == [
            self.page.valeria
        ]

    def _value(self, place: int) -> FieldValueId:
        # Two values of the sex, on which the experts may differ.
        rows = self.page.world.rows(
            "SELECT id FROM field_value WHERE field = ? ORDER BY id",
            str(self.page.scene.rules.field(FieldRole.SEX)),
        )
        return FieldValueId(uuid.UUID(str(rows[place][0])))

    def _records(self) -> CheckRecords:
        world = self.page.world
        return CheckRecords(clock=world.clock, organisation=world.people.organisation)

    def _opens_the_answers(self) -> bool:
        page, records = self.page, self._records()
        work = records.batch(None)
        for each in ANNOTATORS:
            page.world.people.give(each, Role.ANNOTATOR)
        records.takes = [records.take(BatchId(work.identifier), each) for each in ANNOTATORS]
        landing = [work, *records.takes]
        for number in range(_FINAL):
            sequence = SequenceId(uuid.UUID(int=5000 + number))
            row = records.field_row(sequence, page.scene.rules.field(FieldRole.SEX))
            self.rows[sequence] = row
            landing += [row, *records.answers(row, self._value(0))]
        give_facts(page.world, list(self.rows))
        page.world.arrive(*landing)
        # The first check drew the hundred sequences that were Final first, some of these among
        # them, so only the next check can leave them out.
        self.opened = frozenset(list(self.rows)[:_OPENED])
        page.world.arrive(
            *(records.shown(self.rows[sequence], page.valeria) for sequence in self.opened)
        )
        return len(self._computer.checks()) == 1

    def _joins_and_everyone_checks(self) -> bool:
        page, records = self.page, self._records()
        beatriz = self._computer.join(records, page.experts, person=self._grant_on_her_computer())
        page.make_expert(_BEATRIZ, beatriz)
        # Each expert then answers her batch, which the report of the last steps reads.
        checked = sorted(self._drawn(), key=str)
        for expert in self._experts():
            taken = records.take(self._batch_of(expert), expert, AssignmentKind.REVIEW)
            page.world.arrive(
                taken,
                *(
                    records.answer(
                        self.rows[sequence], expert, taken, self._value(self._given(expert, place))
                    )
                    for place, sequence in enumerate(checked)
                ),
            )
        return True

    def _grant_on_her_computer(self) -> PersonId:
        # Synchronisation and membership grants the role, in a file of its own that Annotation
        # never opens; the record of the grant then reaches Annotation with its next arrival.
        folder = self.page.world.folder / "people"
        folder.mkdir()
        with founding_world(folder, locale="es_EC") as sync:
            sync.service.found_organisation(access(), PLACE, DETAILS)
            beside = PeopleBeside.over(sync, self.page.world, founder_of(sync))
            beatriz = beside.admit(_BEATRIZ, Role.ANNOTATOR)
            beside.change(beatriz, roles_to_grant=(_AS_EXPERT,))
        return beatriz

    def _given(self, expert: PersonId, place: int) -> int:
        # The place of the value that the expert gives on one checked sequence, in their order.
        if place < _ANNOTATORS_ERR:
            return 1
        differs = expert == self.page.people[_BEATRIZ]
        return int(differs and place < _ANNOTATORS_ERR + _BEATRIZ_DIFFERS)

    def _drawn(self) -> frozenset[SequenceId]:
        return frozenset(SequenceId(each) for each in self._computer.checks()[-1].sequences)

    def _batch_of(self, expert: PersonId) -> BatchId:
        # Her batch of the last check, which is the newest of her review batches.
        row = self.page.scene.row(
            "SELECT r.id FROM review_batch r JOIN held_field h ON h.review_batch = r.id"
            " WHERE r.is_experts_check = 1 AND r.checked_by = ? ORDER BY h.period DESC LIMIT 1",
            str(expert),
        )
        assert row is not None
        return BatchId(uuid.UUID(str(row[0])))

    def _draws_the_others(self) -> bool:
        check = self._computer.checks()[-1]
        return (
            len(check.sequences) == _CHECKED
            and self.opened.isdisjoint(self._drawn())
            and self._drawn() < self.rows.keys()
        )

    def _gives_each_expert_a_batch(self) -> bool:
        page, sex = self.page, self.page.scene.rules.field(FieldRole.SEX)
        shown = [
            page.world.service.get_batch_change_result(page.valeria, self._batch_of(expert))
            for expert in self._experts()
        ]
        return all(
            {(each.sequence, each.field, each.reason) for each in batch.doubtful_fields}
            == {(sequence, sex, ReviewReason.RANDOM_CHECK) for sequence in self._drawn()}
            for result in shown
            for batch in result.batches
        )

    def _keeps_the_check_blind(self) -> bool:
        fields = {created_field(self.rows[each]) for each in self._drawn()}
        experts = [str(expert) for expert in self._experts()]
        rows = self.page.world.rows(
            "SELECT o.field_of_a_sequence, f.shown_by, a.not_blind FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE a.classified_by IN (?, ?, ?) AND f.arrived_at <> ?",
            *experts,
            SEEDED_ARRIVAL,
        )
        return (
            {FieldOfASequenceId(uuid.UUID(str(asked))) for asked, _, _ in rows} == fields
            and len(rows) == len(experts) * _CHECKED
            and {(shown, not_blind) for _, shown, not_blind in rows} == {("[]", 0)}
        )

    def _compares_the_experts(self) -> bool:
        report = self.page.world.service.get_validation_report(self.page.valeria)
        names = self.page.world.people.names
        agreed = {
            names[each.expert]: (each.agreed, each.compared) for each in report.expert_agreement
        }
        rule = next(each for each in report.methods if each.method is ValidationMethod.RULE_IN_USE)
        # Where Beatriz Lozano differs, neither of the two others has two people to agree with.
        together = _CHECKED - _BEATRIZ_DIFFERS
        return (
            agreed
            == {
                VALERIA: (together, together),
                _IRENE: (together, together),
                _BEATRIZ: (together, _CHECKED),
            }
            and rule.accuracy.value == 1 - _ANNOTATORS_ERR / _CHECKED
        )

    def _counts_among_the_random_checks(self) -> bool:
        page = self.page
        report = page.world.service.get_validation_report(page.valeria)
        rows = page.preview().field_reliabilities
        records = {each.person: each.record for each in rows if each.person in ANNOTATORS}
        # Each annotator is right on 96 of the 100 answers. An answer that counted in both checks
        # would move the share.
        return report.sequences == _CHECKED and records == dict.fromkeys(
            ANNOTATORS, 1 - _ANNOTATORS_ERR / _CHECKED
        )
