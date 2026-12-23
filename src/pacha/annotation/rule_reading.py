"""How the rule page reads one version of the consensus rule: its parameters, texts and changes.

UC-37 main.1 shows each parameter with its value, its default, a definition, what it changes and
its range (D-692). The texts here are the dictionary's English words; the window words them in
each person's language, since the core writes no screen text (C1 of D-1063). A version also
shows the values it replaced, the numbers of its fields' settings among them (UC-37 main.4).
The functions read no file and no clock.
"""

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from pacha.annotation.consensus.ranges import range_of
from pacha.annotation.defaults import DEFAULT_RULE, RULE_PARAMETERS, RuleValues
from pacha.shared_kernel.dtos import ParameterChange, RuleParameterInfo, RuleParameters
from pacha.shared_kernel.identifiers import SpeciesId

if TYPE_CHECKING:
    # The domain's ConsensusRule describes itself through this module, so the settings' class
    # is named for the type checker only, which keeps the import one-way at run time.
    from pacha.annotation.domain import RuleSettings


@dataclass(frozen=True)
class ParameterText:
    """The words that explain one parameter on the rule page (D-692).

    Attributes:
        definition: What the parameter is.
        effect: What a higher or lower value changes.
    """

    definition: str
    effect: str


PARAMETER_TEXTS: Final[Mapping[str, ParameterText]] = MappingProxyType(
    {
        "ordinary_target": ParameterText(
            "The confidence that a field needs to become Final.",
            "A higher target asks more agreeing answers of every field.",
        ),
        "sensitive_target": ParameterText(
            "The confidence that a field of a sensitive species needs.",
            "A higher target asks more agreeing answers where a sensitive species is named.",
        ),
        "annotator_starting_reliability": ParameterText(
            "What an annotator's answer weighs until a calibration learns her own value.",
            "A higher value lets fewer annotators make a field Final.",
        ),
        "expert_starting_reliability": ParameterText(
            "What an expert's or a specialist's answer weighs until a calibration learns hers.",
            "A higher value lets an expert's answer carry more of the vote.",
        ),
        "minimum_agreeing_people": ParameterText(
            "The people who must agree on a value; an expert or a specialist counts as two.",
            "A higher minimum asks more people even when the confidence is reached.",
        ),
        "animal_answer_weight": ParameterText(
            "The weight of an animal answer, chosen or accepted.",
            "A higher weight lets each animal answer add more points.",
        ),
        "blank_answer_weight": ParameterText(
            "The weight of a blank answer.",
            "A lower weight asks more blank answers before a blank becomes Final.",
        ),
        "blank_minimum_annotators": ParameterText(
            "The annotators who must answer blank before a blank becomes Final.",
            "A higher minimum asks more people of every blank.",
        ),
        "detector_blank_weight": ParameterText(
            "The detector's fixed vote, in points, for a blank when it finds nothing.",
            "A higher vote lets fewer blank answers make a blank Final; it never decides alone.",
        ),
        "answers_before_experts": ParameterText(
            "The annotators' answers after which a field that is not Final goes to the experts.",
            "A higher number keeps doubtful fields longer with the annotators.",
        ),
        "sensitive_species_experts": ParameterText(
            "The agreeing experts that a sensitive species' species field needs.",
            "A higher number asks more experts before such a field becomes Final.",
        ),
        "annotators_beside_one_expert": ParameterText(
            "The agreeing annotators that one expert needs beside her instead.",
            "A higher number asks more annotators beside a single expert.",
        ),
        "individual_needs_expert": ParameterText(
            "Whether the individual field needs an expert among those who agree; 1 means yes.",
            "With 1, no individual becomes Final on annotators alone while an expert is active.",
        ),
        "count_tolerance_share": ParameterText(
            "The share of the median within which counts raised by hand agree.",
            "A larger share lets counts that differ more agree.",
        ),
        "blank_audit_share": ParameterText(
            "The share of Final blanks drawn for the blank sweep.",
            "A larger share sends more Final blanks to an expert's check.",
        ),
        "random_check_share": ParameterText(
            "The share of Final sequences drawn for the random check.",
            "A larger share sends more Final sequences to an expert's check.",
        ),
        "audit_line": ParameterText(
            "How sure the audit's models must be of another value to send a field on.",
            "A lower line sends more fields to the audit's review.",
        ),
        "box_match_overlap": ParameterText(
            "The overlap at which two boxes or two behaviour spans match.",
            "A higher overlap matches fewer boxes and spans, so more stay apart.",
        ),
    }
)
"""The definition and the effect of each parameter, by its name in RuleValues (D-692)."""


