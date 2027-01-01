"""The rows that the subscriber derives from an individual answer and a merge when they arrive.

The records land in the order that the cloud store gives them (UC-48, UC-49 V1, V5, C52 of
D-1079).

The world is the real service, outbox, bus and subscriber over a SQLite file of its own, and a
history that lands records as the cloud store does (tests/support/annotation.py). The experts,
bears and files are invented (D-1082).
"""

import itertools
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.checked_answers import expert_confirms
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.rule import arrival_order
from pacha.shared_kernel.dtos import IndividualMerge
from pacha.shared_kernel.enumerations import FieldState, IndividualAnswerKind, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    IndividualId,
    MergeId,
    ObservationId,
    PersonId,
)
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.annotation_founding import founding_record
from tests.support.catalogue import EXPERT, RIVAL_EXPERT, Catalogue, both_flanks, give_species
from tests.support.identification import IdentificationScene, left_and_right
from tests.support.review_votes import keep_from_annotators, seed_vote

_CATALOGUE = IndividualAnswerKind.CATALOGUE_INDIVIDUAL


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[IdentificationScene]:
    with PartitionWorld.open(tmp_path) as world:
        made = IdentificationScene.take(world)
        world.arrive(founding_record(world.clock))
        world.arrive(*made.review.scene.written())
        # The arrivals judged the species field again, which has no answer, so it becomes Final
        # again as the rule would make it after its own answers.
        made.settle_species(made.track)
        yield made


def _land_since(scene: IdentificationScene, acts: int) -> None:
    scene.world.arrive(*(r for act in scene.world.outbox.appended[acts:] for r in act))


def _answer_and_land(
    scene: IdentificationScene, person: PersonId, individual: IndividualId
) -> None:
    acts = len(scene.world.outbox.appended)
    scene.world.service.record_individual_answer(
        person, scene.track, scene.name(_CATALOGUE, individual)
    )
    _land_since(scene, acts)


def _second_expert(scene: IdentificationScene) -> PersonId:
    expert = scene.review.another_expert()
    acts = len(scene.world.outbox.appended)
    scene.world.service.take_batch(expert, scene.review.offer.batch)
    _land_since(scene, acts)
    return expert


def _annotators_name_the_species(scene: IdentificationScene) -> None:
    """Give the species the answers that make it Final, for a test that judges a past instant."""
    ((row,),) = scene.world.rows(
        "SELECT id FROM field_of_a_sequence WHERE field = ? AND track = ?",
        str(scene.species_field),
        str(scene.track),
    )
    with scene.world.by_hand() as rows:
        rows.execute(
            "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term, added_at,"
            " retired, field, position) VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 0)",
            (
                str(scene.catalogue.species),
                to_column(wording_of("an invented species")),
                scene.world.clock.now().isoformat(),
                str(scene.species_field),
            ),
        )
    for _ in range(3):
        seed_vote(
            scene.world,
            PersonId(uuid.uuid4()),
            FieldValueId(scene.catalogue.species),
            role=Role.ANNOTATOR,
            row=FieldOfASequenceId(uuid.UUID(str(row))),
        )


def _field(scene: IdentificationScene) -> tuple[object, ...]:
    """Read the state, the lead and the individuals that the judge keeps for the field."""
    (state,) = scene.world.rows(
        "SELECT state, final_kind, ROUND(lead, 2), answers_still_needed FROM field_of_a_sequence"
        " WHERE id = ?",
        str(scene.review.field),
    )
    final = scene.world.rows(
        "SELECT field_value FROM field_of_a_sequence_final_values WHERE field_of_a_sequence = ?",
        str(scene.review.field),
    )
    ahead = scene.world.rows(
        "SELECT field_value FROM field_of_a_sequence_values_ahead WHERE field_of_a_sequence = ?",
        str(scene.review.field),
    )
    return (*state, tuple(r[0] for r in final), tuple(r[0] for r in ahead))


def _final_record(scene: IdentificationScene) -> object:
    """Read the record of the arrival that made the field Final, which the draw reads (D-1085)."""
    ((record,),) = scene.world.rows(
        "SELECT final_record FROM field_of_a_sequence WHERE id = ?", str(scene.review.field)
    )
    return record


def _merge_id(scene: IdentificationScene) -> MergeId:
    (row,) = scene.world.rows("SELECT id FROM merge")
    return MergeId(uuid.UUID(str(row[0])))


