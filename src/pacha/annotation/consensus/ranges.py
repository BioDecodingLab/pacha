"""The ranges of the consensus rule's parameters, and the species that must stay sensitive.

PACHA checks every parameter against its range before a coordinator signs a version, and a
refused value names its parameter and its range (UC-37 E1, I-36, D-700). Most ranges are fixed.
Three depend on another value of the same version:

- the sensitive target runs from the ordinary target to 0.995;
- the detector's vote on a blank runs from 0 to half the ordinary target's points, so the
  detector never makes a blank Final on its own (TC-12, D-939);
- the answers before the experts run from 5 to 50 and never fall below the agreeing people.

A value that lies outside its own range cannot set another value's range, so the version in force
sets that range until she corrects the value. In UC-37 E1 she types a target of 1.2, and PACHA
states the detector's range at the target of 0.95 in force: 0 to 1.472219 points.

The functions read no file and no clock, so the command and the preview of UC-37 share one rule
(C17 of D-1066).
"""

import math
from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Final

from pacha.annotation.consensus.rule import MILLIONTHS, fixed_points, points_of
from pacha.annotation.defaults import RuleValues
from pacha.shared_kernel.dtos import (
    NumberFieldLimits,
    RangeViolation,
    RestrictedFieldAgreement,
    RuleParameters,
    SpeciesThreat,
)
from pacha.shared_kernel.enumerations import ThreatCategory
from pacha.shared_kernel.identifiers import SpeciesId

type Number = int | float

FIXED_RANGES: Final[Mapping[str, tuple[Number, Number]]] = MappingProxyType(
    {
        "ordinary_target": (0.51, 0.995),
        "annotator_starting_reliability": (0.51, 0.99),
        "expert_starting_reliability": (0.51, 0.995),
        "minimum_agreeing_people": (1, 10),
        "animal_answer_weight": (0.1, 2),
        "blank_answer_weight": (0.1, 2),
        "blank_minimum_annotators": (1, 10),
        "sensitive_species_experts": (1, 3),
        "annotators_beside_one_expert": (1, 5),
        "count_tolerance_share": (0, 0.5),
        "blank_audit_share": (0.01, 0.5),
        "random_check_share": (0.01, 0.5),
        "audit_line": (0.51, 0.99),
        "box_match_overlap": (0.10, 0.95),
    }
)
"""Each parameter whose range reads no other value, with its lowest and its highest value.

UC-37 E1 and I-36 give these ranges, each from the literature, from the vote's arithmetic or from
PACHA's own choice (D-700, D-741).
"""

HIGHEST_TARGET: Final = 0.995
"""The highest target, which also caps the sensitive target (I-36)."""

ANSWERS_BEFORE_EXPERTS: Final[tuple[int, int]] = (5, 50)
"""The fewest and the most annotators' answers after which a field goes to the experts (I-36)."""

AGREEING_ANSWERS: Final[tuple[int, int]] = (1, 10)
"""The range of the agreeing answers that make a restricted field Final (UC-37 E1.1, D-955)."""

VULNERABLE_OR_WORSE: Final = frozenset(
    {
        ThreatCategory.VULNERABLE,
        ThreatCategory.ENDANGERED,
        ThreatCategory.CRITICALLY_ENDANGERED,
        ThreatCategory.EXTINCT_IN_THE_WILD,
        ThreatCategory.EXTINCT,
    }
)
"""The categories that keep a species sensitive on either list (I-62, D-696).

Data Deficient and Not Evaluated stay out: such a species is sensitive only when a coordinator
adds it by hand (D-1000).
"""


def range_violations(parameters: RuleParameters, in_force: RuleValues) -> list[RangeViolation]:
    """List every value that lies outside its range, each with its parameter and its range.

    Args:
        parameters: The values she is setting.
        in_force: The values of the version in force. A dependent range reads one of them in
            place of an entered value that lies outside its own range.

    Returns:
        One violation per refused value, in the order of the parameters; empty when every value
        lies inside its range.
    """
    found = [
        _violation(name, low, high)
        for name, (low, high) in FIXED_RANGES.items()
        if not _within(getattr(parameters, name), low, high)
    ]
    target = _governing(parameters, in_force, "ordinary_target")
    if not _within(parameters.sensitive_target, target, HIGHEST_TARGET):
        found.append(_violation("sensitive_target", target, HIGHEST_TARGET, "ordinary_target"))
    cap = detector_cap(float(target))
    # The comparison runs in whole millionths, the form in which the vote adds the detector's
    # points, so no computer's floating point decides the edge (D-1044).
    weight = parameters.detector_blank_weight
    if not (math.isfinite(weight) and 0 <= fixed_points(weight) <= cap):
        found.append(_violation("detector_blank_weight", 0, cap / MILLIONTHS, "ordinary_target"))
    fewest = max(
        ANSWERS_BEFORE_EXPERTS[0], _governing(parameters, in_force, "minimum_agreeing_people")
    )
    if not _within(parameters.answers_before_experts, fewest, ANSWERS_BEFORE_EXPERTS[1]):
        found.append(
            _violation(
                "answers_before_experts",
                fewest,
                ANSWERS_BEFORE_EXPERTS[1],
                "minimum_agreeing_people",
            )
        )
    for limits in parameters.number_field_limits:
        found.extend(_number_field_violations(limits))
    found.extend(_agreement_violations(parameters.restricted_field_agreements))
    return found


