"""The reads of a plan and a report on inference runs over the other modules' files (D-1038)."""

import datetime as dt
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.local_api.media_views import media_view
from pacha.local_api.run_plan_views import RunPlanViews
from pacha.local_api.run_report_views import RunReportViews
from pacha.local_api.run_scopes import ViewRunScopes
from pacha.models import tables as models_tables
from pacha.models.run_estimates import LineStanding
from pacha.models.run_ports import PlanSettings, ScopedSequences, ScopeMedium, ShellRun
from pacha.shared_kernel.dtos import InferenceScope, TrackProposalView
from pacha.shared_kernel.enumerations import (
    FileState,
    Hardware,
    LeftOutReason,
    Role,
    RoleGrantState,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SurveyId,
    TaskId,
    TrackId,
)
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import (
    CardView,
    OrganisationView,
    PeopleView,
    StorageAccountView,
    TaskView,
)
from pacha.synchronisation.domain import folders_of
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles

_HERE: Final = ComputerKeyId("this computer's key")
_ELSEWHERE: Final = ComputerKeyId("another computer's key")


def _id(number: int) -> uuid.UUID:
    return uuid.UUID(int=number)


@dataclass(frozen=True)
class _Files:
    """The module files of one test, with Models' file open and the views over them."""

    arranged: ModuleFiles
    own: OwnFile

    @property
    def folder(self) -> Path:
        return self.arranged.folder

    def plan_views(self) -> RunPlanViews:
        arranged = self.arranged
        people = PeopleView(arranged.owner_file(Module.SYNCHRONISATION), FakeClock())
        return RunPlanViews(
            own=self.own,
            organisation=OrganisationView(arranged.owner_file(Module.SYNCHRONISATION)),
            media=media_view(arranged.folder),
            tasks=TaskView(arranged.owner_file(Module.DESKTOP_SHELL)),
            accounts=StorageAccountView(
                arranged.owner_file(Module.SYNCHRONISATION), people, folders_of
            ),
            time_for_plan=lambda _person, _detector: None,
        )

    def report_views(self, line: "_Line | None" = None) -> RunReportViews:
        return RunReportViews(
            folder=self.folder,
            own=self.own,
            line=_Line() if line is None else line,
            people=PeopleView(self.arranged.owner_file(Module.SYNCHRONISATION), FakeClock()),
            key=_HERE,
            clock=FakeClock(),
        )


@dataclass(frozen=True)
class _Line:
    """The line of runs, with the standings and the finished sequences that a test gives it."""

    stands: tuple[LineStanding, ...] = ()
    done: int = 0

    def standings(self) -> list[LineStanding]:
        return list(self.stands)

    def sequences_done(self, run: InferenceRunId) -> int:
        del run  # A test asks the line of one run at a time.
        return self.done


@pytest.fixture(name="files")
def _files(tmp_path: Path) -> Iterator[_Files]:
    arranged = ModuleFiles(tmp_path)
    for module in Module:
        arranged.create(module)
    with models_tables.open_own_file(tmp_path) as own:
        yield _Files(arranged, own)


def test_a_scope_lists_a_complete_batch_and_then_the_cards_deployments_and_survey_once(
    files: _Files,
) -> None:
    batched, carded, deployed, surveyed = (SequenceId(_id(n)) for n in (1, 2, 3, 4))
    batch, card = BatchId(_id(5)), CardId(_id(6))
    deployment, in_survey, survey = DeploymentId(_id(7)), DeploymentId(_id(8)), SurveyId(_id(9))
    # A complete batch keeps its memberships with held = 0, so it holds no sequence any more.
    files.arranged.arrange(
        Module.ANNOTATION,
        "batch_membership",
        {"batch": batch, "sequence": batched, "held": 0},
    )
    files.arranged.arrange(
        Module.MEDIA,
        "card_medium",
        {"sequence": carded, "card": card, "deployment": deployment},
        {"sequence": deployed, "card": CardId(_id(10)), "deployment": deployment},
        {"sequence": surveyed, "card": CardId(_id(11)), "deployment": in_survey},
    )
    files.arranged.arrange(Module.FIELD_REGISTER, "deployment", {"id": in_survey})
    files.arranged.arrange(
        Module.FIELD_REGISTER, "survey_deployments", {"survey": survey, "deployment": in_survey}
    )
    scope = InferenceScope(
        cards=frozenset({card}),
        deployments=frozenset({deployment}),
        survey=survey,
        batches=frozenset({batch}),
    )

    parts = ViewRunScopes.in_folder(files.folder).sequences_in(scope)

    assert parts == [
        ScopedSequences(batch, (batched,)),
        ScopedSequences(None, (carded, deployed, surveyed)),
    ]


