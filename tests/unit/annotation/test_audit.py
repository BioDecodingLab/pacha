"""The audit of the rule: which Final fields go to the experts, and with which sentence (UC-47).

A Final field goes to the experts when MACE or the hierarchical Dawid-Skene model is surer of
another value than the audit line, 70% by default (D-725, D-739). Most tests give the audit a
fake model with a set estimate, so each rule of the audit shows alone; the last ones run the two
real models. Under the default rule three annotators who agree make a field Final (D-691).
"""

import dataclasses
import random
import uuid
from collections.abc import Mapping, Sequence
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.audit import (
    AuditedField,
    AuditMethod,
    AuditSentence,
    Disagreement,
    ModelFinding,
    ModelFit,
    audit,
)
from pacha.annotation.consensus.audit_models import Ballot, Estimate, Label, PeerGroup, Voter
from pacha.annotation.consensus.judgement import FieldJudgement, judge
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape, Points, Rule
from pacha.annotation.consensus.taxa import Lineage, SpeciesList
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AuditModel,
    FieldKind,
    FieldState,
    FinalKind,
    Role,
    TaxonRank,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    PersonId,
    SpeciesGroupId,
)
from tests.support.votes import START, vote

RULE: Final = Rule.of(DEFAULT_RULE)
SPECIES: Final = FieldShape(FieldKind.SPECIES, several_values=False)
DEER: Final = FieldValueId(uuid.UUID(int=11))
GOAT: Final = FieldValueId(uuid.UUID(int=12))
PUMA: Final = FieldValueId(uuid.UUID(int=13))
TAPIR: Final = FieldValueId(uuid.UUID(int=14))
BROCKET: Final = FieldValueId(uuid.UUID(int=15))
_SMALL_CATS: Final = SpeciesGroupId(uuid.UUID(int=21))
FIELD: Final = FieldOfASequenceId(uuid.UUID(int=901))
LINE: Final = DEFAULT_RULE.audit_line
MACE: Final = AuditModel.MACE
HIERARCHICAL: Final = AuditModel.HIERARCHICAL_DAWID_SKENE


@dataclasses.dataclass(frozen=True)
class _Fit:
    estimates: Mapping[FieldOfASequenceId, Estimate]


@dataclasses.dataclass
class _FakeModel:
    """A model with set estimates, which keeps the ballots that the audit gives it."""

    estimates: Mapping[FieldOfASequenceId, Estimate] = dataclasses.field(default_factory=dict)
    read: list[Ballot] = dataclasses.field(default_factory=list)

    def __call__(self, ballots: Sequence[Ballot], deciding: Sequence[Ballot] = ()) -> ModelFit:
        assert not deciding, "the audit learns from every vote and holds none back"
        self.read.extend(ballots)
        return _Fit(self.estimates)


def _finding(label: Label, probability: float, field: FieldOfASequenceId = FIELD) -> AuditMethod:
    return _FakeModel({field: Estimate(label, probability)})


def _audited(*answers: CountedAnswer, field: FieldOfASequenceId = FIELD) -> AuditedField:
    return AuditedField(field, answers, judge(answers, SPECIES, RULE))


def _final_deer(field: FieldOfASequenceId = FIELD) -> AuditedField:
    return _audited(*(vote(DEER, author=person) for person in (1, 2, 3)), field=field)


def _person(number: int) -> PersonId:
    return PersonId(uuid.UUID(int=number))


@pytest.mark.parametrize(("confidence", "listed"), [(0.69, False), (0.70, False), (0.71, True)])
def test_a_model_must_be_surer_of_another_value_than_the_line(
    confidence: float, *, listed: bool
) -> None:
    found = audit(SPECIES, [_final_deer()], LINE, {MACE: _finding(GOAT, confidence)})

    assert bool(found) is listed


def test_a_listed_field_names_what_the_rule_decided_and_what_the_model_found() -> None:
    found = audit(SPECIES, [_final_deer()], LINE, {HIERARCHICAL: _finding(GOAT, 0.81)})

    assert found == (Disagreement(FIELD, DEER, (ModelFinding(HIERARCHICAL, GOAT, 0.81),)),)


def test_a_model_that_finds_the_rule_s_value_lists_nothing() -> None:
    found = audit(SPECIES, [_final_deer()], LINE, {MACE: _finding(DEER, 0.99)})

    assert not found


