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

from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId, ObservationId, TrackId
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.bus import stamp_at
from tests.support.correction_scenes import another_animal, correction_scene, states_of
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