def range_of(name: str, values: RuleValues) -> str:
    """Write the range of one parameter as the values of a version set it.

    The rule page shows each parameter beside its range (UC-37 main.1). A dependent range reads
    the value it depends on, so the detector's vote at the target of 0.95 runs from 0 to
    1.472219 points.

    Args:
        name: The parameter, as RuleValues names it.
        values: The values of the version, inside their ranges.

    Returns:
        The range, such as «0.51 to 0.995»; «0 to 1» for the yes-or-no parameter, whose 1 means
        yes.
    """
    if name in FIXED_RANGES:
        low, high = FIXED_RANGES[name]
        return _violation(name, low, high).range
    ends: dict[str, tuple[Number, Number]] = {
        "sensitive_target": (values.ordinary_target, HIGHEST_TARGET),
        "detector_blank_weight": (0, detector_cap(values.ordinary_target) / MILLIONTHS),
        "answers_before_experts": (
            max(ANSWERS_BEFORE_EXPERTS[0], values.minimum_agreeing_people),
            ANSWERS_BEFORE_EXPERTS[1],
        ),
        "individual_needs_expert": (0, 1),
    }
    low, high = ends[name]
    return _violation(name, low, high).range


def detector_cap(ordinary_target: float) -> int:
    """Give the highest vote of the detector at a target, in whole millionths of a point.

    The cap is half the target's points, so the detector alone never makes a blank Final
    (TC-12, D-939). The target of 0.95 holds 2.944439 points, so its cap is 1.472219 points.

    Args:
        ordinary_target: The ordinary target, inside its range.

    Returns:
        Half the target's points, rounded down to whole millionths.
    """
    return points_of(ordinary_target) // 2


def listed_vulnerable_or_worse(threat: SpeciesThreat) -> bool:
    """Tell whether either list gives a species as Vulnerable or worse (I-62, D-696).

    Args:
        threat: The species' categories on the IUCN list and on the national list.

    Returns:
        True when one of the two categories keeps the species sensitive.
    """
    return threat.iucn in VULNERABLE_OR_WORSE or threat.national in VULNERABLE_OR_WORSE


def dropped_sensitive(
    parameters: RuleParameters, in_force: Iterable[SpeciesThreat]
) -> set[SpeciesId]:
    """List the species that a version would take out of the sensitive species while listed.

    A species that the species table lists as Vulnerable or worse stays sensitive (UC-37 E5,
    I-62). The table holds the categories in force, and the version holds the categories she
    entered, so both count. A species whose categories she lowers therefore stays sensitive in
    that version. She takes it out in a later version, once the lower categories are in force,
    because a position that leaked cannot be recalled (D-696).

    Args:
        parameters: The values she is setting, with the categories she entered.
        in_force: The species settings of the version in force.

    Returns:
        The species listed as Vulnerable or worse, in force or entered, that the parameters
        leave out of the sensitive species.
    """
    listed = {
        threat.species
        for threat in (*in_force, *parameters.threat_categories)
        if listed_vulnerable_or_worse(threat)
    }
    return listed - parameters.sensitive_species


def describe(violations: Iterable[RangeViolation]) -> str:
    """Write the violations as one message that names each parameter and its range (D-700).

    Args:
        violations: The values outside their ranges.

    Returns:
        A message such as «ordinary_target must lie from 0.51 to 0.995».
    """
    parts = []
    for violation in violations:
        part = f"{violation.parameter} must lie from {violation.range}"
        if violation.dependent_on is not None:
            part += f", a range that {violation.dependent_on} sets"
        parts.append(part)
    return "; ".join(parts)


def _governing(parameters: RuleParameters, in_force: RuleValues, name: str) -> Number:
    # A value outside its own range cannot set another value's range, so the version in force
    # sets that range until she corrects the value (UC-37 E1).
    entered: Number = getattr(parameters, name)
    low, high = FIXED_RANGES[name]
    held: Number = getattr(in_force, name)
    return entered if _within(entered, low, high) else held


def _number_field_violations(limits: NumberFieldLimits) -> list[RangeViolation]:
    # A number field's lower end lies below its upper end, and its tolerance lies between 0 and
    # the range's width, as its creator gave them (UC-37 E1.1, D-803). A field created without a
    # highest value keeps an open upper end, which the setting holds as infinity. A NaN end
    # compares false with every number, so it fails the comparison of the two ends.
    name = f"number_field_limits[{limits.field}]"
    found = []
    ends_valid = math.isfinite(limits.range_low) and limits.range_low < limits.range_high
    if not ends_valid:
        found.append(
            RangeViolation(
                parameter=f"{name}.range_low",
                range=f"any value below {_shown(limits.range_high)}",
                dependent_on=f"{name}.range_high",
            )
        )
    width = limits.range_high - limits.range_low if ends_valid else 0.0
    if not _within(limits.tolerance, 0, width):
        found.append(_violation(f"{name}.tolerance", 0, width, f"{name}.range_low"))
    return found


def _agreement_violations(
    agreements: Iterable[RestrictedFieldAgreement],
) -> list[RangeViolation]:
    low, high = AGREEING_ANSWERS
    return [
        _violation(f"restricted_field_agreements[{agreement.field}].agreeing_answers", low, high)
        for agreement in agreements
        if not _within(agreement.agreeing_answers, low, high)
    ]


def _within(value: Number, low: Number, high: Number) -> bool:
    # A value that is not a finite number lies in no range, so NaN and infinity are refused.
    return math.isfinite(value) and low <= value <= high


def _violation(
    parameter: str, low: Number, high: Number, dependent_on: str | None = None
) -> RangeViolation:
    return RangeViolation(
        parameter=parameter,
        range=f"{_shown(low)} to {_shown(high)}",
        dependent_on=dependent_on,
    )


def _shown(value: Number) -> str:
    # Six decimals reach the millionth of a point in which the vote counts (D-1044). The trailing
    # zeros go, so 0.5 shows as 0.5 and 10 as 10.
    return f"{value:.6f}".rstrip("0").rstrip(".")
