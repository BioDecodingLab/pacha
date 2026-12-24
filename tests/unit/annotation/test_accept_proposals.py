"""Tests of accept_proposals: which proposals an acceptance takes and what her answer names.

The scenes follow UC-02 V5 and E6. Models and datasets writes the proposals' records in a later
task (MD1), so each test seeds them as rows, and Annotation reads them as it will.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from pacha.annotation.errors import AssignmentNoLongerOpen
from pacha.shared_kernel.dtos import ProposalAcceptance
from pacha.shared_kernel.enumerations import AcceptanceScope, AnswerOrigin, BoxKind
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    PersonId,
    TrackId,
)
from tests.support.annotation import PartitionWorld
from tests.support.annotation_models import USUAL_RUN
from tests.support.answers import AnswerScene, accepted_value
from tests.support.track_queries import seed_box

_SPECIES_MODEL = ModelId(uuid.UUID(int=101))
_COMPARISON_MODEL = ModelId(uuid.UUID(int=102))
_ONE_SECOND = dt.timedelta(seconds=1)


def _with_one_value_species(taken: AnswerScene) -> AnswerScene:
    # The species takes one value, unlike the behaviour (D-688).
    with taken.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET several_values = 0 WHERE id = ?", (str(taken.listed),)
        )
    return taken


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[AnswerScene]:
    with PartitionWorld.open(tmp_path) as world:
        yield _with_one_value_species(AnswerScene.take(world))


_NOTHING = {"track": None, "field": None, "value": None, "model": None}


def _acceptance(scope: AcceptanceScope, **named: object) -> ProposalAcceptance:
    return ProposalAcceptance.model_validate({"scope": scope, **_NOTHING, **named})


def _accept(scene: AnswerScene, scope: AcceptanceScope, **named: object) -> None:
    scene.world.service.accept_proposals(scene.holder, scene.sequence, _acceptance(scope, **named))


def _one_value(
    scene: AnswerScene, model: ModelId | None = None, *, track: TrackId | None = None
) -> None:
    _accept(
        scene,
        AcceptanceScope.ONE_VALUE,
        track=track or scene.track,
        field=scene.listed,
        value=str(scene.values[0]),
        model=model,
    )


def _answers_on(scene: AnswerScene, track: TrackId) -> list[tuple[str, str]]:
    """Read the identifier and the values of each answer on the list field of a track."""
    rows = scene.world.rows(
        "SELECT a.id, COALESCE(group_concat(v.field_value), '') FROM answer a"
        " JOIN observation o ON o.id = a.id LEFT JOIN observation_values v ON v.observation = a.id"
        " WHERE o.field_of_a_sequence = ? GROUP BY a.id ORDER BY o.classification_timestamp, a.id",
        scene.row_of(scene.listed, track=track),
    )
    return [(str(row[0]), str(row[1])) for row in rows]


def _accepted_by(scene: AnswerScene, answer: str) -> set[str]:
    rows = scene.world.rows(
        "SELECT proposal FROM answer_accepted_proposals WHERE answer = ?", answer
    )
    return {str(row[0]) for row in rows}


def test_one_value_without_a_model_takes_the_proposal_of_every_model_that_made_it(
    scene: AnswerScene,
) -> None:
    first = scene.propose(scene.values[0], 0.92, _SPECIES_MODEL)
    second = scene.propose(scene.values[0], 0.80, _COMPARISON_MODEL)

    _one_value(scene)

    ((answer, values),) = _answers_on(scene, scene.track)
    assert values == str(scene.values[0])
    assert _accepted_by(scene, answer) == {first, second}
    rows = scene.world.rows(
        "SELECT classified_by, assignment, accepted_proposal, counted FROM answer WHERE id = ?",
        answer,
    )
    assert rows == [(str(scene.holder), str(scene.assignment), 1, 0)]


def test_one_value_with_a_model_takes_only_that_models_proposal(scene: AnswerScene) -> None:
    scene.propose(scene.values[0], 0.92, _SPECIES_MODEL)
    second = scene.propose(scene.values[0], 0.80, _COMPARISON_MODEL)

    _one_value(scene, _COMPARISON_MODEL)

    ((answer, _),) = _answers_on(scene, scene.track)
    assert _accepted_by(scene, answer) == {second}


def test_the_screen_reads_back_an_accepted_value_as_hers_and_names_its_model(
    scene: AnswerScene,
) -> None:
    scene.propose(scene.values[0], 0.92, _SPECIES_MODEL)

    _one_value(scene)

    current = scene.world.service.get_current_answer(scene.holder, scene.sequence)
    assert current is not None
    (given,) = [g for t in current.track_answers for g in t.field_answers]
    assert (given.value, given.origin, given.model) == (
        str(scene.values[0]),
        AnswerOrigin.ACCEPTED_PROPOSAL,
        _SPECIES_MODEL,
    )


def test_the_screen_reads_back_a_value_that_her_save_accepted_with_its_model(
    scene: AnswerScene,
) -> None:
    """UC-02 V5.4: the model of a value she accepted before she saved comes back to her screen."""
    scene.record(scene.answer(accepted_value(scene.listed, str(scene.values[0]), _SPECIES_MODEL)))

    current = scene.world.service.get_current_answer(scene.holder, scene.sequence)

    assert current is not None
    (given,) = [
        g for t in current.track_answers for g in t.field_answers if g.field == scene.listed
    ]
    assert (given.value, given.origin, given.model) == (
        str(scene.values[0]),
        AnswerOrigin.ACCEPTED_PROPOSAL,
        _SPECIES_MODEL,
    )


def test_the_models_that_agree_on_one_animal_are_accepted_and_the_ones_that_disagree_are_not(
    scene: AnswerScene,
) -> None:
    """UC-02 E6: accepting what agrees takes only Animal 1 (Animals 2 and 3 differ)."""
    animal_2, animal_3 = scene.add_track(), scene.add_track()
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    scene.propose(scene.values[0], 0.8, _COMPARISON_MODEL)
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL, track=animal_2)
    scene.propose(scene.values[1], 0.7, _COMPARISON_MODEL, track=animal_2)
    scene.propose(scene.values[1], 0.41, _SPECIES_MODEL, track=animal_3)
    scene.propose(scene.values[0], 0.6, _COMPARISON_MODEL, track=animal_3)

    _accept(scene, AcceptanceScope.AGREED_VALUES)

    assert len(_answers_on(scene, scene.track)) == 1
    assert _answers_on(scene, animal_2) == []
    assert _answers_on(scene, animal_3) == []


def test_an_acceptance_takes_nothing_of_an_animal_that_her_screen_leaves_out(
    scene: AnswerScene,
) -> None:
    """UC-02 V5.3 with UC-26 V3: she accepts only the proposals that her screen shows."""
    faint = scene.add_track()
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    unseen = scene.propose(scene.values[0], 0.9, _SPECIES_MODEL, track=faint)
    seed_box(scene, BoxKind.DETECTED, observation=unseen, track=faint, score=0.1)

    _accept(scene, AcceptanceScope.AGREED_VALUES)

    assert len(_answers_on(scene, scene.track)) == 1
    assert _answers_on(scene, faint) == []


def test_an_acceptance_still_takes_an_animal_that_she_answered(scene: AnswerScene) -> None:
    """The animal that she answered stays on her screen when the threshold hides its boxes."""
    faint = scene.add_track()
    proposed = scene.propose(scene.values[0], 0.9, _SPECIES_MODEL, track=faint)
    _one_value(scene, track=faint)
    seed_box(scene, BoxKind.DETECTED, observation=proposed, track=faint, score=0.1)

    # An acceptance of one value that takes nothing is refused, so this one took the proposal.
    _one_value(scene, track=faint)

    assert len(_answers_on(scene, faint)) == 2


def test_an_acceptance_takes_no_proposal_of_another_persons_recompute(scene: AnswerScene) -> None:
    """UC-02 V16.2: another person's recompute shows to them alone (D-835)."""
    proposed = scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    ((run,),) = scene.world.rows("SELECT inference_run FROM proposal WHERE id = ?", proposed)
    scene.world.models.runs[InferenceRunId(uuid.UUID(str(run)))] = replace(
        USUAL_RUN, usual_settings=False, started_by=PersonId(uuid.uuid4())
    )

    _accept(scene, AcceptanceScope.AGREED_VALUES)

    assert _answers_on(scene, scene.track) == []


