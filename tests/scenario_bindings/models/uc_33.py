"""The scenario binding of UC-33, Run inference: flows V1 to V3, V5, E1, E3 to E7, E9 and E10.

The steps of flows V1, E6 and E9 are in ``uc_33_guesses.py``. Flow E5 opens a second world,
Media's, beside Models', since Media names the missing media (D-1038). The flows that wait for
parts no task has built report pending with their reason (D-1114).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import contextlib
import dataclasses
import datetime as dt
import json
import re
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.models.errors import NothingLeftToClassify
from pacha.models.run_bodies import ProposalBody, ProposedTrack
from pacha.models.run_ports import ScopeMedium, ShellRun
from pacha.models.worker_messages import Detected, DetectedBox, Ended, JobOutcome
from pacha.shared_kernel.dtos import (
    Box,
    InferencePlan,
    InferenceRequest,
    InferenceRunRow,
    InferenceRunSummary,
)
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    LeftOutReason,
    StopReason,
    TaskState,
    TrackKind,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationId,
    PersonId,
    SequenceId,
    SurveyId,
    TrackId,
)
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.scenario_bindings.models.uc_33_guesses import FLOWS as GUESS_FLOWS
from tests.scenario_bindings.models.uc_33_guesses import GuessSteps
from tests.support.classification import ImportedCard
from tests.support.inference import EMPTY_SCOPE, current_detector, only_run, request_over
from tests.support.media import FakeAssignments
from tests.support.media_world import MediaWorld, jpeg
from tests.support.models import (
    COORDINATOR,
    KEY,
    PRACTITIONER,
    SPECIES,
    ModelsWorld,
    declaration,
)
from tests.support.run_views import one_medium, record_run, use_of

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_DISPUTED_BLANK: Final = (
    "a task that gives Annotation the models' proposals, so that a new detector's box turns a "
    "Final blank into a disputed blank (D-247); no reaction opens that review yet"
)
_HPC_RESULTS: Final = "record_hpc_inference_run, which reads a run's results from its folder"
_MAIN_WAITS: Final = (
    f"{_DISPUTED_BLANK}. The flow also asks that a new species model check again only the "
    "sequences with boxes (D-247), and Models keeps no boxes in its own file, so every run of "
    "one has the detector read every sequence that the model lacks"
)
_WAITS: Final = {
    "main": _MAIN_WAITS,
    "V7": _HPC_RESULTS,
    "E2": "a task that marks a part of a run «Waiting for room», which no code does yet",
    "E13": _HPC_RESULTS,
}
_PUMA: Final = FieldValueId(uuid.uuid4())  # The species list's value of Puma concolor.
# A day of the deployment of Media's fake.
_PHOTOS_TAKEN: Final = dt.datetime(2025, 10, 6, 6, 0)  # noqa: DTZ001  # A camera has no zone.


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes,too-many-public-methods  # One per thing and step.
class RunWorld:
    """The laptops of the coordinator and the practitioner, with what the steps arrange.

    Attributes:
        world: Models and datasets with its fakes.
        folder: The folder of the test's own.
        stack: What the world opens beside Models and closes at the end.
        people: Each person by the name that the steps give.
        runs: Each run by the name that the steps give it.
        request: What the person last chose.
        plan: The plan that PACHA last showed.
        refused: The refusal that the plan last met.
        made: The records made when the person last made a choice.
        sequences: The sequences that the steps speak of, in their order.
        earlier: The species proposal that an earlier run made.
        media: Media's world, for the flow that asks it for the missing media.
        species: The species program of flow E4.
        guesses: The steps of the flows that read the species programs' proposals.
    """

    world: ModelsWorld
    folder: Path
    stack: contextlib.ExitStack
    people: dict[str, PersonId] = dataclasses.field(default_factory=dict)
    runs: dict[str, InferenceRunId] = dataclasses.field(default_factory=dict)
    request: InferenceRequest | None = None
    plan: InferencePlan | None = None
    refused: NothingLeftToClassify | None = None
    made: int = 0
    sequences: tuple[SequenceId, ...] = ()
    earlier: ProposalBody | None = None
    media: MediaWorld | None = None
    species: ModelId | None = None
    guesses: GuessSteps = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Give the steps of the species programs this world."""
        self.guesses = GuessSteps(self)

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the module's file, the records made and the fakes."""
        return self.world.snapshot()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.flow in _WAITS:
            pytest.skip(f"{PENDING} UC-33 flow {step.flow} waits for {_WAITS[step.flow]}")
        if step.flow in GUESS_FLOWS and self.guesses.perform(step):
            return
        for registered, pattern, method in _REGISTRY:
            match = pattern.fullmatch(step.text)
            if registered is keyword and match is not None:
                method(self, **match.groupdict())
                return
        message = f"UC-33 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    def card(self, name: str, sizes: list[int]) -> ImportedCard:
        """Import a card under its name, with sequences of the given numbers of media."""
        imported = self.world.import_card(sizes)
        self.world.run_views.cards[imported.card] = name
        self.sequences = tuple(imported.sequences)
        self.request = request_over(imported)
        return imported

    def _survey(self, card: CardId, name: str) -> SurveyId:
        """Put the card in a deployment of a survey of its own, under the survey's name."""
        survey = SurveyId(uuid.uuid4())
        deployment = DeploymentId(uuid.uuid4())
        self.world.scopes.deployments[deployment] = (card,)
        self.world.scopes.surveys[survey] = (deployment,)
        self.world.run_views.surveys[survey] = name
        return survey

    def _plan(self, member: PersonId) -> InferencePlan:
        assert self.request is not None
        return self.world.service.get_inference_plan(member, self.request)

    def _start(self, member: PersonId) -> None:
        assert self.request is not None
        self.world.service.start_inference_run(member, self.request)

    def _active(self) -> list[InferenceRunSummary]:
        return self.world.service.list_active_inference_runs(COORDINATOR)

    def _records(self, record_type: str) -> list[str]:
        return [
            json.dumps(record.body)
            for record in self.world.outbox.waiting.made
            if record.type == record_type
        ]

    def _proposals(self) -> list[ProposalBody]:
        return [ProposalBody.model_validate_json(body) for body in self._records("Proposal")]

    def _detect(self, media: int) -> None:
        sheet = self.world.worker.submitted[-1]
        box = DetectedBox(
            box=Box(bbox_x=0.1, bbox_y=0.1, bbox_width=0.2, bbox_height=0.2), category=0, score=0.8
        )
        for medium in sheet.media_paths[:media]:
            self.world.runs.receive(Detected(subject=sheet.subject, medium=medium, boxes=(box,)))
        self.world.runs.deliver()

    def _failed_row(self) -> InferenceRunRow:
        (row,) = self.world.service.list_inference_runs(
            PRACTITIONER, KEY, None, None, None, failed_included=True
        )
        return row

    def _model(self, name: str, version: str) -> ModelId:
        """Make a detector the current model under the name that the steps give.

        The steps of E3 name a species program. The flow checks what a run does with any model,
        so a detector stands in.
        """
        model = self.world.import_model(declaration(name, version=version))
        self.world.choose_current(model)
        return model

    @_step(Keyword.GIVEN, r"(?P<name>\w+) is an identified coordinator")
    def a_coordinator(self, name: str) -> None:
        """Name the coordinator."""
        self.people[name] = COORDINATOR
        self.world.run_views.people[COORDINATOR] = name

    @_step(Keyword.GIVEN, r"(?P<name>\w+) is an identified ML practitioner")
    def a_practitioner(self, name: str) -> None:
        """Name the ML practitioner."""
        self.people[name] = PRACTITIONER
        self.world.run_views.people[PRACTITIONER] = name

    @_step(Keyword.GIVEN, r"three batches were cut from card (?P<card>\w+)")
    def three_batches(self, card: str) -> None:
        """Cut a card of six sequences into three batches, with 1,100 s of work each medium."""
        current_detector(self.world)
        imported = self.card(card, [1] * 6)
        batches = {
            BatchId(uuid.uuid4()): tuple(imported.sequences[start : start + 2])
            for start in (0, 2, 4)
        }
        self.world.scopes.batches.update(batches)
        for number, batch in enumerate(batches, start=1):
            self.world.run_views.batches[batch] = f"{card}-{number}"
        self.request = InferenceRequest(
            scope=EMPTY_SCOPE.model_copy(update={"batches": frozenset(batches)}), named_model=None
        )
        self.world.run_views.seconds_per_medium = 1100.0

    @_step(Keyword.WHEN, r"(?P<name>\w+) selects the three batches")
    def the_batches_are_selected(self, name: str) -> None:
        """Ask for the plan of the runs over the batches."""
        self.plan = self._plan(self.people[name])

    @_step(Keyword.THEN, r"PACHA shows three runs, one per batch, started together")
    def one_run_per_batch(self) -> None:
        """Read one planned run of two sequences for each batch."""
        assert self.plan is not None
        assert [run.sequences_to_classify for run in self.plan.runs] == [2, 2, 2]

    @_step(Keyword.THEN, r"PACHA shows an estimate of about 1 h 50 min for all three on her laptop")
    def the_estimate_of_all(self) -> None:
        """Read the total of the three estimates."""
        assert self.plan is not None
        assert self.plan.total_estimated_time == dt.timedelta(hours=1, minutes=50)

    @_step(Keyword.WHEN, r"(?P<name>\w+) starts them")
    def the_runs_are_started(self, name: str) -> None:
        """Start the three runs."""
        self._start(self.people[name])

    @_step(Keyword.THEN, r"the first run runs and the other two wait in the queue after it")
    def one_runs_and_two_wait(self) -> None:
        """Read the states of the three runs, and that the worker has one sheet."""
        states = sorted(run.state.value for run in self._active())
        assert states == ["Queued", "Queued", "Running"]
        assert len(self.world.worker.submitted) == 1

    @_step(
        Keyword.GIVEN,
        r"run (?P<run>inf-38) has run for three minutes over card (?P<card>\w+)",
    )
    def a_run_under_way(self, run: str, card: str) -> None:
        """Start a run over the card, and let three minutes pass."""
        current_detector(self.world)
        self.card(card, [1] * 200)
        self._start(COORDINATOR)
        self.runs[run] = only_run(self.world)
        self.world.clock.advance(dt.timedelta(minutes=3))

    @_step(Keyword.GIVEN, r"run inf-38 has classified 180 sequences of card \w+ so far")
    def the_run_has_classified(self) -> None:
        """Let the worker give a box on 180 media, one for each sequence."""
        self._detect(180)

    @_step(Keyword.WHEN, r"(?P<name>\w+) cancels run (?P<run>inf-38)")
    def the_run_is_cancelled(self, name: str, run: str) -> None:
        """Cancel the run."""
        self.world.service.cancel_inference_run(self.people[name], self.runs[run])

    @_step(Keyword.THEN, r"PACHA shows run inf-38 failed, with the reason «cancelada»")
    def the_run_shows_cancelled(self) -> None:
        """Read the run's state and the reason that the report words."""
        summary = self.world.service.get_inference_run(COORDINATOR, self.runs["inf-38"])
        assert summary is not None
        assert (summary.state, summary.stop_reason) == (
            InferenceRunState.FAILED,
            StopReason.CANCELLED,
        )
        assert self._failed_row().failure_reason == "cancelada"

    @_step(Keyword.THEN, r"run inf-38 wrote no proposals")
    @_step(Keyword.THEN, r"none of those 180 sequences carries a proposal of run inf-38")
    def no_proposal_was_written(self) -> None:
        """Read that no Proposal record exists."""
        assert not self._records("Proposal")

    @_step(Keyword.WHEN, r"(?P<name>\w+) selects the whole 2025 survey")
    def the_survey_is_selected(self, name: str) -> None:
        """Arrange a survey of six media that take 31 hours together, and ask for its plan."""
        current_detector(self.world)
        imported = self.card("LOM01_R1", [1] * 6)
        survey = self._survey(imported.card, "Monitoreo 2025")
        self.request = InferenceRequest(
            scope=EMPTY_SCOPE.model_copy(update={"survey": survey}), named_model=None
        )
        self.world.run_views.seconds_per_medium = 31 * 3600 / 6
        self.made = len(self.world.outbox.waiting.made)
        self.plan = self._plan(self.people[name])

    @_step(Keyword.THEN, r"PACHA shows that the run would take about 31 hours on her laptop")
    def about_31_hours(self) -> None:
        """Read the estimate."""
        assert self.plan is not None
        assert self.plan.total_estimated_time == dt.timedelta(hours=31)

    @_step(Keyword.WHEN, r"\w+ withdraws")
    def the_person_withdraws(self) -> None:
        """Do nothing, as leaving the screen does."""

    @_step(Keyword.THEN, r"PACHA records no run")
    def no_run_is_recorded(self) -> None:
        """Read that no run is going and that none was recorded."""
        assert not self._active()
        assert not self._records("InferenceRun")

    @_step(Keyword.GIVEN, r"(?P<name>\w+)'s laptop has no GPU")
    def a_laptop_without_gpu(self, name: str) -> None:
        """Keep the processor as the hardware of the person's laptop."""
        assert name in self.people
        current_detector(self.world)

    @_step(Keyword.GIVEN, r"the organisation's time limit is 8 hours, the default")
    def the_default_time_limit(self) -> None:
        """Read the default limit that the settings hold."""
        assert self.world.run_views.settings().time_limit == dt.timedelta(hours=8)

    @_step(Keyword.GIVEN, r"(?P<name>\w+)'s account opens the coordinators' folder")
    def an_account_with_a_restricted_folder(self, name: str) -> None:
        """Give the person's account the coordinators' folder."""
        self.world.run_views.restricted.add(self.people[name])

    @_step(Keyword.WHEN, r"(?P<name>\w+) selects the cards of station LOM13")
    def the_stations_cards_are_selected(self, name: str) -> None:
        """Arrange two cards of the station that take 9 hours together, and ask for the plan."""
        first = self.card("LOM13_R1", [1, 1])
        second = self.card("LOM13_R2", [1, 1])
        self.request = InferenceRequest(
            scope=EMPTY_SCOPE.model_copy(update={"cards": frozenset({first.card, second.card})}),
            named_model=None,
        )
        self.world.run_views.seconds_per_medium = 9 * 3600 / 4
        self.plan = self._plan(self.people[name])

    @_step(
        Keyword.THEN,
        r"PACHA warns that the run would take about 9 hours on the processor, more than the time "
        r"limit of 8 hours",
    )
    def a_warning_of_time(self) -> None:
        """Read the estimate, the limit and the warning."""
        assert self.plan is not None
        assert (self.plan.total_estimated_time, self.plan.over_time_limit) == (
            dt.timedelta(hours=9),
            True,
        )

    @_step(Keyword.THEN, r"PACHA offers no job kit")
    def no_kit_is_offered(self) -> None:
        """Read that the plan offers none."""
        assert self.plan is not None
        assert self.plan.can_make_kit is False

    @_step(
        Keyword.THEN,
        r"PACHA says that a practitioner whose account sees the shared folder only, such as "
        r"(?P<name>\w+), can make one",
    )
    def a_practitioner_can_make_one(self, name: str) -> None:
        """Read that the practitioner's plan of the same choice offers a kit."""
        assert self._plan(self.people[name]).can_make_kit is True

    @_step(Keyword.WHEN, r"(?P<name>\w+) starts the run on her laptop")
    def the_run_is_started_here(self, name: str) -> None:
        """Start the run."""
        self._start(self.people[name])

    @_step(Keyword.THEN, r"PACHA shows the run recorded")
    def the_run_is_recorded(self) -> None:
        """Read the one run that goes."""
        (run,) = self._active()
        assert run.state is InferenceRunState.RUNNING

    @_step(
        Keyword.GIVEN,
        r"run (?P<run>inf-36) runs over the 2025 survey on \w+'s laptop",
    )
    def a_run_over_the_survey(self, run: str) -> None:
        """Start a run of the next model over the survey's card of three sequences."""
        self._model("PACHA-Sierra", "v4")
        imported = self.card("LOM07_R1", [1] * 3)
        survey = self._survey(imported.card, "Monitoreo 2025")
        self.request = InferenceRequest(
            scope=EMPTY_SCOPE.model_copy(update={"survey": survey}), named_model=None
        )
        self._start(PRACTITIONER)
        self.runs[run] = only_run(self.world)

    @_step(
        Keyword.GIVEN,
        r"sequence LOM07_R1-0233 of the survey carries the proposal of PACHA-Sierra v3, Puma "
        r"concolor at 0.91",
    )
    def an_earlier_proposal(self) -> None:
        """Record the proposal that an earlier run of the version before made."""
        self.earlier = ProposalBody(
            id=ObservationId(uuid.uuid4()),
            sequence=self.sequences[0],
            track=ProposedTrack(
                id=TrackId(uuid.uuid4()),
                number=1,
                kind=TrackKind.ANIMAL,
                detector=ModelId(uuid.uuid4()),
            ),
            field=SPECIES,
            value=_PUMA,
            model_category="puma",
            classification_probability=0.91,
            classification_timestamp=self.world.clock.now(),
            proposed_by=ModelId(uuid.uuid4()),
            inference_run=InferenceRunId(uuid.uuid4()),
            boxes=(),
            names_sensitive_species=0,
        )
        self.world.outbox.append(
            self.world.record("Proposal", json.loads(self.earlier.model_dump_json()))
        )

    @_step(
        Keyword.GIVEN,
        r"run inf-36 runs PACHA-Sierra v4 and has already classified sequence LOM07_R1-0233",
    )
    def one_sequence_is_classified(self) -> None:
        """Let the worker give a box on the media of the first sequence."""
        self._detect(1)

    @_step(Keyword.WHEN, r"the laptop runs out of memory on a long clip")
    def the_memory_runs_out(self) -> None:
        """Let the worker end the job with the failure."""
        sheet = self.world.worker.submitted[-1]
        self.world.runs.receive(
            Ended(
                subject=sheet.subject,
                outcome=JobOutcome.FAILED,
                reason="out of memory on a long clip",
            )
        )
        self.world.runs.deliver()

    @_step(Keyword.THEN, r"PACHA records run inf-36 failed with that reason")
    def the_run_is_recorded_failed(self) -> None:
        """Read the run's record, and the worker's words in the shell's list."""
        summary = self.world.service.get_inference_run(PRACTITIONER, self.runs["inf-36"])
        assert summary is not None
        assert (summary.state, summary.stop_reason) == (
            InferenceRunState.FAILED,
            StopReason.CANNOT_CONTINUE,
        )
        (task,) = self.world.tasks()
        assert "memory" in str(task.failure)

    @_step(Keyword.THEN, r"the sequences of the 2025 survey stay as they were")
    def the_sequences_stay(self) -> None:
        """Read that all three sequences still lack the run's usual result."""
        (run,) = self._plan(PRACTITIONER).runs
        assert run.sequences_to_classify == 3

    @_step(
        Keyword.THEN,
        r"sequence LOM07_R1-0233 carries only the proposal of PACHA-Sierra v3, Puma concolor at "
        r"0.91",
    )
    def only_the_earlier_proposal(self) -> None:
        """Read the one proposal that any record holds."""
        assert self._proposals() == [self.earlier]

    @_step(Keyword.THEN, r"Report on inference runs shows why run inf-36 failed")
    def the_report_shows_why(self) -> None:
        """Read the failed run's row."""
        row = self._failed_row()
        assert (row.state, row.failure_reason) == (
            InferenceRunState.FAILED,
            StopReason.CANNOT_CONTINUE,
        )

    @_step(Keyword.GIVEN, r"card (?P<card>\w+) has 400 sequences")
    def a_card_of_400(self, card: str) -> None:
        """Import the card, with a current detector and PACHA-Sierra v3 as the species program."""
        detector = current_detector(self.world)
        self.species = self.world.classifier(detector, "PACHA-Sierra v3")
        self.world.choose_current(self.species, job=SPECIES)
        self.card(card, [1] * 400)

    @_step(
        Keyword.GIVEN,
        r"\w+ ran PACHA-Sierra v3 last week with the usual settings on 120 of them",
    )
    def a_run_on_120(self) -> None:
        """Record the finished run over the first 120, dated 5 November 2026."""
        detector = ModelId(uuid.UUID(str(self.world.rows("SELECT id FROM detector")[0][0])))
        assert self.species is not None
        species = use_of(self.species).model_copy(update={"names_boxes": True})
        uses = (use_of(detector), species)
        clock = self.world.clock
        self.world.clock = type(clock)(dt.datetime(2026, 11, 5, 9, 0, tzinfo=dt.UTC))
        record_run(self.world, covered_sequences=self.sequences[:120], model_uses=uses)
        self.world.clock = clock

    @_step(
        Keyword.GIVEN, r"the proposals of that run on the 120 sequences date from 5 November 2026"
    )
    def the_run_is_of_november(self) -> None:
        """Read what the step before arranged."""
        assert len(self.world.rows("SELECT 1 FROM inference_run")) == 1

    @_step(Keyword.WHEN, r"(?P<name>\w+) selects card (?P<card>\w+)")
    def a_card_is_selected(self, name: str, card: str) -> None:
        """Ask for the plan of the runs over the card."""
        assert card in self.world.run_views.cards.values()
        try:
            self.plan = self._plan(self.people[name])
        except NothingLeftToClassify as refusal:
            self.refused = refusal

    @_step(Keyword.THEN, r"PACHA shows those 120 sequences with the date of their proposals")
    def the_results_that_exist(self) -> None:
        """Read the 120 earlier results and their date."""
        assert self.request is not None
        found = self.world.service.list_existing_results(COORDINATOR, self.request)
        assert {result.sequence for result in found} == set(self.sequences[:120])
        assert {result.made_at.date() for result in found} == {dt.date(2026, 11, 5)}

    @_step(Keyword.THEN, r"those 120 sequences keep their proposals")
    def the_proposals_stay(self) -> None:
        """Read that choosing the card records nothing over the earlier run's results."""
        assert len(self._records("InferenceRun")) == 1

    @_step(Keyword.THEN, r"the run gives PACHA-Sierra v3 only the other 280 sequences")
    def only_the_others(self) -> None:
        """Read what the planned run would classify."""
        assert self.plan is not None
        (run,) = self.plan.runs
        assert (run.sequences_to_classify, run.media_to_classify) == (280, 280)
        assert self.species in {planned.model for planned in run.models}

    @_step(Keyword.GIVEN, r"every photo of card (?P<card>\w+) failed its check on import")
    def a_card_of_unreadable_photos(self, card: str) -> None:
        """Import a card whose every medium Media leaves out of a run."""
        current_detector(self.world)
        self.card(card, [1] * 3)
        for sequence in self.sequences:
            self.world.run_views.media[sequence] = [
                ScopeMedium(
                    one_medium(sequence).medium,
                    sequence,
                    1.0,
                    LeftOutReason.MEDIUM_UNVERIFIED_OR_UNREADABLE,
                )
            ]

    @_step(Keyword.THEN, r"PACHA says that there is nothing to classify")
    def nothing_to_classify(self) -> None:
        """Read the refusal of the plan."""
        assert self.refused is not None

    @_step(
        Keyword.GIVEN,
        r"(?P<name>\w+)'s laptop holds none of the media of batch (?P<batch>[\w-]+)",
    )
    def a_batch_that_is_not_here(self, name: str, batch: str) -> None:
        """Arrange 900 media in Media's and in Models' views, with no copy on the laptop."""
        assert name in self.people
        current_detector(self.world)
        media = self.stack.enter_context(MediaWorld.open(self.folder / "media"))
        files = {
            f"DCIM/100MEDIA/IMG_{number:04d}.JPG": jpeg(
                _PHOTOS_TAKEN + dt.timedelta(minutes=number)
            )
            for number in range(900)
        }
        media.source.add_card("/cards/LOM26", files)
        media.import_card("/cards/LOM26")
        imported = self.card(batch, [3] * 300)
        identifier = BatchId(uuid.uuid4())
        self.world.scopes.batches[identifier] = tuple(imported.sequences)
        self.world.run_views.batches[identifier] = batch
        assignments = media.ports.assignments
        assert isinstance(assignments, FakeAssignments)  # The fake that the test arranges.
        assignments.batches[identifier] = {
            SequenceId(uuid.UUID(row.id)) for row in media.sequences()
        }
        for row in media.media():
            media.store.remove_file(MediaId(uuid.UUID(row.id)))
        for copy in self.world.folder.rglob("*.JPG"):
            copy.unlink()
        self.media = media
        self.request = InferenceRequest(
            scope=EMPTY_SCOPE.model_copy(update={"batches": frozenset({identifier})}),
            named_model=None,
        )

    @_step(Keyword.GIVEN, r"batch [\w-]+ holds 900 media")
    def the_batch_holds_900(self) -> None:
        """Read the number of media that Media holds."""
        assert self.media is not None
        assert len(self.media.media()) == 900

    @_step(Keyword.GIVEN, r"the connection of the organisation's office is down")
    def the_connection_is_down(self) -> None:
        """Keep the media away: no synchronisation runs until a later step brings them."""

    @_step(Keyword.WHEN, r"(?P<name>\w+) selects batch [\w-]+")
    def the_batch_is_selected(self, name: str) -> None:
        """Ask for the plan of the run over the batch."""
        self.plan = self._plan(self.people[name])

    @_step(Keyword.THEN, r"PACHA names the 900 missing media")
    def the_missing_media(self) -> None:
        """Ask Media for the media that the run would read and the laptop lacks."""
        assert self.media is not None
        assert self.request is not None
        missing = self.media.service.list_inference_missing_media(PRACTITIONER, self.request)
        assert len(missing) == 900

    @_step(Keyword.THEN, r"no run starts")
    def no_run_starts(self) -> None:
        """Read that no run was recorded."""
        assert not self._records("InferenceRun")

    @_step(
        Keyword.WHEN,
        r"the connection returns, and the next synchronisation brings the 900 media to her laptop",
    )
    def the_media_arrive(self) -> None:
        """Put the copies of the media back in both stores."""
        assert self.media is not None
        for row in self.media.media():
            self.media.store.receive_file(MediaId(uuid.UUID(row.id)), b"invented photo")
        rows = self.world.rows("SELECT store_path FROM imported_medium")
        for (path,) in rows:
            (self.world.store / str(path)).write_bytes(b"invented photo")

    @_step(Keyword.THEN, r"the laptop holds the 900 media of batch [\w-]+")
    def the_laptop_holds_them(self) -> None:
        """Read that Media names none as missing."""
        assert self.media is not None
        assert self.request is not None
        assert not self.media.service.list_inference_missing_media(PRACTITIONER, self.request)

    @_step(Keyword.WHEN, r"(?P<name>\w+) starts the run over batch [\w-]+")
    def the_batch_run_is_started(self, name: str) -> None:
        """Start the run."""
        self._start(self.people[name])

    @_step(Keyword.THEN, r"PACHA shows the run recorded and running over batch [\w-]+")
    def the_batch_run_runs(self) -> None:
        """Read the running run over the batch, and its sheet of 900 media."""
        assert self.request is not None
        (run,) = self._active()
        assert (run.state, run.covers.batches) == (
            InferenceRunState.RUNNING,
            self.request.scope.batches,
        )
        assert len(self.world.worker.submitted[-1].media_paths) == 900

    @_step(
        Keyword.GIVEN,
        r"run (?P<run>inf-35) over card (?P<card>\w+) has finished 260 of the card's 400 sequences",
    )
    def a_run_two_thirds_done(self, run: str, card: str) -> None:
        """Start the run over the card and let the worker finish 260 of its media."""
        current_detector(self.world)
        self.card(card, [1] * 400)
        self._start(COORDINATOR)
        self.runs[run] = only_run(self.world)
        self._detect(260)
        # The report asks a view of the shell which computer runs a run, and here a fake answers
        # it, as in the binding of UC-40.
        self.world.run_views.shell[self.runs[run]] = ShellRun(
            computer=KEY,
            computer_name="the coordinator's laptop",
            sequences_done=260,
            estimated_end=None,
            queued_behind=None,
        )

    @_step(Keyword.WHEN, r"a power cut stops run inf-35 at \d\d:\d\d")
    def the_power_fails(self) -> None:
        """Lose what the core held in memory, and keep the files."""
        self.world.restart()

    @_step(Keyword.WHEN, r"the laptop starts again")
    def the_laptop_starts(self) -> None:
        """Open PACHA: its first look for owed work, then the recovery of the list."""
        self.world.runs.start_owed()
        self.world.shell.service.recover_background_work(COORDINATOR)

    @_step(
        Keyword.THEN,
        r"PACHA shows run inf-35 Interrupted, with the reason and «Reintentar»",
    )
    def the_run_shows_interrupted(self) -> None:
        """Read the run's state and reason, and the task that the list lets a person retry."""
        summary = self.world.service.get_inference_run(COORDINATOR, self.runs["inf-35"])
        assert summary is not None
        assert (summary.state, summary.stop_reason) == (
            InferenceRunState.INTERRUPTED,
            StopReason.CRASH_OR_SHUTDOWN,
        )
        (row,) = self.world.service.list_inference_runs(
            COORDINATOR, KEY, None, None, None, failed_included=True
        )
        assert row.retry_offered
        (task,) = self.world.tasks()
        assert task.state is TaskState.INTERRUPTED

    @_step(Keyword.WHEN, r"(?P<name>\w+) retries run (?P<run>inf-35)")
    def the_run_is_retried(self, name: str, run: str) -> None:
        """Retry the run from its report."""
        self.world.service.retry_inference_run(self.people[name], self.runs[run])

    @_step(Keyword.THEN, r"run inf-35 continues from sequence 261")
    def the_run_continues(self) -> None:
        """Read the running run, whose sheet lists the 140 media that no result came for."""
        (run,) = self._active()
        assert (run.inference_run, run.state) == (
            self.runs["inf-35"],
            InferenceRunState.RUNNING,
        )
        first, resumed = self.world.worker.submitted
        assert resumed.media_paths == first.media_paths[260:]
        (task,) = self.world.tasks()
        assert (task.state, task.progress.units_done) == (TaskState.RUNNING, 260)


@contextlib.contextmanager
def open_world(folder: Path) -> Iterator[RunWorld]:
    """Open the laptops in the folder; the cloud store accepts each act at once."""
    with (
        contextlib.ExitStack() as stack,
        ModelsWorld.open(folder / "models", accepting=True) as world,
    ):
        yield RunWorld(world, folder, stack)
