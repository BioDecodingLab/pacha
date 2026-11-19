"""What PACHA gives every new organisation: the first consensus rule, the fields and their values.

Annotation's subscriber writes these values when a founding record reaches it, first while the
record waits and again when it arrives (D-1098). The values come from the approved design and
nowhere else:

- The rule's values are the defaults that UC-37 lists with each parameter, as the conceptual
  model keeps them in its ``init`` column of ConsensusRule (D-692). The design calls them
  provisional until they are replayed against at least 1,000 expert-confirmed sequences (IFR-4).
- The six fields are the ones that UC-43 names: the species, «Cuántos», «Tipo de observación»,
  «Sexo», the life stage and «Qué hace» (D-808). The count, the sex and the life stage depend on
  the species, so a batch that asks one of them asks the species too (D-510, D-805).
- The four list fields start with the values that the planner decided on 18 November 2026
  (D-1114): the twelve behaviours of D-808 with their definitions, and the values of the
  observation type, the sex and the life stage that the annotation screen shows.

The values stay fixed once a release carries them (C52 of D-1079). An organisation changes a
default only through its own signed acts (UC-37, UC-43).
"""

# pylint: disable=duplicate-code  # RuleValues lists the parameters of the kernel's RuleParameters.

import dataclasses
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    FieldKind,
    InterfaceLanguage,
    LevelOfMeasurement,
)
from pacha.shared_kernel.identifiers import RuleVersionNumber
from pacha.shared_kernel.values import MultilingualText

# Every organisation starts at version 1, and each signed change adds one (model: ConsensusRule
# number).
FIRST_RULE_NUMBER: Final = RuleVersionNumber(1)


@dataclass(frozen=True, slots=True)
class RuleValues:  # pylint: disable=too-many-instance-attributes  # UC-37 gives the rule 18 parameters.
    """The values of the 18 parameters of one version of the consensus rule.

    The attribute names are the column names of the ``consensus_rule`` table, so the subscriber
    writes each value to the column of its own name.

    Attributes:
        ordinary_target: The confidence that a field needs to become Final.
        sensitive_target: The confidence for a sensitive species.
        annotator_starting_reliability: What an annotator weighs until a calibration learns her
            own value.
        expert_starting_reliability: What an expert or a specialist weighs until then.
        minimum_agreeing_people: The people who must agree; an expert counts as two.
        animal_answer_weight: The weight of an animal answer, chosen or accepted.
        blank_answer_weight: The weight of a blank answer.
        blank_minimum_annotators: The annotators who must answer blank before a blank is Final.
        detector_blank_weight: The detector's fixed vote on a blank, in points.
        answers_before_experts: The annotators' answers after which a field goes to the experts.
        sensitive_species_experts: The agreeing experts that a sensitive species' species field
            needs.
        annotators_beside_one_expert: The annotators that one expert needs beside her instead.
        individual_needs_expert: Whether the individual field needs an expert among those who
            agree.
        count_tolerance_share: The share of the median within which counts raised by hand agree.
        blank_audit_share: The share of Final blanks drawn for the blank sweep.
        random_check_share: The share of Final sequences drawn for the random check.
        audit_line: How sure the audit's models must be of another value to send a field on.
        box_match_overlap: The overlap at which two boxes or spans match.
    """

    ordinary_target: float
    sensitive_target: float
    annotator_starting_reliability: float
    expert_starting_reliability: float
    minimum_agreeing_people: int
    animal_answer_weight: float
    blank_answer_weight: float
    blank_minimum_annotators: int
    detector_blank_weight: float
    answers_before_experts: int
    sensitive_species_experts: int
    annotators_beside_one_expert: int
    individual_needs_expert: bool
    count_tolerance_share: float
    blank_audit_share: float
    random_check_share: float
    audit_line: float
    box_match_overlap: float


# The subscriber writes each parameter to the column of its own name, so it reads the names here.
RULE_PARAMETERS: Final = tuple(field.name for field in dataclasses.fields(RuleValues))