def _cats(*, genus_listed: bool) -> FieldShape:
    # DEER and GOAT are two species of one genus here, PUMA is of another, and TAPIR is the
    # genus itself where the list has a value for it.
    names = {DEER: "Leopardus inventus", GOAT: "Leopardus fictus", PUMA: "Puma inventus"}
    lineages = {
        value: Lineage.of(value, name, TaxonRank.SPECIES, groups={}, species_group=_SMALL_CATS)
        for value, name in names.items()
    }
    if genus_listed:
        lineages[TAPIR] = Lineage.of(
            TAPIR, "Leopardus", TaxonRank.GENUS, groups={}, species_group=_SMALL_CATS
        )
    return dataclasses.replace(
        SPECIES,
        species=SpeciesList(lineages),
        accepted_ranks={_SMALL_CATS: TaxonRank.GENUS},
    )


@pytest.mark.parametrize(
    ("genus_listed", "found", "listed"),
    [(True, GOAT, False), (True, PUMA, True), (False, PUMA, False)],
    ids=["a species of the genus", "a species of another", "the list has no value to name"],
)
def test_a_field_final_at_the_genus_is_listed_only_against_another_genus(
    *, genus_listed: bool, found: FieldValueId, listed: bool
) -> None:
    # Two answers name one species and one the other, so only their genus is Final (D-293).
    shape = _cats(genus_listed=genus_listed)
    answers = tuple(vote(each, author=person) for person, each in ((1, DEER), (2, DEER), (3, GOAT)))
    field = AuditedField(FIELD, answers, judge(answers, shape, RULE))
    assert field.judgement.state is FieldState.FINAL

    disagreements = audit(shape, [field], LINE, {MACE: _finding(found, 0.99)})

    assert [each.decided for each in disagreements] == ([TAPIR] if listed else [])


def test_the_audit_goes_on_after_a_field_that_it_cannot_list() -> None:
    # The first field is open, the second is Final at a genus that the list lacks, and only the
    # third names a value that a model can dispute.
    shape = _cats(genus_listed=False)
    given = ((DEER,), (DEER, DEER, GOAT), (DEER, DEER, DEER))
    fields = []
    for number, values in enumerate(given, start=1):
        answers = tuple(vote(each, author=person) for person, each in enumerate(values, start=1))
        field = FieldOfASequenceId(uuid.UUID(int=number))
        fields.append(AuditedField(field, answers, judge(answers, shape, RULE)))
    found = {field.field_of_a_sequence: Estimate(PUMA, 0.99) for field in fields}

    disagreements = audit(shape, fields, LINE, {MACE: _FakeModel(found)})

    assert [each.field_of_a_sequence for each in disagreements] == [fields[2].field_of_a_sequence]


@pytest.mark.parametrize("kind", [AnswerKind.NOT_VISIBLE, AnswerKind.UNKNOWN])
def test_a_model_that_finds_no_value_of_the_list_lists_nothing(kind: AnswerKind) -> None:
    # A disagreement names the value that its model prefers (A131), so a preferred kind of
    # answer sends nothing.
    found = audit(SPECIES, [_final_deer()], LINE, {MACE: _finding(kind, 0.99)})

    assert not found


def test_a_field_that_is_not_final_is_never_listed() -> None:
    # Two annotators lead by 2.77 points, short of the 2.94 that the rule needs.
    open_field = _audited(vote(DEER, author=1), vote(DEER, author=2))

    found = audit(SPECIES, [open_field], LINE, {MACE: _finding(GOAT, 0.99)})

    assert open_field.judgement.state is FieldState.OPEN
    assert not found


def test_a_field_that_is_not_final_teaches_the_models_its_votes() -> None:
    other = FieldOfASequenceId(uuid.UUID(int=902))
    model = _FakeModel()

    audit(
        SPECIES, [_final_deer(), _audited(vote(GOAT, author=4), field=other)], LINE, {MACE: model}
    )

    assert Ballot(other, Voter(_person(4), PeerGroup.ANNOTATORS), GOAT) in model.read


def test_the_audit_reads_only_the_answers_that_vote() -> None:
    later = START.replace(minute=45)
    answers = (
        vote(DEER, author=1),
        vote(GOAT, author=1, written=later),
        vote(DEER, author=2, flagged=True),
        vote(author=3, kind=AnswerKind.UNKNOWN),
        vote(author=4, kind=AnswerKind.UNKNOWN, role=Role.EXPERT),
        vote(author=5, kind=AnswerKind.NOT_VISIBLE),
        vote(DEER, author=6, role=Role.COORDINATOR),
    )
    model = _FakeModel()

    audit(SPECIES, [_audited(*answers)], LINE, {MACE: model})

    assert sorted(model.read, key=str) == sorted(
        [
            Ballot(FIELD, Voter(_person(1), PeerGroup.ANNOTATORS), GOAT),
            Ballot(FIELD, Voter(_person(4), PeerGroup.EXPERTS), AnswerKind.UNKNOWN),
            Ballot(FIELD, Voter(_person(5), PeerGroup.ANNOTATORS), AnswerKind.NOT_VISIBLE),
        ],
        key=str,
    )


