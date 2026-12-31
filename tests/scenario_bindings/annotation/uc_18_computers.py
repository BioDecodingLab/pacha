"""The other computers that a scene of UC-18 opens beside Annotation's world."""

from collections.abc import Callable
from dataclasses import dataclass, field

from tests.support.exchange_world import Computer
from tests.support.notice_audience import FakeKeptActs
from tests.support.people_beside import PeopleBeside


@dataclass(frozen=True)
class Beside:
    """The computers that a scene opens beside Annotation's world, each at its first use.

    Attributes:
        people: Founds a computer of Synchronisation and membership, for the steps that change a
            person or read the outbox.
        exchange: Opens a computer with a fake cloud store, for the steps that synchronise.
        kept: Tells the shell which refused acts a coordinator may count.
    """

    people: Callable[[], PeopleBeside]
    exchange: Callable[[], Computer]
    kept: FakeKeptActs = field(default_factory=FakeKeptActs)
