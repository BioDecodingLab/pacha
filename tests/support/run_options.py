"""The fake views behind the lists that a person picks a run's scope and models from.

``FakeOptionViews`` serves ``OptionViews`` with the rows that a test puts in it. The helpers make
one row each, with invented codes and fresh identifiers.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Set as AbstractSet

from pacha.models.run_options import HeldBatchOption
from pacha.shared_kernel.dtos import BatchOption, CardOption, DeploymentOption, Period
from pacha.shared_kernel.enumerations import FieldReaders
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    CardId,
    DeploymentId,
    ObservationFieldId,
)
from pacha.shared_kernel.values import FieldNameReading


@dataclasses.dataclass
class FakeOptionViews:
    """What the other modules hold for the lists, as a test arranges it.

    Attributes:
        cards: The imported cards.
        deployments: The deployments that nobody deleted.
        batches: The annotation batches that nobody deleted.
        fields: Every field that Annotation holds, whether or not a model serves it.
    """

    cards: list[CardOption] = dataclasses.field(default_factory=list)
    deployments: list[DeploymentOption] = dataclasses.field(default_factory=list)
    batches: list[HeldBatchOption] = dataclasses.field(default_factory=list)
    fields: list[FieldNameReading] = dataclasses.field(default_factory=list)

    def imported_cards(self) -> list[CardOption]:
        """Give the cards in the order that the test put them."""
        return list(self.cards)

    def live_deployments(self) -> list[DeploymentOption]:
        """Give the deployments in the order that the test put them."""
        return list(self.deployments)

    def annotation_batches(self) -> list[HeldBatchOption]:
        """Give the batches in the order that the test put them."""
        return list(self.batches)

    def fields_named(self, fields: AbstractSet[ObservationFieldId]) -> list[FieldNameReading]:
        """Give the fields asked for that the test put."""
        return [field for field in self.fields if field.field in fields]


def card_option(label: str, number: int = 1) -> CardOption:
    """Give the row of an imported card whose identifier holds the given number."""
    days = Period(start=dt.date(2030, 5, 5), end=dt.date(2030, 6, 20))
    return CardOption(
        card=CardId(uuid.UUID(int=number)),
        label=label,
        deployment=DeploymentId(uuid.UUID(int=900)),
        period=days,
    )


def deployment_option(code: str, number: int = 1) -> DeploymentOption:
    """Give the row of a deployment whose identifier holds the given number."""
    return DeploymentOption(
        deployment=DeploymentId(uuid.UUID(int=number)),
        code=code,
        station="ZZZ01",
        surveys=frozenset(),
    )


def held_batch(code: str, number: int = 1, *, coordinators_only: bool = False) -> HeldBatchOption:
    """Give an annotation batch over one card, whose identifier holds the given number."""
    option = BatchOption(
        batch=BatchId(uuid.UUID(int=number)),
        code=BatchCode(code),
        cards=frozenset({CardId(uuid.UUID(int=901))}),
    )
    return HeldBatchOption(option, coordinators_only=coordinators_only)


def job_field(
    job: ObservationFieldId, name: str, readers: FieldReaders = FieldReaders.EVERY_MEMBER
) -> FieldNameReading:
    """Give the name of a job's field, which every member may read unless a test says otherwise."""
    return FieldNameReading(field=job, name=name, readers=readers)
