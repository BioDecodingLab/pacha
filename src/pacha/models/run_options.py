"""What an inference run may cover and which models it may use, as UC-33 and UC-40 offer them.

A person picks cards, deployments and batches before a run starts, and narrows the report of the
runs by the same things. The lists come from the views of the modules that own them (D-1038), and
the models from Models' own file. Each row reaches only a person whose role may see it.
"""

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Protocol

from pacha.models.rules import folded
from pacha.models.runs import JobChoice
from pacha.shared_kernel.dtos import (
    BatchOption,
    CardOption,
    DeploymentOption,
    InferenceOptions,
    JobOption,
    RegisteredModelRow,
)
from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.values import FieldNameReading


@dataclass(frozen=True, slots=True)
class HeldBatchOption:
    """An annotation batch as its owner holds it, before the roles of the person who asks count.

    Attributes:
        option: The batch's row of the list.
        coordinators_only: Whether the batch asks a field kept to coordinators, so only they may
            see it (D-1021).
    """

    option: BatchOption
    coordinators_only: bool


class OptionViews(Protocol):
    """What the choice of a run's scope and models reads from the modules that own it (D-1038).

    Media's CardView holds the cards, the Field register's DeploymentView the deployments, and
    Annotation's BatchView and FieldView the batches and the names of the jobs. No row carries a
    coordinate, a place or a field team, because an ML practitioner sees a deployment only by its
    code (D-354, D-672, D-675).
    """

    def imported_cards(self) -> list[CardOption]:
        """List every imported card.

        Returns:
            The cards, in no set order.
        """

    def live_deployments(self) -> list[DeploymentOption]:
        """List every deployment that nobody deleted.

        Returns:
            The deployments, in no set order.
        """

    def annotation_batches(self) -> list[HeldBatchOption]:
        """List every annotation batch that nobody deleted, with the cards of its sequences.

        Returns:
            The batches, in no set order, complete and cancelled ones included. Each one names the
            cards of every sequence that it ever held, because a complete batch holds none.
        """

    def fields_named(self, fields: AbstractSet[ObservationFieldId]) -> list[FieldNameReading]:
        """Name the fields that models serve, with who may read each.

        Args:
            fields: The fields.

        Returns:
            One reading for each of them that this computer holds, in no set order.
        """


class RunOptions:
    """Puts together the lists that a person picks from before a run and in the report of runs."""

    def __init__(self, views: OptionViews) -> None:
        """Keep the views of the other modules.

        Args:
            views: The cards, deployments, batches and fields that other modules hold.
        """
        self._views = views

    def offered_to(
        self,
        roles: AbstractSet[Role],
        models: Sequence[RegisteredModelRow],
        choices: Sequence[JobChoice],
    ) -> InferenceOptions:
        """Give the lists that a person with some roles may pick from.

        Args:
            roles: The person's roles in force.
            models: The rows of the list of models, in its order.
            choices: The current and the comparison model of each job that has one.

        Returns:
            The cards, deployments, batches and jobs, each list in the order of its label, code or
            name, and the models in the order given.
        """
        coordinates = Role.COORDINATOR in roles
        cards = self._views.imported_cards()
        deployments = self._views.live_deployments()
        batches = [
            held.option
            for held in self._views.annotation_batches()
            if coordinates or not held.coordinators_only
        ]
        return InferenceOptions(
            cards=tuple(sorted(cards, key=lambda card: _place(card.label, card.card))),
            deployments=tuple(
                sorted(deployments, key=lambda each: _place(each.code, each.deployment))
            ),
            batches=tuple(sorted(batches, key=lambda batch: _place(batch.code, batch.batch))),
            models=tuple(models),
            jobs=self._jobs(models, choices, coordinates=coordinates),
        )

    def _jobs(
        self,
        models: Sequence[RegisteredModelRow],
        choices: Sequence[JobChoice],
        *,
        coordinates: bool,
    ) -> tuple[JobOption, ...]:
        """List the fields that a listed model serves or that have a model in use."""
        chosen = {choice.job: choice for choice in choices}
        # A new mapping can take a job from a model that is still the job's current one, so the
        # jobs in use join the jobs that the models serve (D-852).
        jobs = {job for model in models for job in model.jobs} | chosen.keys()
        readable = [
            field
            for field in self._views.fields_named(jobs)
            if coordinates or field.readers is FieldReaders.EVERY_MEMBER
        ]
        return tuple(
            _job_option(field, chosen.get(field.field))
            for field in sorted(readable, key=lambda each: _place(each.name, each.field))
        )


def _job_option(field: FieldNameReading, choice: JobChoice | None) -> JobOption:
    """Give the row of a job, whose models stay empty while no expert chose one."""
    return JobOption(
        job=field.field,
        name=field.name,
        current_model=None if choice is None else choice.current,
        comparison_model=None if choice is None else choice.comparison,
    )


def _place(text: str, identifier: object) -> tuple[str, str, str]:
    """Give the key that sorts a row by its text, without case and accents, then by identifier.

    The raw text comes before the identifier, so two texts that fold alike keep one order on every
    computer, as in the list of models.
    """
    return folded(text), text, str(identifier)
