"""Property tests of the rule that decides which proposals an acceptance takes (UC-02 V5.3, E6).

The rule is pure: a field of a sequence holds the proposals that models made on it, and an
acceptance of one scope takes some of them. The tests draw fields and proposals and check what
must hold for every one: where two proposals of a field of one value differ, no acceptance of
several values takes any of them, and a value she chose herself stays hers.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterable

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.domain import Answer, BatchAssignment, FieldOfASequence, Proposal
from pacha.shared_kernel.dtos import ProposalAcceptance
from pacha.shared_kernel.enumerations import (
    AcceptanceScope,
    AnswerKind,
    AssignmentKind,
    FieldKind,
    FieldState,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)

_SEQUENCE = SequenceId(uuid.UUID(int=1))
_ROW = FieldOfASequenceId(uuid.UUID(int=2))
_FIELD = ObservationFieldId(uuid.UUID(int=3))
_TRACK = TrackId(uuid.UUID(int=4))
_ANNOTATOR = PersonId(uuid.UUID(int=5))
_VALUES = tuple(FieldValueId(uuid.UUID(int=100 + n)) for n in range(3))
_MODELS = tuple(ModelId(uuid.UUID(int=200 + n)) for n in range(3))
_MADE_AT = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
_CASES = settings(max_examples=200, deadline=None)

_SCOPES = st.sampled_from(
    [
        AcceptanceScope.ANIMAL_VALUES,
        AcceptanceScope.FIELD_FOR_ALL_ANIMALS,
        AcceptanceScope.AGREED_VALUES,
    ]
)


def _proposal(value: FieldValueId, model: ModelId, number: int) -> Proposal:
    return Proposal(
        id=ObservationId(uuid.UUID(int=1000 + number)),
        sequence=_SEQUENCE,
        field_of_a_sequence=_ROW,
        field=_FIELD,
        track=_TRACK,
        values=frozenset({value}),
        number_value=None,
        classification_probability=0.5,
        model_category=None,
        proposed_by=model,
        inference_run=InferenceRunId(uuid.UUID(int=2000 + number)),
    )


def _field(proposals: Iterable[Proposal], *, several: bool = False) -> FieldOfASequence:
    return FieldOfASequence(
        state=FieldState.OPEN,
        final_kind=None,
        final_number=None,
        lead=0.0,
        answers_still_needed=1,
        needs_another_expert=False,
        final_under_waiver=False,
        names_sensitive_species=False,
        disputed_blank=False,
        sequence=_SEQUENCE,
        shown_by=frozenset(),
        id=_ROW,
        field=_FIELD,
        track=_TRACK,
        kind=FieldKind.LIST_OF_VALUES,
        several_values=several,
        values=frozenset(_VALUES),
        people_values=frozenset(),
        proposals=tuple(proposals),
    )


def _acceptance(scope: AcceptanceScope, **named: object) -> ProposalAcceptance:
    parts: dict[str, object] = {"track": None, "field": None, "value": None, "model": None}
    return ProposalAcceptance.model_validate({"scope": scope, **parts, **named})


def _wide(scope: AcceptanceScope) -> ProposalAcceptance:
    # An acceptance of the given scope that names this field and this animal.
    return _acceptance(scope, track=_TRACK, field=_FIELD)


_PROPOSALS = st.lists(
    st.tuples(st.sampled_from(_VALUES), st.sampled_from(_MODELS)), max_size=6
).map(lambda made: [_proposal(value, model, n) for n, (value, model) in enumerate(made)])


@_CASES
@given(proposals=_PROPOSALS, scope=_SCOPES)
def test_a_wide_scope_takes_all_of_a_field_whose_proposals_agree_and_none_otherwise(
    proposals: list[Proposal], scope: AcceptanceScope
) -> None:
    taken = _field(proposals).proposals_taken(_wide(scope))

    agree = len({p.values for p in proposals}) <= 1
    assert taken == (set(proposals) if agree else set())


@_CASES
@given(proposals=_PROPOSALS, scope=_SCOPES)
def test_a_field_of_one_value_never_gives_two_values_to_a_wide_scope(
    proposals: list[Proposal], scope: AcceptanceScope
) -> None:
    taken = _field(proposals).proposals_taken(_wide(scope))

    assert len({value for p in taken for value in p.values}) <= 1


@_CASES
@given(proposals=_PROPOSALS, scope=_SCOPES)
def test_a_field_of_several_values_takes_every_proposal_since_each_value_votes_alone(
    proposals: list[Proposal], scope: AcceptanceScope
) -> None:
    taken = _field(proposals, several=True).proposals_taken(_wide(scope))

    assert taken == set(proposals)


@_CASES
@given(
    proposals=_PROPOSALS,
    value=st.sampled_from(_VALUES),
    model=st.none() | st.sampled_from(_MODELS),
)
def test_one_value_takes_exactly_the_proposals_that_name_it_from_the_model_it_names(
    proposals: list[Proposal], value: FieldValueId, model: ModelId | None
) -> None:
    acceptance = _acceptance(
        AcceptanceScope.ONE_VALUE, track=_TRACK, field=_FIELD, value=str(value), model=model
    )

    taken = _field(proposals).proposals_taken(acceptance)

    assert taken == {
        p for p in proposals if value in p.values and (model is None or p.proposed_by == model)
    }


# What each scope reads: an acceptance that names another animal, or another field, takes all the
# proposals of this field only when its scope does not read that part.
_READS: dict[AcceptanceScope, tuple[bool, bool]] = {
    AcceptanceScope.ONE_VALUE: (True, True),
    AcceptanceScope.ANIMAL_VALUES: (True, False),
    AcceptanceScope.FIELD_FOR_ALL_ANIMALS: (False, True),
    AcceptanceScope.AGREED_VALUES: (False, False),
}


@_CASES
@given(proposals=_PROPOSALS, scope=st.sampled_from(list(AcceptanceScope)))
def test_an_acceptance_that_names_another_animal_or_field_takes_nothing_where_its_scope_reads_it(
    proposals: list[Proposal], scope: AcceptanceScope
) -> None:
    other_track, other_field = TrackId(uuid.UUID(int=8)), ObservationFieldId(uuid.UUID(int=9))
    value = {"value": str(_VALUES[0])} if scope is AcceptanceScope.ONE_VALUE else {}
    # A field of several values takes every proposal, so only the scope decides what it takes.
    here = _field(proposals, several=True)
    reads_track, reads_field = _READS[scope]

    on_another_animal = here.proposals_taken(
        _acceptance(scope, track=other_track, field=_FIELD, **value)
    )
    on_another_field = here.proposals_taken(
        _acceptance(scope, track=_TRACK, field=other_field, **value)
    )

    assert on_another_animal == (set() if reads_track else set(proposals))
    assert on_another_field == (set() if reads_field else set(proposals))


@pytest.mark.parametrize(
    "acceptance",
    [
        _acceptance(AcceptanceScope.ONE_VALUE, track=_TRACK, field=_FIELD),
        _acceptance(AcceptanceScope.ONE_VALUE, track=_TRACK, value="x"),
        _acceptance(AcceptanceScope.ANIMAL_VALUES),
        _acceptance(AcceptanceScope.FIELD_FOR_ALL_ANIMALS),
    ],
    ids=["one value without a value", "one value without a field", "animal", "field"],
)
def test_an_acceptance_lacks_a_part_its_scope_reads_and_is_refused(
    acceptance: ProposalAcceptance,
) -> None:
    with pytest.raises(InvalidInputError):
        _field([]).proposals_taken(acceptance)


def test_one_value_reads_a_number_proposal_from_its_decimal_text() -> None:
    count = dataclasses.replace(
        _proposal(_VALUES[0], _MODELS[0], 0), values=frozenset(), number_value=3.0
    )
    acceptance = _acceptance(AcceptanceScope.ONE_VALUE, track=_TRACK, field=_FIELD, value="3")

    assert _field([count]).proposals_taken(acceptance) == {count}
    assert _field([count]).proposals_taken(acceptance.model_copy(update={"value": "four"})) == set()


# --- the answer that an acceptance writes


def _assignment() -> BatchAssignment:
    return BatchAssignment(
        AssignmentId(uuid.UUID(int=6)),
        _ANNOTATOR,
        _ANNOTATOR,
        _MADE_AT,
        kind=AssignmentKind.ANNOTATION,
        batch=BatchId(uuid.UUID(int=7)),
        covered_sequences=frozenset({_SEQUENCE}),
    )


def _answer(values: frozenset[FieldValueId], *, time_taken: dt.timedelta | None) -> Answer:
    return Answer(
        id=ObservationId(uuid.UUID(int=3000)),
        sequence=_SEQUENCE,
        field_of_a_sequence=_ROW,
        field=_FIELD,
        track=_TRACK,
        classified_by=_ANNOTATOR,
        assignment=AssignmentId(uuid.UUID(int=6)),
        classification_timestamp=_MADE_AT,
        answer_kind=AnswerKind.VALUE,
        values=values,
        number_value=None,
        comment=None,
        time_taken=time_taken,
        accepted_from=frozenset(),
        holds_people=False,
    )


@_CASES
@given(proposals=_PROPOSALS.filter(bool), several=st.booleans())
def test_her_accepted_answer_names_each_proposal_and_each_model_it_took(
    proposals: list[Proposal], *, several: bool
) -> None:
    a_field = _field(proposals, several=several)
    taken = a_field.proposals_taken(_wide(AcceptanceScope.AGREED_VALUES))
    if not taken:
        return

    accepted = _assignment().accept(_ANNOTATOR, a_field, taken, her_answer=None, made_at=_MADE_AT)

    assert accepted is not None
    assert accepted.accepted_proposals == {p.id for p in taken}
    assert accepted.accepted_from == {p.proposed_by for p in taken}
    assert accepted.values == {value for p in taken for value in p.values}
    assert accepted.classified_by == _ANNOTATOR
    assert (accepted.answer_kind, accepted.time_taken) == (AnswerKind.VALUE, None)


def test_her_own_value_on_a_field_of_one_value_stays_hers() -> None:
    a_field = _field([_proposal(_VALUES[0], _MODELS[0], 0)])
    hers = _answer(frozenset({_VALUES[1]}), time_taken=dt.timedelta(seconds=5))

    accepted = _assignment().accept(
        _ANNOTATOR, a_field, set(a_field.proposals), her_answer=hers, made_at=_MADE_AT
    )

    assert accepted is None


def test_the_empty_answer_that_her_box_opened_gives_way_to_the_accepted_value() -> None:
    a_field = _field([_proposal(_VALUES[0], _MODELS[0], 0)])
    opened = _answer(frozenset(), time_taken=None)

    accepted = _assignment().accept(
        _ANNOTATOR, a_field, set(a_field.proposals), her_answer=opened, made_at=_MADE_AT
    )

    assert accepted is not None
    assert accepted.values == {_VALUES[0]}


@_CASES
@given(own=st.sets(st.sampled_from(_VALUES), min_size=1), proposal=st.sampled_from(_VALUES))
def test_a_field_of_several_values_keeps_the_values_she_chose_beside_the_accepted_one(
    own: set[FieldValueId], proposal: FieldValueId
) -> None:
    a_field = _field([_proposal(proposal, _MODELS[0], 0)], several=True)
    hers = _answer(frozenset(own), time_taken=dt.timedelta(seconds=5))

    accepted = _assignment().accept(
        _ANNOTATOR, a_field, set(a_field.proposals), her_answer=hers, made_at=_MADE_AT
    )

    assert accepted is not None
    assert accepted.values == own | {proposal}
    assert accepted.accepted_proposals == {p.id for p in a_field.proposals}


def test_an_accepted_answer_with_no_proposal_or_with_two_values_of_one_field_is_refused() -> None:
    both = [_proposal(_VALUES[0], _MODELS[0], 0), _proposal(_VALUES[1], _MODELS[1], 1)]

    with pytest.raises(InvalidInputError):
        Answer.accepting(
            _field(both),
            _ANNOTATOR,
            AssignmentId(uuid.UUID(int=6)),
            _MADE_AT,
            proposals=frozenset(),
        )
    with pytest.raises(InvalidInputError):
        Answer.accepting(
            _field(both),
            _ANNOTATOR,
            AssignmentId(uuid.UUID(int=6)),
            _MADE_AT,
            proposals=frozenset(both),
        )