def test_an_acceptance_takes_the_animal_that_her_own_recompute_found(scene: AnswerScene) -> None:
    """UC-02 V16.2: her recompute shows to her, so she accepts what it found (D-835)."""
    found = scene.add_track()
    proposed = scene.propose(scene.values[0], 0.9, _SPECIES_MODEL, track=found)
    # Under the usual threshold, and above the one that her recompute ran at.
    seed_box(scene, BoxKind.DETECTED, observation=proposed, track=found, score=0.15)
    ((run,),) = scene.world.rows("SELECT inference_run FROM proposal WHERE id = ?", proposed)
    scene.world.models.runs[InferenceRunId(uuid.UUID(str(run)))] = replace(
        USUAL_RUN, usual_settings=False, started_by=scene.holder, detection_threshold=0.1
    )

    _accept(scene, AcceptanceScope.AGREED_VALUES)

    assert len(_answers_on(scene, found)) == 1


def test_an_acceptance_leaves_out_an_animal_that_she_removed(scene: AnswerScene) -> None:
    """UC-02 V5.3: she removes a leaf that the detector took for an animal, with its whole track."""
    leaf = scene.add_track()
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL, track=leaf)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO removal_record (id, removed) VALUES (?, ?)", (str(uuid.uuid4()), str(leaf))
        )

    _accept(scene, AcceptanceScope.AGREED_VALUES)

    assert len(_answers_on(scene, scene.track)) == 1
    assert _answers_on(scene, leaf) == []