# These values are version 1 of every organisation on every computer, and each computer derives
# them from the code of its own release. They stay fixed once a release carries them: a founding
# record must give the same rows on every computer and in every replay (C52 of D-1079), and two
# releases with different values would give one organisation two versions 1. An organisation
# changes a default only through its own signed acts (UC-37, UC-43). The tests of this module pin
# the rule's values to UC-37 and the fields to UC-43.
#
# UC-37 step 1 gives each default with its parameter (D-692). The detector's vote of 1.39 points
# follows D-1008. UC-37 gives the tolerance of a count as exact for a count taken from the tracks
# and a tenth of the median for a count raised by hand (D-693), so the parameter holds the tenth.
DEFAULT_RULE: Final = RuleValues(
    ordinary_target=0.95,
    sensitive_target=0.985,
    annotator_starting_reliability=0.80,
    expert_starting_reliability=0.97,
    minimum_agreeing_people=3,
    animal_answer_weight=1.0,
    blank_answer_weight=0.5,
    blank_minimum_annotators=4,
    detector_blank_weight=1.39,
    answers_before_experts=5,
    sensitive_species_experts=2,
    annotators_beside_one_expert=2,
    individual_needs_expert=True,
    count_tolerance_share=0.1,
    blank_audit_share=0.10,
    random_check_share=0.10,
    audit_line=0.70,
    box_match_overlap=0.5,
)


class FieldRole(StrEnum):
    """The part that one default field plays in PACHA, which the field's identifier derives from.

    C8 of D-1066 asks for an enumeration of a fixed list. The subscriber derives each field's
    identifier from the founding record and the role's value. A value never changes. After a
    rename, a computer on the later release would derive other identifiers for the fields of an
    existing organisation than the computers on earlier releases hold. A replay there would also
    rebuild the fields under identifiers that the organisation's records do not name (C52 of
    D-1079).
    """

    SPECIES = "species"
    COUNT = "count"
    OBSERVATION_TYPE = "observation type"
    SEX = "sex"
    LIFE_STAGE = "life stage"
    BEHAVIOUR = "behaviour"


@dataclass(frozen=True, slots=True)
class DefaultValue:
    """One starting value of a default list field, such as «Macho» of «Sexo».

    Attributes:
        name: The value's name, in Spanish with its English translation (D-807).
        camtrap_term: The Camtrap DP term that the export writes for the value. None for a value
            of «Qué hace», since the export writes its English name instead (D-808).
        definition: The one-line definition that the annotator reads beside the value, in both
            languages, or None for a value without one.
    """

    name: MultilingualText
    camtrap_term: str | None = None
    definition: MultilingualText | None = None


@dataclass(frozen=True, slots=True)
class DefaultField:  # pylint: disable=too-many-instance-attributes  # A field has these attributes.
    """One observation field that every organisation starts with.

    Attributes:
        role: The part of the field in PACHA. The subscriber derives the field's identifier from
            the founding record and this role, so every computer gives the field the same
            identifier (C52 of D-1079).
        name: The field's name, in Spanish with its English translation (D-807).
        kind: A list of values, a number or the species list.
        several_values: Whether one answer may hold several values.
        answer_granularity: One answer per animal, or time ranges along the track.
        level_of_measurement: The level that sets the field's agreement alpha.
        fixed: Whether the field is PACHA's own, which nobody renames, retires or deletes.
        camtrap_column: The Camtrap DP column that the export writes the field to.
        unit: The unit of a number field's answers, or None for any other field.
        depends_on: The roles of the fields that a batch asking this field asks too wherever they
            are not Final (A66, D-510, D-805).
        values: The starting values of a list field, in the order that its list shows them. The
            subscriber writes each value's place in this tuple as its position.
    """

    role: FieldRole
    name: MultilingualText
    kind: FieldKind
    several_values: bool
    answer_granularity: AnswerGranularity
    level_of_measurement: LevelOfMeasurement
    fixed: bool
    camtrap_column: str
    unit: str | None = None
    depends_on: tuple[FieldRole, ...] = ()
    values: tuple[DefaultValue, ...] = ()


def _named(spanish: str, english: str) -> MultilingualText:
    """Write a text in Spanish, its original language, with its English translation (D-807)."""
    return MultilingualText(
        original=spanish,
        original_language=InterfaceLanguage.SPANISH,
        translations={InterfaceLanguage.ENGLISH: english},
    )


