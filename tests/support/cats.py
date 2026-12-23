"""A short species list of cats and foxes, for the unit tests of the vote at each rank (D-293).

The list holds two species and the genus of Leopardus, two species and the genus of Puma, the
family Felidae and two foxes, one of which has no family. An annotator adds 1.386294 points and
an expert 3.476099, and a rank needs 2.944439 points with three people agreeing (D-691). Three
agreeing annotators reach 4.158882, so one against them leaves 2.772588, which is too little.
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import FieldJudgement, RuleVersion, judge
from pacha.annotation.consensus.rule import FieldShape, Rule
from pacha.annotation.consensus.taxa import RANKS, Lineage, SpeciesList, taxon_named
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import FieldKind, ReviewReason, Role, TaxonRank
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, RecordId, SpeciesGroupId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.votes import START, vote

SPECIES, GENUS, FAMILY, ORDER, CLASS = RANKS
RULE: Final = Rule.of(DEFAULT_RULE)
SMALL_CATS: Final = SpeciesGroupId(uuid.UUID(int=901))
BIG_CATS: Final = SpeciesGroupId(uuid.UUID(int=902))
FELIDAE_TAXON: Final = taxon_named(FAMILY, "Felidae")
CANIDAE_TAXON: Final = taxon_named(FAMILY, "Canidae")
CARNIVORA_TAXON: Final = taxon_named(ORDER, "Carnivora")
MAMMALIA_TAXON: Final = taxon_named(CLASS, "Mammalia")
CAT_GROUPS: Final = {FAMILY: FELIDAE_TAXON, ORDER: CARNIVORA_TAXON, CLASS: MAMMALIA_TAXON}


def value_numbered(number: int) -> FieldValueId:
    """Give a value of the list the identifier that its number names."""
    return FieldValueId(uuid.UUID(int=number))


TIGRINUS: Final = value_numbered(301)
WIEDII: Final = value_numbered(302)
LEOPARDUS: Final = value_numbered(303)
CONCOLOR: Final = value_numbered(304)
YAGOUAROUNDI: Final = value_numbered(305)
PUMA: Final = value_numbered(306)
FELIDAE: Final = value_numbered(307)
CULPAEUS: Final = value_numbered(308)
UNPLACED_FOX: Final = value_numbered(309)
UNLISTED: Final = value_numbered(310)
LINEAGES: Final = {
    value: Lineage.of(value, name, rank, groups=groups, species_group=group)
    for value, name, rank, groups, group in (
        (TIGRINUS, "Leopardus tigrinus", SPECIES, CAT_GROUPS, SMALL_CATS),
        (WIEDII, "Leopardus wiedii", SPECIES, CAT_GROUPS, SMALL_CATS),
        (LEOPARDUS, "Leopardus", GENUS, CAT_GROUPS, SMALL_CATS),
        (CONCOLOR, "Puma concolor", SPECIES, CAT_GROUPS, BIG_CATS),
        (YAGOUAROUNDI, "Puma yagouaroundi", SPECIES, CAT_GROUPS, BIG_CATS),
        (PUMA, "Puma", GENUS, CAT_GROUPS, BIG_CATS),
        (FELIDAE, "Felidae", FAMILY, CAT_GROUPS, None),
        (
            CULPAEUS,
            "Lycalopex culpaeus",
            SPECIES,
            {FAMILY: CANIDAE_TAXON, ORDER: CARNIVORA_TAXON, CLASS: MAMMALIA_TAXON},
            None,
        ),
        (UNPLACED_FOX, "Lycalopex sechurae", SPECIES, {}, None),
    )
}
FIELD: Final = FieldShape(FieldKind.SPECIES, several_values=False, species=SpeciesList(LINEAGES))
"""The species field while no group has an accepted rank, so PACHA asks every species."""
GENUS_ACCEPTED: Final = dataclasses.replace(FIELD, accepted_ranks={SMALL_CATS: GENUS})
"""The same field where the genus is enough for a small cat."""
EXPERT: Final = Role.EXPERT
SELMA: Final = 900
ONLY_SELMA: Final = ExpertsOnHand(frozenset({PersonId(uuid.UUID(int=SELMA))}), frozenset())
"""One active expert, so nothing is waived."""
NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())
"""No active expert, so the rule waives the expert of a flag and of a sensitive species (D-273)."""


def judge_cats(shape: FieldShape, *values: FieldValueId) -> FieldJudgement:
    """Judge one annotator's answer for each value, in the order given."""
    return judge([vote(value) for value in values], shape, RULE)


def cats_with(*rows: tuple[FieldValueId, Lineage]) -> SpeciesList:
    """Give the same list with more values, or with other rows for the values it holds."""
    return SpeciesList({**LINEAGES, **dict(rows)})


def ranks_of(judged: FieldJudgement) -> list[TaxonRank]:
    """Name the ranks at which a field is Final, the finest first."""
    return [each.rank for each in judged.final_ranks]


def reasons_of(judged: FieldJudgement) -> set[ReviewReason]:
    """Name the reasons for which a field still waits in the review queue."""
    spells = {
        ReviewReason.FLAG: judged.history.flag,
        ReviewReason.SENSITIVE_SPECIES: judged.history.sensitive,
        ReviewReason.ANSWERS_DISAGREE: judged.history.disagreement,
    }
    return {reason for reason, spell in spells.items() if spell is not None and spell.holds}


def version_at(minute: int, version: RuleVersion) -> tuple[ArrivalKey, RuleVersion]:
    """Let a version of the rule arrive some minutes after START, where `vote` puts its answers."""
    arrival = ArrivalKey(START + dt.timedelta(minutes=minute), RecordId(uuid.UUID(int=minute)))
    return arrival, version
