"""The queries that measure agreement between annotators and list where they disagree (UC-09)."""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.annotation.errors import NothingToMeasure
from pacha.shared_kernel.dtos import AgreementReport
from pacha.shared_kernel.enumerations import NoAlphaReason, Role, TaxonRank, WithheldItem
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import BatchId, ObservationFieldId, SequenceId
from tests.support.agreement_scene import ADDED, AgreementScene
from tests.support.annotation import PartitionWorld


def measure(scene: AgreementScene, rank: TaxonRank | None = None) -> AgreementReport:
    """Measure the scene's field over its scope."""
    return scene.world.service.get_agreement_figures(
        scene.coordinator, scene.scope, {scene.field}, rank
    )


def test_the_figure_of_a_field_counts_its_sequences_and_shows_the_raw_agreement(
    tmp_path: Path,
) -> None:
    """Two annotators agree on two of three sequences: two thirds raw, three with two answers."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        [figure] = measure(scene).fields
        assert figure.field == scene.field
        assert figure.value is None
        assert figure.raw_agreement == pytest.approx(2 / 3)
        assert (figure.sequences_with_several_answers, figure.sequences_with_one_answer) == (3, 0)
        assert figure.alpha is not None
        assert (figure.interval_low, figure.mark) == (None, None)
        assert (figure.discarded_answers, figure.review_or_superseded_answers) == (0, 0)
        assert figure.unknown_share == 0.0


def test_a_discarded_answer_and_a_superseded_one_are_left_out_and_counted_apart(
    tmp_path: Path,
) -> None:
    """A discard names its field's answers (D-967); a Superseded answer never counts again."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        first = scene.answer(1, scene.sequences[0], scene.values[0])
        second = scene.answer(0, scene.sequences[0], scene.values[1])
        with world.own.transaction() as connection:
            connection.execute("UPDATE answer SET state = 'Superseded' WHERE id = ?", (second,))
            connection.execute(
                "INSERT INTO discard (id, discarded_at, reason, arrived_stamp)"
                " VALUES ('d', ?1, 'wrong photos', ?1)",
                (ADDED.isoformat(timespec="microseconds"),),
            )
            connection.execute(
                "INSERT INTO discard_discarded_answers (discard, answer) VALUES ('d', ?)", (first,)
            )
        [figure] = measure(scene).fields
        assert figure.discarded_answers == 1
        assert figure.review_or_superseded_answers == 1


def test_an_unknown_is_no_answer_and_each_person_has_her_share_of_them(tmp_path: Path) -> None:
    """The unknown leaves the unit, so a sequence keeps one answer, and the share is shown.

    The shares come in the order of the people's identifiers, and the person with the smaller one
    gave the unknown, so an order by share would put her second.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        first, second = sorted(scene.annotators, key=str)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE answer SET answer_kind = 'unknown' WHERE id = ("
                "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
                " WHERE a.classified_by = ? AND o.sequence = ?)",
                (str(first), str(scene.sequences[2])),
            )
        [figure] = measure(scene).fields
        assert figure.unknown_share == pytest.approx(1 / 6)
        assert [(each.person, each.share) for each in figure.unknown_share_by_person] == [
            (first, pytest.approx(1 / 3)),
            (second, 0.0),
        ]
        assert figure.sequences_with_several_answers == 2
        assert figure.sequences_with_one_answer == 1
        assert figure.raw_agreement == 1.0
        assert figure.no_alpha_reason is NoAlphaReason.EVERY_ANSWER_GIVES_SAME_VALUE


def test_the_genus_makes_two_species_of_one_genus_agree(tmp_path: Path) -> None:
    """At the genus the three values name one genus, so the sequences no longer disagree."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        species = measure(scene)
        genus = measure(scene, TaxonRank.GENUS)
        assert len(species.disagreements or ()) == 1
        assert genus.disagreements == ()
        assert genus.confused_pairs == ()
        assert genus.fields[0].no_alpha_reason is NoAlphaReason.EVERY_ANSWER_GIVES_SAME_VALUE