def test_a_specialist_answers_among_the_experts() -> None:
    model = _FakeModel()

    audit(SPECIES, [_audited(vote(DEER, author=7, role=Role.SPECIALIST))], LINE, {MACE: model})

    assert model.read == [Ballot(FIELD, Voter(_person(7), PeerGroup.EXPERTS), DEER)]


@pytest.mark.parametrize(
    "shape",
    [
        FieldShape(FieldKind.NUMBER, several_values=False),
        FieldShape(FieldKind.LIST_OF_VALUES, several_values=True),
        FieldShape(FieldKind.INDIVIDUAL, several_values=False),
    ],
)
def test_a_field_of_a_number_several_values_or_an_individual_is_not_audited(
    shape: FieldShape,
) -> None:
    model = _FakeModel({FIELD: Estimate(GOAT, 0.99)})

    found = audit(shape, [_final_deer()], LINE, {MACE: model})

    assert (found, model.read) == ((), [])


def test_a_list_field_of_one_value_is_audited() -> None:
    shape = FieldShape(FieldKind.LIST_OF_VALUES, several_values=False)

    found = audit(shape, [_final_deer()], LINE, {MACE: _finding(GOAT, 0.99)})

    assert len(found) == 1


@pytest.mark.parametrize(
    "shape", [SPECIES, _cats(genus_listed=True)], ids=["without ranks", "with ranks"]
)
@pytest.mark.parametrize(
    ("kind", "role", "decided"),
    [
        (AnswerKind.NOT_VISIBLE, Role.ANNOTATOR, AnswerKind.NOT_VISIBLE),
        (AnswerKind.UNKNOWN, Role.EXPERT, AnswerKind.UNKNOWN),
    ],
)
def test_a_field_final_without_a_value_names_its_kind_as_the_rule_s_decision(
    kind: AnswerKind, role: Role, decided: AnswerKind, shape: FieldShape
) -> None:
    # Three annotators' not visible, or two experts' unknown, make the field Final (D-748).
    field = _audited(*(vote(author=person, kind=kind, role=role) for person in (1, 2, 3)))

    (found,) = audit(shape, [field], LINE, {MACE: _finding(GOAT, 0.99)})

    assert found.decided == decided


@pytest.mark.parametrize(
    ("hierarchical_value", "sentence"),
    [(GOAT, AuditSentence.MODELS_FIND_ONE_VALUE), (PUMA, AuditSentence.MODELS_FIND_SEVERAL_VALUES)],
)
def test_the_sentence_says_whether_both_models_find_the_same_value(
    hierarchical_value: FieldValueId, sentence: AuditSentence
) -> None:
    models = {MACE: _finding(GOAT, 0.81), HIERARCHICAL: _finding(hierarchical_value, 0.77)}

    (found,) = audit(SPECIES, [_final_deer()], LINE, models)

    assert found.sentence is sentence


def test_one_model_s_finding_gives_the_sentence_of_one_model() -> None:
    models = {MACE: _finding(GOAT, 0.81), HIERARCHICAL: _finding(GOAT, 0.69)}

    (found,) = audit(SPECIES, [_final_deer()], LINE, models)

    assert (found.findings, found.sentence) == (
        (ModelFinding(MACE, GOAT, 0.81),),
        AuditSentence.ONE_MODEL,
    )


@pytest.mark.parametrize(
    ("confidences", "surest"),
    [
        ((0.75, 0.80), ModelFinding(HIERARCHICAL, PUMA, 0.80)),
        ((0.80, 0.75), ModelFinding(MACE, GOAT, 0.80)),
        ((0.80, 0.80), ModelFinding(MACE, GOAT, 0.80)),
    ],
)
def test_the_surer_model_names_the_saved_disagreement(
    confidences: tuple[float, float], surest: ModelFinding
) -> None:
    mace_sure, hierarchical_sure = confidences
    models = {MACE: _finding(GOAT, mace_sure), HIERARCHICAL: _finding(PUMA, hierarchical_sure)}

    (found,) = audit(SPECIES, [_final_deer()], LINE, models)

    assert found.surest == surest


def test_a_disagreement_needs_a_finding() -> None:
    with pytest.raises(ValueError, match="no other value"):
        Disagreement(FIELD, DEER, ())