def _behaviour(
    spanish: str, english: str, spanish_definition: str, english_definition: str
) -> DefaultValue:
    """Write one value of «Qué hace» with the definition that the annotator reads (D-808)."""
    return DefaultValue(
        _named(spanish, english), definition=_named(spanish_definition, english_definition)
    )


_PER_ANIMAL: Final = AnswerGranularity.ONE_ANSWER_PER_ANIMAL

# The starting values of the four list fields, each list in the order that the annotation screen
# shows it. The planner decided the texts on 18 November 2026 (D-1114), because the approved
# documents gave no English names and no definitions:
#
# - The observation type, the sex and the life stage take the values of the annotation screen of
#   the Figma. Their Camtrap DP terms come from the dictionary's row observationType, from D-353
#   for the life stage, and from the standard's own terms for the sex.
# - «Qué hace» takes the twelve values of D-808, each with its one-line definition. The twelve
#   values carry no Camtrap DP term, since the export writes their English names (D-808).
# - No list holds «No sé» or «No se ve». An answer of either kind holds no value: an annotator's
#   unknown is a flag and an expert's unknown a vote (D-564, D-748), and a not visible answer
#   counts in every field (D-254). The dictionary's unknown is that answer, and unclassified
#   marks an observation that nobody classified, so neither enters the observation type's list.
_OBSERVATION_TYPES: Final = (
    DefaultValue(_named("Animal", "Animal"), camtrap_term="animal"),
    DefaultValue(_named("Persona", "Person"), camtrap_term="human"),
    DefaultValue(_named("Vehículo", "Vehicle"), camtrap_term="vehicle"),
    DefaultValue(_named("Vacía", "Blank"), camtrap_term="blank"),
)
_SEXES: Final = (
    DefaultValue(_named("Macho", "Male"), camtrap_term="male"),
    DefaultValue(_named("Hembra", "Female"), camtrap_term="female"),
)
# The screen lists the oldest stage first. The ordinal agreement of D-793 reads «Cría» before
# «Juvenil» before «Adulto», which is this order reversed, and a reversed order keeps every
# distance between two stages.
_LIFE_STAGES: Final = (
    DefaultValue(_named("Adulto", "Adult"), camtrap_term="adult"),
    DefaultValue(_named("Juvenil", "Juvenile"), camtrap_term="subadult"),
    DefaultValue(_named("Cría", "Young"), camtrap_term="juvenile"),
)
_BEHAVIOURS: Final = (
    _behaviour("Camina", "Walks", "Avanza al paso.", "Moves at a walk."),
    _behaviour("Corre", "Runs", "Avanza a la carrera.", "Moves at a run."),
    _behaviour(
        "Come",
        "Eats",
        "Come, pasta, ramonea u hoza en busca de comida.",
        "Eats, grazes, browses or roots for food.",
    ),
    _behaviour("Bebe", "Drinks", "Toma agua.", "Takes water."),
    _behaviour(
        "Olfatea",
        "Sniffs",
        "Huele el suelo, una planta, el aire u otro animal.",
        "Smells the ground, a plant, the air or another animal.",
    ),
    _behaviour(
        "Marca",
        "Marks",
        "Deja olor, orina, heces o rasguños para marcar su territorio.",
        "Leaves scent, urine, dung or scratches to mark its territory.",
    ),
    _behaviour(
        "Vigila",
        "Watches",
        "Se detiene alerta, con la cabeza alta.",
        "Stops, alert, with its head up.",
    ),
    _behaviour(
        "Mira la cámara",
        "Looks at the camera",
        "Mira hacia la cámara.",
        "Looks towards the camera.",
    ),
    _behaviour(
        "Descansa",
        "Rests",
        "Está echado, sentado o quieto.",
        "Lies, sits or stands still.",
    ),
    _behaviour(
        "Se acicala",
        "Grooms",
        "Se lame, se rasca o se limpia.",
        "Licks, scratches or cleans itself.",
    ),
    _behaviour(
        "Con otro animal",
        "With another animal",
        "Se relaciona con otro animal: juega, pelea, lo sigue o lo amamanta.",
        "Interacts with another animal: plays, fights, follows or nurses it.",
    ),
    _behaviour(
        "Trepa o está posado",
        "Climbs or perches",
        "Sube a un árbol o a una roca, o está posado en lo alto.",
        "Climbs a tree or a rock, or perches up high.",
    ),
)