def test_a_scope_of_batches_alone_has_one_part_for_each_batch_in_the_order_of_their_ids(
    files: _Files,
) -> None:
    # A set has no order of its own, and these identifiers iterate in no sorted order.
    batches = [BatchId(uuid.uuid5(uuid.NAMESPACE_DNS, str(number))) for number in range(8)]
    for number, batch in enumerate(batches):
        files.arranged.arrange(
            Module.ANNOTATION,
            "batch_membership",
            {"batch": batch, "sequence": _id(20 + number), "held": 1},
        )
    scope = InferenceScope(
        cards=frozenset(), deployments=frozenset(), survey=None, batches=frozenset(batches)
    )

    parts = ViewRunScopes.in_folder(files.folder).sequences_in(scope)

    assert [part.batch for part in parts] == sorted(batches, key=str)


_LEFT_OUT_AS: Final = {
    FileState.AVAILABLE: None,
    FileState.UNVERIFIED: LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE,
    FileState.UNREADABLE: LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE,
    FileState.LOST: LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE,
    FileState.IN_THE_RECYCLE_BIN: LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED,
    FileState.ERASED: LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED,
    FileState.RETAINED: LeftOutReason.EVERY_MEDIUM_IN_PAPELERA_OR_ERASED,
}


def test_the_plan_lists_each_medium_that_no_run_reads_as_left_out_and_gives_sizes_in_megabytes(
    files: _Files,
) -> None:
    sequence = SequenceId(_id(1))
    media = [MediaId(_id(number)) for number in range(2, 2 + len(_LEFT_OUT_AS))]
    for medium, state in zip(media, _LEFT_OUT_AS, strict=True):
        files.arranged.arrange(
            Module.MEDIA, "media", {"id": medium, "size_bytes": 2_500_000, "file_state": state}
        )
        files.arranged.arrange(Module.MEDIA, "card_medium", {"id": medium, "sequence": sequence})
    # A medium of another sequence, which the scope does not name.
    outside = MediaId(_id(20))
    files.arranged.arrange(
        Module.MEDIA, "media", {"id": outside, "size_bytes": 1, "file_state": FileState.AVAILABLE}
    )
    files.arranged.arrange(Module.MEDIA, "card_medium", {"id": outside, "sequence": _id(21)})

    found = files.plan_views().media_of([sequence])

    assert sorted(found, key=lambda medium: str(medium.medium)) == [
        ScopeMedium(medium, sequence, 2.5, reason)
        for medium, reason in zip(media, _LEFT_OUT_AS.values(), strict=True)
    ]


def test_the_plan_lists_a_clip_with_the_length_that_media_keeps(files: _Files) -> None:
    sequence = SequenceId(_id(1))
    clip = MediaId(_id(2))
    files.arranged.arrange(
        Module.MEDIA,
        "media",
        {"id": clip, "size_bytes": 40_000_000, "file_state": FileState.AVAILABLE},
    )
    files.arranged.arrange(
        Module.MEDIA,
        "card_medium",
        {"id": clip, "sequence": sequence, "duration": 15_000_000},
    )

    found = files.plan_views().media_of([sequence])

    assert found == [ScopeMedium(clip, sequence, 40.0, length=dt.timedelta(seconds=15))]


def test_the_estimate_scales_the_measured_speed_of_the_detector_to_the_media(
    files: _Files,
) -> None:
    detector, person = ModelId(_id(1)), PersonId(_id(2))
    files.arranged.arrange(
        Module.MODELS, "model_speed", {"model": detector, "minutes_per_1000_media": 32.0}
    )

    estimate = files.plan_views().estimated_time(person, detector, 500)

    assert estimate == dt.timedelta(minutes=16)


@pytest.mark.parametrize(
    ("roles", "restricted"),
    [
        pytest.param((Role.ML_PRACTITIONER,), False, id="a practitioner"),
        pytest.param((Role.ML_PRACTITIONER, Role.EXPERT), True, id="who is also an expert"),
        pytest.param((Role.COORDINATOR,), True, id="a coordinator"),
    ],
)
def test_a_person_whose_roles_open_a_restricted_folder_gets_no_job_kit(
    files: _Files, roles: tuple[Role, ...], *, restricted: bool
) -> None:
    person = PersonId(_id(1))
    for role in roles:
        files.arranged.arrange(
            Module.SYNCHRONISATION,
            "role_grant",
            {
                "person": person,
                "role": role,
                "validity": Interval(FakeClock().now() - dt.timedelta(days=1), None),
                "state": RoleGrantState.GRANTED,
            },
        )

    assert files.plan_views().opens_restricted_folder(person) is restricted