def test_a_rank_that_the_species_list_lacks_is_refused_and_the_list_names_its_ranks(
    tmp_path: Path,
) -> None:
    """E2: the family is no rank of this list, which holds the species and the genus."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        service = world.service
        assert service.list_species_list_ranks(scene.coordinator) == [
            TaxonRank.SPECIES,
            TaxonRank.GENUS,
        ]
        with pytest.raises(InvalidInputError):
            measure(scene, TaxonRank.FAMILY)


def test_nothing_to_measure_says_how_many_answers_the_measure_left_out(tmp_path: Path) -> None:
    """E1: one person's answers stand alone, so nothing pairs, and the left-out count is named.

    The count adds the three Superseded answers of Nora to the answer that a discard names.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE answer SET state = 'Superseded' WHERE classified_by = ?",
                (str(scene.annotators[1]),),
            )
            connection.execute(
                "INSERT INTO discard (id, discarded_at, reason, arrived_stamp)"
                " VALUES ('d', ?1, 'wrong photos', ?1)",
                (ADDED.isoformat(timespec="microseconds"),),
            )
            connection.execute(
                "INSERT INTO discard_discarded_answers (discard, answer)"
                " SELECT 'd', a.id FROM answer a JOIN observation o ON o.id = a.id"
                " WHERE a.classified_by = ? AND o.sequence = ?",
                (str(scene.annotators[0]), str(scene.sequences[0])),
            )
        with pytest.raises(NothingToMeasure, match="4 answers left out"):
            measure(scene)


def test_a_coordinator_who_is_an_expert_sees_the_alphas_and_no_answer_of_anyone(
    tmp_path: Path,
) -> None:
    """The lists that name what others answered wait until she shows a field (D-744)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT)
        report = measure(scene)
        assert report.withheld == frozenset(WithheldItem)
        assert report.disagreements is None
        assert report.confused_pairs is None
        assert report.fields[0].alpha is not None
        assert measure(scene).fields == report.fields
    with PartitionWorld.open(tmp_path / "again") as world:
        assert measure(AgreementScene.open(world)).withheld == frozenset()


def test_the_listed_disagreements_name_the_values_and_the_pair_that_people_confuse(
    tmp_path: Path,
) -> None:
    """The sequence where they differ lists both values, and one pair explains it (UC-09 V3.3)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        result = world.service.get_field_disagreements(
            scene.coordinator, scene.scope, scene.field, None
        )
        [listed] = result.disagreeing_sequences
        assert listed.sequence == scene.sequences[2]
        assert listed.values == frozenset({"tapir", "mountain tapir"})
        [pair] = result.confused_pairs
        assert (pair.value_a, pair.value_b, pair.sequences_explained) == (
            "mountain tapir",
            "tapir",
            1,
        )
        assert result.hidden_value_lines == ()


def test_a_field_with_several_values_gets_one_alpha_for_each_value(tmp_path: Path) -> None:
    """The behaviour asks only whether a value is present (D-794); a value no one gives has none."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute("UPDATE observation_field SET several_values = 1")
        figures = {each.value: each for each in measure(scene).fields}
        assert set(figures) == {"tapir", "mountain tapir", "tapir genus"}
        assert figures["tapir"].alpha is not None
        assert figures["mountain tapir"].alpha is not None
        assert figures["tapir genus"].alpha is None
        assert figures["tapir genus"].no_alpha_reason is NoAlphaReason.NO_ANSWER_GIVES_VALUE
        hidden = world.service.get_field_disagreements(
            scene.coordinator, scene.scope, scene.field, None
        ).hidden_value_lines
        assert [each.value for each in hidden] == ["tapir genus"]


def test_a_coordinator_who_is_an_expert_receives_no_line_of_a_value_that_every_answer_gives(
    tmp_path: Path,
) -> None:
    """Every answer gives «tapir», so its line would tell every answer, and it waits (D-744)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute("UPDATE observation_field SET several_values = 1")
            connection.execute(
                "UPDATE observation_values SET field_value = ?", (str(scene.values[0]),)
            )
        lines = measure(scene).fields
        assert next((each.value, each.no_alpha_reason) for each in lines) == (
            "tapir",
            NoAlphaReason.EVERY_ANSWER_GIVES_SAME_VALUE,
        )
        world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT)
        assert measure(scene).fields == ()
        hidden = world.service.get_field_disagreements(
            scene.coordinator, scene.scope, scene.field, None
        ).hidden_value_lines
        assert [each.value for each in hidden] == ["tapir", "mountain tapir", "tapir genus"]