# The six fields that UC-43 names, in the order it names them. The Spanish names are those of
# UC-43 and of the dictionary, which alone names the life stage. The English names are the
# dictionary's English terms, since no document gives other ones. A field here differs from
# another only where the design says so:
#
# - The count, the sex and the life stage depend on the species, and the species, the observation
#   type and the behaviour depend on no field (D-510, D-805).
# - «Cuántos» and «Tipo de observación» are PACHA's and fixed (D-802).
# - «Qué hace» takes several values and time ranges along the track, as the behaviour does
#   (D-688, D-804).
# - The life stage is ordinal: «Cría» before «Juvenil» before «Adulto» (D-793).
# - A number takes one answer per animal (D-804), and its level is ratio (D-803).
# - The Camtrap DP column is the standard's own name for each field's observation column
#   (D-083, D-084); every default field has one, so none travels as an observation tag.
# - «Cuántos» has an empty unit: the documents give a unit to the fields an organisation creates,
#   such as centimetres for a tail, and none to the count, so the unit stays empty until a
#   document gives one.
DEFAULT_FIELDS: Final = (
    DefaultField(
        role=FieldRole.SPECIES,
        name=_named("Especie", "Species"),
        kind=FieldKind.SPECIES,
        several_values=False,
        answer_granularity=_PER_ANIMAL,
        level_of_measurement=LevelOfMeasurement.NOMINAL,
        fixed=False,
        camtrap_column="scientificName",
    ),
    DefaultField(
        role=FieldRole.COUNT,
        name=_named("Cuántos", "Count"),
        kind=FieldKind.NUMBER,
        several_values=False,
        answer_granularity=_PER_ANIMAL,
        level_of_measurement=LevelOfMeasurement.RATIO,
        fixed=True,
        camtrap_column="count",
        unit="",
        depends_on=(FieldRole.SPECIES,),
    ),
    DefaultField(
        role=FieldRole.OBSERVATION_TYPE,
        name=_named("Tipo de observación", "Observation type"),
        kind=FieldKind.LIST_OF_VALUES,
        several_values=False,
        answer_granularity=_PER_ANIMAL,
        level_of_measurement=LevelOfMeasurement.NOMINAL,
        fixed=True,
        camtrap_column="observationType",
        values=_OBSERVATION_TYPES,
    ),
    DefaultField(
        role=FieldRole.SEX,
        name=_named("Sexo", "Sex"),
        kind=FieldKind.LIST_OF_VALUES,
        several_values=False,
        answer_granularity=_PER_ANIMAL,
        level_of_measurement=LevelOfMeasurement.NOMINAL,
        fixed=False,
        camtrap_column="sex",
        depends_on=(FieldRole.SPECIES,),
        values=_SEXES,
    ),
    DefaultField(
        role=FieldRole.LIFE_STAGE,
        name=_named("Etapa de desarrollo", "Life stage"),
        kind=FieldKind.LIST_OF_VALUES,
        several_values=False,
        answer_granularity=_PER_ANIMAL,
        level_of_measurement=LevelOfMeasurement.ORDINAL,
        fixed=False,
        camtrap_column="lifeStage",
        depends_on=(FieldRole.SPECIES,),
        values=_LIFE_STAGES,
    ),
    DefaultField(
        role=FieldRole.BEHAVIOUR,
        name=_named("Qué hace", "Behaviour"),
        kind=FieldKind.LIST_OF_VALUES,
        several_values=True,
        answer_granularity=AnswerGranularity.TIME_RANGES_ALONG_THE_TRACK,
        level_of_measurement=LevelOfMeasurement.NOMINAL,
        fixed=False,
        camtrap_column="behavior",
        values=_BEHAVIOURS,
    ),
)