def test_one_expert_who_names_an_individual_leads_it_by_her_weight(
    scene: IdentificationScene,
) -> None:
    bear = scene.individual("Bear 1")

    _answer_and_land(scene, scene.expert, bear)

    assert _field(scene) == ("Open", None, 3.48, 1, (), (str(bear),))


def test_an_answer_on_an_animal_whose_species_is_not_final_gives_no_vote_beside_another_that_is(
    scene: IdentificationScene,
) -> None:
    bear = scene.individual("Bear 1")

    for person in (scene.expert, _second_expert(scene)):
        acts = len(scene.world.outbox.appended)
        scene.world.service.record_individual_answer(
            person, scene.second_track, scene.name(_CATALOGUE, bear)
        )
        _land_since(scene, acts)

    (row,) = scene.world.rows(
        "SELECT state FROM field_of_a_sequence WHERE track = ? AND field = ?",
        str(scene.second_track),
        str(scene.review.observation_field),
    )
    assert row == ("Unannotated",)


def test_an_answer_that_lands_while_the_species_field_is_open_gives_no_vote(
    scene: IdentificationScene,
) -> None:
    bear = scene.individual("Bear 1")
    scene.reopen_species(scene.track)

    _answer_and_land(scene, scene.expert, bear)
    _answer_and_land(scene, _second_expert(scene), bear)

    assert _field(scene)[:2] == ("Unannotated", None)
    assert _field(scene)[4:] == ((), ())
    # The two answers wait, with no reason against them (UC-48 E9).
    assert scene.world.rows(
        "SELECT counted, not_counted_reason, stopped_by_species FROM answer"
    ) == [(0, None, 1), (0, None, 1)]


def test_an_answer_that_lands_once_the_species_field_is_open_again_gives_no_vote(
    scene: IdentificationScene,
) -> None:
    # Two experts make the individual field Final, so the track holds a Final field that is not
    # the species field. Only the species field decides whether the answers vote (UC-48 E9).
    bear = scene.individual("Bear 1")
    second, third = _second_expert(scene), _second_expert(scene)
    _answer_and_land(scene, scene.expert, bear)
    _answer_and_land(scene, second, bear)
    assert _field(scene)[:2] == ("Final", "value")
    scene.reopen_species(scene.track)

    _answer_and_land(scene, third, bear)

    assert _field(scene)[:2] == ("Unannotated", None)


def test_a_proposal_that_arrives_stays_proposed_and_leads_by_the_weight_of_its_expert(
    scene: IdentificationScene,
) -> None:
    acts = len(scene.world.outbox.appended)

    scene.world.service.record_individual_answer(
        scene.expert,
        scene.track,
        scene.name(IndividualAnswerKind.NEW_INDIVIDUAL, None, scene.views),
    )
    _land_since(scene, acts)

    ((proposed,),) = scene.world.rows("SELECT id FROM individual WHERE code IS NULL")
    assert _field(scene) == ("Open", None, 3.48, 1, (), (proposed,))
    assert scene.world.rows("SELECT state FROM individual WHERE id = ?", str(proposed)) == [
        ("Proposed",)
    ]


def test_an_answer_written_before_the_flanks_existed_still_reads_and_marks_none(
    scene: IdentificationScene, tmp_path: Path
) -> None:
    taken = scene.review.scene.written()
    acts = len(scene.world.outbox.appended)
    scene.world.service.record_individual_answer(
        scene.expert,
        scene.track,
        scene.name(IndividualAnswerKind.NEW_INDIVIDUAL, None, scene.views),
    )
    written = [record for act in scene.world.outbox.appended[acts:] for record in act]
    # An older version of PACHA wrote the same body without the key of the flanks (D-1093).
    older = [
        record.model_copy(
            update={"body": {k: v for k, v in record.body.items() if k != "view_flanks"}}
        )
        for record in written
    ]
    assert older != written

    with PartitionWorld.open(tmp_path / "second") as second:
        second.arrive(founding_record(second.clock), *taken, *older)

        ((picked,),) = second.rows("SELECT picked_views FROM answer")
        assert set(json.loads(str(picked))) == {str(view) for view in scene.views}
        assert second.rows("SELECT medium, flank FROM answer_view_flank") == []


