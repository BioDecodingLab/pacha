"""How a removal of sequences starts the runs over them again (MD13, UC-14 V3.2, V8.2).

A regrouping removes sequences and names new ones. Each test arranges its records and its runs
in its own folder, over the real SQLite file of Models and datasets and a fake worker.
"""

import dataclasses
import json
import uuid
from collections import defaultdict
from pathlib import Path

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.desktop_shell.work import ShellTaskProgress
from pacha.models.errors import InferenceRunNotCancellable
from pacha.models.run_bodies import InferenceRunBody, ModelUseBody
from pacha.models.worker_messages import Ended, JobKind, JobOutcome
from pacha.shared_kernel.dtos import RecomputeSettings
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    ModelUseRole,
    StopReason,
    TaskState,
)
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    DeploymentId,
    InferenceRunId,
    ModelId,
    PersonId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.records import Record
from tests.support.classification import (
    DETECTOR,
    KEY,
    OTHER_KEY,
    ImportedCard,
    ModelsWorld,
    add_current_detector,
    card_records,
)
from tests.support.file_lock import locked
from tests.support.inference import (
    EMPTY_SCOPE,
    current_detector,
    interrupt,
    request_over,
    request_over_batches,
)
from tests.support.models import EXPERT, OBSERVATION_TYPE, PRACTITIONER, SPECIES
from tests.support.models import ModelsWorld as VersionsWorld


def _refuse(*_: object) -> None:
    """Fail as a write to a full disk."""
    message = "database or disk is full"
    raise sqlcipher.OperationalError(message)


def _regroup(
    world: ModelsWorld | VersionsWorld,
    card: ImportedCard,
    *sequences: SequenceId,
    key: ComputerKeyId = KEY,
) -> tuple[SequenceId, list[Record]]:
    """Make the records of a regrouping that moves the media of some sequences to one new one."""
    new = SequenceId(uuid.uuid4())
    records = [world.record("Sequence", {"id": str(new)}, key=key)]
    records.extend(
        world.record("CardMedium", {**record.body, "sequence": str(new)}, key=key)
        for record in card.records
        if record.type == "CardMedium" and str(record.body["sequence"]) in map(str, sequences)
    )
    records.extend(
        world.record("SequenceRemoval", {"id": str(sequence)}, key=key) for sequence in sequences
    )
    return new, records


def _run_records(world: ModelsWorld | VersionsWorld) -> list[Record]:
    """Give the InferenceRun records that this computer made, in order."""
    made = (
        world.made("InferenceRun") if isinstance(world, ModelsWorld) else world.outbox.waiting.made
    )
    return [record for record in made if record.type == "InferenceRun"]


def _runs(world: ModelsWorld | VersionsWorld) -> dict[uuid.UUID, InferenceRunBody]:
    """Give the latest version of each run, in the order they started."""
    bodies = [
        InferenceRunBody.model_validate_json(json.dumps(record.body))
        for record in _run_records(world)
    ]
    return {body.id: body for body in bodies}


def _authors(world: ModelsWorld | VersionsWorld) -> dict[uuid.UUID, set[PersonId]]:
    """Give the authors of the records of each run."""
    authors: defaultdict[uuid.UUID, set[PersonId]] = defaultdict(set)
    for record in _run_records(world):
        authors[uuid.UUID(str(record.body["id"]))].add(record.author)
    return dict(authors)


def _task_state(world: ModelsWorld, run: uuid.UUID) -> TaskState:
    ((task,),) = world.own.connection.execute(
        "SELECT task FROM run_task WHERE run = ?", (str(run),)
    ).fetchall()
    (state,) = [shown.state for shown in world.tasks() if str(shown.task) == task]
    return state


def _taken(world: ModelsWorld, sequence: SequenceId) -> bool:
    """Tell whether the module's file marks a sequence as owed no more run."""
    ((taken,),) = world.own.connection.execute(
        "SELECT taken FROM classification_owed WHERE sequence = ?", (str(sequence),)
    ).fetchall()
    return bool(taken)


def _ended_for(body: InferenceRunBody, reason: StopReason) -> bool:
    return (body.state, body.stop_reason) == (InferenceRunState.FAILED, reason)


