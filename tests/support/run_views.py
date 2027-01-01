"""The fake views behind the queries on inference runs, and a helper that records a run.

``FakeRunViews`` serves ``RunViews``, ``PlanViews`` and ``JobKitReader`` with what a test puts in
it. ``record_run`` writes a run through the outbox and the real subscriber, so the queries read
the rows that a record makes.
"""

import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Collection, Sequence
from typing import TYPE_CHECKING

from pacha.models.run_bodies import InferenceRunBody, ModelUseBody
from pacha.models.run_ports import HeavyRun, PlanSettings, ScopeMedium, ShellRun
from pacha.shared_kernel.dtos import JobKit, TrackProposalView
from pacha.shared_kernel.enumerations import Hardware, InferenceRunState, ModelUseRole
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    InferenceRunId,
    MediaId,
    ModelId,
    PersonId,
    SequenceId,
    SurveyId,
)

if TYPE_CHECKING:
    from tests.support.models import ModelsWorld


_SETTINGS = PlanSettings(
    hardware=Hardware.PROCESSOR, time_limit=dt.timedelta(hours=8), frame_stride=5
)


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field for each thing that a view gives.
class FakeRunViews:
    """What the other modules hold of the inference runs, as a test arranges it.

    Attributes:
        shell: What the shell knows of each run's task.
        cards: The name of each card.
        deployments: The name of each deployment.
        surveys: The name of each survey.
        batches: The code of each batch.
        people: The display name of each person.
        proposals: What each run proposed on the tracks of each sequence.
        plan_settings: The hardware and the organisation's settings of runs.
        media: The media of each sequence; a sequence left out has one medium of 1 MB.
        seconds_per_medium: How long the detector takes on one medium.
        tail: The run that a new run would wait behind.
        restricted: The people whose storage account opens a restricted folder.
        kits: The job kit of each run.
    """

    shell: dict[InferenceRunId, ShellRun] = dataclasses.field(default_factory=dict)
    cards: dict[CardId, str] = dataclasses.field(default_factory=dict)
    deployments: dict[DeploymentId, str] = dataclasses.field(default_factory=dict)
    surveys: dict[SurveyId, str] = dataclasses.field(default_factory=dict)
    batches: dict[BatchId, str] = dataclasses.field(default_factory=dict)
    people: dict[PersonId, str] = dataclasses.field(default_factory=dict)
    proposals: dict[InferenceRunId, dict[SequenceId, list[TrackProposalView]]] = dataclasses.field(
        default_factory=dict
    )
    plan_settings: PlanSettings = dataclasses.field(default_factory=lambda: _SETTINGS)
    media: dict[SequenceId, list[ScopeMedium]] = dataclasses.field(default_factory=dict)
    seconds_per_medium: float = 1.0
    tail: HeavyRun | None = None
    restricted: set[PersonId] = dataclasses.field(default_factory=set)
    kits: dict[InferenceRunId, JobKit] = dataclasses.field(default_factory=dict)

    def shell_run(self, run: InferenceRunId) -> ShellRun | None:
        """Give what the test put for the run's task."""
        return self.shell.get(run)

    def card_names(self, cards: Collection[CardId]) -> list[str]:
        """Name the cards."""
        return [self.cards[card] for card in cards]

    def deployment_names(self, deployments: Collection[DeploymentId]) -> list[str]:
        """Name the deployments."""
        return [self.deployments[deployment] for deployment in deployments]

    def survey_name(self, survey: SurveyId) -> str:
        """Name the survey."""
        return self.surveys[survey]

    def batch_codes(self, batches: Collection[BatchId]) -> list[str]:
        """Give the codes of the batches."""
        return [self.batches[batch] for batch in batches]

    def display_name(self, person: PersonId) -> str:
        """Name the person."""
        return self.people[person]

    def proposed_sequence_count(self, run: InferenceRunId) -> int:
        """Count the sequences that hold a proposal of the run."""
        return len(self.proposals.get(run, {}))

    def track_proposals(self, run: InferenceRunId, sequence: SequenceId) -> list[TrackProposalView]:
        """List what the run proposed on the sequence."""
        return list(self.proposals.get(run, {}).get(sequence, ()))

    def settings(self) -> PlanSettings:
        """Give the settings."""
        return self.plan_settings

    def media_of(self, sequences: Sequence[SequenceId]) -> list[ScopeMedium]:
        """List the media of the sequences."""
        return [
            medium
            for sequence in sequences
            for medium in self.media.get(sequence, [one_medium(sequence)])
        ]

    def estimated_time(self, person: PersonId, detector: ModelId, media: int) -> dt.timedelta:
        """Estimate the time at the rate of the test."""
        del person, detector  # Every detector of a test runs at one rate.
        return dt.timedelta(seconds=self.seconds_per_medium * media)

    def queue_tail(self) -> HeavyRun | None:
        """Give the run that the test put ahead in the queue."""
        return self.tail

    def opens_restricted_folder(self, member: PersonId) -> bool:
        """Tell whether the test gave the person's account a restricted folder."""
        return member in self.restricted

    def kit_of(self, run: InferenceRunId) -> JobKit:
        """Give the kit that the test put for the run."""
        return self.kits[run]


def one_medium(sequence: SequenceId, size: float = 1.0) -> ScopeMedium:
    """Give a sequence one medium, of 1 MB unless the test says otherwise."""
    return ScopeMedium(MediaId(uuid.uuid5(sequence, "medium")), sequence, size)


def new_sequences(count: int) -> tuple[SequenceId, ...]:
    """Make the identifiers of as many sequences."""
    return tuple(SequenceId(uuid.uuid4()) for _ in range(count))


def use_of(
    model: ModelId,
    role: ModelUseRole = ModelUseRole.CURRENT,
    *,
    threshold: float | None = 0.2,
    untested: bool = False,
) -> ModelUseBody:
    """Give a model's use in a run."""
    return ModelUseBody(
        model=model, role=role, untested_when_run=untested, detection_threshold=threshold
    )


def record_run(world: "ModelsWorld", **fields: object) -> InferenceRunId:
    """Record a run through the outbox and the subscriber.

    The run is a Finished run over an invented card, with the organisation's settings and no
    model, unless the fields say otherwise.

    Args:
        world: The world of the test.
        **fields: The fields of ``InferenceRunBody`` that the test sets.

    Returns:
        The run.
    """
    now = world.clock.now()
    state = fields.get("state", InferenceRunState.FINISHED)
    assert isinstance(state, InferenceRunState)  # The tests pass the enumeration.
    ended = state in (InferenceRunState.FINISHED, InferenceRunState.FAILED)
    started = state is not InferenceRunState.QUEUED
    fields.setdefault("sent_sequences", fields.get("covered_sequences", ()))
    body = InferenceRunBody(
        id=InferenceRunId(uuid.uuid4()),
        state=state,
        started_at=now if started else None,
        ended_at=now + dt.timedelta(minutes=9) if ended else None,
        stop_reason=None,
        media_not_read=0,
        cards=(CardId(uuid.uuid4()),),
        sent_sequences=(),
        covered_sequences=(),
        started_by=None,
        model_uses=(),
    ).model_copy(update=fields)
    world.outbox.append(world.record("InferenceRun", json.loads(body.model_dump_json())))
    return body.id