def test_not_identifiable_from_an_expert_is_a_vote_that_names_no_individual(
    scene: IdentificationScene,
) -> None:
    acts = len(scene.world.outbox.appended)

    scene.world.service.record_individual_answer(
        scene.expert, scene.track, scene.name(IndividualAnswerKind.NOT_IDENTIFIABLE)
    )
    _land_since(scene, acts)

    assert _field(scene)[:4] == ("Open", None, 3.48, 1)


def test_a_merge_sends_the_votes_for_the_absorbed_code_to_the_code_kept_and_its_undoing_back(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    _answer_and_land(scene, scene.expert, absorbed)
    _answer_and_land(scene, _second_expert(scene), kept)
    assert _field(scene)[:2] == ("Open", None)

    acts = len(scene.world.outbox.appended)
    scene.merge(kept, absorbed)
    # The merge moves no vote while it waits, as no other waiting act does (D-370, D-577).
    assert _field(scene)[:2] == ("Open", None)
    _land_since(scene, acts)
    assert _field(scene) == ("Final", "value", 6.95, 0, (str(kept),), ())

    acts = len(scene.world.outbox.appended)
    scene.world.service.undo_merge(EXPERT, _merge_id(scene))
    assert _field(scene)[:2] == ("Final", "value")
    _land_since(scene, acts)
    assert _field(scene)[:2] == ("Open", None)
    assert _field(scene)[4:] == ((), ())


def test_an_answer_that_lands_after_a_merge_leaves_the_merge_standing(
    scene: IdentificationScene,
) -> None:
    kept, absorbed, other = (scene.individual(c) for c in ("Bear 1", "Bear 2", "Bear 3"))
    _answer_and_land(scene, scene.expert, absorbed)
    _answer_and_land(scene, _second_expert(scene), other)
    acts = len(scene.world.outbox.appended)
    scene.merge(kept, absorbed)
    _land_since(scene, acts)
    # The merge sends the first expert's vote to Bear 1, which ties Bear 3 (UC-49 V1.1).
    assert _field(scene)[:3] == ("Open", None, 0.0)

    _answer_and_land(scene, _second_expert(scene), kept)

    # Bear 1 holds the votes of two experts, the one that the merge sent and the one that landed.
    assert _field(scene) == ("Final", "value", 3.48, 0, (str(kept),), ())


def test_the_merge_that_makes_a_field_final_is_the_arrival_that_made_it_final(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    _answer_and_land(scene, scene.expert, absorbed)
    _answer_and_land(scene, _second_expert(scene), kept)
    before = _final_record(scene)
    acts = len(scene.world.outbox.appended)

    scene.merge(kept, absorbed)
    _land_since(scene, acts)

    (merging,) = [r for r in scene.world.outbox.appended[acts] if r.type == "Merge"]
    assert before is None
    assert _final_record(scene) == str(merging.identifier)
    # The field as it stood at an earlier arrival reads no merge that arrived later.
    evidence = FieldStates(scene.world.own.connection).evidence(
        FieldOfASequenceId(scene.review.field)
    )
    assert evidence is not None
    latest = max((each.arrival for each in evidence.answers), key=arrival_order)
    assert evidence.judged().state is FieldState.FINAL
    # The field is Final by its experts, and an individual's code calibrates nobody (UC-47 pre).
    assert not expert_confirms(evidence, evidence.judged(), ())
    assert evidence.until(latest).judged().state is not FieldState.FINAL


def test_a_field_that_a_merge_made_final_stays_final_when_no_answer_is_left_out(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    _answer_and_land(scene, scene.expert, absorbed)
    _answer_and_land(scene, _second_expert(scene), kept)
    acts = len(scene.world.outbox.appended)
    scene.merge(kept, absorbed)
    _land_since(scene, acts)

    # A discard that takes no answer of this field reads the merge as the judge did (UC-36 V12.1).
    states = FieldStates(scene.world.own.connection)
    assert states.final_without(scene.review.field, frozenset()) is True


def test_an_answer_that_arrives_after_the_merge_counts_for_the_code_kept(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    acts = len(scene.world.outbox.appended)
    scene.merge(kept, absorbed)
    _land_since(scene, acts)
    _answer_and_land(scene, scene.expert, kept)
    _answer_and_land(scene, _second_expert(scene), kept)

    assert _field(scene) == ("Final", "value", 6.95, 0, (str(kept),), ())


def test_a_merge_that_lands_before_its_individuals_gives_the_rows_of_the_right_order(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        bears = IdentificationScene.take(world)
        kept = bears.individual("Bear 1")
        absorbed = bears.individual("Bear 2", flanks=left_and_right())
        bears.merge(kept, absorbed, description="a pale band and a torn ear")
        records = [r for act in world.outbox.appended[-3:] for r in act]
        assert [r.type for r in records] == [
            "Individual",
            "Individual",
            "ReferencePhoto",
            "ReferencePhoto",
            "Merge",
            "ReferencePhoto",
            "ReferencePhoto",
            "Individual",
        ]

        # The merge's four records land first, and the records that they follow land after
        # them, so the subscriber clears its rows and replays every arrival in stamp order.
        world.receive(records, [4, 5, 6, 7, 0, 1, 2, 3])

        assert world.rows("SELECT id, state FROM individual ORDER BY code") == [
            (str(kept), "Confirmed"),
            (str(absorbed), "Merged"),
        ]
        assert world.rows("SELECT individual, COUNT(*) FROM reference_photo GROUP BY 1") == [
            (str(kept), 2)
        ]
        assert world.rows("SELECT description FROM individual WHERE id = ?", str(kept)) == [
            ("a pale band and a torn ear",)
        ]


def test_the_field_before_an_answer_holds_the_merges_that_arrived_before_it_and_no_later_one(
    scene: IdentificationScene,
) -> None:
    kept, absorbed, other = (scene.individual(c) for c in ("Bear 1", "Bear 2", "Bear 3"))
    _annotators_name_the_species(scene)
    _answer_and_land(scene, scene.expert, absorbed)
    _answer_and_land(scene, _second_expert(scene), kept)
    before_merge, after_merge = _second_expert(scene), _second_expert(scene)
    _answer_and_land(scene, before_merge, other)
    acts = len(scene.world.outbox.appended)
    scene.merge(kept, absorbed)
    _land_since(scene, acts)
    _answer_and_land(scene, after_merge, other)
    states = FieldStates(scene.world.own.connection)

    def final_before(person: PersonId) -> bool | None:
        ((answer,),) = scene.world.rows(
            "SELECT id FROM answer WHERE classified_by = ?", str(person)
        )
        return states.final_before(
            FieldOfASequenceId(scene.review.field), ObservationId(uuid.UUID(str(answer)))
        )

    # The first two answers tie, and the merge only joins them from its own arrival on.
    assert (final_before(before_merge), final_before(after_merge)) == (False, True)


def test_an_answer_that_names_the_absorbed_individual_agrees_on_a_restricted_field(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = (scene.individual(code) for code in ("Bear 1", "Bear 2"))
    _annotators_name_the_species(scene)
    _answer_and_land(scene, scene.expert, absorbed)
    _answer_and_land(scene, _second_expert(scene), kept)
    # The restriction comes after both answers, since one answer alone would make the field Final
    # and leave the second expert nothing to take.
    keep_from_annotators(scene.world, FieldOfASequenceId(scene.review.field))
    tied = _field(scene)[0]
    acts = len(scene.world.outbox.appended)

    scene.merge(kept, absorbed)
    _land_since(scene, acts)

    assert (tied, _field(scene)[0]) == (FieldState.OPEN.value, FieldState.FINAL.value)


def test_a_merge_that_arrives_after_another_that_absorbed_the_same_code_counts_for_nothing(
    scene: IdentificationScene,
) -> None:
    first, second, absorbed = (scene.individual(code) for code in ("Bear 1", "Bear 2", "Bear 3"))
    scene.world.arrive(*(r for act in scene.world.outbox.appended[-3:] for r in act))
    with scene.world.outbox.held() as won:
        scene.merge(first, absorbed)
    with scene.world.outbox.held() as lost:
        scene.merge(second, absorbed)

    scene.world.arrive(*won)
    scene.world.arrive(*lost)

    assert scene.world.rows("SELECT kept, absorbed FROM merge") == [(str(first), str(absorbed))]
    assert scene.world.rows("SELECT state FROM individual WHERE id = ?", str(second)) == [
        ("Confirmed",)
    ]


def test_a_merge_of_an_individual_that_a_deletion_reached_first_counts_for_nothing(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    scene.world.arrive(*(r for act in scene.world.outbox.appended[-2:] for r in act))
    with scene.world.outbox.held() as deletion:
        scene.world.service.delete_individual(RIVAL_EXPERT, absorbed)
    with scene.world.outbox.held() as merging:
        scene.merge(kept, absorbed)

    scene.world.arrive(*deletion)
    scene.world.arrive(*merging)

    assert scene.world.rows("SELECT 1 FROM merge") == []
    assert scene.world.rows("SELECT state FROM individual WHERE id = ?", str(absorbed)) == [
        ("Deleted",)
    ]


def test_an_individual_whose_merge_was_undone_before_another_arrives_may_be_merged_again(
    scene: IdentificationScene,
) -> None:
    kept, absorbed, other = (scene.individual(code) for code in ("Bear 1", "Bear 2", "Bear 3"))
    scene.world.arrive(*(r for act in scene.world.outbox.appended[-3:] for r in act))
    acts = len(scene.world.outbox.appended)
    scene.merge(kept, absorbed)
    scene.world.service.undo_merge(EXPERT, _merge_id(scene))
    _land_since(scene, acts)
    acts = len(scene.world.outbox.appended)

    scene.merge(other, absorbed)
    _land_since(scene, acts)

    assert scene.world.rows("SELECT kept FROM merge WHERE undone_at IS NULL") == [(str(other),)]


def test_a_second_merge_judges_again_the_fields_that_name_the_first_merges_absorbed_code(
    scene: IdentificationScene,
) -> None:
    first, second, third = (scene.individual(code) for code in ("Bear 1", "Bear 2", "Bear 3"))
    other = scene.second_track
    scene.settle_species(other)
    for person in (scene.expert, _second_expert(scene)):
        acts = len(scene.world.outbox.appended)
        scene.world.service.record_individual_answer(person, other, scene.name(_CATALOGUE, second))
        _land_since(scene, acts)
    (row,) = scene.world.rows(
        "SELECT id FROM field_of_a_sequence WHERE track = ? AND field = ?",
        str(other),
        str(scene.review.observation_field),
    )

    def final() -> list[tuple[object, ...]]:
        return scene.world.rows(
            "SELECT field_value FROM field_of_a_sequence_final_values"
            " WHERE field_of_a_sequence = ?",
            str(row[0]),
        )

    assert final() == [(str(second),)]
    for kept, absorbed in ((first, second), (third, first)):
        acts = len(scene.world.outbox.appended)
        scene.merge(kept, absorbed)
        _land_since(scene, acts)

    assert final() == [(str(third),)]


def test_a_merge_that_arrives_while_an_earlier_merge_undoing_still_waits_is_refused(
    scene: IdentificationScene,
) -> None:
    first, second, absorbed = (scene.individual(code) for code in ("Bear 1", "Bear 2", "Bear 3"))
    scene.world.arrive(*(r for act in scene.world.outbox.appended[-3:] for r in act))
    acts = len(scene.world.outbox.appended)
    scene.merge(first, absorbed)
    _land_since(scene, acts)
    scene.world.service.undo_merge(EXPERT, _merge_id(scene))
    with scene.world.outbox.held() as theirs:
        scene.merge(second, absorbed)

    scene.world.arrive(*theirs)

    assert scene.world.rows("SELECT kept, undone_at IS NULL FROM merge") == [(str(first), 0)]


def test_a_merge_that_the_arrival_check_refused_and_its_undoing_move_no_vote(
    scene: IdentificationScene,
) -> None:
    first, second, absorbed = (scene.individual(c) for c in ("Bear 1", "Bear 2", "Bear 3"))
    scene.world.arrive(*(r for act in scene.world.outbox.appended[-3:] for r in act))
    _answer_and_land(scene, scene.expert, absorbed)
    _answer_and_land(scene, _second_expert(scene), absorbed)
    with scene.world.outbox.held() as won:
        scene.merge(first, absorbed)
    acts = len(scene.world.outbox.appended)
    scene.merge(second, absorbed)
    scene.world.service.undo_merge(EXPERT, _merge_id(scene))

    scene.world.arrive(*won)
    _land_since(scene, acts)

    assert _field(scene)[4:] == ((str(first),), ())


def test_the_undoing_of_an_inner_merge_counts_after_another_merge_absorbed_its_code_kept(
    scene: IdentificationScene,
) -> None:
    first, second, third = (scene.individual(c) for c in ("Bear 1", "Bear 2", "Bear 3"))
    scene.world.arrive(*(r for act in scene.world.outbox.appended[-3:] for r in act))
    for kept, absorbed in ((second, third), (first, second)):
        acts = len(scene.world.outbox.appended)
        scene.merge(kept, absorbed)
        _land_since(scene, acts)
    ((inner,),) = scene.world.rows("SELECT id FROM merge WHERE kept = ?", str(second))
    acts = len(scene.world.outbox.appended)

    scene.world.service.undo_merge(EXPERT, MergeId(uuid.UUID(str(inner))))
    _land_since(scene, acts)

    assert scene.world.rows("SELECT id, state FROM individual ORDER BY code") == [
        (str(first), "Confirmed"),
        (str(second), "Merged"),
        (str(third), "Confirmed"),
    ]


def test_a_deletion_that_arrives_after_a_merge_of_the_individual_leaves_it_deleted(
    scene: IdentificationScene,
) -> None:
    kept, absorbed = scene.individual("Bear 1"), scene.individual("Bear 2")
    scene.world.arrive(*(r for act in scene.world.outbox.appended[-2:] for r in act))
    with scene.world.outbox.held() as deletion:
        scene.world.service.delete_individual(RIVAL_EXPERT, absorbed)
    with scene.world.outbox.held() as merging:
        scene.merge(kept, absorbed)

    scene.world.arrive(*merging)
    scene.world.arrive(*deletion)

    assert scene.world.rows("SELECT state FROM merge m JOIN individual i ON i.id = m.absorbed") == [
        ("Deleted",)
    ]


def _flat(world: PartitionWorld) -> list[Record]:
    return [record for act in world.outbox.appended for record in act]


@dataclass
class _Computers:
    """Two computers of one organisation, and a merge that only the first one has made."""

    first: PartitionWorld
    second: PartitionWorld
    kept: IndividualId
    absorbed: IndividualId


@contextmanager
def _two_computers(tmp_path: Path) -> Iterator[_Computers]:
    with (
        PartitionWorld.open(tmp_path / "first") as first,
        PartitionWorld.open(tmp_path / "second") as second,
    ):
        mine = Catalogue(first)
        give_species(second.own, mine.species)
        kept = mine.individual(mine.draft("Bear 1"))
        absorbed = mine.individual(mine.draft("Bear 2", photos=both_flanks()[:1]))
        second.arrive(*_flat(first))
        first.service.merge_individuals(
            EXPERT,
            IndividualMerge(
                kept=kept,
                absorbed=absorbed,
                characteristics=frozenset(),
                description="a pale band and a torn ear",
            ),
        )
        yield _Computers(first, second, kept, absorbed)


@pytest.mark.parametrize(
    "order", list(itertools.permutations(("Merge", "ReferencePhoto", "Individual")))
)
def test_a_merge_gives_the_same_rows_on_another_computer_in_any_order(
    tmp_path: Path, order: tuple[str, ...]
) -> None:
    with _two_computers(tmp_path) as bears:
        second = bears.second
        by_type = {record.type: record for record in bears.first.outbox.appended[-1]}

        second.arrive(*(by_type[kind] for kind in order))

        assert second.rows("SELECT id, state FROM individual ORDER BY code") == [
            (str(bears.kept), "Confirmed"),
            (str(bears.absorbed), "Merged"),
        ]
        assert second.rows("SELECT individual FROM reference_photo") == [(str(bears.kept),)]
        assert second.rows("SELECT description FROM individual WHERE id = ?", str(bears.kept)) == [
            ("a pale band and a torn ear",)
        ]


@pytest.mark.parametrize("order", list(itertools.permutations(range(4))))
def test_an_undone_merge_gives_the_same_rows_on_another_computer_in_any_order(
    tmp_path: Path, order: tuple[int, ...]
) -> None:
    with _two_computers(tmp_path) as bears:
        first, second = bears.first, bears.second
        second.arrive(*first.outbox.appended[-1])
        (row,) = first.rows("SELECT id FROM merge")
        first.service.undo_merge(EXPERT, MergeId(uuid.UUID(str(row[0]))))
        act = first.outbox.appended[-1]
        assert [record.type for record in act] == [
            "Merge",
            "ReferencePhoto",
            "Individual",
            "Individual",
        ]

        second.arrive(*(act[position] for position in order))

        assert second.rows("SELECT id, state FROM individual ORDER BY code") == [
            (str(bears.kept), "Confirmed"),
            (str(bears.absorbed), "Confirmed"),
        ]
        assert second.rows("SELECT individual FROM reference_photo") == [(str(bears.absorbed),)]
