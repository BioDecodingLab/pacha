"""The restriction of a field, the change of its readers, its lifting and the blanking of answers.

Each test runs against the module's real SQLite file and the records that the service writes: it
arranges a founded organisation, acts through the service or lands a record by hand, and asserts
the rows that the subscriber derives (UC-43 V5, V7, E8, E12; QA-5).
"""

import dataclasses
import uuid
from pathlib import Path

import pytest

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.restricted import agreeing_answers_asked
from pacha.annotation.defaults import FieldRole
from pacha.annotation.domain import AnswerBlanking, FieldConsensusSetting, ObservationField
from pacha.annotation.errors import DependentFieldsNotRestricted, RestrictionWarningNotConfirmed
from pacha.annotation.field_reads import FieldReads
from pacha.shared_kernel.dtos import RestrictedFieldAgreement
from pacha.shared_kernel.enumerations import FieldReaders
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RecordId,
    RuleVersionNumber,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import replayed_digest
from tests.support.bus import by_decision
from tests.support.clock import FakeClock
from tests.support.coordinators import FakeCoordinators
from tests.support.field_delete_contract import annotate, use_field
from tests.support.field_restriction_contract import (
    answer_the_field,
    create_burrow,
    create_dependent,
    restrict,
    values_of,
)
from tests.support.field_update_contract import (
    change,
    hold_one_file,
    read_field,
    text,
    two_computers,
)
from tests.support.fields import COORDINATOR, EXPERT, FieldScene, draft, value_row
from tests.support.rule_contract import bare_parameters, field_of
from tests.support.take import Scene

_FOUNDING = founding_record(FakeClock())
_ADMITTED = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS
_ONLY = FieldReaders.COORDINATORS_ONLY


def _setting_rows(scene: FieldScene, field: ObservationFieldId) -> list[tuple[str, int]]:
    return [
        (str(row[0]), int(str(row[1])))
        for row in scene.world.rows(
            "SELECT consensus_rule, agreeing_answers FROM field_consensus_setting"
            " WHERE observation_field = ? ORDER BY id",
            str(field),
        )
    ]


def _readers(scene: FieldScene, field: ObservationFieldId) -> FieldReaders:
    found = FieldReads(scene.world.own.connection).find(field)
    assert found is not None
    return found.readers


def _blanked(scene: FieldScene, answer: ObservationId) -> int:
    return int(str(scene.world.rows("SELECT blanked FROM answer WHERE id = ?", str(answer))[0][0]))


def _blanking(scene: FieldScene, answer: ObservationId, *, by: PersonId = EXPERT) -> Record:
    # A record of the type Answer that blanks the answer, with an author of the test's choice, as a
    # computer that skipped the service would write it.
    version = AnswerBlanking(
        answer=answer,
        field=ObservationFieldId(uuid.uuid4()),
        record=RecordId(new_record_id(scene.world.clock.now())),
    )
    return Record(
        identifier=version.record,
        type=AnswerBlanking.record_type,
        version=1,
        author=by,
        key=scene.world.key,
        time=scene.world.clock.now(),
        superseded_record=version.supersedes,
        body=version.body(),
    )


# What the service writes.