def test_a_run_that_works_over_a_regrouped_sequence_starts_again(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2, 2])
        world.classifications.start_owed()
        kept, gone = card.sequences
        new, records = _regroup(world, card, gone)

        world.outbox.append(*records)
        other = world.import_here([2])
        world.classifications.start_owed()
        world.classifications.start_owed()

        old, again, third = _runs(world).values()
        assert _taken(world, new)
        assert _ended_for(old, StopReason.CONTINUED_BY_NEW_RUN)
        assert world.fake_worker.stopped == [old.id]
        assert set(again.sent_sequences) == {kept, new}
        assert third.sent_sequences == tuple(other.sequences)
        own_of_each_run = {"id", "state", "started_at", "ended_at", "stop_reason", "sent_sequences"}
        assert again.model_dump(exclude=own_of_each_run) == old.model_dump(exclude=own_of_each_run)
        authors = _authors(world)
        assert authors[old.id] == authors[again.id] == {world.author}


def test_a_run_that_waits_starts_again_and_the_one_that_works_goes_on(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        world.import_here([2])
        world.classifications.start_owed()
        second = world.import_here([2])
        world.classifications.start_owed()
        new, records = _regroup(world, second, second.sequences[0])

        world.outbox.append(*records)
        world.classifications.start_owed()

        working, waiting, again = _runs(world).values()
        assert working.state is not InferenceRunState.FAILED
        assert _ended_for(waiting, StopReason.CONTINUED_BY_NEW_RUN)
        assert again.sent_sequences == (new,)
        assert not world.fake_worker.stopped
        assert _task_state(world, waiting.id) is TaskState.CANCELLED
        authors = _authors(world)
        assert authors[waiting.id] == authors[again.id] == {world.author}


@pytest.mark.parametrize("where", ["in the list", "by the act"])
def test_a_run_that_the_person_cancelled_is_not_started_again(tmp_path: Path, where: str) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2, 2])
        world.classifications.start_owed()
        if where == "in the list":
            with world.shell.own.transaction() as connection:
                connection.execute("UPDATE background_task SET state = 'Cancelled'")
        else:
            (body,) = _runs(world).values()
            world.classifications.cancel(body.id, world.author)
        new, records = _regroup(world, card, card.sequences[0])

        world.outbox.append(*records)
        world.classifications.start_owed()

        cancelled, own = _runs(world).values()
        assert cancelled.stop_reason is not StopReason.CONTINUED_BY_NEW_RUN
        assert own.sent_sequences == (new,)


def test_a_run_whose_sequences_all_left_ends_and_no_run_takes_its_place(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2])
        world.classifications.start_owed()

        world.outbox.append(world.record("SequenceRemoval", {"id": str(card.sequences[0])}))
        started = world.classifications.start_owed()

        (old,) = _runs(world).values()
        assert _ended_for(old, StopReason.MEDIA_MISSING_OR_CHANGED)
        assert _authors(world)[old.id] == {world.author}
        assert not started


def test_a_restart_that_a_full_disk_refuses_leaves_the_run_at_work_and_comes_at_a_later_look(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2, 2])
        world.classifications.start_owed()
        kept, gone = card.sequences
        new, records = _regroup(world, card, gone)
        world.outbox.append(*records)
        keep = world.outbox.append

        def refuse_a_new_run(*act: Record) -> None:
            if any(record.superseded_record is None for record in act):
                _refuse()
            keep(*act)

        with monkeypatch.context() as disk:
            disk.setattr(world.outbox, "append", refuse_a_new_run)
            with pytest.raises(sqlcipher.OperationalError):
                world.classifications.start_owed()
        assert [run.state for run in _runs(world).values()] == [InferenceRunState.RUNNING]
        assert not world.fake_worker.stopped

        world.classifications.start_owed()

        old, again = _runs(world).values()
        assert _ended_for(old, StopReason.CONTINUED_BY_NEW_RUN)
        assert set(again.sent_sequences) == {kept, new}