_WAITING_ROWS: Final = [
    # The run at work may have started after the runs that wait, when a person retried one.
    ("the run at work", "Running", "LongRun", 5),
    ("a quick request", "Queued", "QuickRequest", 9),
    ("an earlier run", "Queued", "LongRun", 1),
    ("the last waiting run", "Queued", "LongRun", 2),
]


@pytest.mark.parametrize(
    ("rows", "changes", "behind"),
    [
        pytest.param(_WAITING_ROWS, {}, "the last waiting run", id="behind the last waiting run"),
        pytest.param(_WAITING_ROWS[:2], {}, "the run at work", id="behind the run at work"),
        pytest.param(
            [("a run that stops", "Stopping", "LongRun", 0)],
            {},
            "a run that stops",
            id="behind a run that stops",
        ),
        pytest.param(
            _WAITING_ROWS,
            {"the last waiting run": "Cancelled"},
            "an earlier run",
            id="not behind a cancelled run",
        ),
        pytest.param(
            [
                ("the run at work", "Running", "LongRun", 5),
                ("a retried run", "Failed", "LongRun", 1),
            ],
            {"a retried run": "Queued"},
            "a retried run",
            id="behind a retried run",
        ),
    ],
)
def test_a_new_run_waits_behind_the_last_long_run_of_the_queue(
    files: _Files, rows: list[tuple[str, str, str, int]], changes: dict[str, str], behind: str
) -> None:
    started = FakeClock().now()
    runs: dict[str, InferenceRunId] = {}
    for number, (name, state, hardware, minutes) in enumerate(rows, start=1):
        task, runs[name] = _id(number), InferenceRunId(_id(100 + number))
        files.arranged.arrange(
            Module.DESKTOP_SHELL,
            "background_task",
            {
                "id": task,
                "state": state,
                "hardware": hardware,
                "started_at": started + dt.timedelta(minutes=minutes),
            },
        )
        # A person's command and a restart's recovery write the new state here.
        if name in changes:
            files.arranged.arrange(
                Module.DESKTOP_SHELL, "task_change", {"task": task, "state": changes[name]}
            )
        files.arranged.arrange(Module.MODELS, "run_task", {"run": runs[name], "task": task})

    assert files.plan_views().queue_tail() == runs[behind]


@pytest.mark.parametrize(
    ("state", "change", "going"),
    [
        pytest.param("Queued", None, True, id="a task that waits"),
        pytest.param("Running", None, True, id="a task that runs"),
        pytest.param("Running", "Stopping", True, id="a task that a person stops"),
        pytest.param("Failed", "Queued", True, id="a retried task"),
        pytest.param("Running", "Interrupted", False, id="a task that a restart cut"),
        pytest.param("Running", "Cancelled", False, id="a task that a person dismissed"),
        pytest.param("Failed", None, False, id="a task that failed"),
        pytest.param("Finished", None, False, id="a task that finished"),
    ],
)
def test_a_task_waits_or_runs_as_the_list_shows_it(
    files: _Files, state: str, change: str | None, *, going: bool
) -> None:
    task = TaskId(_id(1))
    files.arranged.arrange(Module.DESKTOP_SHELL, "background_task", {"id": task, "state": state})
    if change is not None:
        files.arranged.arrange(Module.DESKTOP_SHELL, "task_change", {"task": task, "state": change})
    tasks = TaskView(files.arranged.owner_file(Module.DESKTOP_SHELL))

    assert (tasks.waits_or_runs(task), tasks.waits_or_runs(TaskId(_id(2)))) == (going, False)


def test_a_run_of_another_computer_shows_its_person_and_no_progress(files: _Files) -> None:
    run, person = InferenceRunId(_id(1)), PersonId(_id(2))
    files.arranged.arrange(
        Module.MODELS,
        "inference_run",
        {"id": run, "first_key": _ELSEWHERE, "state": "Running"},
    )
    files.arranged.arrange(
        Module.SYNCHRONISATION, "computer_key", {"person": person, "computer_key": _ELSEWHERE}
    )
    files.arranged.arrange(
        Module.SYNCHRONISATION, "person", {"id": person, "display_name": "Celia"}
    )

    shown = files.report_views().shell_run(run)

    assert shown == ShellRun(_ELSEWHERE, "Celia", None, None, None)