def test_she_picks_one_of_two_disagreeing_proposals_and_the_answer_records_its_model(
    scene: AnswerScene,
) -> None:
    animal_2, animal_3 = scene.add_track(), scene.add_track()
    for track, model in ((animal_2, _SPECIES_MODEL), (animal_3, _COMPARISON_MODEL)):
        scene.propose(scene.values[0], 0.9, model, track=track)
        scene.propose(scene.values[1], 0.7, _COMPARISON_MODEL, track=track)

    _one_value(scene, _SPECIES_MODEL, track=animal_2)
    _one_value(scene, _COMPARISON_MODEL, track=animal_3)

    current = scene.world.service.get_current_answer(scene.holder, scene.sequence)
    assert current is not None
    models = {t.track: [g.model for g in t.field_answers] for t in current.track_answers}
    assert models == {animal_2: [_SPECIES_MODEL], animal_3: [_COMPARISON_MODEL]}


def test_the_values_of_one_animal_take_each_field_whose_proposals_agree(
    scene: AnswerScene,
) -> None:
    other = scene.add_track()
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    scene.propose(scene.values[1], 0.9, _SPECIES_MODEL, track=other)

    _accept(scene, AcceptanceScope.ANIMAL_VALUES, track=scene.track)

    assert len(_answers_on(scene, scene.track)) == 1
    assert _answers_on(scene, other) == []


def test_one_field_for_every_animal_takes_the_agreeing_proposals_of_each_animal(
    scene: AnswerScene,
) -> None:
    other = scene.add_track()
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    scene.propose(scene.values[1], 0.9, _SPECIES_MODEL, track=other)

    _accept(scene, AcceptanceScope.FIELD_FOR_ALL_ANIMALS, field=scene.listed)

    assert len(_answers_on(scene, scene.track)) == 1
    assert len(_answers_on(scene, other)) == 1