def test_a_restart_whose_row_the_file_refuses_is_the_one_run_over_the_new_sequence(
    tmp_path: Path,
) -> None:
    # The new sequence still reads as owed, and no row says that a run already takes it (D-833).
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2])
        world.classifications.start_owed()
        new, records = _regroup(world, card, card.sequences[0])
        world.outbox.append(*records)

        with locked(world.own), pytest.raises(sqlcipher.OperationalError):
            world.classifications.start_owed()
        world.classifications.start_owed()

        old, again = _runs(world).values()
        assert _ended_for(old, StopReason.CONTINUED_BY_NEW_RUN)
        assert again.sent_sequences == (new,)
        assert _taken(world, new)
        # The file still shows the old run Running, so the report offers its cancel (D-835).
        with pytest.raises(InferenceRunNotCancellable):
            world.classifications.cancel(old.id, world.author)


def test_two_runs_that_a_regrouping_joins_start_one_again_while_the_file_refuses_its_row(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        cards = []
        for _ in range(2):
            cards.append(world.import_here([1]))
            world.classifications.start_owed()
        both = dataclasses.replace(cards[0], records=cards[0].records + cards[1].records)
        new, records = _regroup(world, both, cards[0].sequences[0], cards[1].sequences[0])
        world.outbox.append(*records)

        with locked(world.own), pytest.raises(sqlcipher.OperationalError):
            world.classifications.start_owed()

        assert len([run for run in _runs(world).values() if new in run.sent_sequences]) == 1


def test_a_run_of_a_replaced_detector_starts_again_beside_a_run_of_the_one_in_use(
    tmp_path: Path,
) -> None:
    # The models in use run on the regrouped sequences, and so does the run in progress (UC-14
    # V3.2, V8.2).
    with VersionsWorld.open(tmp_path) as world:
        replaced = current_detector(world)
        species, comparison = (world.classifier(replaced, name) for name in ("Andes", "Global"))
        world.choose_current(species, job=SPECIES, comparison=comparison)
        card = world.import_card([2])
        world.service.start_inference_run(PRACTITIONER, request_over(card))
        in_use = world.detector("Other detector", size="MDV6-yolov9-c")
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE job_setting SET current_model = ? WHERE job = ?",
                (str(in_use), str(OBSERVATION_TYPE)),
            )
        new, records = _regroup(world, card, card.sequences[0])

        world.outbox.append(*records)
        world.runs.start_owed()
        # One look starts both runs, and a later one adds none.
        world.runs.start_owed()

        again, own = [run for run in _runs(world).values() if new in run.sent_sequences]
        # Nobody chose the replaced detector for the new run, yet it runs in place of the current
        # one, so the record gives it the role of a named model (CH11).
        assert {use.model: use.role for use in again.model_uses} == {
            replaced: ModelUseRole.NAMED,
            species: ModelUseRole.CURRENT,
            comparison: ModelUseRole.COMPARISON,
        }
        # The run of the detector in use has the classifiers too, which name its animals.
        assert {use.model: use.role for use in own.model_uses} == {
            in_use: ModelUseRole.CURRENT,
            species: ModelUseRole.CURRENT,
            comparison: ModelUseRole.COMPARISON,
        }


def test_a_regrouped_run_whose_detector_lost_its_files_starts_again_once_they_are_back(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2, 2])
        world.classifications.start_owed()
        kept, gone = card.sequences
        new, records = _regroup(world, card, gone)
        weights = world.files.weights.pop(DETECTOR)
        world.outbox.append(*records)
        assert not world.classifications.start_owed()
        assert [run.state for run in _runs(world).values()] == [InferenceRunState.RUNNING]

        world.files.weights[DETECTOR] = weights
        world.classifications.start_owed()

        old, again = _runs(world).values()
        assert _ended_for(old, StopReason.CONTINUED_BY_NEW_RUN)
        assert set(again.sent_sequences) == {kept, new}


def test_a_cancelled_run_whose_task_the_list_refuses_to_end_is_not_started_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2, 2])
        (run,) = world.classifications.start_owed()
        monkeypatch.setattr(ShellTaskProgress, "stopped", _refuse)
        world.classifications.cancel(run, world.author)
        new, records = _regroup(world, card, card.sequences[0])

        world.outbox.append(*records)
        world.classifications.start_owed()

        cancelled, own = _runs(world).values()
        assert _ended_for(cancelled, StopReason.CANCELLED)
        assert own.sent_sequences == (new,)