def test_a_run_of_this_computer_shows_how_far_it_came_and_what_it_waits_behind(
    files: _Files,
) -> None:
    run, ahead, detector = InferenceRunId(_id(1)), InferenceRunId(_id(2)), ModelId(_id(3))
    files.arranged.arrange(Module.MODELS, "inference_run", {"id": run, "first_key": _HERE})
    files.arranged.arrange(
        Module.MODELS, "model_speed", {"model": detector, "minutes_per_1000_media": 1000.0}
    )
    line = _Line(
        stands=(
            LineStanding(ahead, detector, media=4, done=0, task=None, works=True, quick=False),
            LineStanding(run, detector, media=6, done=0, task=None, works=False, quick=False),
        ),
        done=3,
    )

    shown = files.report_views(line).shell_run(run)

    # One medium takes a minute, so the run ends after the 4 ahead of it and its own 6.
    assert shown == ShellRun(_HERE, None, 3, FakeClock().now() + dt.timedelta(minutes=10), ahead)


def test_a_run_that_reported_ends_at_its_own_speed_since_that_report(files: _Files) -> None:
    run, task, detector = InferenceRunId(_id(1)), TaskId(_id(2)), ModelId(_id(3))
    now = FakeClock().now()
    files.arranged.arrange(Module.MODELS, "inference_run", {"id": run, "first_key": _HERE})
    files.arranged.arrange(
        Module.DESKTOP_SHELL,
        "progress_record",
        {
            "id": task,
            "units_done": 25,
            "units_total": 100,
            "elapsed": dt.timedelta(minutes=5),
            "reported_at": now - dt.timedelta(minutes=1),
        },
    )
    line = _Line(
        stands=(
            LineStanding(run, detector, media=100, done=25, task=task, works=True, quick=False),
        )
    )

    shown = files.report_views(line).shell_run(run)

    # 25 media took 5 minutes, so the other 75 take 15 minutes from the report.
    assert shown is not None
    assert shown.estimated_end == now + dt.timedelta(minutes=14)


def test_the_plan_reads_no_frame_stride_while_the_coordinator_set_none(files: _Files) -> None:
    files.arranged.arrange(
        Module.SYNCHRONISATION,
        "organisation",
        {"inference_time_limit": dt.timedelta(hours=8), "inference_frame_stride": None},
    )

    settings = files.plan_views().settings()

    assert settings == PlanSettings(Hardware.PROCESSOR, dt.timedelta(hours=8), None)


def test_a_card_or_survey_that_its_module_lacks_has_no_name(files: _Files) -> None:
    card, unknown = CardId(_id(1)), _id(2)
    files.arranged.arrange(Module.MEDIA, "card", {"id": card, "label": "CARD 7"})
    cards = CardView(files.arranged.owner_file(Module.MEDIA))

    assert cards.name_of(card) == "CARD 7"
    with pytest.raises(UnknownIdentifierError):
        cards.name_of(CardId(unknown))
    with pytest.raises(UnknownIdentifierError):
        files.report_views().survey_name(SurveyId(unknown))


def test_a_run_whose_first_record_never_arrived_shows_no_computer(files: _Files) -> None:
    run = InferenceRunId(_id(1))
    files.arranged.arrange(Module.MODELS, "inference_run", {"id": run, "first_key": None})

    assert files.report_views().shell_run(run) is None


def test_a_report_names_what_a_run_covers_as_the_owners_name_it(files: _Files) -> None:
    card, deployment, survey, batch = (
        CardId(_id(1)),
        DeploymentId(_id(2)),
        SurveyId(_id(3)),
        BatchId(_id(4)),
    )
    earlier_card, earlier = CardId(_id(6)), BatchId(_id(5))
    earlier_deployment = DeploymentId(_id(7))
    files.arranged.arrange(
        Module.MEDIA,
        "card",
        {"id": card, "label": "CARD 7"},
        {"id": earlier_card, "label": "CARD 3"},
    )
    files.arranged.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        {"id": deployment, "code": "D-07"},
        {"id": earlier_deployment, "code": "D-03"},
    )
    files.arranged.arrange(Module.FIELD_REGISTER, "survey", {"id": survey, "name": "Dry season"})
    # A run keeps the code of a batch that a coordinator deleted since. The names come in order,
    # whatever the order of the rows.
    files.arranged.arrange(
        Module.ANNOTATION,
        "batch",
        {"id": batch, "code": "S26-1002-7f3a", "deleted_at": FakeClock().now()},
        {"id": earlier, "code": "S26-0915-1c20"},
    )
    views = files.report_views()

    assert (
        views.card_names({card, earlier_card}),
        views.deployment_names({deployment, earlier_deployment}),
        views.survey_name(survey),
        views.batch_codes({batch, earlier}),
    ) == (
        ["CARD 3", "CARD 7"],
        ["D-03", "D-07"],
        "Dry season",
        ["S26-0915-1c20", "S26-1002-7f3a"],
    )


