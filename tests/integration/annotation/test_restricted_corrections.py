"""Integration tests of who corrects a field, and who hears of it, when its mark hides it.

The coordinators keep a field to themselves, or open it to the experts and the specialists too
(D-955). The scenario of UC-18 V5 follows one correction that the mark admits. These tests cover
the people whom the mark leaves out, and the person who answered the field before (UC-18 E5).
"""

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.annotation.errors import AnswerLocked
from pacha.annotation.reopenings import Reopenings
from pacha.shared_kernel.enumerations import FieldKind, FieldReaders, FieldState, Role
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, RecordId
from pacha.shared_kernel.values import ArrivalKey
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.bus import stamp_at
from tests.support.correction_scenes import correction_scene, states_of
from tests.support.records import sample_record
from tests.support.review_votes import seed_vote

_ONLY = FieldReaders.COORDINATORS_ONLY
_ADMITTED = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS


def _keep(scene: CorrectionScene, readers: FieldReaders) -> None:
    """Restrict the scene's field, as the restriction's record would, and judge it again."""
    row = scene.field_of(None)
    with scene.queue.world.by_hand() as rows:
        rows.execute(
            "UPDATE observation_field SET readers = ? WHERE id ="
            " (SELECT field FROM field_of_a_sequence WHERE id = ?)",
            (readers.value, str(row)),
        )
    scene.settle(row)


def _restricted_life_stage(scene: CorrectionScene, readers: FieldReaders) -> None:
    """Give a restricted life stage that one agreeing answer makes Final as adult."""
    row = scene.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=scene.animal())
    scene.vote(row, 1, value="adult")
    scene.row = row
    _keep(scene, readers)
    scene.final(row)


def _answer_as_annotator(scene: CorrectionScene, name: str, row: FieldOfASequenceId) -> None:
    """Seed the answer that a person gave through an assignment that is over."""
    scene.vote(row, 1, value="adult", person=scene.people[name])


def _verdict(scene: CorrectionScene, row: FieldOfASequenceId) -> list[tuple[object, ...]]:
    """Read whether Greta's newest answer on the field counts, and why not."""
    return scene.queue.world.rows(
        "SELECT a.counted, a.not_counted_reason FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE o.field_of_a_sequence = ? AND a.classified_by = ?"
        " ORDER BY o.arrived_at DESC LIMIT 1",
        str(row),
        str(scene.people["Greta"]),
    )