def _restarted_as_the_person_asked(world: VersionsWorld, card: ImportedCard) -> SequenceId:
    """Regroup the first sequence of the card and check that its run starts again unchanged."""
    new, records = _regroup(world, card, card.sequences[0])
    world.outbox.append(*records)
    started = world.runs.start_owed()

    (old,) = [run for run in _runs(world).values() if card.sequences[0] in run.sent_sequences]
    (again,) = [
        run
        for run in _runs(world).values()
        if new in run.sent_sequences and run.started_by == old.started_by
    ]
    own_of_each_run = {"id", "state", "started_at", "ended_at", "stop_reason", "sent_sequences"}
    assert _ended_for(old, StopReason.CONTINUED_BY_NEW_RUN)
    assert again.model_dump(exclude=own_of_each_run) == old.model_dump(exclude=own_of_each_run)
    assert again.id in started
    authors = _authors(world)
    assert authors[again.id] == authors[old.id]
    assert len(authors[old.id]) == 1
    return new


def _usual_runs_over(world: VersionsWorld, sequence: SequenceId) -> list[InferenceRunBody]:
    current = next(iter(_runs(world).values())).model_uses[0].model
    return [
        run
        for run in _runs(world).values()
        if sequence in run.sent_sequences
        and run.uses_usual_settings
        and run.model_uses[0].model == current
    ]


