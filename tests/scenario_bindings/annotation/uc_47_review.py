"""The steps of UC-47 in which something arrives while Valeria reviews a calibration.

Flows E2, E3, E5, E6 and E7 share one season: Samuel, Alicia and Martín count animals, and an
expert finds 4 of the 12 checked counts of each one wrong. Calibration cal-3 weighs each count at
0.90, so three equal counts are Final, and what the checks teach would send such a field back.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

import pytest

from pacha.annotation.errors import RuleChangedDuringReview
from pacha.shared_kernel.dtos import (
    ArrivalSummary,
    CalibrationPreview,
    FieldReliability,
)
from pacha.shared_kernel.enumerations import FieldState, Role
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId, RuleVersionNumber
from pacha.shared_kernel.records import Record
from tests.acceptance.steps.scenario import PENDING
from tests.support.calibration_contract import finding_on
from tests.support.calibration_page import TERESA, VALERIA, Act, FlowSteps

_COUNTERS: Final = ("Samuel", "Alicia", "Martín")
_TRUSTED: Final = 0.90
"""What cal-3 and cal-4 give each annotator's count, enough for three equal counts."""


def _all_count(number: float) -> dict[str, float]:
    return dict.fromkeys(_COUNTERS, number)


@dataclass
class ReviewSteps(FlowSteps):
    """What flows E2, E3, E5, E6 and E7 share.

    Attributes:
        opened: The calibration that Valeria reviews, once a step opened it.
        shown: What PACHA computed again, once a step asked for it.
        cal_3: The calibration in use at the start.
        waiting: The records that wait for their stamp.
        disputed: The count of EST09_R1-0311, which is Final under cal-3 only.
    """

    opened: CalibrationPreview | None = None
    shown: CalibrationPreview | None = None
    cal_3: str = ""
    waiting: list[Record] = field(default_factory=list)
    disputed: FieldOfASequenceId | None = None

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        raise NotImplementedError

    @property
    def reviewed(self) -> CalibrationPreview:
        """The calibration that Valeria opened."""
        assert self.opened is not None
        return self.opened

    def open_over_cal_3(self) -> bool:
        """Put cal-3 in use, and open at 10:43 the calibration that replaces it."""
        page = self.page
        for mistaken in _COUNTERS * 4:
            page.check({**_all_count(1.0), mistaken: 9.0}, 1.0)
        page.world.arrive(page.sign(_COUNTERS, _TRUSTED, by=VALERIA))
        self.cal_3 = str(page.world.service.get_counted_calibration(page.valeria).calibration)
        self.disputed = page.count(_all_count(1.0), page.moment(9))
        page.reach(10, 43)
        self.opened = page.preview()
        going_back = [each.field for each in self.opened.stop_being_final]
        return str(self.opened.replaces) == self.cal_3 and self.disputed in going_back

    def teresa_saves_cal_4(self) -> bool:
        """Sign at 10:46, on Teresa's laptop, a calibration that also replaces cal-3."""
        self.page.reach(10, 46)
        self.waiting.append(self.page.sign(_COUNTERS, _TRUSTED, by=TERESA, replaces=self.cal_3))
        return True

    def teresa_saves_a_version(self, replaces: int) -> bool:
        """Sign the version of the rule that asks for six answers before the experts."""
        page = self.page
        page.world.service.update_consensus_rule(
            page.person(TERESA, Role.COORDINATOR),
            RuleVersionNumber(replaces),
            page.scene.rules.parameters(answers_before_experts=6),
        )
        self.waiting.append(page.scene.rules.written())
        return True

    def reach_version_7(self) -> None:
        """Land versions 2 to 7 of the rule, each with the default parameters."""
        for replaced in range(1, 7):
            self.page.scene.rules.change(replaced)

    def is_computed_again(self) -> bool:
        """Compute the calibration again, and tell whether the people's numbers came out alike.

        The rule's version and the calibration in use move no number that the checks teach, so
        the numbers equal the ones she opened; the fields are judged from the rule in force.
        """
        self.shown = self.page.preview()
        learned = [_learned(row) for row in self.shown.field_reliabilities]
        return bool(learned) and learned == [
            _learned(row) for row in self.reviewed.field_reliabilities
        ]

    def marks_hers_not_counted(self) -> bool:
        """Tell whether the history holds her calibration, marked not counted."""
        history = self.page.world.service.list_calibrations(self.page.valeria)
        hers = [each for each in history if each.calibration == self.reviewed.calibration]
        return [(each.saved_by, each.counted) for each in hers] == [(VALERIA, False)]


