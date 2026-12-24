"""The steps of UC-47 V4 and V5: the Clock and the return to an earlier calibration.

In flow V5, calibration cal-3 weighs the count of three annotators at 0.72 and cal-4 at 0.90. The
three equal counts of EST07_R1-0208 hold 2.83 points under cal-3, short of the 2.94 that a
target of 95% asks, and 6.59 under cal-4.
"""

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

import pytest

from pacha.annotation import domain
from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.dtos import CalibrationSchedule, PersonWeights, ReturnWarning
from pacha.shared_kernel.enumerations import CalibratedValue, FieldState, ScheduleFrequency
from pacha.shared_kernel.identifiers import CalibrationId, FieldOfASequenceId, PersonId
from tests.acceptance.steps.scenario import PENDING
from tests.support.bus import stamp_at
from tests.support.calibration_contract import signed_calibration
from tests.support.calibration_page import VALERIA, Act, FlowSteps

_COUNTERS: Final = ("Samuel", "Alicia", "Martín")
_LORENA: Final = "Lorena Castillo"
_MONDAYS_AT_6: Final = CalibrationSchedule(
    frequency=ScheduleFrequency.EVERY_WEEK, day=1, hour=dt.time(6)
)


@dataclass
class ScheduleSteps(FlowSteps):
    """Flow V4: the coordinator sets when the Clock calibrates."""

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        return {
            "the Clock is off": self._clock_is_off,
            "Valeria Montes, a coordinator, turns on the Clock": self._turns_it_on,
            "PACHA shows the schedule in force": self._shows_the_schedule,
            "what the Clock computes waits": self._nothing_is_saved,
        }

    def _clock_is_off(self) -> bool:
        shown = self.page.world.service.get_calibration_schedule(self.page.valeria)
        return shown.frequency is ScheduleFrequency.NEVER

    def _turns_it_on(self) -> bool:
        self.page.world.service.set_calibration_schedule(self.page.valeria, _MONDAYS_AT_6)
        self.page.scene.land_written()
        return True

    def _shows_the_schedule(self) -> bool:
        (record,) = self.page.world.outbox.appended[-1]
        shown = self.page.world.service.get_calibration_schedule(self.page.valeria)
        return shown == _MONDAYS_AT_6 and record.author == self.page.valeria

    def _nothing_is_saved(self) -> bool:
        # What the Clock computes is this preview, which saves nothing until she accepts it.
        self.page.preview()
        return self.page.world.service.list_calibrations(self.page.valeria) == []