@pytest.mark.parametrize("scope_kind", ["batches", "survey", "deployments"])
def test_a_run_that_a_person_started_over_a_scope_starts_again_over_that_scope(
    tmp_path: Path, scope_kind: str
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        current_detector(world)
        card = world.import_card([2, 2])
        survey, deployment = SurveyId(uuid.uuid4()), DeploymentId(uuid.uuid4())
        world.scopes.surveys[survey] = (deployment,)
        world.scopes.deployments[deployment] = (card.card,)
        if scope_kind == "batches":
            request = request_over_batches(world, card)
        else:
            chosen = (
                {"survey": survey}
                if scope_kind == "survey"
                else {"deployments": frozenset({deployment})}
            )
            request = request_over(card).model_copy(
                update={"scope": EMPTY_SCOPE.model_copy(update=chosen)}
            )
        world.service.start_inference_run(PRACTITIONER, request)

        new = _restarted_as_the_person_asked(world, card)

        assert len(_usual_runs_over(world, new)) == 1


def test_a_recompute_over_a_regrouped_sequence_starts_again_with_its_settings(
    tmp_path: Path,
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        detector = current_detector(world)
        card = world.import_card([2])
        settings = RecomputeSettings(detection_threshold=0.01, brighter_copy=True)
        world.service.recompute_proposals(EXPERT, card.sequences[0], settings)

        new = _restarted_as_the_person_asked(world, card)

        recompute = world.worker.submitted[-1]
        assert (recompute.kind, recompute.settings.lowest_score) == (JobKind.RECOMPUTE, 0.01)
        assert recompute.settings.brighter_copy
        # The new sequence still gets the usual proposals of the current detector.
        (later,) = [run for run in _runs(world).values() if run.uses_usual_settings]
        assert (new in later.sent_sequences, later.model_uses[0].model) == (True, detector)


def test_a_recompute_starts_again_over_what_the_restarted_run_also_covers(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        current_detector(world)
        card = world.import_card([2])
        world.service.start_inference_run(PRACTITIONER, request_over(card))
        settings = RecomputeSettings(detection_threshold=0.5, brighter_copy=False)
        world.service.recompute_proposals(EXPERT, card.sequences[0], settings)
        new, records = _regroup(world, card, card.sequences[0])

        world.outbox.append(*records)
        world.runs.start_owed()

        over_new = [run for run in _runs(world).values() if new in run.sent_sequences]
        assert sorted(run.uses_usual_settings for run in over_new) == [False, True]


@pytest.mark.parametrize("has_current", [True, False], ids=["with a current", "without one"])
def test_a_run_of_another_model_leaves_the_new_sequence_to_the_current_detector(
    tmp_path: Path,
    has_current: bool,  # noqa: FBT001  # A case of the parametrization.
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        current = {current_detector(world)} if has_current else set()
        other = world.detector("Other detector", size="MDV6-yolov9-c")
        card = world.import_card([2])
        request = request_over(card).model_copy(update={"named_model": other})
        world.service.start_inference_run(PRACTITIONER, request)

        new = _restarted_as_the_person_asked(world, card)

        over_new = [run for run in _runs(world).values() if new in run.sent_sequences]
        assert {run.model_uses[0].model for run in over_new} == {other} | current


def test_a_regrouping_of_another_computer_starts_the_run_here_again(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2])
        world.classifications.start_owed()
        new, records = _regroup(world, card, card.sequences[0], key=OTHER_KEY)

        world.land(records, minute=2)
        world.classifications.start_owed()

        old, again = _runs(world).values()
        assert _ended_for(old, StopReason.CONTINUED_BY_NEW_RUN)
        assert world.fake_worker.stopped == [old.id]
        assert again.sent_sequences == (new,)


def test_two_runs_that_a_regrouping_joins_into_one_sequence_start_only_one_again(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        first = world.import_here([2])
        world.classifications.start_owed()
        second = world.import_here([1])
        world.classifications.start_owed()
        both = dataclasses.replace(first, records=first.records + second.records)
        new, records = _regroup(world, both, *first.sequences, *second.sequences)

        world.outbox.append(*records)
        started = world.classifications.start_owed()

        working, waiting, again = _runs(world).values()
        assert _ended_for(working, StopReason.CONTINUED_BY_NEW_RUN)
        assert _ended_for(waiting, StopReason.CONTINUED_BY_NEW_RUN)
        assert started == [again.id]
        assert again.sent_sequences == (new,)


def test_a_run_that_starts_again_twice_keeps_the_sequences_it_kept(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2, 2])
        world.classifications.start_owed()
        kept, gone = card.sequences
        new, records = _regroup(world, card, gone)
        world.outbox.append(*records)
        world.classifications.start_owed()
        newer, later_records = _regroup(world, dataclasses.replace(card, records=records), new)

        world.outbox.append(*later_records)
        world.classifications.start_owed()

        *_, last = _runs(world).values()
        assert set(last.sent_sequences) == {kept, newer}


def _order_another_run(world: VersionsWorld, card: ImportedCard, other_run: str) -> None:
    """Order a run beside the one over the card, which gives its sequences no usual result."""
    request = request_over(card)
    (first,) = (InferenceRunId(run) for run in _runs(world))
    if other_run == "a recompute":
        settings = RecomputeSettings(detection_threshold=0.5, brighter_copy=False)
        world.service.recompute_proposals(EXPERT, card.sequences[0], settings)
        return
    if other_run == "of another detector":
        other = world.detector("Other detector", size="MDV6-yolov9-c")
        request = request.model_copy(update={"named_model": other})
    if other_run == "cancelled":
        world.runs.cancel(first, PRACTITIONER)
    if other_run == "finished having read nothing":
        world.runs.receive(Ended(subject=str(first), outcome=JobOutcome.FINISHED, reason=None))
        world.runs.deliver()
    if other_run == "interrupted":
        world.restart()
        interrupt(world, first)
    world.service.start_inference_run(PRACTITIONER, request)


@pytest.mark.parametrize(
    "other_run",
    [
        "cancelled",
        "a recompute",
        "of another detector",
        "finished having read nothing",
        "interrupted",
    ],
)
def test_a_run_that_starts_again_keeps_what_another_run_gives_no_usual_proposals(
    tmp_path: Path, other_run: str
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        current = current_detector(world)
        card = world.import_card([2, 2])
        kept, gone = card.sequences
        world.service.start_inference_run(PRACTITIONER, request_over(card))
        _order_another_run(world, card, other_run)
        new, records = _regroup(world, card, gone)

        world.outbox.append(*records)
        world.runs.start_owed()

        (again,) = [
            run
            for run in _runs(world).values()
            if new in run.sent_sequences
            and run.uses_usual_settings
            and run.model_uses[0].model == current
        ]
        assert set(again.sent_sequences) == {kept, new}


def test_a_run_of_the_comparison_detector_starts_again_over_both_sequences(
    tmp_path: Path,
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        current = world.detector()
        comparison = world.detector("Other detector", size="MDV6-yolov9-c")
        world.choose_current(current, comparison=comparison)
        card = world.import_card([2, 2])
        kept, gone = card.sequences
        world.service.start_inference_run(PRACTITIONER, request_over(card))
        named = request_over(card).model_copy(update={"named_model": comparison})
        world.service.start_inference_run(PRACTITIONER, named)
        new, records = _regroup(world, card, gone)

        world.outbox.append(*records)
        world.runs.start_owed()

        _, _, current_again, comparison_again = _runs(world).values()
        # The restarted run of the current detector lists the new sequence and records the
        # comparison detector as used, and it gives that detector no result (UR4).
        assert comparison in {use.model for use in current_again.model_uses}
        assert set(comparison_again.sent_sequences) == {kept, new}


def _run_elsewhere(
    world: ModelsWorld,
    sequence: SequenceId,
    state: InferenceRunState,
    *,
    covered: bool,
    usual: bool = True,
) -> Record:
    """Make another computer's record of a run of the current detector over one sequence.

    The run also uses a species model, whose identifier is lower than the detector's.
    """
    detector, species = (
        ModelUseBody(
            model=model,
            role=ModelUseRole.CURRENT,
            untested_when_run=False,
            detection_threshold=None,
        )
        for model in (DETECTOR, ModelId(uuid.UUID(int=1)))
    )
    body = InferenceRunBody(
        id=InferenceRunId(uuid.uuid4()),
        state=state,
        started_at=world.shell.clock.now(),
        ended_at=None,
        stop_reason=None,
        media_not_read=0,
        cards=(),
        sent_sequences=(sequence,),
        covered_sequences=(sequence,) if covered else (),
        started_by=None,
        model_uses=(detector, species),
        uses_usual_settings=usual,
    )
    return world.record("InferenceRun", body.model_dump(mode="json"), key=OTHER_KEY)


@pytest.mark.parametrize(
    ("state", "covered", "usual", "sends_the_new"),
    [
        pytest.param(InferenceRunState.INTERRUPTED, False, True, False, id="interrupted"),
        pytest.param(InferenceRunState.FAILED, False, True, True, id="failed"),
        pytest.param(InferenceRunState.FINISHED, False, True, True, id="finished, nothing read"),
        pytest.param(InferenceRunState.FINISHED, True, True, False, id="finished"),
        pytest.param(InferenceRunState.RUNNING, False, False, True, id="a recompute"),
    ],
)
def test_a_run_that_starts_again_sends_a_new_sequence_that_no_other_run_serves(
    tmp_path: Path,
    state: InferenceRunState,
    covered: bool,  # noqa: FBT001  # A case of the parametrization.
    usual: bool,  # noqa: FBT001  # A case of the parametrization.
    sends_the_new: bool,  # noqa: FBT001  # A case of the parametrization.
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2, 2])
        world.classifications.start_owed()
        kept, gone = card.sequences
        new, records = _regroup(world, card, gone)
        world.outbox.append(*records)
        world.land([_run_elsewhere(world, new, state, covered=covered, usual=usual)], minute=2)

        world.classifications.start_owed()

        _, again = _runs(world).values()
        assert set(again.sent_sequences) == ({kept, new} if sends_the_new else {kept})


def test_a_run_that_starts_again_leaves_out_a_sequence_that_has_its_usual_result(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2, 2])
        world.classifications.start_owed()
        covered, gone = card.sequences
        new, records = _regroup(world, card, gone)
        finished = _run_elsewhere(world, covered, InferenceRunState.FINISHED, covered=True)
        world.land([finished], minute=2)
        world.outbox.append(*records)

        world.classifications.start_owed()

        _, again = _runs(world).values()
        assert again.sent_sequences == (new,)


def test_a_run_that_starts_again_leaves_out_a_withdrawn_sequence(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        card = world.import_here([2, 2])
        world.classifications.start_owed()
        withdrawn, gone = card.sequences
        new, records = _regroup(world, card, gone)

        world.outbox.append(
            world.record("Sequence", {"id": str(withdrawn), "withdrawn": 1}), *records
        )
        world.classifications.start_owed()

        _, again = _runs(world).values()
        assert again.sent_sequences == (new,)


def test_each_card_of_an_imported_archive_gets_a_run_of_its_own(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        cards = [card_records(world, [2]), card_records(world, [2])]

        world.outbox.append(*(record for card in cards for record in card.records))
        world.classifications.start_owed()

        assert sorted(body.cards for body in _runs(world).values()) == sorted(
            (card.card,) for card in cards
        )