def _learned(row: FieldReliability) -> tuple[PersonId, float, float]:
    return row.person, row.record, row.reliability


@dataclass
class ReplacedSteps(ReviewSteps):
    """Flow E2: Teresa's calibration reaches the cloud before Valeria's."""

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        return {
            "Valeria Montes opened at 10:43 a calibration": self.open_over_cal_3,
            "Teresa Ortega, the organisation's second coordinator": self.teresa_saves_cal_4,
            "the computer of Valeria Montes has not received cal-4": self._cal_3_counts,
            "Valeria Montes accepts the opened values": self._valeria_accepts,
            "both calibrations reach the cloud, cal-4 first": self._both_are_stamped,
            "cal-4 counts": self._cal_4_counts,
            "the calibration of Valeria Montes stays in the history": self._hers_is_kept,
            "PACHA tells Valeria Montes and shows cal-4": self._tells_her_and_shows_cal_4,
            "the computer of Valeria Montes judges every field": self._judges_under_cal_4,
            "the count of EST09_R1-0311": self._judges_under_cal_4,
            "PACHA tells Samuel": _waits_for_the_notice,
        }

    def _cal_3_counts(self) -> bool:
        counted = self.page.world.service.get_counted_calibration(self.page.valeria)
        return str(counted.calibration) == self.cal_3

    def _valeria_accepts(self) -> bool:
        # The small season gives the audit nothing to doubt, so the step adds the scenario's two
        # findings to what she accepts.
        doubted = [self.page.scene.sex_field, self.disputed]
        findings = tuple(
            finding_on(each, self.page.scene.other_sex) for each in doubted if each is not None
        )
        self.opened = self.reviewed.model_copy(update={"audit": findings})
        self.page.reach(10, 50)
        self.page.world.service.accept_calibration(self.page.valeria, self.opened)
        self.waiting.extend(self.page.world.outbox.appended[-1])
        return True

    def _both_are_stamped(self) -> bool:
        # Cal-4 took its stamp first. No calibration acts before its stamp, so hers never does.
        self.page.synchronise(self.waiting)
        return True

    def _cal_4_counts(self) -> bool:
        counted = self.page.world.service.get_counted_calibration(self.page.valeria)
        return counted.saved_by == TERESA and str(counted.calibration) != self.cal_3

    def _hers_is_kept(self) -> bool:
        return self._cal_4_counts() and self.marks_hers_not_counted()

    def _tells_her_and_shows_cal_4(self) -> bool:
        # What she reviews again is checked first, so only the notice of the step waits.
        counted = self.page.world.service.get_counted_calibration(self.page.valeria)
        assert self.is_computed_again()
        assert self.page.preview().replaces == counted.calibration
        return _waits_for_the_notice()

    def _judges_under_cal_4(self) -> bool:
        assert self.disputed is not None
        return self.page.state(self.disputed) == (FieldState.FINAL.value, 0)


def _waits_for_the_notice() -> bool:
    pytest.skip(
        f"{PENDING} UC-47 E2 waits for the task A-NOTICES, which writes the notice that a"
        " calibration did not count"
    )


