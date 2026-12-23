"""The steps of UC-47 V2: the validation report over the season of tests/support/validation_votes.

The season holds real votes, so each figure comes from the replay that the report runs. A figure
of the scenario is a rounded percentage, so each comparison rounds as the scenario does.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final
from uuid import uuid4

from pacha.shared_kernel.dtos import MethodFigures, ValidationReport
from pacha.shared_kernel.enumerations import ValidationMethod
from pacha.shared_kernel.identifiers import SpeciesId
from tests.support.calibration_page import Act, FlowSteps
from tests.support.validation_votes import EXPERTS, ValidationSeason

_RESAMPLED: Final = 0.003
"""How far a bound may lie from the scenario's, since each comes from random resamples."""


@dataclass
class ReportSteps(FlowSteps):
    """Flow V2: the coordinator reads the validation report."""

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        return {
            "Valeria Montes, a coordinator and an expert, reviews": self._she_reviews,
            "experts checked 412 sequences": self._season_is_checked,
            "the organisation's three experts": self._season_is_checked,
            "Valeria Montes asks for the validation report": self._she_asks,
            "PACHA replays the 412 sequences": lambda: self._read.sequences == 412,
            "the rule in use is right on 96.8%": self._the_rule_is_right,
            "plain majority is right on 91.3%": self._the_others_are_right,
            "the rule misses 3 animals": self._animals_are_missed,
            "the fields the rule declares 95% sure": self._confidence_holds,
            "month by month": self._months_rise,
            "each expert agrees with the other two": self._experts_agree,
            "of the 412 sequences, 268 hold an animal": self._animals_are_told,
            "at its threshold in force, 0.2": self._detector_misses,
            "the detector's fixed vote": self._vote_is_fixed,
            "the report says that 6 more fields": self._strict_rule_adds,
            "PACHA marks the report": lambda: self._read.below_validation_size,
            "Valeria Montes returns to the choice": self._nothing_changed,
        }

    @property
    def _read(self) -> ValidationReport:
        # Each step reads the report anew, as the harness asks of a step whose row names it.
        return self.page.world.service.get_validation_report(self.page.valeria)

    def _of(self, method: ValidationMethod) -> MethodFigures:
        return self._by_method()[method]

    def _by_method(self) -> dict[ValidationMethod, MethodFigures]:
        return {each.method: each for each in self._read.methods}

    def _she_reviews(self) -> bool:
        # The season teaches every figure, so the answers of the scene's two fields go first.
        with self.page.world.own.transaction() as connection:
            connection.execute("DELETE FROM answer")
        rules = self.page.scene.rules
        rules.add_species(SpeciesId(uuid4()), "Odocoileus inventus")
        ValidationSeason(rules, coordinator_expert=self.page.valeria).answer_the_season()
        return True

    def _season_is_checked(self) -> bool:
        return self.page.scene.row("SELECT 1 FROM experts_check") is not None

    def _she_asks(self) -> bool:
        return self._read.sequences > 0

    def _the_rule_is_right(self) -> bool:
        measured = self._of(ValidationMethod.RULE_IN_USE).accuracy
        return (
            round(measured.value, 3) == 0.968
            and abs(measured.low - 0.951) <= _RESAMPLED
            and abs(measured.high - 0.985) <= _RESAMPLED
        )

    def _the_others_are_right(self) -> bool:
        others = [each for each in ValidationMethod if each is not ValidationMethod.RULE_IN_USE]
        methods = self._by_method()
        return [round(methods[each].accuracy.value, 3) for each in others] == [0.913, 0.961, 0.971]

    def _animals_are_missed(self) -> bool:
        methods = self._by_method()
        missed = (ValidationMethod.RULE_IN_USE, ValidationMethod.PLAIN_MAJORITY)
        return [methods[each].missed_animals for each in missed] == [3, 11]

    def _confidence_holds(self) -> bool:
        fit = self._of(ValidationMethod.RULE_IN_USE).confidence_fit
        return fit is not None and round(fit, 2) == 0.96

    def _months_rise(self) -> bool:
        months = [
            (each.month.month, round(each.accuracy.value, 3))
            for each in self._read.months
            if each.method is ValidationMethod.RULE_IN_USE
        ]
        return months[0] == (8, 0.961) and months[-1] == (10, 0.974)

    def _experts_agree(self) -> bool:
        return {
            self.page.world.people.names[each.expert]: (each.agreed, each.compared)
            for each in self._read.expert_agreement
        } == dict(zip(EXPERTS, ((92, 93), (92, 94), (92, 97)), strict=True))

    def _animals_are_told(self) -> bool:
        misses = self._read.detector_misses
        return misses.by_day.animal_sequences + misses.at_night.animal_sequences == 268

    def _detector_misses(self) -> bool:
        misses = self._read.detector_misses
        return (
            misses.threshold,
            (misses.by_day.missed, misses.by_day.animal_sequences),
            (misses.at_night.missed, misses.at_night.animal_sequences),
        ) == (0.2, (2, 181), (4, 87))

    def _vote_is_fixed(self) -> bool:
        # The report shows how often the detector missed an animal, and the vote stays the rule's.
        in_force = self.page.world.service.get_consensus_rule(self.page.valeria)
        weight = in_force.parameters.detector_blank_weight
        return self._read.detector_misses.threshold > 0 and round(weight, 2) == 1.39

    def _strict_rule_adds(self) -> bool:
        return self._read.strict_rule_fields == 6

    def _nothing_changed(self) -> bool:
        # The report saves nothing, so what she reviews still replaces no calibration.
        return self.page.world.service.list_calibrations(self.page.valeria) == []