@dataclass(frozen=True)
class _Proposed:
    """One proposal of an observation, as Annotation's file keeps it."""

    observation: uuid.UUID
    sequence: uuid.UUID
    field_of_a_sequence: uuid.UUID
    value: str
    probability: float
    run: InferenceRunId


def _arrange_proposals(files: _Files, model: ModelId, proposals: list[_Proposed]) -> None:
    for proposed in proposals:
        files.arranged.arrange(
            Module.ANNOTATION,
            "observation",
            {
                "id": proposed.observation,
                "sequence": proposed.sequence,
                "field_of_a_sequence": proposed.field_of_a_sequence,
            },
        )
        files.arranged.arrange(
            Module.ANNOTATION,
            "proposal",
            {
                "id": proposed.observation,
                "classification_probability": proposed.probability,
                "proposed_by": model,
                "inference_run": proposed.run,
            },
        )
        files.arranged.arrange(
            Module.ANNOTATION,
            "observation_values",
            {"observation": proposed.observation, "field_value": proposed.value},
        )


def test_a_report_counts_the_proposed_sequences_and_lists_the_proposals_of_each_track(
    files: _Files,
) -> None:
    run, model = InferenceRunId(_id(1)), ModelId(_id(2))
    sequence, other = SequenceId(_id(3)), SequenceId(_id(4))
    track, field = TrackId(_id(5)), ObservationFieldId(_id(6))
    other_track = TrackId(_id(13))
    files.arranged.arrange(
        Module.ANNOTATION,
        "track",
        {"id": track, "number": 1, "sequence": sequence},
        {"id": other_track, "number": 1, "sequence": other},
    )
    files.arranged.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {"id": _id(7), "sequence": sequence, "field": field, "track": track},
        {"id": _id(8), "sequence": sequence, "field": field, "track": None},
        {"id": _id(12), "sequence": other, "field": field, "track": other_track},
    )
    # Two proposals on one sequence, one of them on a field of the whole sequence, and one on
    # another sequence. A second run proposed on the first sequence and on a third one.
    recompute = InferenceRunId(_id(14))
    observed = [
        _Proposed(_id(9), sequence, _id(7), "deer", 0.9, run),
        _Proposed(_id(10), sequence, _id(8), "person", 0.8, run),
        _Proposed(_id(11), other, _id(12), "fox", 0.7, run),
        _Proposed(_id(15), sequence, _id(7), "tapir", 0.95, recompute),
        _Proposed(_id(16), SequenceId(_id(17)), _id(18), "bear", 0.6, recompute),
    ]
    _arrange_proposals(files, model, observed)
    views = files.report_views()

    assert views.proposed_sequence_count(run) == 2
    assert views.track_proposals(run, sequence) == [
        TrackProposalView(
            track=track, field=field, value="deer", probability=0.9, models=frozenset({model})
        )
    ]


def test_the_proposals_of_a_sequence_come_by_track_and_the_likeliest_value_first(
    files: _Files,
) -> None:
    run, model, sequence = InferenceRunId(_id(1)), ModelId(_id(2)), SequenceId(_id(3))
    field = ObservationFieldId(_id(4))
    second, first = TrackId(_id(5)), TrackId(_id(6))
    # The rows arrive out of the order that the screen lists them in.
    for number, track, field_of_sequence in ((2, second, _id(7)), (1, first, _id(8))):
        files.arranged.arrange(
            Module.ANNOTATION, "track", {"id": track, "number": number, "sequence": sequence}
        )
        files.arranged.arrange(
            Module.ANNOTATION,
            "field_of_a_sequence",
            {"id": field_of_sequence, "sequence": sequence, "field": field, "track": track},
        )
    _arrange_proposals(
        files,
        model,
        [
            _Proposed(_id(9), sequence, _id(7), "fox", 0.9, run),
            _Proposed(_id(10), sequence, _id(8), "tapir", 0.3, run),
            _Proposed(_id(11), sequence, _id(8), "deer", 0.6, run),
        ],
    )

    listed = files.report_views().track_proposals(run, sequence)

    assert [(found.track, found.value) for found in listed] == [
        (first, "deer"),
        (first, "tapir"),
        (second, "fox"),
    ]