@dataclass
class NewVersionSteps(ReviewSteps):
    """Flow E3: Teresa changes the rule while Valeria reviews."""

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        return {
            "Valeria Montes, a coordinator, reviews a calibration": self._opens_under_7,
            "Teresa Ortega saves at 10:50 version 8": self._version_8_arrives,
            "PACHA says that Teresa Ortega changed the rule": self._names_the_change,
            "PACHA computes again under version 8": self._computes_under_8,
            "PACHA shows the result before": self._old_values_are_refused,
        }

    def _opens_under_7(self) -> bool:
        self.reach_version_7()
        return self.open_over_cal_3() and self.reviewed.rule_version == 7

    def _version_8_arrives(self) -> bool:
        self.page.reach(10, 50)
        self.teresa_saves_a_version(replaces=7)
        self.page.synchronise(self.waiting)
        return True

    def _names_the_change(self) -> bool:
        change = self.page.world.service.get_latest_rule_change(self.page.valeria)
        return (change.rule_version, change.changed_by, change.changed_at) == (
            8,
            TERESA,
            self.page.moment(10, 50),
        )

    def _computes_under_8(self) -> bool:
        again = self.is_computed_again()
        assert self.shown is not None
        # Version 8 keeps every weight and target, so the same count would go back.
        return (
            again
            and self.shown.rule_version == 8
            and self.shown.stop_being_final == self.reviewed.stop_being_final
        )

    def _old_values_are_refused(self) -> bool:
        with pytest.raises(RuleChangedDuringReview):
            self.page.world.service.accept_calibration(self.page.valeria, self.reviewed)
        return self._computes_under_8()


@dataclass
class ArrivalSteps(ReviewSteps):
    """Flow E5: answers arrive after PACHA computed the values."""

    corrected: FieldOfASequenceId | None = None
    checked: list[FieldOfASequenceId] = field(default_factory=list)

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        return {
            "the Clock computed a calibration at 06:00": self._computed_at_6,
            "by 09:30 fifteen expert-confirmed fields": self._answers_arrive,
            "Valeria Montes asks to calibrate at 09:30": self._valeria_asks,
            "PACHA computes again the values": self._numbers_moved,
            "PACHA says that since 06:00": self._says_what_arrived,
            "3 more answers arrive at 09:40": self._three_more_arrive,
            "PACHA computes everything again": self._says_what_arrived_then,
        }

    def _computed_at_6(self) -> bool:
        yesterday = self.page.moment(0)
        self.checked = [self.page.count(_all_count(1.0), yesterday) for _ in range(15)]
        self.corrected = self.page.count(_all_count(1.0), yesterday)
        self.page.reach(6)
        self.opened = self.page.preview()
        return True

    def _answers_arrive(self) -> bool:
        assert self.corrected is not None
        for each in self.checked:
            self.page.answer(each, 1.0, self.page.moment(8))
        self.page.answer(self.corrected, 3.0, self.page.moment(8))
        for _ in range(40):
            self.page.count({"Samuel": 1.0}, self.page.moment(9))
        return True

    def _valeria_asks(self) -> bool:
        self.page.reach(9, 30)
        return self.page.preview(self.page.moment(6)).since_first_computed is not None

    def _numbers_moved(self) -> bool:
        # At 06:00 no expert had checked a count; now each annotator has 16, all right within the
        # tolerance of 2.
        shown = self.page.preview(self.page.moment(6))
        counters = {self.page.person(name) for name in _COUNTERS}
        first = {row.person for row in self.reviewed.field_reliabilities}
        now = {row.person: row.record for row in shown.field_reliabilities}
        return not counters & first and {now.get(each) for each in counters} == {1.0}

    def _says_what_arrived(self) -> bool:
        return self._arrived_since_6(others=40)

    def _arrived_since_6(self, others: int) -> bool:
        return self.page.preview(self.page.moment(6)).since_first_computed == ArrivalSummary(
            expert_confirmed_fields=15, changed_fields=1, other_answers=others
        )

    def _three_more_arrive(self) -> bool:
        self.page.synchronise()
        self.page.count(_all_count(1.0), self.page.moment(9, 40))
        return True

    def _says_what_arrived_then(self) -> bool:
        return self._arrived_since_6(others=43)


