"""The scenario binding of UC-40, Report on inference runs: flows main, V1, E1 and E2.

Each run of a scenario is recorded through the outbox and Models' subscriber. The run that the
coordinator retries goes through the real line of runs, so the fake worker receives its sheets.
What other modules hold, such as the names and the computer of a run, comes from a fake of their
views (D-1038).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import dataclasses
import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.models.ports import ShellRun
from pacha.models.worker_messages import Detected
from pacha.shared_kernel.dtos import CategoryMapping, InferenceRunRow, Period, RunCoverage
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    ModelKind,
    ModelUseRole,
    StopReason,
)
from pacha.shared_kernel.identifiers import (
    CardId,
    ComputerKeyId,
    DeploymentId,
    DetectorId,
    InferenceRunId,
    ModelId,
    SequenceId,
    SurveyId,
    TrainingRunId,
)
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.inference import current_detector, interrupt, request_over
from tests.support.models import (
    COORDINATOR,
    EXPERT,
    KEY,
    NO_SPECIES,
    PRACTITIONER,
    SPECIES,
    ModelsWorld,
    declaration,
)
from tests.support.run_views import new_sequences, record_run, use_of

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_OTHER_LAPTOP: Final = ComputerKeyId("d" * 64)
_OCTOBER: Final = Period(start=dt.date(2026, 10, 1), end=dt.date(2026, 10, 31))
_SEPTEMBER: Final = Period(start=dt.date(2026, 9, 1), end=dt.date(2026, 9, 30))


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


def _on(month: int, day: int) -> dt.datetime:
    return dt.datetime(2026, month, day, 9, 0, tzinfo=dt.UTC)


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes,too-many-public-methods  # One per thing and step.
class ReportWorld:
    """The coordinator's and the practitioner's laptops, with the runs that the steps arrange.

    Attributes:
        world: Models and datasets with its fakes.
        runs: Each run by the name that the steps give it, such as inf-38.
        models: Each model by the name and version that the steps give it.
        survey: The survey of 2026.
        rows: The list that the last request showed.
        failed_rows: The list with the failed runs added.
        hidden: How many failed runs PACHA last said it hides.
        made: The records made when the person last asked for a list.
    """

    world: ModelsWorld
    runs: dict[str, InferenceRunId] = dataclasses.field(default_factory=dict)
    models: dict[str, ModelId] = dataclasses.field(default_factory=dict)
    survey: SurveyId = dataclasses.field(default_factory=lambda: SurveyId(uuid.uuid4()))
    rows: list[InferenceRunRow] = dataclasses.field(default_factory=list)
    failed_rows: list[InferenceRunRow] = dataclasses.field(default_factory=list)
    hidden: int = 0
    made: int = 0
    asked: tuple[ModelId | None, Period | None] = (None, None)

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
        for registered, pattern, method in _REGISTRY:
            match = pattern.fullmatch(step.text)
            if registered is keyword and match is not None:
                method(self, **match.groupdict())
                return
        message = f"UC-40 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    def _list(
        self,
        covered: RunCoverage | None = None,
        *,
        here: ComputerKeyId = KEY,
        failed: bool = False,
    ) -> list[InferenceRunRow]:
        model, period = self.asked
        return self.world.service.list_inference_runs(
            PRACTITIONER, here, covered, model, period, failed_included=failed
        )

    def _survey_coverage(self) -> RunCoverage:
        return RunCoverage(
            card=None, deployments=frozenset(), survey=self.survey, batches=frozenset()
        )

    def _row(self, name: str) -> InferenceRunRow:
        (found,) = [row for row in self.rows if row.name == name]
        return found

    def _card(self, name: str, sequences: tuple[SequenceId, ...]) -> CardId:
        """Put a card in a deployment of the 2026 survey, under its name."""
        card = CardId(uuid.uuid4())
        self.world.scopes.cards[card] = sequences
        self._name_card(card, name)
        return card

    def _name_card(self, card: CardId, name: str) -> DeploymentId:
        deployment = DeploymentId(uuid.uuid4())
        self.world.run_views.cards[card] = name
        self.world.run_views.deployments[deployment] = name.partition("_")[0]
        self.world.scopes.deployments[deployment] = (card,)
        surveys = self.world.scopes.surveys
        surveys[self.survey] = (*surveys.get(self.survey, ()), deployment)
        self.world.run_views.surveys[self.survey] = "Monitoreo 2026"
        return deployment

    def _detector(self) -> ModelId:
        if "MegaDetector v6" not in self.models:
            self.models["MegaDetector v6"] = current_detector(self.world)
        return self.models["MegaDetector v6"]

    def _classifier(self, name: str, version: str) -> ModelId:
        detector = DetectorId(self._detector())
        self.world.source.categories[name] = ("animal",)
        model = self.world.import_model(
            declaration(
                name,
                version=version,
                kind=ModelKind.CLASSIFIER,
                detector=detector,
                job=SPECIES,
                mapping=frozenset(
                    {CategoryMapping(model_category="animal", mapped_value=NO_SPECIES)}
                ),
            )
        )
        self.models[f"{name} {version}"] = model
        return model

    @_step(
        Keyword.GIVEN,
        r"(?P<coordinator>\w+), a coordinator, works on her laptop, and (?P<practitioner>\w+), "
        r"an ML practitioner, works on his laptop",
    )
    def two_people_work(self, coordinator: str, practitioner: str) -> None:
        """Name the two people, and record a run that no survey of the scene holds."""
        self.world.run_views.people = {COORDINATOR: coordinator, PRACTITIONER: practitioner}
        # A list narrowed to the survey of 2026 must leave this run out (UC-40 main.1).
        card = CardId(uuid.uuid4())
        self.world.run_views.cards[card] = "RIO21_R1"
        record_run(self.world, cards=(card,))

    @_step(
        Keyword.GIVEN,
        r'PACHA ran the model after the import of card (?P<card>\w+) of "Monitoreo 2026" on 14 '
        r"September 2026",
    )
    def a_run_after_an_import(self, card: str) -> None:
        """Record the run that nobody started, over 200 sequences of the card."""
        sequences = new_sequences(200)
        run = record_run(
            self.world,
            cards=(self._card(card, sequences),),
            covered_sequences=sequences,
            started_at=_on(9, 14),
            ended_at=_on(9, 14) + dt.timedelta(minutes=9),
            media_not_read=3,
            model_uses=(use_of(self._detector()),),
        )
        self.runs["import"] = run
        self.world.run_views.proposals[run] = {sequence: [] for sequence in sequences}

    @_step(
        Keyword.GIVEN,
        r"that run wrote proposals for 200 sequences in about 9 minutes and could not read 3 "
        r"media",
    )
    def that_run_wrote_proposals(self) -> None:
        """Read what the step before arranged."""
        assert len(self.world.run_views.proposals[self.runs["import"]]) == 200

    @_step(
        Keyword.GIVEN,
        r'\w+ tested "MegaDetector v6" on the organisation\'s photos before 20 October 2026',
    )
    def the_detector_was_tested(self) -> None:
        """Keep the detector, which each later run records as tested."""
        self._detector()

    @_step(Keyword.GIVEN, r'"PACHA-Sierra v4" is the organisation\'s own model')
    def the_organisations_model(self) -> None:
        """Register the organisation's model."""
        self._classifier("PACHA-Sierra", "v4")

    @_step(
        Keyword.GIVEN,
        r'\w+ chose deployment (?P<deployment>\w+) of "Monitoreo 2026" and started run '
        r"(?P<run>inf-38) over it on 20 October 2026",
    )
    def a_run_over_a_deployment(self, deployment: str, run: str) -> None:
        """Record run inf-38, after the earlier computation of 40 of its sequences.

        An annotator's computer computed those 40 on opening them, in a run that names no scope,
        so the list never shows it (D-255).
        """
        sequences = new_sequences(1150)
        card = self._card(f"{deployment}_R2", sequences)
        record_run(
            self.world,
            cards=(),
            covered_sequences=sequences[:40],
            started_by=EXPERT,
            model_uses=(use_of(self._detector()),),
        )
        (chosen,) = [
            found for found, cards in self.world.scopes.deployments.items() if card in cards
        ]
        self.runs[run] = record_run(
            self.world,
            cards=(),
            deployments=(chosen,),
            covered_sequences=sequences,
            started_by=COORDINATOR,
            started_at=_on(10, 20),
            ended_at=_on(10, 20) + dt.timedelta(hours=1),
            model_uses=(
                use_of(self._detector()),
                use_of(self._classifier("SpeciesNet", "v4"), threshold=None, untested=True),
                use_of(self.models["PACHA-Sierra v4"], ModelUseRole.COMPARISON, threshold=None),
            ),
        )
        self.world.run_views.proposals[self.runs[run]] = {sequence: [] for sequence in sequences}

    @_step(
        Keyword.GIVEN,
        r'run inf-38 used "MegaDetector v6" for the boxes at the detector\'s threshold of 0.2',
    )
    @_step(
        Keyword.GIVEN,
        r'run inf-38 used "SpeciesNet v4" for the species, with "PACHA-Sierra v4" beside it as '
        r"the comparison model",
    )
    @_step(
        Keyword.GIVEN,
        r"run inf-38 wrote proposals for 1,150 sequences and found no unreadable media",
    )
    @_step(Keyword.GIVEN, r"an annotator's computer had computed 40 of those sequences first")
    @_step(Keyword.GIVEN, r'\w+ tested "SpeciesNet v4" only after run inf-38')
    def what_run_38_recorded(self) -> None:
        """Read that the run's record already holds what the step states."""
        assert "inf-38" in self.runs

    @_step(
        Keyword.GIVEN,
        r'\w+ started run (?P<run>inf-39) over card (?P<card>\w+) of "Monitoreo 2026", which '
        r"waits behind training run 21",
    )
    def a_queued_run(self, run: str, card: str) -> None:
        """Record a queued run, and let the shell queue it behind a training run."""
        sequences = new_sequences(30)
        self.runs[run] = record_run(
            self.world,
            state=InferenceRunState.QUEUED,
            cards=(self._card(card, sequences),),
            sent_sequences=sequences,
            started_by=PRACTITIONER,
            model_uses=(use_of(self._detector()),),
        )
        self.world.run_views.shell[self.runs[run]] = ShellRun(
            computer=_OTHER_LAPTOP,
            computer_name="Practitioner's laptop",
            sequences_done=0,
            estimated_end=None,
            queued_behind=TrainingRunId(uuid.UUID(int=21)),
        )

    @_step(
        Keyword.GIVEN,
        r"a power cut stopped run (?P<run>inf-40), over card (?P<card>\w+) on (?P<laptop>\w+'s "
        r"laptop), after 260 of its 400 sequences",
    )
    def a_power_cut(self, run: str, card: str, laptop: str) -> None:
        """Start the run on the real line, give boxes on 260 media and cut the power."""
        self._detector()
        imported = self.world.import_card([1] * 400)
        self._name_card(imported.card, card)
        self.world.service.start_inference_run(COORDINATOR, request_over(imported))
        sheet = self.world.worker.submitted[-1]
        for medium in sheet.media_paths[:260]:
            self.world.runs.receive(Detected(subject=sheet.subject, medium=medium, boxes=()))
        self.world.runs.deliver()
        started = InferenceRunId(uuid.UUID(sheet.subject))
        self.runs[run] = started
        self.world.restart()
        interrupt(self.world, started)
        self.world.run_views.shell[started] = ShellRun(
            computer=KEY,
            computer_name=laptop,
            sequences_done=260,
            estimated_end=None,
            queued_behind=None,
        )

    @_step(
        Keyword.GIVEN,
        r'run (?P<run>inf-41), over card (?P<card>\w+) of "Monitoreo 2026", failed with the '
        r"reason cancelled, since \w+ cancelled it three minutes after it started",
    )
    def a_cancelled_run(self, run: str, card: str) -> None:
        """Record a run over the deployment's card that the coordinator cancelled."""
        (found,) = [each for each, name in self.world.run_views.cards.items() if name == card]
        self.runs[run] = record_run(
            self.world,
            state=InferenceRunState.FAILED,
            stop_reason=StopReason.CANCELLED,
            cards=(found,),
            sent_sequences=self.world.scopes.cards[found],
            started_by=COORDINATOR,
            started_at=_on(10, 5),
            ended_at=_on(10, 5) + dt.timedelta(minutes=3),
            model_uses=(use_of(self._detector()),),
        )

    @_step(
        Keyword.WHEN,
        r'\w+ opens "Informe de ejecuciones del modelo" and asks for the runs over "Monitoreo '
        r'2026"',
    )
    def the_survey_is_asked_for(self) -> None:
        """List the runs over the survey."""
        self.made = len(self.world.outbox.waiting.made)
        self.rows = self._list(self._survey_coverage())

    @_step(
        Keyword.THEN,
        r'PACHA lists every run that covered sequences of "Monitoreo 2026", whatever scope it was '
        r"started with",
    )
    def every_run_of_the_survey(self) -> None:
        """Read the runs started by a card, by a deployment and after an import."""
        assert sorted(row.name for row in self.rows) == [
            "RIO03",
            "RIO11_R3",
            "RIO12_R2",
            "RIO14_R1",
        ]
        # A query by one deployment reaches the run over its card too, and no other run (D-325).
        (deployment,) = [
            found for found, name in self.world.run_views.deployments.items() if name == "RIO03"
        ]
        alone = RunCoverage(
            card=None, deployments=frozenset({deployment}), survey=None, batches=frozenset()
        )
        assert sorted(row.name for row in self._list(alone, failed=True)) == [
            "RIO03",
            "RIO03_R2",
        ]

    @_step(
        Keyword.THEN,
        r"the run after the import is named by its card (?P<card>\w+), shows PACHA as the one that "
        r"started it, 200 sequences in about 9 minutes and 3 unreadable media",
    )
    def the_run_after_the_import(self, card: str) -> None:
        """Read the row of the run that nobody started."""
        row = self._row(card)
        assert (row.started_by, row.sequences_with_proposals, row.duration, row.media_not_read) == (
            None,
            200,
            dt.timedelta(minutes=9),
            3,
        )

    @_step(
        Keyword.THEN,
        r"run inf-38 names deployment (?P<deployment>\w+) and shows (?P<person>\w+) as the one "
        r"that started it on 20 October 2026",
    )
    def run_38_names_its_deployment(self, deployment: str, person: str) -> None:
        """Read the row's name, person and date."""
        row = self._row(deployment)
        assert (row.started_by, row.made_on) == (person, dt.date(2026, 10, 20))

    @_step(
        Keyword.THEN,
        r'run inf-38 shows "MegaDetector v6" at the threshold of 0.2, "SpeciesNet v4", and '
        r'"PACHA-Sierra v4" as the comparison model',
    )
    def run_38_names_its_models(self) -> None:
        """Read each model of the row with its role and threshold."""
        shown = [
            (f"{used.model_name} {used.model_version}", used.role, used.detection_threshold)
            for used in self._row("RIO03").models
        ]
        assert sorted(shown) == [
            ("MegaDetector v6", ModelUseRole.CURRENT, 0.2),
            ("PACHA-Sierra v4", ModelUseRole.COMPARISON, None),
            ("SpeciesNet v4", ModelUseRole.CURRENT, None),
        ]

    @_step(
        Keyword.THEN,
        r"run inf-38 shows 1,150 sequences with proposals and 40 of them counted apart",
    )
    def run_38_counts(self) -> None:
        """Read the two counts."""
        row = self._row("RIO03")
        assert (row.sequences_with_proposals, row.sequences_not_used) == (1150, 40)

    @_step(
        Keyword.THEN,
        r'"MegaDetector v6" and "PACHA-Sierra v4" show no mark, and "SpeciesNet v4" shows '
        r'"sin probar"',
    )
    def only_speciesnet_is_untested(self) -> None:
        """Read the untested mark of each model."""
        marks = {used.model_name: used.untested_when_run for used in self._row("RIO03").models}
        assert marks == {"MegaDetector": False, "PACHA-Sierra": False, "SpeciesNet": True}

    @_step(
        Keyword.THEN,
        r'run inf-39 shows "En cola" behind training run 21 and no duration yet',
    )
    def run_39_waits(self) -> None:
        """Read the row, and the run that it waits behind."""
        row = self._row("RIO14_R1")
        assert (row.state, row.duration, row.progress) == (InferenceRunState.QUEUED, None, None)
        summary = self.world.service.get_inference_run(COORDINATOR, self.runs["inf-39"])
        assert summary is not None
        assert summary.queued_behind == uuid.UUID(int=21)

    @_step(Keyword.THEN, r'run inf-40 shows "Interrumpida" with "Reintentar" on \w+\'s laptop')
    def run_40_offers_a_retry(self) -> None:
        """Read the interrupted row on the computer that ran it."""
        row = self._row("RIO12_R2")
        assert (row.state, row.retry_offered, row.ran_on) == (
            InferenceRunState.INTERRUPTED,
            True,
            None,
        )

    @_step(
        Keyword.THEN, r"PACHA hides run inf-41 and every other failed run until \w+ asks for them"
    )
    def failed_runs_are_hidden(self) -> None:
        """Read that the list without failed runs omits it, and the list with them holds it."""
        assert all(row.state is not InferenceRunState.FAILED for row in self.rows)
        with_failed = self._list(self._survey_coverage(), failed=True)
        assert [row.name for row in with_failed if row not in self.rows] == ["RIO03_R2"]

    @_step(Keyword.THEN, r"PACHA records nothing")
    def pacha_records_nothing(self) -> None:
        """Read that no record joined those made before the list was asked for."""
        assert len(self.world.outbox.waiting.made) == self.made

    @_step(Keyword.WHEN, r"\w+ opens the same list on his laptop")
    def the_list_on_another_laptop(self) -> None:
        """List the same runs on a computer that ran none of them."""
        self.rows = self._list(self._survey_coverage(), here=_OTHER_LAPTOP)

    @_step(
        Keyword.THEN,
        r"the row of run inf-40 names (?P<laptop>\w+'s laptop) in place of \"Reintentar\"",
    )
    def run_40_names_its_computer(self, laptop: str) -> None:
        """Read the computer in place of the retry."""
        row = self._row("RIO12_R2")
        assert (row.retry_offered, row.ran_on) == (False, laptop)

    @_step(Keyword.THEN, r'"SpeciesNet v4" still shows "sin probar" on run inf-38')
    def speciesnet_is_still_untested(self) -> None:
        """Read the mark that the run recorded (D-835)."""
        (used,) = [used for used in self._row("RIO03").models if used.model_name == "SpeciesNet"]
        assert used.untested_when_run

    @_step(Keyword.WHEN, r'\w+ presses "Reintentar" on run inf-40')
    def the_run_is_retried(self) -> None:
        """Retry the interrupted run."""
        self.world.service.retry_inference_run(COORDINATOR, self.runs["inf-40"])

    @_step(Keyword.THEN, r"Run inference continues run inf-40 from sequence 261")
    def the_run_continues(self) -> None:
        """Read that the run is running, with a sheet of the 140 media after the 260th."""
        summary = self.world.service.get_inference_run(COORDINATOR, self.runs["inf-40"])
        assert summary is not None
        assert summary.state is InferenceRunState.RUNNING
        first, resumed = self.world.worker.submitted[0], self.world.worker.submitted[-1]
        assert resumed.media_paths == first.media_paths[260:]

    @_step(
        Keyword.GIVEN,
        r"run (?P<run>inf-36), over the 2025 survey, failed on 12 October 2026 when \w+'s laptop "
        r"ran out of memory on a long clip",
    )
    @_step(
        Keyword.GIVEN,
        r"run (?P<run>inf-36) failed on 12 October 2026, when \w+'s laptop ran out of memory on a "
        r"long clip",
    )
    def a_run_out_of_memory(self, run: str) -> None:
        """Record a failed run over the survey of 2025, stopped for lack of memory."""
        survey = SurveyId(uuid.uuid4())
        self.world.run_views.surveys[survey] = "Monitoreo 2025"
        self.world.scopes.surveys[survey] = ()
        self.runs[run] = record_run(
            self.world,
            state=InferenceRunState.FAILED,
            stop_reason=StopReason.OUT_OF_GRAPHICS_MEMORY,
            cards=(),
            survey=survey,
            sent_sequences=new_sequences(4),
            started_at=_on(10, 12),
            ended_at=_on(10, 12) + dt.timedelta(minutes=20),
            model_uses=(use_of(self._detector()),),
        )

    @_step(
        Keyword.GIVEN,
        r"\w+, a coordinator, cancelled run (?P<run>inf-41), over card (?P<card>\w+), in October "
        r"2026, three minutes after it started",
    )
    def a_run_cancelled_in_october(self, run: str, card: str) -> None:
        """Record the cancelled run over its card."""
        self._card(card, new_sequences(5))
        self.a_cancelled_run(run, card)

    @_step(
        Keyword.GIVEN,
        r"run (?P<run>inf-38), made on 20 October 2026 over deployment (?P<deployment>\w+), did "
        r"not fail",
    )
    def a_finished_run_in_october(self, run: str, deployment: str) -> None:
        """Record a finished run over the deployment of the cancelled run's card."""
        (chosen,) = [
            found for found, name in self.world.run_views.deployments.items() if name == deployment
        ]
        self.runs[run] = record_run(
            self.world,
            cards=(),
            deployments=(chosen,),
            started_at=_on(10, 20),
            ended_at=_on(10, 20) + dt.timedelta(hours=1),
            model_uses=(use_of(self._detector()),),
        )

    @_step(Keyword.WHEN, r"\w+, an ML practitioner, asks for the runs made in October 2026")
    def october_is_asked_for(self) -> None:
        """List the runs of the month."""
        self.made = len(self.world.outbox.waiting.made)
        self.asked = (None, _OCTOBER)
        self.rows = self._list()

    @_step(Keyword.WHEN, r"\w+ asks for the failed runs too")
    def the_failed_runs_are_asked_for(self) -> None:
        """List the same month with the failed runs."""
        self.failed_rows = self._list(failed=True)

    @_step(
        Keyword.THEN,
        r"PACHA adds run inf-36, marked failed because \w+'s laptop ran out of memory on a long "
        r"clip",
    )
    def run_36_is_added(self) -> None:
        """Read the run's reason, the code that the screen words."""
        (added,) = [row for row in self.failed_rows if row.name == "Monitoreo 2025"]
        assert added not in self.rows
        assert (added.state, added.failure_reason) == (
            InferenceRunState.FAILED,
            StopReason.OUT_OF_GRAPHICS_MEMORY,
        )

    @_step(Keyword.THEN, r"PACHA adds run inf-41, marked failed with the reason cancelled")
    def run_41_is_added(self) -> None:
        """Read the cancelled run's reason."""
        (added,) = [row for row in self.failed_rows if row.name == "RIO03_R2"]
        assert added not in self.rows
        assert (added.state, added.failure_reason) == (InferenceRunState.FAILED, "cancelada")

    @_step(
        Keyword.THEN, r"run inf-38 and the other runs that did not fail stay listed as they were"
    )
    def the_others_stay(self) -> None:
        """Read that the longer list keeps each row of the shorter one."""
        assert [row.name for row in self.rows] == ["RIO03"]
        assert [row for row in self.failed_rows if row.state is not InferenceRunState.FAILED] == (
            self.rows
        )

    @_step(Keyword.GIVEN, r'"PACHA-Sierra v4" did not exist in September')
    def a_model_of_october(self) -> None:
        """Register the model, and record a September run without it and an October run with it."""
        sierra = self._classifier("PACHA-Sierra", "v4")
        card = self._card("RIO11_R3", new_sequences(3))
        for month, uses in (
            (9, (use_of(self._detector()),)),
            (10, (use_of(self._detector()), use_of(sierra, threshold=None))),
        ):
            record_run(self.world, cards=(card,), started_at=_on(month, 14), model_uses=uses)

    @_step(
        Keyword.WHEN,
        r'\w+, an ML practitioner, asks for the runs with "PACHA-Sierra v4" in September',
    )
    def september_with_the_model(self) -> None:
        """List the month's runs that used the model."""
        self.asked = (self.models["PACHA-Sierra v4"], _SEPTEMBER)
        self.rows = self._list()

    @_step(Keyword.GIVEN, r"no other run was made on 12 October 2026")
    def another_day_has_a_run(self) -> None:
        """Record a run of the next day, which the day's list must leave out."""
        card = self._card("RIO11_R3", new_sequences(3))
        record_run(
            self.world,
            cards=(card,),
            started_at=_on(10, 13),
            model_uses=(use_of(self._detector()),),
        )

    @_step(Keyword.WHEN, r"\w+, an ML practitioner, asks for the runs made on 12 October 2026")
    def one_day_is_asked_for(self) -> None:
        """List the runs of the day."""
        day = dt.date(2026, 10, 12)
        self.asked = (None, Period(start=day, end=day))
        self.rows = self._list()

    @_step(Keyword.THEN, r"PACHA shows an empty list")
    def the_list_is_empty(self) -> None:
        """Read that no row was shown."""
        assert not self.rows

    @_step(Keyword.THEN, r"PACHA says that 1 failed run matches and is hidden")
    def one_failed_run_is_hidden(self) -> None:
        """Read the count of the failed runs that the filters match."""
        model, period = self.asked
        count = self.world.service.count_failed_inference_runs(PRACTITIONER, None, model, period)
        assert count == 1

    @_step(Keyword.THEN, r"PACHA offers to show it")
    def the_hidden_run_can_be_shown(self) -> None:
        """Read that asking for the failed runs adds the one."""
        assert [row.name for row in self._list(failed=True)] == ["Monitoreo 2025"]


@contextmanager
def open_world(folder: Path) -> Iterator[ReportWorld]:
    """Open the laptops in the folder; the cloud store accepts each act at once."""
    with ModelsWorld.open(folder, accepting=True) as world:
        world.run_views.people = {COORDINATOR: "A coordinator", PRACTITIONER: "A practitioner"}
        yield ReportWorld(world)