def test_a_value_that_she_chose_herself_stays_hers_on_a_field_of_one_value(
    scene: AnswerScene,
) -> None:
    scene.record(scene.answer(scene.chose(scene.values[1])))
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    written = len(scene.world.outbox.appended)

    _one_value(scene)

    assert len(scene.world.outbox.appended) == written
    assert [values for _, values in _answers_on(scene, scene.track)] == [str(scene.values[1])]


def test_a_second_acceptance_replaces_the_value_that_she_accepted_before_on_a_field_of_one_value(
    scene: AnswerScene,
) -> None:
    """UC-02 V5.4 keeps only a value she chose herself; an accepted one gives way (Q1)."""
    first = scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    second = scene.propose(scene.values[1], 0.8, _COMPARISON_MODEL)
    _one_value(scene, _SPECIES_MODEL)
    scene.world.clock.advance(_ONE_SECOND)

    _accept(
        scene,
        AcceptanceScope.ONE_VALUE,
        track=scene.track,
        field=scene.listed,
        value=str(scene.values[1]),
        model=_COMPARISON_MODEL,
    )

    (earlier, later) = _answers_on(scene, scene.track)
    assert earlier[1] == str(scene.values[0])
    assert _accepted_by(scene, earlier[0]) == {first}
    assert later[1] == str(scene.values[1])
    assert _accepted_by(scene, later[0]) == {second}


def test_her_own_choice_after_an_acceptance_stays_hers_against_a_new_acceptance(
    scene: AnswerScene,
) -> None:
    """She accepts a value, then picks another herself, and a new acceptance leaves her pick."""
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    _one_value(scene)
    scene.world.clock.advance(_ONE_SECOND)
    scene.record(scene.answer(scene.chose(scene.values[1])))
    scene.world.clock.advance(_ONE_SECOND)
    written = len(scene.world.outbox.appended)

    _one_value(scene)

    assert len(scene.world.outbox.appended) == written
    assert _answers_on(scene, scene.track)[-1][1] == str(scene.values[1])


def test_an_accepted_behaviour_joins_the_behaviours_she_marked_and_keeps_the_ones_accepted_before(
    scene: AnswerScene,
) -> None:
    """UC-02 V5.4: the accepted value joins the ones she marked, and each keeps its origin."""
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET several_values = 1 WHERE id = ?", (str(scene.listed),)
        )
    scene.record(scene.answer(scene.chose(scene.values[1])))
    first = scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    scene.world.clock.advance(_ONE_SECOND)
    _one_value(scene)
    third = scene.propose(scene.values[1], 0.5, _SPECIES_MODEL)
    scene.world.clock.advance(_ONE_SECOND)
    _accept(
        scene,
        AcceptanceScope.ONE_VALUE,
        track=scene.track,
        field=scene.listed,
        value=str(scene.values[1]),
    )

    *_, (answer, values) = _answers_on(scene, scene.track)

    assert set(values.split(",")) == {str(scene.values[0]), str(scene.values[1])}
    assert _accepted_by(scene, answer) == {first, third}


def _models_of(scene: AnswerScene, answer: str) -> list[str]:
    """Read the models that the row of an answer names, in the order the row keeps them."""
    (row,) = scene.world.rows("SELECT accepted_from FROM answer WHERE id = ?", answer)
    return [str(model) for model in json.loads(str(row[0]))]


def test_a_new_acceptance_keeps_the_model_of_a_value_that_her_save_accepted(
    scene: AnswerScene,
) -> None:
    """UC-02 V5.4: the value she accepted before she saved stays accepted from its model."""
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET several_values = 1 WHERE id = ?", (str(scene.listed),)
        )
    scene.record(scene.answer(accepted_value(scene.listed, str(scene.values[1]), _SPECIES_MODEL)))
    scene.propose(scene.values[0], 0.9, _COMPARISON_MODEL)
    scene.world.clock.advance(_ONE_SECOND)

    _one_value(scene)

    *_, (answer, values) = _answers_on(scene, scene.track)
    assert set(values.split(",")) == {str(scene.values[0]), str(scene.values[1])}
    assert _models_of(scene, answer) == sorted([str(_SPECIES_MODEL), str(_COMPARISON_MODEL)])