@dataclass
class OvertakenSteps(ReviewSteps):
    """Flow E6: Teresa's calibration arrives while Valeria reviews hers."""

    written: int = 0

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        return {
            "Valeria Montes opens at 10:43 a calibration": self.open_over_cal_3,
            "Teresa Ortega saves at 10:46 calibration cal-4": self.teresa_saves_cal_4,
            "cal-4 reaches the computer of Valeria Montes": self._cal_4_arrives,
            "PACHA shows cal-4, saved by Teresa Ortega at 10:46": self._shows_cal_4,
            "PACHA asks Valeria Montes to review the values again": self._asks_for_a_review,
            "nothing of Valeria Montes is saved": self._nothing_is_saved,
        }

    def _cal_4_arrives(self) -> bool:
        self.written = len(self.page.world.outbox.appended)
        self.page.synchronise(self.waiting)
        return True

    def _shows_cal_4(self) -> bool:
        counted = self.page.world.service.get_counted_calibration(self.page.valeria)
        return (counted.saved_by, counted.saved_at) == (TERESA, self.page.moment(10, 46))

    def _asks_for_a_review(self) -> bool:
        # Her page holds a calibration over cal-3, and the one computed now replaces cal-4.
        counted = self.page.world.service.get_counted_calibration(self.page.valeria)
        again = self.page.preview()
        return again.replaces == counted.calibration != self.reviewed.replaces

    def _nothing_is_saved(self) -> bool:
        saved = self.page.world.service.list_calibrations(self.page.valeria)
        return len(
            self.page.world.outbox.appended
        ) == self.written and self.reviewed.calibration not in {each.calibration for each in saved}


@dataclass
class RuleFirstSteps(ReviewSteps):
    """Flow E7: a version of the rule is stamped before Valeria's calibration."""

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        return {
            "Teresa Ortega saves version 8 of the rule at 10:49": self._version_8_waits,
            "Valeria Montes accepts at 10:50 a calibration": self._valeria_accepts,
            "the cloud stamps the calibration of Valeria Montes": self._both_are_stamped,
            "the calibration of Valeria Montes stays in the history": self._hers_is_kept,
            "PACHA tells Valeria Montes that Teresa Ortega": self._names_the_change,
            "PACHA judges every field again under version 8": self._judges_under_cal_3,
            "PACHA computes the values": self._computes_under_8,
        }

    def _version_8_waits(self) -> bool:
        self.reach_version_7()
        self.open_over_cal_3()
        self.page.reach(10, 49)
        return self.teresa_saves_a_version(replaces=7)

    def _valeria_accepts(self) -> bool:
        self.page.reach(10, 50)
        self.page.world.service.accept_calibration(self.page.valeria, self.reviewed)
        self.waiting.extend(self.page.world.outbox.appended[-1])
        return self.reviewed.rule_version == 7

    def _both_are_stamped(self) -> bool:
        # The world stamps by the minute, so version 8 takes 10:50 and her calibration 10:51.
        self.page.synchronise(self.waiting)
        return True

    def _hers_is_kept(self) -> bool:
        result = self.page.world.service.get_calibration_result(self.page.valeria)
        return str(result.calibration) == self.cal_3 and self.marks_hers_not_counted()

    def _names_the_change(self) -> bool:
        change = self.page.world.service.get_latest_rule_change(self.page.valeria)
        return (change.changed_by, change.changed_at) == (TERESA, self.page.moment(10, 49))

    def _judges_under_cal_3(self) -> bool:
        assert self.disputed is not None
        return self.page.state(self.disputed) == (FieldState.FINAL.value, 0)

    def _computes_under_8(self) -> bool:
        again = self.is_computed_again()
        assert self.shown is not None
        return again and (str(self.shown.replaces), self.shown.rule_version) == (self.cal_3, 8)