@dataclass
class ReturnSteps(FlowSteps):
    """Flow V5: the coordinator returns to cal-3.

    Attributes:
        saved: The calibrations cal-3, cal-4 and cal-5, in the order in which they counted.
        warning: What PACHA warned before the return.
        counted: The count of EST07_R1-0208.
    """

    saved: tuple[CalibrationId, ...] = ()
    warning: ReturnWarning | None = None
    counted: FieldOfASequenceId | None = None

    def acts(self) -> Mapping[str, Act]:
        """Give what each step does, by the words it opens with."""
        return {
            "calibration cal-4, accepted on 19 October 2026": self._cal_4_counts,
            "cal-3 of 1 October holds": lambda: len(self.saved) == 2,
            "Valeria Montes, a coordinator, asks on 26 October": self._asks_to_return,
            "PACHA warns before it acts": self._warns_only,
            "the warning says that Lorena Castillo": self._names_the_people,
            "the warning says that one field": self._names_the_fields,
            "the confirming button": self._button_belongs_to_the_window,
            "Valeria Montes confirms": self._confirms,
            "PACHA saves cal-5": self._cal_5_copies_cal_3,
            "cal-4 stays in the history unchanged": self._history_is_whole,
            "PACHA judges every field again": self._sends_the_count_back,
            "PACHA tells the annotators": _waits_for_the_notice,
        }

    def _save(self, birds: float, count: float, box: float, span: float) -> None:
        page = self.page
        role = page.scene.rules
        values = domain.CalibrationValues(
            group_reliabilities=(
                domain.GroupReliability(
                    **_figures_of(page.person(_LORENA), birds), species_group=role.group
                ),
            ),
            field_reliabilities=tuple(
                domain.FieldReliability(
                    **_figures_of(page.person(name), count), field=role.field(FieldRole.COUNT)
                )
                for name in _COUNTERS
            ),
            drawing_weights=(
                PersonWeights(person=page.person("Martín"), box_weight=box, span_weight=span),
            ),
        )
        replaced = self.saved[-1] if self.saved else None
        page.world.arrive(
            signed_calibration(page.scene.rules, values, replaced, author=page.valeria)
        )
        saved = page.world.service.get_counted_calibration(page.valeria).calibration
        self.saved = (*self.saved, saved)

    def _cal_4_counts(self) -> bool:
        self.counted = self.page.count(dict.fromkeys(_COUNTERS, 1.0), stamp_at(0))
        self._save(birds=0.80, count=0.72, box=11.0, span=2.0)
        self._save(birds=0.74, count=0.90, box=14.0, span=3.0)
        return self._state() == (FieldState.FINAL.value, 0)

    def _state(self) -> tuple[object, ...]:
        assert self.counted is not None
        return self.page.state(self.counted)

    def _warn(self) -> ReturnWarning:
        return self.page.world.service.get_return_warning(self.page.valeria, self.saved[0])

    def _asks_to_return(self) -> bool:
        history = self.page.world.service.list_calibrations(self.page.valeria)
        self.warning = self._warn()
        return [each.calibration for each in history] == list(reversed(self.saved))

    def _warns_only(self) -> bool:
        # Asking again gives the same warning, and the harness checks that no state changed.
        return self._warn() == self.warning

    def _names_the_people(self) -> bool:
        names = self.page.world.people.names
        changes = {
            (names[each.person], each.value, each.now, each.after) for each in self._warn().changes
        }
        return changes == {
            (_LORENA, CalibratedValue.RELIABILITY, 0.74, 0.80),
            *((name, CalibratedValue.RELIABILITY, 0.90, 0.72) for name in _COUNTERS),
            ("Martín", CalibratedValue.BOX_WEIGHT, 14.0, 11.0),
            ("Martín", CalibratedValue.BEHAVIOUR_SPAN_WEIGHT, 3.0, 2.0),
        }

    def _names_the_fields(self) -> bool:
        warned = self._warn()
        return (warned.fields_becoming_final, warned.fields_stopping_being_final) == (0, 1)

    def _button_belongs_to_the_window(self) -> bool:
        # The service gives the warning that the window shows; the window's own tests place its
        # button (UC-47 V5.2).
        return self._warn() == self.warning

    def _confirms(self) -> bool:
        self.page.world.service.return_to_calibration(self.page.valeria, self.saved[0])
        self.page.scene.land_written()
        history = self.page.world.service.list_calibrations(self.page.valeria)
        self.saved = (*self.saved, history[0].calibration)
        return True

    def _cal_5_copies_cal_3(self) -> bool:
        result = self.page.world.service.get_calibration_result(self.page.valeria)
        copied = [self._figures(each) for each in (self.saved[2], self.saved[0])]
        return (
            (result.calibration, result.replaces, result.signed_by)
            == (self.saved[2], self.saved[1], VALERIA)
            and bool(copied[0])
            and copied[0] == copied[1]
        )

    def _figures(self, calibration: CalibrationId) -> list[tuple[object, ...]]:
        return self.page.world.rows(
            "SELECT person, value FROM reliability WHERE calibration = ?1 UNION ALL"
            " SELECT person, box_weight FROM drawing_weight WHERE calibration = ?1 ORDER BY 1, 2",
            str(calibration),
        )

    def _history_is_whole(self) -> bool:
        history = self.page.world.service.list_calibrations(self.page.valeria)
        return [(each.calibration, each.counted) for each in history] == [
            (each, True) for each in reversed(self.saved)
        ]

    def _sends_the_count_back(self) -> bool:
        result = self.page.world.service.get_calibration_result(self.page.valeria)
        return (
            [each.field for each in result.stopped_being_final] == [self.counted]
            and result.became_final == ()
            and self._state() == (FieldState.OPEN.value, 1)
        )


def _figures_of(person: PersonId, value: float) -> domain.ReliabilityParts:
    return {
        "person": person,
        "value": value,
        "easy_score": value,
        "hard_score": value,
        "at_bound": False,
    }


def _waits_for_the_notice() -> bool:
    pytest.skip(
        f"{PENDING} UC-47 V5 waits for the coordinators' notice of an accepted calibration, which"
        " the task A-BOX-AGREE writes with the kind FieldReopened (docs/design/desktop-shell.md)"
    )