def describe_parameters(values: RuleValues) -> list[RuleParameterInfo]:
    """List each parameter with its value, default, definition, effect and range.

    Args:
        values: The values of the version in force.

    Returns:
        One item per parameter, in the order of RuleValues; the yes-or-no parameter shows 1 for
        yes and 0 for no.
    """
    return [
        RuleParameterInfo(
            parameter=name,
            value=float(getattr(values, name)),
            default=float(getattr(DEFAULT_RULE, name)),
            definition=PARAMETER_TEXTS[name].definition,
            effect=PARAMETER_TEXTS[name].effect,
            range=range_of(name, values),
        )
        for name in RULE_PARAMETERS
    ]


def changes(before: RuleValues, after: RuleValues) -> tuple[ParameterChange, ...]:
    """List each parameter whose value differs between two versions, with both values.

    Args:
        before: The values of the version replaced.
        after: The values of the version that replaced it.

    Returns:
        One change per differing parameter, in the order of RuleValues.
    """
    return tuple(
        ParameterChange(
            parameter=name,
            before=float(getattr(before, name)),
            after=float(getattr(after, name)),
        )
        for name in RULE_PARAMETERS
        if getattr(before, name) != getattr(after, name)
    )


def setting_changes(before: "RuleSettings", after: "RuleSettings") -> tuple[ParameterChange, ...]:
    """List each number of a field's setting that differs between two versions, with both values.

    A number field's range and tolerance and a restricted field's agreeing answers carry the
    names that the range check gives them, such as number_field_limits[<field>].range_low
    (UC-37 E1). A field that only one of the two versions sets has nothing to compare.

    Args:
        before: The settings of the version replaced.
        after: The settings of the version that replaced it.

    Returns:
        One change per differing number, in the order of the later version's settings.
    """
    replaced = _setting_numbers(before)
    return tuple(
        ParameterChange(parameter=name, before=replaced[name], after=value)
        for name, value in _setting_numbers(after).items()
        if name in replaced and replaced[name] != value
    )


def _setting_numbers(settings: "RuleSettings") -> dict[str, float]:
    numbers: dict[str, float] = {}
    for limits in settings.number_fields:
        name = f"number_field_limits[{limits.field}]"
        numbers[f"{name}.range_low"] = limits.range_low
        numbers[f"{name}.range_high"] = limits.range_high
        numbers[f"{name}.tolerance"] = limits.tolerance
    for agreement in settings.restricted_fields:
        name = f"restricted_field_agreements[{agreement.field}].agreeing_answers"
        numbers[name] = float(agreement.agreeing_answers)
    return numbers


def parameters_of(
    values: RuleValues, settings: "RuleSettings", sensitive: frozenset[SpeciesId]
) -> RuleParameters:
    """Give a version's values and settings in the form in which a coordinator sets them.

    Args:
        values: The version's values.
        settings: The settings of the fields, groups and species it names.
        sensitive: The species that the version marks sensitive.

    Returns:
        The parameters, which a coordinator may change and sign over the version.
    """
    return RuleParameters(
        **dataclasses.asdict(values),
        number_field_limits=settings.number_fields,
        restricted_field_agreements=settings.restricted_fields,
        accepted_ranks=settings.groups.as_parameters(),
        threat_categories=settings.species,
        sensitive_species=sensitive,
        accepted_proposals=settings.accepted_proposals,
    )


def values_of(parameters: RuleParameters) -> RuleValues:
    """Give the parameters' values of the vote, without the settings of fields and species.

    Args:
        parameters: The values she is setting.

    Returns:
        The values, in the form that the vote reads.
    """
    return RuleValues(**{name: getattr(parameters, name) for name in RULE_PARAMETERS})
