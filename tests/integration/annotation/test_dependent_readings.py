"""Integration tests of the readings of a field that depends on its animal's species (D-865).

Each reading that replays a field, such as «the field had become Final», follows the same rules
as the field's state: the species of the animal, its sensitivity and the vote by people of a
restricted field (D-727, D-955).
"""

import datetime as dt
import uuid
from collections.abc import Sequence
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import Answer
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationId,
    RecordId,
    TrackId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.bus import stamp_at
from tests.support.correction_scenes import another_animal, correction_scene, states_of
from tests.support.discards import discard_record
from tests.support.review_votes import keep_from_annotators, seed_vote


def _species(scene: CorrectionScene) -> FieldOfASequenceId:
    """Add a deer's species field, whose other value is the puma, a sensitive species."""
    return scene.field(FieldKind.SPECIES, "deer", "puma", track=scene.animal(), sensitive=("puma",))


def _sex_of(scene: CorrectionScene, species: FieldOfASequenceId) -> FieldOfASequenceId:
    """Add the sex of the same animal, which depends on its species."""
    ((track,),) = scene.queue.world.rows(
        "SELECT track FROM field_of_a_sequence WHERE id = ?", str(species)
    )
    sex = scene.field(
        FieldKind.LIST_OF_VALUES, "female", "male", track=TrackId(uuid.UUID(str(track)))
    )
    scene.depends(species, sex)
    return sex


def _answers(scene: CorrectionScene, row: FieldOfASequenceId) -> list[ObservationId]:
    """Give the field's answers, whose one stamp leaves the order to the identifiers."""
    return [
        ObservationId(uuid.UUID(str(answer)))
        for (answer,) in scene.queue.world.rows(
            "SELECT id FROM observation WHERE field_of_a_sequence = ? ORDER BY id", str(row)
        )
    ]