@pytest.mark.parametrize(
    "act",
    [
        lambda scene: scene.save("Greta", value="juvenile"),
        lambda scene: scene.outcome("Greta"),
        lambda scene: scene.queue.world.service.get_answered_field(
            scene.people["Greta"], scene.field_of(None)
        ),
    ],
    ids=["she answers", "she reads the outcome", "she reads the answered field"],
)
def test_an_expert_neither_corrects_nor_reads_a_field_kept_to_the_coordinators(
    tmp_path: Path, act: Callable[[CorrectionScene], object]
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.life_stage(3)
        _keep(scene, _ONLY)

        with pytest.raises(InvalidInputError, match="does not admit"):
            act(scene)

        assert scene.answers() == scene.before


def test_an_expert_corrects_and_reads_a_field_that_the_coordinators_opened_to_her(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        _restricted_life_stage(scene, _ADMITTED)

        scene.correct("Greta", value="juvenile")

        assert scene.outcome("Greta").state is FieldState.OPEN


def test_a_person_who_answered_the_field_as_an_annotator_cannot_correct_it(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.life_stage(3)
        _answer_as_annotator(scene, "Greta", scene.field_of(None))
        before = scene.answers()

        lock = scene.queue.world.service.get_answer_lock(
            scene.people["Greta"], scene.field_of(None)
        )
        with pytest.raises(AnswerLocked):
            scene.save("Greta", value="juvenile")

        # Her answer closed with her assignment, so PACHA offers her a comment (UC-18 E5).
        assert lock.locked
        assert scene.answers() == before


@pytest.mark.parametrize(
    ("counted", "verdict"),
    [(1, (0, "given after her answers closed")), (0, (1, None))],
    ids=["it counts", "it does not count"],
)
def test_only_a_counted_answer_of_hers_that_arrives_first_bars_her_correction(
    tmp_path: Path, counted: int, verdict: tuple[object, ...]
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.life_stage(3)
        row = scene.field_of(None)
        scene.save("Greta", value="juvenile")

        # The answer that she gave as an annotator on another computer reaches this one first.
        _answer_as_annotator(scene, "Greta", row)
        with scene.queue.world.by_hand() as rows:
            rows.execute(
                "UPDATE answer SET counted = ? WHERE author_role = 'annotator'"
                " AND classified_by = ?",
                (counted, str(scene.people["Greta"])),
            )
        scene.queue.land()

        assert _verdict(scene, row) == [verdict]


def test_a_correction_counts_on_a_field_she_never_answered_after_she_opened_a_reply(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        sex = scene.field(FieldKind.LIST_OF_VALUES, "adult", track=scene.animal())
        _answer_as_annotator(scene, "Greta", sex)
        # She opened the experts' reply on the sex, which closes her answers on the sequence
        # (D-717). The life stage of the same sequence holds no answer of hers.
        with scene.queue.world.by_hand() as rows:
            rows.execute(
                "INSERT INTO answer_reply_opening (id, answer, author, opened_at, arrived_at,"
                " counts) SELECT ?, id, classified_by, ?, ?, 1 FROM answer"
                " WHERE classified_by = ?",
                (
                    str(uuid.uuid4()),
                    to_column(stamp_at(0)),
                    to_column(stamp_at(0)),
                    str(scene.people["Greta"]),
                ),
            )
        scene.life_stage(3)

        scene.correct("Greta", value="juvenile")

        assert _verdict(scene, scene.field_of(None)) == [(1, None)]


@pytest.mark.parametrize(
    ("readers", "waits_in_the_queue"),
    [(_ONLY, False), (_ADMITTED, True)],
    ids=["kept to the coordinators", "open to the experts"],
)
def test_only_experts_who_may_see_the_field_can_check_its_correction(
    tmp_path: Path, readers: FieldReaders, *, waits_in_the_queue: bool
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.person("Lena", Role.COORDINATOR, Role.EXPERT)
        _restricted_life_stage(scene, readers)

        scene.correct("Lena", value="juvenile")

        # Greta and Henrik are experts, and only the second mark lets them see the field. A field
        # that no other expert may answer goes on the coordinators' list (D-941).
        assert (scene.waiting() == ["answers disagree"]) is waits_in_the_queue
        assert scene.outcome("Lena").waits_for_another_expert is not waits_in_the_queue


@pytest.mark.parametrize(
    ("readers", "needs_another_expert"),
    [(_ADMITTED, False), (_ONLY, True)],
    ids=["open to the experts", "kept to the coordinators"],
)
def test_a_doubt_needs_another_expert_while_no_expert_may_see_the_field(
    tmp_path: Path, readers: FieldReaders, *, needs_another_expert: bool
) -> None:
    with correction_scene(tmp_path) as scene:
        selma, world = scene.person("Selma", Role.ANNOTATOR), scene.queue.world
        row = scene.field(FieldKind.LIST_OF_VALUES, "adult", track=scene.animal())
        adult = scene.row_values[row]["adult"]
        seed_vote(world, selma, adult, role=Role.ANNOTATOR, row=row, flagged=True, doubt="a calf?")
        scene.row = row
        _keep(scene, readers)

        judged = states_of(scene).judgement(row, ArrivalKey(stamp_at(1), RecordId(uuid.uuid4())))

        # Greta and Henrik are experts and no coordinators (UC-18 V5.2, D-941).
        assert judged is not None
        assert judged.needs_another_expert is needs_another_expert


def test_a_new_coordinator_who_is_an_expert_takes_the_field_off_the_coordinators_list(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.person("Lena", Role.COORDINATOR, Role.EXPERT)
        _restricted_life_stage(scene, _ONLY)
        scene.correct("Lena", value="juvenile")
        assert not scene.waiting()
        greta, world = scene.people["Greta"], scene.queue.world

        scene.person("Greta", Role.COORDINATOR)
        world.arrive(
            sample_record(record_type="RoleGrant").model_copy(
                update={"body": {"person": str(greta), "role": Role.COORDINATOR.value}}
            )
        )

        assert scene.waiting() == ["answers disagree"]


@pytest.mark.parametrize(
    ("readers", "told"),
    [(_ONLY, {"Lena"}), (_ADMITTED, {"Lena", "Henrik"})],
    ids=["kept to the coordinators", "open to the experts"],
)
def test_pacha_tells_only_the_authors_who_may_still_see_the_field_that_it_reopened(
    tmp_path: Path, readers: FieldReaders, told: set[str]
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.person("Lena", Role.COORDINATOR, Role.EXPERT)
        selma = scene.person("Selma", Role.ANNOTATOR)
        row = scene.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=scene.animal())
        scene.vote(row, 1, value="adult", person=selma)
        scene.vote(row, 1, value="adult", role=Role.EXPERT, person=scene.people["Henrik"])
        scene.vote(row, 1, value="juvenile", role=Role.EXPERT, person=scene.people["Greta"])
        scene.row = row
        _keep(scene, readers)
        assert scene.state() is FieldState.FINAL

        scene.correct("Lena", value="juvenile")

        names = {name for name in ("Lena", "Henrik", "Selma") if _heard(scene, name)}
        assert (scene.state(), names) == (FieldState.OPEN, told)


def test_pacha_tells_no_expert_who_never_answered_the_field_that_it_reopened(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.person("Lena", Role.COORDINATOR, Role.EXPERT)
        _restricted_life_stage(scene, _ADMITTED)

        scene.correct("Lena", value="juvenile")

        heard = [name for name in ("Greta", "Henrik") if _heard(scene, name)]
        assert (scene.state(), heard) == (FieldState.OPEN, [])


def test_pacha_tells_nobody_of_a_restricted_field_where_nothing_says_who_holds_a_role(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        row = scene.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=scene.animal())
        scene.vote(row, 1, value="adult")
        scene.vote(row, 1, value="juvenile")
        scene.row = row
        _keep(scene, _ADMITTED)

        with scene.queue.world.own.transaction() as connection:
            arrival = ArrivalKey(stamp_at(1), RecordId(uuid.uuid4()))
            Reopenings(connection, None).note(frozenset({str(row)}), arrival)

        assert scene.queue.world.rows("SELECT authors FROM reopened_field") == [("[]",)]


def _heard(scene: CorrectionScene, name: str) -> bool:
    return scene.reopened_notices(scene.people[name]) > 0


def test_a_role_that_ended_before_the_correction_no_longer_shows_the_field_to_its_author(
    tmp_path: Path,
) -> None:
    with correction_scene(tmp_path) as scene:
        scene.person("Lena", Role.COORDINATOR, Role.EXPERT)
        henrik = scene.people["Henrik"]
        row = scene.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=scene.animal())
        scene.vote(row, 1, value="adult", role=Role.EXPERT, person=henrik)
        scene.row = row
        _keep(scene, _ADMITTED)
        scene.experts.removals[henrik] = ArrivalKey(stamp_at(0), RecordId(uuid.UUID(int=0)))

        scene.correct("Lena", value="juvenile")

        assert (scene.state(), _heard(scene, "Henrik")) == (FieldState.OPEN, False)