def test_a_restriction_writes_the_field_version_and_its_setting_and_blanks_nothing_unasked(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer_the_field(scene, field)

        scene.world.service.restrict_observation_field(
            COORDINATOR, field, _ADMITTED, 2, blank_answers=False, warning_confirmed=True
        )

        records = scene.last_act()
        assert [each.type for each in records] == ["ObservationField", "FieldConsensusSetting"]
        assert records[0].body["readers"] == _ADMITTED.value
        assert records[1].body["restriction"] == str(records[0].identifier)


def test_blanking_writes_one_version_of_each_answer_and_none_of_a_models_proposal(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        first = answer_the_field(scene, field)
        second = answer_the_field(scene, field)
        use_field(scene, field, values_of(scene, field)[0], by_model=True)
        answer_the_field(scene, scene.create(draft("Otro campo", values=(value_row("Uno"),))))

        restrict(scene.world.service, field, blank=True)

        blankings = [each for each in scene.last_act() if each.type == "Answer"]
        assert sorted(str(each.superseded_record) for each in blankings) == sorted(
            [str(first), str(second)]
        )
        assert all(each.author == COORDINATOR for each in blankings)


def test_blanking_leaves_out_an_answer_that_a_blanking_covered_already(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer = answer_the_field(scene, field)
        scene.world.arrive(_blanking(scene, answer, by=COORDINATOR))
        other = answer_the_field(scene, field)

        restrict(scene.world.service, field, blank=True)

        blanked = [each for each in scene.last_act() if each.type == "Answer"]
        assert [str(each.superseded_record) for each in blanked] == [str(other)]


@pytest.mark.parametrize("agreeing", [1, 10])
def test_a_restriction_takes_the_ends_of_the_range_of_agreeing_answers(
    tmp_path: Path, agreeing: int
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)

        scene.world.service.restrict_observation_field(
            COORDINATOR, field, _ONLY, agreeing, blank_answers=False, warning_confirmed=False
        )

        scene.world.arrive(*scene.acts_from())
        assert [count for _rule, count in _setting_rows(scene, field)] == [agreeing]


@pytest.mark.parametrize("agreeing", [0, 11, -1])
def test_a_restriction_refuses_a_count_outside_the_range_and_writes_nothing(
    tmp_path: Path, agreeing: int
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        before = len(scene.world.outbox.appended)

        with pytest.raises(InvalidInputError, match="1 to 10"):
            scene.world.service.restrict_observation_field(
                COORDINATOR, field, _ONLY, agreeing, blank_answers=False, warning_confirmed=False
            )

        assert len(scene.world.outbox.appended) == before


def test_a_restriction_refuses_every_member_as_readers_and_a_fixed_field_and_a_restricted_one(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        count = FieldReads(scene.world.own.connection).find(scene.field_named("Cuántos"))
        assert count is not None
        assert count.fixed
        before = len(scene.world.outbox.appended)

        with pytest.raises(InvalidInputError, match="admits the coordinators"):
            restrict(scene.world.service, field, FieldReaders.EVERY_MEMBER)
        with pytest.raises(InvalidInputError, match="fixed"):
            restrict(scene.world.service, count.id)
        restrict(scene.world.service, field)
        with pytest.raises(InvalidInputError, match="restricted already"):
            restrict(scene.world.service, field, _ADMITTED)

        assert len(scene.world.outbox.appended) == before + 1


def test_a_field_with_answers_asks_for_the_warning_and_then_restricts(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer_the_field(scene, field)
        before = len(scene.world.outbox.appended)

        with pytest.raises(RestrictionWarningNotConfirmed, match="confirms the warning"):
            restrict(scene.world.service, field)
        scene.world.service.restrict_observation_field(
            COORDINATOR, field, _ONLY, 1, blank_answers=False, warning_confirmed=True
        )

        assert len(scene.world.outbox.appended) == before + 1


def test_a_field_with_a_dependent_restricts_after_its_dependent_holds_the_same_readers(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        dependent = create_dependent(scene, field)

        with pytest.raises(DependentFieldsNotRestricted, match="Con cría en la madriguera"):
            restrict(scene.world.service, field, _ONLY)
        restrict(scene.world.service, dependent, _ONLY)
        with pytest.raises(DependentFieldsNotRestricted):
            restrict(scene.world.service, field, _ADMITTED)
        restrict(scene.world.service, field, _ONLY)

        assert _readers(scene, field) is _ONLY


def test_a_retired_dependent_holds_back_no_restriction(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        dependent = create_dependent(scene, field)
        scene.world.arrive(*scene.acts_from())
        scene.world.arrive(
            scene.later_version(
                dependent,
                at=scene.world.clock.now(),
                becoming=lambda each: dataclasses.replace(each, retired=True),
            )
        )

        restrict(scene.world.service, field)

        assert _readers(scene, field) is _ONLY


def test_the_readers_change_and_the_lift_refuse_a_field_that_is_not_restricted(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        before = len(scene.world.outbox.appended)

        with pytest.raises(InvalidInputError, match="no readers to change"):
            scene.world.service.change_field_readers(COORDINATOR, field, _ADMITTED)
        with pytest.raises(InvalidInputError, match="no mark to lift"):
            scene.world.service.lift_field_restriction(COORDINATOR, field)

        assert len(scene.world.outbox.appended) == before


def test_the_readers_change_refuses_every_member_since_only_a_lift_gives_it(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)

        with pytest.raises(InvalidInputError, match="admits the coordinators"):
            scene.world.service.change_field_readers(COORDINATOR, field, FieldReaders.EVERY_MEMBER)


def test_a_coordinator_changes_the_readers_and_lifts_the_mark_one_after_the_other(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)

        scene.world.service.change_field_readers(COORDINATOR, field, _ADMITTED)
        scene.world.arrive(*scene.acts_from())
        admitted = _readers(scene, field)
        scene.world.service.lift_field_restriction(COORDINATOR, field)
        scene.world.arrive(*scene.acts_from())

        assert (admitted, _readers(scene, field)) == (_ADMITTED, FieldReaders.EVERY_MEMBER)


@pytest.mark.parametrize("act", ["restricts", "changes the readers", "lifts"])
def test_an_update_after_her_own_act_on_the_readers_meets_no_change_meanwhile(
    tmp_path: Path, act: str
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        if act != "restricts":
            restrict(scene.world.service, field)
        read_field(scene, COORDINATOR, field)

        if act == "restricts":
            restrict(scene.world.service, field)
        elif act == "changes the readers":
            scene.world.service.change_field_readers(COORDINATOR, field, _ADMITTED)
        else:
            scene.world.service.lift_field_restriction(COORDINATOR, field)

        scene.world.service.update_observation_field(
            COORDINATOR, field, change(texts=(text("name", "Madriguera honda"),))
        )

        scene.world.arrive(*scene.acts_from())
        assert scene.field_named("Madriguera honda") == field


# What arrives.


def test_a_restriction_signed_by_an_expert_does_not_count_and_a_coordinator_s_does(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        scene.world.arrive(*scene.acts_from())
        by_expert = _restricted_version(scene, field, author=EXPERT)

        scene.world.arrive(by_expert)
        refused = _readers(scene, field)
        by_coordinator = _restricted_version(scene, field, author=COORDINATOR)
        scene.world.arrive(by_coordinator)

        assert (refused, _readers(scene, field)) == (FieldReaders.EVERY_MEMBER, _ONLY)


def test_a_restriction_or_a_blanking_that_a_decision_counts_needs_a_former_coordinator(
    tmp_path: Path,
) -> None:
    former = PersonId(uuid.uuid4())
    with FieldScene.open(tmp_path) as scene:
        assert isinstance(scene.world.coordinators, FakeCoordinators)
        scene.world.coordinators.former.add(former)
        field = create_burrow(scene)
        answer = answer_the_field(scene, field)
        readings = []
        for author in (EXPERT, former):
            scene.world.arrive(by_decision(_restricted_version(scene, field, author=author)))
            scene.world.arrive(by_decision(_blanking(scene, answer, by=author)))
            readings.append((_readers(scene, field), _blanked(scene, answer)))

    assert readings == [(FieldReaders.EVERY_MEMBER, 0), (_ONLY, 1)]


def test_a_restriction_that_waits_shows_on_its_authors_computer_until_the_arrival_refuses_it(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        scene.world.arrive(*scene.acts_from())
        by_expert = _restricted_version(scene, field, author=EXPERT)

        scene.world.outbox.append(by_expert)
        while_waiting = _readers(scene, field)
        scene.world.arrive(by_expert)

        assert (while_waiting, _readers(scene, field)) == (_ONLY, FieldReaders.EVERY_MEMBER)


def test_a_version_that_keeps_the_readers_of_a_restricted_field_counts_from_any_author(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)
        scene.world.arrive(*scene.acts_from())

        scene.world.arrive(
            scene.later_version(
                field,
                at=scene.world.clock.now(),
                becoming=lambda each: dataclasses.replace(each, retired=True),
                author=EXPERT,
            )
        )

        found = FieldReads(scene.world.own.connection).find(field)
        assert found is not None
        assert (found.retired, found.readers) == (True, _ONLY)


def test_an_experts_version_that_overtakes_the_restriction_it_keeps_counts(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        scene.world.arrive(*scene.acts_from())
        restriction = _restricted_version(scene, field, author=COORDINATOR)
        now = scene.world.clock.now()
        kept = {"version": 3, "retired": True}
        later = restriction.model_copy(
            update={
                "identifier": new_record_id(now),
                "author": EXPERT,
                "superseded_record": restriction.identifier,
                "body": restriction.body | kept,
            }
        )

        # While no notary answers for the restriction's file, a later file gets its stamps first
        # (UC-10 E11). The arrival check compared the readers of both versions.
        scene.world.arrive(later)
        scene.world.arrive(restriction)

        found = FieldReads(scene.world.own.connection).find(field)
        assert found is not None
        assert (found.retired, found.readers) == (True, _ONLY)


def test_a_restriction_counts_nowhere_when_no_reader_of_the_coordinators_is_wired(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, coordinated=False) as scene:
        field = create_burrow(scene)

        restrict(scene.world.service, field)
        scene.world.arrive(*scene.acts_from())

        assert _readers(scene, field) is FieldReaders.EVERY_MEMBER


def test_a_restriction_shows_its_setting_and_the_lift_takes_it_away(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)

        restrict(scene.world.service, field)
        scene.world.arrive(*scene.acts_from())
        shown = _setting_rows(scene, field)
        scene.world.service.lift_field_restriction(COORDINATOR, field)
        scene.world.arrive(*scene.acts_from())

        assert (shown, _setting_rows(scene, field)) == ([(str(scene.rule_in_force()), 2)], [])


def test_the_deletion_of_a_restricted_field_takes_its_setting_with_it(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)
        scene.world.arrive(*scene.acts_from())
        shown = _setting_rows(scene, field)

        scene.world.service.delete_observation_field(COORDINATOR, field)
        scene.world.arrive(*scene.last_act())

        assert len(shown) == 1
        assert _setting_rows(scene, field) == []
        assert scene.world.rows("SELECT 1 FROM observation_field WHERE id = ?", str(field)) == []


def test_a_setting_that_the_arrival_check_refuses_sets_no_number(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)
        version, setting = scene.last_act()
        scene.world.arrive(*scene.acts_from(0)[:-2])

        scene.world.arrive(version)
        scene.world.arrive(setting, verdict=Verdict.NOT_COUNTED)

        # The restriction itself counts, so the field asks the one answer of the default (D-955).
        assert (_setting_rows(scene, field), _asked(scene, field)) == ([], 1)


def test_a_second_restriction_shows_only_the_setting_of_the_last_one(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)
        scene.world.service.lift_field_restriction(COORDINATOR, field)

        scene.world.service.restrict_observation_field(
            COORDINATOR, field, _ADMITTED, 5, blank_answers=False, warning_confirmed=False
        )
        scene.world.arrive(*scene.acts_from())

        assert [count for _rule, count in _setting_rows(scene, field)] == [5]


def test_a_version_of_the_rule_carries_no_setting_of_a_restriction_that_waits(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "author") as scene:
        field = create_burrow(scene)
        scene.world.arrive(*scene.acts_from())
        with scene.world.outbox.held() as version_2:
            scene.world.service.update_consensus_rule(
                COORDINATOR, RuleVersionNumber(1), bare_parameters()
            )
        restrict(scene.world.service, field)
        version_1 = str(scene.rule_in_force())

        # Version 2 arrives while the restriction still waits.
        scene.world.arrive(*list(version_2), *scene.last_act())

        assert _setting_rows(scene, field) == [(version_1, 2)]
        records = [each.record for each in scene.world.history.arrivals.values()]
        assert database_digest(scene.world.own.connection) == replayed_digest(
            tmp_path / "replay", records, live=scene.world
        )


def test_of_two_restrictions_of_one_version_the_first_to_arrive_keeps_its_setting(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        field = create_burrow(first)
        made = first.acts_from()
        acts = len(first.world.outbox.appended)
        first.world.arrive(*made)
        second.world.arrive(*made)
        restrict(first.world.service, field, _ONLY)
        second.world.service.restrict_observation_field(
            COORDINATOR, field, _ADMITTED, 7, blank_answers=False, warning_confirmed=False
        )
        mine, theirs = first.acts_from(acts), second.acts_from()

        first.world.arrive(*mine, *theirs)
        second.world.arrive(*mine, *theirs)

        assert _setting_rows(first, field) == [(str(first.rule_in_force()), 2)]
        assert _readers(first, field) is _ONLY
        assert hold_one_file(first, second)


def test_an_open_batch_asks_a_restricted_field_no_more_and_asks_it_again_after_the_lift(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        # The batch asks another field too. One that asked the restricted field alone would have
        # nothing left to ask, and so be Complete.
        other = scene.create(draft("Pendiente"))
        scene.world.arrive(*scene.acts_from())
        batches = Scene(scene.world)
        batch = batches.annotation_batch(sequences=1, founded=(field, other))
        scene.world.arrive(*batches.written())
        asked = (
            "SELECT observation_field FROM annotation_batch_asked_fields WHERE annotation_batch = ?"
        )
        before = scene.world.rows(asked, str(batch.batch))

        restrict(scene.world.service, field)
        scene.world.arrive(*scene.acts_from())
        restricted = scene.world.rows(asked, str(batch.batch))
        scene.world.service.lift_field_restriction(COORDINATOR, field)
        scene.world.arrive(*scene.acts_from())
        lifted = scene.world.rows(asked, str(batch.batch))

        assert (len(before), len(restricted), len(lifted)) == (2, 1, 2)


def test_a_restriction_that_only_waits_changes_no_batch(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        batch = annotate(scene, field)
        scene.world.arrive(*scene.acts_from())

        restrict(scene.world.service, field)

        rows = scene.world.rows(
            "SELECT 1 FROM annotation_batch_asked_fields WHERE annotation_batch = ?",
            str(batch.batch),
        )
        assert len(rows) == 1


# The blanking of answers.


def test_a_blanking_from_a_coordinator_marks_the_answer_and_it_keeps_counting(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer = answer_the_field(scene, field)

        restrict(scene.world.service, field, blank=True)
        scene.world.arrive(*scene.acts_from())

        assert _blanked(scene, answer) == 1
        counted = scene.world.rows("SELECT counted FROM answer WHERE id = ?", str(answer))
        assert counted == [(1,)]


def test_a_blanking_from_an_expert_marks_nothing(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer = answer_the_field(scene, field)

        scene.world.arrive(_blanking(scene, answer, by=EXPERT))

        assert _blanked(scene, answer) == 0


def test_a_blanking_that_the_arrival_check_refuses_marks_nothing(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer = answer_the_field(scene, field)

        scene.world.arrive(_blanking(scene, answer, by=COORDINATOR), verdict=Verdict.NOT_COUNTED)

        assert _blanked(scene, answer) == 0


def test_a_blanking_that_names_no_answer_leaves_no_row(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer = answer_the_field(scene, field)
        nameless = _blanking(scene, answer, by=COORDINATOR).model_copy(
            update={"superseded_record": None}
        )

        scene.world.arrive(nameless)

        assert scene.world.rows("SELECT 1 FROM answer_blanking") == []
        assert _blanked(scene, answer) == 0


def test_a_blanking_that_waits_shows_on_its_authors_computer_and_a_refusal_at_arrival_takes_it_back(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer = answer_the_field(scene, field)
        forged = _blanking(scene, answer, by=EXPERT)

        scene.world.outbox.append(forged)
        while_waiting = _blanked(scene, answer)
        scene.world.arrive(forged)

        assert (while_waiting, _blanked(scene, answer)) == (1, 0)


def test_a_refusal_at_arrival_stays_when_the_waiting_copy_is_handed_again(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer = answer_the_field(scene, field)
        forged = _blanking(scene, answer, by=EXPERT)
        scene.world.outbox.append(forged)
        scene.world.arrive(forged)

        scene.world.outbox.append(forged)

        assert _blanked(scene, answer) == 0


def test_a_blanking_that_arrives_before_its_answer_marks_the_answer_once_it_arrives(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live") as scene:
        field = create_burrow(scene)
        batch = annotate(scene, field)
        answer = batch.answer(scene, values_of(scene, field)[0], at=scene.world.clock.now())
        named = ObservationId(uuid.UUID(str(answer.identifier)))
        blanking = _blanking(scene, named, by=COORDINATOR)

        scene.world.arrive(blanking)
        scene.world.arrive(answer)

        assert _blanked(scene, named) == 1


def test_the_rows_of_a_restriction_with_its_blanking_replay_to_the_same_file(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        answer_the_field(scene, field)
        restrict(scene.world.service, field, blank=True)
        scene.world.service.change_field_readers(COORDINATOR, field, _ADMITTED)
        scene.world.arrive(*scene.acts_from())

        arrived = [each.record for each in scene.world.history.arrivals.values()]
        replayed = replayed_digest(tmp_path / "replay", arrived, live=scene.world)

        assert replayed == database_digest(scene.world.own.connection)


def test_a_restriction_replays_to_the_same_file_when_the_draw_takes_every_sequence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The draw reads the arrival that made the sequence Final (D-1085), so one draw more in the
    # replay shows that a field was Final there before the agreeing answers arrived.
    monkeypatch.setattr("pacha.annotation.consensus.review_queue.draw", lambda *_: 0.0)
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        answer_the_field(scene, field)
        restrict(scene.world.service, field, blank=True)
        scene.world.service.change_field_readers(COORDINATOR, field, _ADMITTED)
        scene.world.arrive(*scene.acts_from())

        arrived = [each.record for each in scene.world.history.arrivals.values()]
        replayed = replayed_digest(tmp_path / "replay", arrived, live=scene.world)

        assert replayed == database_digest(scene.world.own.connection)


def test_the_agreeing_answers_of_a_restriction_count_from_the_arrival_of_their_record(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        answer_the_field(scene, field)
        scene.world.arrive(*scene.acts_from())
        landed = len(scene.acts_from())
        restrict(scene.world.service, field, blank=True)
        version, setting = (
            next(each for each in scene.acts_from()[landed:] if each.type == kind)
            for kind in (ObservationField.record_type, FieldConsensusSetting.record_type)
        )
        waiting = _asked(scene, field)

        scene.world.arrive(version)
        before = (_asked(scene, field), _states(scene, field))
        scene.world.arrive(setting)
        after = (_asked(scene, field), _states(scene, field))

    # One person answered: one agreeing answer is enough until the two that the act asks arrive.
    assert (waiting, before, after) == (None, (1, ["Final"]), (2, ["Open"]))


def test_a_restriction_that_does_not_count_leaves_the_vote_to_the_points(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        answer_the_field(scene, field)
        scene.world.arrive(*scene.acts_from())

        scene.world.arrive(_restricted_version(scene, field, author=EXPERT))

        assert (_asked(scene, field), _states(scene, field)) == (None, ["Open"])


def test_a_version_that_lost_to_an_earlier_one_changes_no_vote(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        scene.world.arrive(*scene.acts_from())
        # Both versions replace the field's first one, and the first to arrive counts (D-580).
        restricted = _restricted_version(scene, field, author=COORDINATOR)
        open_to_all = _restricted_version(
            scene, field, author=COORDINATOR, readers=FieldReaders.EVERY_MEMBER
        )

        scene.world.arrive(restricted, open_to_all)

        assert _asked(scene, field) == 1


def test_a_restriction_of_a_founding_field_moves_no_vote_while_it_waits(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        # No other field depends on «Qué hace», so the restriction needs none beside it.
        field = field_of(_FOUNDING, FieldRole.BEHAVIOUR)
        restrict(scene.world.service, field)

        waiting = _asked(scene, field)
        scene.world.arrive(*scene.acts_from())

        assert (waiting, _asked(scene, field)) == (None, 2)


def test_the_newest_version_of_the_rule_gives_the_agreeing_answers(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)
        scene.world.arrive(*scene.acts_from())
        newer = str(uuid.uuid4())
        with scene.world.own.transaction() as connection:
            rule = connection.execute("SELECT * FROM consensus_rule")
            columns = [each[0] for each in rule.description]
            row = dict(zip(columns, rule.fetchone(), strict=True))
            row |= {"id": newer, "arrived_at": "2099-01-01T00:00:00+00:00"}
            marks = ", ".join("?" * len(columns))
            connection.execute(
                f"INSERT INTO consensus_rule VALUES ({marks})",  # noqa: S608  # Only question marks.
                tuple(row.values()),
            )
            connection.execute(
                "INSERT INTO field_consensus_setting"
                " (id, agreeing_answers, consensus_rule, observation_field) VALUES (?, 3, ?, ?)",
                (str(uuid.uuid4()), newer, str(field)),
            )

        assert _asked(scene, field) == 3


def test_the_number_set_last_holds_after_a_version_that_kept_an_earlier_one(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path / "live", founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        answer_the_field(scene, field)
        scene.world.service.restrict_observation_field(
            COORDINATOR, field, _ONLY, 2, blank_answers=False, warning_confirmed=True
        )
        scene.world.service.update_consensus_rule(
            COORDINATOR,
            RuleVersionNumber(1),
            bare_parameters(
                restricted_field_agreements=(
                    RestrictedFieldAgreement(field=field, agreeing_answers=2),
                )
            ),
        )
        scene.world.service.lift_field_restriction(COORDINATOR, field)
        scene.world.arrive(*scene.acts_from())
        landed = len(scene.acts_from())
        scene.world.service.restrict_observation_field(
            COORDINATOR, field, _ONLY, 3, blank_answers=False, warning_confirmed=True
        )
        version, setting = scene.acts_from()[landed:]

        scene.world.arrive(version)
        before = (_asked(scene, field), _states(scene, field))
        scene.world.arrive(setting)
        after = (_asked(scene, field), _states(scene, field))

        # The earlier number holds on every computer, the author's too, until the setting that
        # replaces it arrives. The author's file then equals the one that the records give.
        assert (before, after) == ((2, ["Open"]), (3, ["Open"]))
        arrived = [each.record for each in scene.world.history.arrivals.values()]
        replayed = replayed_digest(tmp_path / "replay", arrived, live=scene.world)
        assert replayed == database_digest(scene.world.own.connection)


def test_the_number_of_a_restriction_that_lost_to_an_earlier_one_never_rules(
    tmp_path: Path,
) -> None:
    with two_computers(tmp_path, _FOUNDING) as (first, second):
        field = create_burrow(first)
        created = first.acts_from()
        first.world.arrive(*created)
        second.world.arrive(*created)
        restrict(first.world.service, field)
        second.world.service.restrict_observation_field(
            COORDINATOR, field, _ONLY, 3, blank_answers=False, warning_confirmed=True
        )

        # Both versions replace the field's first one, and the first to arrive counts (D-580).
        first.world.arrive(*first.acts_from()[len(created) :], *second.acts_from())

        assert _asked(first, field) == 2


def test_a_new_version_gives_no_number_to_a_field_whose_restriction_was_lifted(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)
        scene.world.service.lift_field_restriction(COORDINATOR, field)
        scene.world.service.update_consensus_rule(
            COORDINATOR, RuleVersionNumber(1), bare_parameters()
        )

        scene.world.arrive(*scene.acts_from())

        assert _setting_rows(scene, field) == []


def test_a_new_version_takes_over_the_number_of_a_restricted_field_that_it_leaves_out(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)
        scene.world.service.update_consensus_rule(
            COORDINATOR, RuleVersionNumber(1), bare_parameters()
        )

        scene.world.arrive(*scene.acts_from())

        assert (str(scene.rule_in_force()), 2) in _setting_rows(scene, field)


def test_a_restriction_that_waits_gives_no_number_to_a_version_from_another_computer(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        restrict(scene.world.service, field)
        scene.world.service.lift_field_restriction(COORDINATOR, field)
        scene.world.arrive(*scene.acts_from())
        with scene.world.outbox.held() as version:
            scene.world.service.update_consensus_rule(
                COORDINATOR, RuleVersionNumber(1), bare_parameters()
            )
        scene.world.service.restrict_observation_field(
            COORDINATOR, field, _ONLY, 3, blank_answers=False, warning_confirmed=False
        )

        scene.world.arrive(*version)  # pylint: disable=not-an-iterable  # held() yields a list.

        # The other computers hold no restriction now, so the version gives the field no number.
        # Only the row of her own waiting restriction stays here (D-370, D-1091).
        assert [number for _rule, number in _setting_rows(scene, field)] == [3]


def test_each_restricted_field_asks_its_own_number_of_agreeing_answers(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        burrow = create_burrow(scene)
        other = scene.create(draft("Otro campo", values=(value_row("Uno"),)))
        for field, agreeing in ((burrow, 2), (other, 3)):
            scene.world.service.restrict_observation_field(
                COORDINATOR, field, _ONLY, agreeing, blank_answers=False, warning_confirmed=False
            )

        scene.world.arrive(*scene.acts_from())

        assert (_asked(scene, burrow), _asked(scene, other)) == (2, 3)


def test_a_past_reading_keeps_the_restriction_that_ruled_at_its_instant(tmp_path: Path) -> None:
    with FieldScene.open(tmp_path, founding=_FOUNDING) as scene:
        field = create_burrow(scene)
        answer_the_field(scene, field)
        restricted = _restrict_to(scene, field, 1)
        scene.world.service.lift_field_restriction(COORDINATOR, field)
        scene.world.arrive(*scene.last_act())
        lifted = _arrival_of(scene, scene.last_act()[0])
        restricted_again = _restrict_to(scene, field, 3)
        ((row,),) = scene.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ?", str(field)
        )

        states = FieldStates(scene.world.own.connection)
        judged = [
            states.judged_before(FieldOfASequenceId(uuid.UUID(str(row))), instant)
            for instant in (restricted, lifted, restricted_again)
        ]

        # One annotator answered, which is enough only while the field asks one agreeing answer.
        assert [each.state.value for each in judged if each is not None] == [
            "Open",
            "Final",
            "Open",
        ]
        assert _states(scene, field) == ["Open"]


def _restrict_to(scene: FieldScene, field: ObservationFieldId, agreeing: int) -> ArrivalKey:
    """Restrict the field, let the act arrive, and give the arrival of the field's version."""
    scene.world.service.restrict_observation_field(
        COORDINATOR, field, _ONLY, agreeing, blank_answers=False, warning_confirmed=True
    )
    scene.world.arrive(*scene.last_act())
    return _arrival_of(scene, scene.last_act()[0])


def _arrival_of(scene: FieldScene, record: Record) -> ArrivalKey:
    (found,) = (key for key in scene.world.history.arrivals if key.record == record.identifier)
    return found


def _asked(scene: FieldScene, field: ObservationFieldId) -> int | None:
    return agreeing_answers_asked(scene.world.own.connection, field)


def _states(scene: FieldScene, field: ObservationFieldId) -> list[str]:
    return [
        str(state)
        for (state,) in scene.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE field = ?", str(field)
        )
    ]


def _restricted_version(
    scene: FieldScene,
    field: ObservationFieldId,
    *,
    author: PersonId,
    readers: FieldReaders = _ONLY,
) -> Record:
    return scene.later_version(
        field,
        at=scene.world.clock.now(),
        becoming=lambda each: ObservationField.change_readers(
            each, readers, made_at=scene.world.clock.now()
        ),
        author=author,
    )