def test_a_second_agreeing_answer_finds_a_restricted_field_already_final(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        row = scene.field(FieldKind.LIST_OF_VALUES, "low", "high")
        keep_from_annotators(scene.queue.world, row)
        # One agreeing answer makes the field Final, though its 1.39 points miss the 2.94 asked.
        scene.vote(row, 2, value="high")
        first, second = _answers(scene, row)
        states = states_of(scene)

        assert (states.final_before(row, first), states.final_before(row, second)) == (False, True)


@pytest.mark.parametrize(
    ("minutes", "was_final"),
    [(-1, True), (1, False)],
    ids=["the species was Final first", "the species became Final later"],
)
def test_a_dependent_field_was_final_only_if_its_species_was(
    tmp_path: Path, minutes: int, *, was_final: bool
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        scene.vote(species, 3, value="deer")
        with scene.queue.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation SET arrived_at = ? WHERE field_of_a_sequence = ?",
                (to_column(stamp_at(0) + dt.timedelta(minutes=minutes)), str(species)),
            )
        scene.settle(species)
        sex = _sex_of(scene, species)
        scene.vote(sex, 4, value="female")
        assert scene.state(sex) is FieldState.FINAL

        assert states_of(scene).final_before(sex, _answers(scene, sex)[-1]) is was_final


def test_a_field_leaves_final_without_an_answer_that_made_its_species_final(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        scene.vote(species, 3, value="deer")
        sex = _sex_of(scene, species)
        scene.vote(sex, 3, value="female")
        states = states_of(scene)

        left_out = frozenset(_answers(scene, species)[:1])

        assert states.final_without(sex, frozenset()) is True
        assert states.final_without(sex, left_out) is False


def test_a_field_asks_the_ordinary_lead_without_the_one_answer_that_names_a_sensitive_species(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        scene.vote(species, 1, value="puma")
        named_puma = frozenset(_answers(scene, species))
        # An answer that names a sensitive species asks an expert beside the annotators (D-741).
        scene.vote(species, 1, value="deer", role=Role.EXPERT, person=scene.people["Greta"])
        scene.vote(species, 5, value="deer")
        assert scene.state(species) is FieldState.FINAL
        sex = _sex_of(scene, species)
        # Three annotators lead by 4.16 points, between the ordinary 2.94 and the sensitive 4.18.
        scene.vote(sex, 3, value="female")
        states = states_of(scene)

        assert states.final_without(sex, frozenset()) is False
        assert states.final_without(sex, named_puma) is True


def test_a_species_that_became_sensitive_later_leaves_an_earlier_reading_as_it_was(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        scene.vote(species, 3, value="deer")
        sex = _sex_of(scene, species)
        # Three annotators lead by 4.16 points, between the ordinary 2.94 and the sensitive 4.18.
        scene.vote(sex, 3, value="female")
        scene.correct("Greta", row=sex, value="female")
        ((hers,),) = scene.queue.world.rows(
            "SELECT o.id FROM observation o JOIN answer a ON a.id = o.id"
            " WHERE o.field_of_a_sequence = ? AND a.classified_by = ?",
            str(sex),
            str(scene.people["Greta"]),
        )
        answer = ObservationId(uuid.UUID(str(hers)))
        assert states_of(scene).final_before(sex, answer) is True

        scene.correct("Henrik", row=species, value="puma")

        assert states_of(scene).final_before(sex, answer) is True


def test_the_individual_leaves_final_with_its_species_and_keeps_no_final_value(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        scene.vote(species, 3, value="deer")
        individual = _individual_of(scene, species)
        sex = _sex_of(scene, species)
        scene.vote(sex, 4, value="female")
        scene.vote(individual, 2, role=Role.EXPERT)
        _name_an_individual(scene, individual, scene.row_values[species]["deer"])
        assert scene.state(individual) is FieldState.FINAL

        scene.correct("Greta", row=species, value="puma")

        assert scene.state(species) is FieldState.OPEN
        assert scene.state(individual) is not FieldState.FINAL
        # The sex keeps its answers, and a field that left Final holds no final value and no
        # instant since which it is Final (D-184).
        judged = states_of(scene).judgement(sex)
        assert judged is not None
        assert judged.state is FieldState.OPEN
        assert (judged.final_values, judged.history.final_since) == (frozenset(), None)


@pytest.mark.parametrize(
    ("species_named", "was_final"),
    [("deer", True), ("puma", False)],
    ids=["an individual of the species", "an individual of another species"],
)
def test_the_individual_was_final_only_on_one_of_the_species_that_was_final_then(
    tmp_path: Path, species_named: str, *, was_final: bool
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        scene.vote(species, 3, value="deer")
        _arrive_a_minute_earlier(scene, species)
        individual = _individual_of(scene, species)
        scene.vote(individual, 4, role=Role.EXPERT)
        _name_an_individual(scene, individual, scene.row_values[species][species_named])
        last = _answers(scene, individual)[-1]

        # The species is Open from here on, and the reading of the earlier instant stays.
        scene.correct("Greta", row=species, value="puma")

        assert scene.state(species) is FieldState.OPEN
        assert states_of(scene).final_before(individual, last) is was_final


@pytest.mark.parametrize("kind", [AnswerKind.NOT_VISIBLE, AnswerKind.UNKNOWN])
def test_an_answer_that_names_no_individual_gave_no_vote_while_the_species_was_open(
    tmp_path: Path, kind: AnswerKind
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        scene.vote(species, 1, value="deer")
        individual = _individual_of(scene, species)
        _experts_answer(scene, individual, 4, kind)
        assert scene.state(species) is FieldState.OPEN

        # Four experts agree, but nobody can say which deer it is before the species is Final
        # (UC-48 E9, D-286).
        last = _answers(scene, individual)[-1]

        assert scene.state(individual) is FieldState.UNANNOTATED
        assert states_of(scene).final_before(individual, last) is False


def test_an_individual_stays_final_at_a_past_instant_whose_species_was_final_as_unknown(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        _experts_answer(scene, species, 3, AnswerKind.UNKNOWN)
        _arrive_a_minute_earlier(scene, species)
        individual = _individual_of(scene, species)
        scene.vote(individual, 4, role=Role.EXPERT)
        _name_an_individual(scene, individual, scene.row_values[species]["deer"])
        last = _answers(scene, individual)[-1]

        # The species is Final and names none, so no answer names an individual of another one.
        assert scene.state(species) is FieldState.FINAL
        assert scene.state(individual) is FieldState.FINAL
        assert states_of(scene).final_before(individual, last) is True

        # A correction that arrives later leaves the reading of the earlier instant as it was.
        scene.correct("Greta", row=species, value="puma")

        assert scene.state(individual) is not FieldState.FINAL
        assert states_of(scene).final_before(individual, last) is True


@pytest.mark.parametrize(
    ("named", "stood", "was_final", "waits"),
    [
        (("puma", "deer", *[None] * 4), FieldState.UNANNOTATED, False, []),
        (("deer", *[None] * 4), FieldState.FINAL, True, ["answers disagree"]),
        (("puma", "deer", "deer"), FieldState.FINAL, True, ["answers disagree"]),
    ],
    ids=[
        "one expert named another species before it became unknown",
        "the experts agreed on the species before it became unknown",
        "the species became Final again as it was",
    ],
)
def test_an_individual_was_final_only_if_its_animal_had_not_left_its_species(
    tmp_path: Path,
    named: tuple[str | None, ...],
    stood: FieldState,
    waits: list[str],
    *,
    was_final: bool,
) -> None:
    with correction_scene(tmp_path) as scene:
        individual, hers = _answer_that_waits_while_experts_correct_the_species(scene, named)
        assert scene.state(individual) is stood

        scene.queue.world.arrive(hers)

        # Hanna reads whether the field was Final before her, and her answer calls another expert
        # only where it disagrees with what was Final (UC-16 E6, D-184).
        assert scene.outcome("Hanna", individual).was_final_when_answered is was_final
        assert scene.waiting(individual) == waits


def test_a_correction_of_the_species_discarded_later_leaves_the_past_reading_as_it_was(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        individual, hers = _answer_that_waits_while_experts_correct_the_species(
            scene, ("puma", *[None] * 4)
        )
        world, nadia = scene.queue.world, scene.person("Nadia", Role.COORDINATOR)
        world.arrive(hers)
        ((correction,),) = world.rows(
            "SELECT id FROM answer WHERE classified_by = ?", str(scene.people["Expert 0"])
        )

        world.arrive(discard_record(world, nadia, correction))

        # The votes for the deer's individual count again now, and they did not at that instant.
        assert scene.state(individual) is FieldState.FINAL
        assert scene.outcome("Hanna", individual).was_final_when_answered is False
        assert not scene.waiting(individual)


def test_a_dependent_field_that_nobody_had_answered_reads_unannotated_at_a_past_instant(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        scene.vote(species, 1, value="deer")
        sex = _sex_of(scene, species)
        scene.settle(sex)
        before = scene.state(sex)
        scene.vote(sex, 1, value="female")
        (first,) = _answers(scene, sex)

        read = states_of(scene).judged_before(sex, ArrivalKey(stamp_at(0), RecordId(first)))

        assert read is not None
        assert (before, read.state) == (FieldState.UNANNOTATED, FieldState.UNANNOTATED)


def _answer_that_waits_while_experts_correct_the_species(
    scene: CorrectionScene, named: Sequence[str | None]
) -> tuple[FieldOfASequenceId, Record]:
    """Let Hanna answer the individual of a deer, whose species changes before her record arrives.

    The species, a deer, and the individual are Final when Hanna, an expert who works offline,
    answers that she cannot tell the individual. Other experts then answer the species one by one.

    Args:
        scene: The scene, which has no field yet.
        named: The species that each of the other experts names, or None for one who answers that
            she cannot tell it.

    Returns:
        The individual field and Hanna's record, which still waits.
    """
    species = scene.field(FieldKind.SPECIES, "deer", "puma", track=scene.animal())
    scene.vote(species, 4, value="deer")
    scene.vote(species, 1, value="puma")
    # The annotators answered in their batches, so the one who named the puma corrected nothing.
    with scene.queue.world.by_hand() as rows:
        rows.execute(
            "UPDATE answer SET assignment = ? WHERE id IN"
            " (SELECT id FROM observation WHERE field_of_a_sequence = ?)",
            (str(uuid.uuid4()), str(species)),
        )
    individual = _individual_of(scene, species)
    scene.vote(individual, 3, role=Role.EXPERT)
    _name_an_individual(scene, individual, scene.row_values[species]["deer"])
    assert scene.state(individual) is FieldState.FINAL
    scene.person("Hanna", Role.EXPERT)
    hers = _answer_unknown(scene, "Hanna", individual)
    # Her record counts as handed over, so the landings below leave it out until the test lands it.
    scene.queue.landed += 1
    for number, value in enumerate(named):
        scene.person(f"Expert {number}", Role.EXPERT)
        if value is None:
            _answer_unknown(scene, f"Expert {number}", species)
        else:
            scene.save(f"Expert {number}", row=species, value=value)
        scene.queue.land()
    assert scene.state(species) is FieldState.FINAL
    return individual, hers


def _answer_unknown(scene: CorrectionScene, name: str, row: FieldOfASequenceId) -> Record:
    """Save an expert's answer that she cannot tell, and give its record, which waits."""
    world = scene.queue.world
    unknown = Answer(
        kind=AnswerKind.UNKNOWN, value=None, rank=None, count=None, comment=None, tracks=()
    )
    world.service.record_answer(scene.people[name], row, unknown)
    (record,) = world.outbox.appended[-1]
    return record


def _individual_of(scene: CorrectionScene, species: FieldOfASequenceId) -> FieldOfASequenceId:
    """Add the individual field of the animal whose species field is given."""
    ((track,),) = scene.queue.world.rows(
        "SELECT track FROM field_of_a_sequence WHERE id = ?", str(species)
    )
    return scene.field(FieldKind.INDIVIDUAL, track=TrackId(uuid.UUID(str(track))))


def _arrive_a_minute_earlier(scene: CorrectionScene, row: FieldOfASequenceId) -> None:
    """Let the field's answers arrive before every other seeded answer."""
    with scene.queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation SET arrived_at = ? WHERE field_of_a_sequence = ?",
            (to_column(stamp_at(0) - dt.timedelta(minutes=1)), str(row)),
        )
    scene.settle(row)


def _experts_answer(
    scene: CorrectionScene, row: FieldOfASequenceId, answers: int, kind: AnswerKind
) -> None:
    """Seed the answers of as many experts, which give no value, and judge the field."""
    for number in range(answers):
        expert = scene.person(f"Expert {number}", Role.EXPERT)
        seed_vote(scene.queue.world, expert, None, role=Role.EXPERT, row=row, kind=kind)
    scene.settle(row)


def _name_an_individual(
    scene: CorrectionScene,
    row: FieldOfASequenceId,
    species: FieldValueId,
    *,
    answers: Sequence[ObservationId] | None = None,
) -> None:
    """Let the given answers of the row, or all of them, name one new individual of the species."""
    code = str(uuid.uuid4())
    naming = _answers(scene, row) if answers is None else answers
    with scene.queue.world.by_hand() as rows:
        rows.execute(
            "INSERT INTO individual (id, code, confirmed, state, sighting_count, species, version,"
            " record) VALUES (?, ?, 1, 'Confirmed', 0, ?, 1, ?)",
            (code, f"Animal {code}", str(species), str(uuid.uuid4())),
        )
        for answer in naming:
            rows.execute(
                "UPDATE observation SET named_individual = ? WHERE id = ?", (code, str(answer))
            )
    scene.settle(row)


def test_the_individual_of_a_sensitive_species_asked_its_stricter_lead_at_a_past_instant(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        for number in range(2):
            expert = scene.person(f"Expert {number}", Role.EXPERT)
            scene.vote(species, 1, value="puma", role=Role.EXPERT, person=expert)
        _arrive_a_minute_earlier(scene, species)
        individual = _individual_of(scene, species)
        scene.vote(individual, 4, role=Role.EXPERT)
        puma = scene.row_values[species]["puma"]
        *_, third, last = _answers(scene, individual)
        _name_an_individual(scene, individual, puma)
        _name_an_individual(scene, individual, puma, answers=(third, last))

        # Two experts led one by 3.48 points, between the ordinary 2.94 and the sensitive 4.18.
        # The puma leaves Final now, and the lead asked at that instant stays (D-727).
        scene.correct("Greta", row=species, value="deer")

        assert scene.state(species) is FieldState.OPEN
        assert states_of(scene).final_before(individual, last) is False


def test_each_animals_field_follows_the_species_of_that_animal_alone(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        deer = _species(scene)
        deers_sex = _sex_of(scene, deer)
        puma, pumas_sex = another_animal(scene, deer, deers_sex)
        scene.vote(deer, 3, value="deer")
        scene.vote(puma, 1, value="puma")

        scene.vote(deers_sex, 3, value="female")
        scene.vote(pumas_sex, 4, value="female")

        # The deer's 4.16 points miss the 4.18 of a sensitive animal, which the deer is not.
        assert scene.state(deers_sex) is FieldState.FINAL
        # The puma's 5.55 points pass every lead, and its own species is still Open.
        assert scene.state(pumas_sex) is FieldState.OPEN


def test_the_fields_of_one_animal_are_found_by_their_sequence_and_never_by_the_track(
    tmp_path: Path,
) -> None:
    # A field about the whole sequence names no track, so a search by track would read every such
    # field of the library at each answer (QA-6).
    with correction_scene(tmp_path) as scene:
        species = _species(scene)
        sex = _sex_of(scene, species)
        scene.vote(sex, 4, value="female")
        connection, states = scene.queue.world.own.connection, states_of(scene)
        ran: list[str] = []

        connection.set_trace_callback(ran.append)
        dependents = states.dependents_of(species)
        states.judgement(sex)
        connection.set_trace_callback(None)

        assert dependents == [sex]
        joins = [statement for statement in ran if "track IS f.track" in statement]
        plans = [
            [str(step) for *_, step in connection.execute(f"EXPLAIN QUERY PLAN {statement}")]
            for statement in joins
        ]
        assert {statement.split(" FROM ")[0] for statement in joins} == {
            "SELECT other.id",
            "SELECT s.id, s.state",
            "SELECT s.id, s.names_sensitive_species",
        }
        for plan in plans:
            assert not [step for step in plan if step.startswith("SCAN") or "(track=" in step], plan
            assert [step for step in plan if "(sequence=" in step], plan