def test_a_coordinator_who_is_an_expert_keeps_the_line_of_a_value_that_has_an_alpha(
    tmp_path: Path,
) -> None:
    """An alpha tells no one's answer, so «tapir» keeps its line and the empty line waits (D-744).

    Iker answers «tapir» on every sequence and Nora on two of them, so «tapir» and «mountain
    tapir» each have an alpha. Nobody gives «tapir genus», and its line would say so for every
    answer, which UC-09 V3.1 holds back.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute("UPDATE observation_field SET several_values = 1")
        world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT)
        lines = {each.value: each for each in measure(scene).fields}
        assert set(lines) == {"tapir", "mountain tapir"}
        assert all(each.alpha is not None for each in lines.values())


def test_a_coordinator_who_is_an_expert_keeps_the_line_of_a_field_that_has_no_alpha(
    tmp_path: Path,
) -> None:
    """Every answer is «tapir», and the field's own line keeps its raw agreement (UC-09 V3.1).

    Only the line of a behaviour value that every answer gives, or that none gives, waits for the
    expert coordinator. The line of the field, as the life stage's «Adulto» on every answer, tells
    no sequence's answer apart, so it stays with its reason for having no alpha.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_values SET field_value = ?", (str(scene.values[0]),)
            )
        world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT)
        [figure] = measure(scene).fields
        assert figure.value is None
        assert figure.alpha is None
        assert figure.no_alpha_reason is NoAlphaReason.EVERY_ANSWER_GIVES_SAME_VALUE
        assert figure.raw_agreement == 1.0


def test_an_answer_given_before_a_value_was_added_stays_out_of_that_values_alpha(
    tmp_path: Path,
) -> None:
    """The organisation added «mountain tapir» after every answer, so nobody voted on it (D-688)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute("UPDATE observation_field SET several_values = 1")
            connection.execute(
                "UPDATE field_value SET added_at = ? WHERE id = ?",
                (
                    (ADDED + dt.timedelta(days=30)).isoformat(timespec="microseconds"),
                    str(scene.values[1]),
                ),
            )
        figures = {each.value: each for each in measure(scene).fields}
        late = figures["mountain tapir"]
        assert late.alpha is None
        assert late.no_alpha_reason is NoAlphaReason.NO_SEQUENCE_WITH_TWO_PEOPLE
        assert figures["tapir"].alpha is not None


def test_an_unknown_field_is_refused_before_anything_is_read(tmp_path: Path) -> None:
    """A field that the file lacks breaks P3 and answers as unknown."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with pytest.raises(LookupError):
            world.service.get_field_disagreements(
                scene.coordinator,
                scene.scope,
                ObservationFieldId(uuid.uuid4()),
                None,
            )


def test_an_answer_of_a_review_batch_is_left_out_and_counted_apart(tmp_path: Path) -> None:
    """Only annotation batches count (D-531), so an answer from a review batch is left out."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO assignment (id, issued_at, opened_at, time_limit, kind,"
                " last_answer_at, completed_at, state, holder, assigned_by)"
                " SELECT 'review', issued_at, NULL, NULL, 'review', NULL, NULL, state, holder,"
                " assigned_by FROM assignment WHERE id = ?",
                (str(scene.assignments[1]),),
            )
            connection.execute(
                "UPDATE answer SET assignment = 'review' WHERE id = ("
                "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
                " WHERE a.classified_by = ? AND o.sequence = ?)",
                (str(scene.annotators[1]), str(scene.sequences[0])),
            )
        [figure] = measure(scene).fields
        assert figure.review_or_superseded_answers == 1
        assert figure.sequences_with_several_answers == 2
        assert figure.sequences_with_one_answer == 1


def test_an_answer_that_does_not_count_is_left_out_of_the_measure(tmp_path: Path) -> None:
    """A Current answer of an annotation batch with its counted mark at 0 enters no unit (D-531)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE answer SET counted = 0 WHERE id = ("
                "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
                " WHERE a.classified_by = ? AND o.sequence = ?)",
                (str(scene.annotators[1]), str(scene.sequences[0])),
            )
        [figure] = measure(scene).fields
        assert (figure.sequences_with_several_answers, figure.sequences_with_one_answer) == (2, 1)
        assert (figure.discarded_answers, figure.review_or_superseded_answers) == (0, 0)