def test_a_value_that_her_save_accepted_gives_way_to_a_new_acceptance_on_a_field_of_one_value(
    scene: AnswerScene,
) -> None:
    """UC-02 V5.4: a value she accepted gives way, whether her save named its proposal or not."""
    scene.record(scene.answer(accepted_value(scene.listed, str(scene.values[0]), _SPECIES_MODEL)))
    second = scene.propose(scene.values[1], 0.8, _COMPARISON_MODEL)
    scene.world.clock.advance(_ONE_SECOND)

    _accept(
        scene,
        AcceptanceScope.ONE_VALUE,
        track=scene.track,
        field=scene.listed,
        value=str(scene.values[1]),
        model=_COMPARISON_MODEL,
    )

    (_, (later, values)) = _answers_on(scene, scene.track)
    assert values == str(scene.values[1])
    assert _accepted_by(scene, later) == {second}
    assert _models_of(scene, later) == [str(_COMPARISON_MODEL)]


def test_a_closed_assignment_refuses_the_acceptance_and_writes_nothing(scene: AnswerScene) -> None:
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = 'Handed back' WHERE id = ?", (str(scene.assignment),)
        )
    written = len(scene.world.outbox.appended)

    with pytest.raises(AssignmentNoLongerOpen):
        _one_value(scene)

    assert len(scene.world.outbox.appended) == written


def test_a_person_with_no_assignment_on_the_sequence_is_refused_as_unknown(
    scene: AnswerScene,
) -> None:
    acceptance = ProposalAcceptance(
        scope=AcceptanceScope.AGREED_VALUES, track=None, field=None, value=None, model=None
    )

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.accept_proposals(PersonId(uuid.uuid4()), scene.sequence, acceptance)


@pytest.mark.parametrize(
    "named",
    [
        {"track": TrackId(uuid.UUID(int=7))},
        {"field": ObservationFieldId(uuid.UUID(int=8))},
        {"model": ModelId(uuid.UUID(int=9))},
    ],
    ids=["a track", "a field", "a model"],
)
def test_an_acceptance_that_names_what_the_sequence_lacks_is_refused_and_writes_nothing(
    scene: AnswerScene, named: dict[str, object]
) -> None:
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    written = len(scene.world.outbox.appended)

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.accept_proposals(
            scene.holder, scene.sequence, _acceptance(AcceptanceScope.AGREED_VALUES, **named)
        )

    assert len(scene.world.outbox.appended) == written


def test_one_value_that_no_proposal_names_is_refused(scene: AnswerScene) -> None:
    scene.propose(scene.values[1], 0.9, _SPECIES_MODEL)

    with pytest.raises(UnknownIdentifierError):
        _one_value(scene)


@pytest.mark.parametrize(
    "scope",
    [
        AcceptanceScope.ONE_VALUE,
        AcceptanceScope.ANIMAL_VALUES,
        AcceptanceScope.FIELD_FOR_ALL_ANIMALS,
    ],
    ids=["one value", "animal values", "field for all animals"],
)
def test_an_acceptance_without_the_part_its_scope_reads_is_refused(
    scene: AnswerScene, scope: AcceptanceScope
) -> None:
    scene.propose(scene.values[0], 0.9, _SPECIES_MODEL)
    written = len(scene.world.outbox.appended)

    with pytest.raises(InvalidInputError):
        scene.world.service.accept_proposals(scene.holder, scene.sequence, _acceptance(scope))

    assert len(scene.world.outbox.appended) == written