def test_the_disagreements_follow_the_order_of_their_fields() -> None:
    fields = [FieldOfASequenceId(uuid.UUID(int=number)) for number in (930, 910, 920)]
    model = _FakeModel({field: Estimate(GOAT, 0.99) for field in fields})

    found = audit(SPECIES, [_final_deer(field) for field in fields], LINE, {MACE: model})

    assert [disagreement.field_of_a_sequence for disagreement in found] == sorted(fields, key=str)


def _habitual_guessers() -> list[AuditedField]:
    # Five knowers name the true value of twelve fields, and four guessers answer brocket deer
    # on most. On the disputed field four guessers answer brocket deer and one knower goat, so
    # the rule makes it Final as brocket deer.
    truths = (DEER, GOAT, PUMA, TAPIR)
    fields: list[AuditedField] = []
    for number in range(12):
        truth = truths[number % 4]
        answers = [vote(truth, author=10 + knower) for knower in range(5)]
        answers += [
            vote(truths[0] if (number + guesser) % 4 == 0 else BROCKET, author=20 + guesser)
            for guesser in range(4)
        ]
        fields.append(_audited(*answers, field=FieldOfASequenceId(uuid.UUID(int=800 + number))))
    disputed = [vote(GOAT, author=10), *(vote(BROCKET, author=20 + n) for n in range(4))]
    return [*fields, _audited(*disputed)]


def test_both_models_send_the_field_that_four_habitual_guessers_made_final() -> None:
    fields = _habitual_guessers()

    found = audit(SPECIES, fields, LINE)

    assert fields[-1].judgement.final_values == {BROCKET}
    assert [
        (
            disagreement.field_of_a_sequence,
            [(finding.found_by, finding.preferred_value) for finding in disagreement.findings],
        )
        for disagreement in found
    ] == [(FIELD, [(MACE, GOAT), (HIERARCHICAL, GOAT)])]


def test_three_annotators_who_always_agree_leave_nothing_for_the_experts() -> None:
    fields = [
        _audited(
            *(vote((DEER, GOAT, PUMA)[number % 3], author=person) for person in (1, 2, 3)),
            field=FieldOfASequenceId(uuid.UUID(int=800 + number)),
        )
        for number in range(12)
    ]

    assert not audit(SPECIES, fields, LINE)


def _final(decided: FieldValueId) -> FieldJudgement:
    return FieldJudgement(
        FieldState.FINAL,
        FinalKind.VALUE,
        None,
        Points(0),
        0,
        frozenset(),
        final_values=frozenset({decided}),
    )


_PEOPLE: Final = tuple(range(1, 7))
_VALUES: Final = (DEER, GOAT, PUMA)


@st.composite
def _observation_fields(draw: st.DrawFn) -> list[AuditedField]:
    # Each field takes answers from some of six people, each as an annotator or an expert, and a
    # decided value drawn apart from the answers, so many fields disagree with a model.
    fields: list[AuditedField] = []
    for number in range(draw(st.integers(min_value=2, max_value=6))):
        people = draw(st.lists(st.sampled_from(_PEOPLE), min_size=1, max_size=5, unique=True))
        answers = tuple(
            vote(
                draw(st.sampled_from(_VALUES)),
                author=person,
                role=draw(st.sampled_from((Role.ANNOTATOR, Role.EXPERT))),
            )
            for person in people
        )
        decided = draw(st.sampled_from(_VALUES))
        field = FieldOfASequenceId(uuid.UUID(int=900 + number))
        fields.append(AuditedField(field, answers, _final(decided)))
    return fields


# The lowest line that the rule allows lists the most fields, so the properties compare many.
_LOWEST_LINE: Final = 0.51


@given(fields=_observation_fields(), names=st.permutations(_PEOPLE))
def test_renaming_the_people_changes_no_result(
    fields: list[AuditedField], names: list[int]
) -> None:
    renamed_person = dict(zip(_PEOPLE, names, strict=True))
    renamed = [
        dataclasses.replace(
            field,
            answers=tuple(
                dataclasses.replace(answer, author=_person(renamed_person[answer.author.int]))
                for answer in field.answers
            ),
        )
        for field in fields
    ]

    assert audit(SPECIES, renamed, _LOWEST_LINE) == audit(SPECIES, fields, _LOWEST_LINE)


@given(fields=_observation_fields(), shuffler=st.randoms(use_true_random=False))
def test_reordering_the_answers_changes_no_result(
    fields: list[AuditedField], shuffler: random.Random
) -> None:
    reordered = [
        dataclasses.replace(
            field, answers=tuple(shuffler.sample(field.answers, len(field.answers)))
        )
        for field in shuffler.sample(fields, len(fields))
    ]

    assert audit(SPECIES, reordered, _LOWEST_LINE) == audit(SPECIES, fields, _LOWEST_LINE)