def test_an_answer_on_a_track_that_a_removal_ended_is_left_out_of_the_measure(
    tmp_path: Path,
) -> None:
    """The field row of a removed track leaves the scope, so its sequence pairs no answer."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET track = 'ended' WHERE sequence = ?",
                (str(scene.sequences[0]),),
            )
            connection.execute(
                "INSERT INTO removal_record (id, removed, arrived_at) VALUES ('end', 'ended', NULL)"
            )
        [figure] = measure(scene).fields
        assert (figure.sequences_with_several_answers, figure.sequences_with_one_answer) == (2, 0)


def test_an_ordinal_field_leaves_not_visible_out_of_the_order_and_shows_its_share(
    tmp_path: Path,
) -> None:
    """The life stage orders its values, and «not visible» has no place in the order (D-793)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute("UPDATE observation_field SET level_of_measurement = 'ordinal'")
            connection.execute(
                "UPDATE answer SET answer_kind = 'not visible' WHERE id = ("
                "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
                " WHERE a.classified_by = ? AND o.sequence = ?)",
                (str(scene.annotators[1]), str(scene.sequences[0])),
            )
        [figure] = measure(scene).fields
        assert figure.level_of_measurement.value == "ordinal"
        assert figure.not_visible_share == pytest.approx(1 / 6)
        assert figure.sequences_with_several_answers == 2
        assert measure(scene).fields[0].alpha is not None
        # A nominal field shows no such share.
        with world.own.transaction() as connection:
            connection.execute("UPDATE observation_field SET level_of_measurement = 'nominal'")
        assert measure(scene).fields[0].not_visible_share is None


def test_a_blind_batch_over_the_scope_is_found_and_no_box_figure_is_given(tmp_path: Path) -> None:
    """The box score waits for its own task, but the report says whether a blind batch exists."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        assert measure(scene).box_agreement.no_blind_batch is True
        scene.give_blind_batch(BatchId(uuid.uuid4()), scene.sequences[0])
        boxes = measure(scene).box_agreement
        assert boxes.no_blind_batch is False
        assert boxes.box_score is None
        assert measure(scene).track_agreement is None


def test_a_field_that_takes_one_value_has_no_hidden_value_lines(tmp_path: Path) -> None:
    """Agreement on every sequence leaves the field no alpha, but no value line to hide (V2)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_values SET field_value = ?", (str(scene.values[0]),)
            )
        result = world.service.get_field_disagreements(
            scene.coordinator, scene.scope, scene.field, None
        )
        assert result.disagreeing_sequences == ()
        assert result.hidden_value_lines == ()
        assert (
            measure(scene).fields[0].no_alpha_reason is NoAlphaReason.EVERY_ANSWER_GIVES_SAME_VALUE
        )


def test_the_pairs_are_listed_from_the_one_that_explains_most_sequences(tmp_path: Path) -> None:
    """Two sequences confuse the mountain tapir with the tapir, and one the genus with it."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        extra = (SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4()))
        world.reads.agreed[scene.scope] = frozenset({*scene.sequences, *extra})
        scene.answer(0, extra[0], scene.values[0])
        scene.answer(1, extra[0], scene.values[2])
        scene.answer(0, extra[1], scene.values[0])
        scene.answer(1, extra[1], scene.values[1])
        result = world.service.get_field_disagreements(
            scene.coordinator, scene.scope, scene.field, None
        )
        assert [
            (each.value_a, each.value_b, each.sequences_explained) for each in result.confused_pairs
        ] == [
            ("mountain tapir", "tapir", 2),
            ("tapir", "tapir genus", 1),
        ]


def test_the_pair_that_explains_more_sequences_comes_before_the_one_that_sorts_first(
    tmp_path: Path,
) -> None:
    """The tapir with its genus confuses two sequences and the mountain tapir with the tapir one."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AgreementScene.open(world)
        extra = (SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4()))
        world.reads.agreed[scene.scope] = frozenset({*scene.sequences, *extra})
        for sequence in extra:
            scene.answer(0, sequence, scene.values[0])
            scene.answer(1, sequence, scene.values[2])
        result = world.service.get_field_disagreements(
            scene.coordinator, scene.scope, scene.field, None
        )
        assert [
            (each.value_a, each.value_b, each.sequences_explained) for each in result.confused_pairs
        ] == [
            ("tapir", "tapir genus", 2),
            ("mountain tapir", "tapir", 1),
        ]
