"""Fakes for the views that the reads of a dataset version and of a card's results take.

The views of Synchronisation and membership, Annotation, the Field register and Media serve these
reads in PACHA. A test sets the answers it needs and leaves the rest to defaults that derive from
an identifier, so a scope of twenty stations needs no table of twenty names (D-1082: every name is
invented).
"""

import dataclasses
import datetime as dt
import enum
import uuid
from collections import Counter
from collections.abc import Collection, Mapping

from pacha.models.ports import HeldMediaReading, SequenceFacts, StationTexts, VersionAuthor
from pacha.shared_kernel.dtos import (
    AbsentMedia,
    BinnedMedia,
    CategoryCount,
    CategoryRef,
    MovedMedia,
    PrioritisationScope,
    SequenceLabel,
)
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    StationId,
)


class Absence(enum.Enum):
    """Why the cloud store or the shared folder no longer gives a held medium (UC-38 V2)."""

    AWAITING_RESTORE = enum.auto()
    LOST = enum.auto()
    IN_BIN = enum.auto()
    ERASED = enum.auto()
    RETAINED = enum.auto()


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One table for each answer a test sets.
class FakeVersionViews:
    """The author, fields, stations, answers and media that a dataset version's reads ask for.

    Attributes:
        authors: The name and role of each person at the time she saved a version.
        names: The name of each field.
        places: The texts of each station as the reader sees them.
        restricted: When each restricted field was marked.
        values: The category that each answer carries: its field and its value.
        now: The station that each moved medium stands at today, by its text.
        absent: How many held media are absent, or None for none.
        absences: Why each medium is absent; the counts of a version's held media then stand in
            place of ``absent``.
        erase_on: When the recycle bin erases the media that wait in it.
        people_media: The held media that show people.
        asked_by: The readers that the stations were asked for, in order.
    """

    authors: dict[PersonId, VersionAuthor] = dataclasses.field(default_factory=dict)
    names: dict[ObservationFieldId, str] = dataclasses.field(default_factory=dict)
    places: dict[StationId, StationTexts] = dataclasses.field(default_factory=dict)
    restricted: dict[ObservationFieldId, dt.datetime] = dataclasses.field(default_factory=dict)
    values: dict[ObservationId, tuple[ObservationFieldId, FieldValueId]] = dataclasses.field(
        default_factory=dict
    )
    now: dict[MediaId, str] = dataclasses.field(default_factory=dict)
    absent: AbsentMedia | None = None
    absences: dict[MediaId, Absence] = dataclasses.field(default_factory=dict)
    erase_on: dt.date = dt.date(2026, 12, 2)
    people_media: set[MediaId] = dataclasses.field(default_factory=set)
    asked_by: list[PersonId] = dataclasses.field(default_factory=list)

    def places_of(
        self, stations: Collection[StationId], reader: PersonId
    ) -> Mapping[StationId, StationTexts]:
        """Give the texts that the test set, or «ST», «localidad» and «hábitat» with the number."""
        self.asked_by.append(reader)
        return {station: self.places.get(station, _default_texts(station)) for station in stations}

    def author_of(self, person: PersonId, when: dt.datetime) -> VersionAuthor:
        """Give the author that the test set, or a coordinator named «Alma»."""
        del when  # The fake keeps one role for each person.
        return self.authors.get(person, VersionAuthor("Alma", Role.COORDINATOR))

    def field_names(
        self, fields: Collection[ObservationFieldId]
    ) -> Mapping[ObservationFieldId, str]:
        """Give each field's name, or «campo» with the identifier's number."""
        return {field: self.names.get(field, f"campo {field.int % 1000}") for field in fields}

    def restricted_among(
        self, fields: Collection[ObservationFieldId], since: dt.datetime
    ) -> frozenset[ObservationFieldId]:
        """Give the fields that the test marked restricted after the instant."""
        return frozenset(
            field for field in fields if field in self.restricted and self.restricted[field] > since
        )

    def category_counts(
        self, observations: Collection[ObservationId], fields: Collection[ObservationFieldId]
    ) -> tuple[CategoryCount, ...]:
        """Count the answers that carry each category of the target fields."""
        counts: dict[tuple[str, str], int] = {}
        for observation in observations:
            field, value = self.values.get(observation, (None, None))
            if field is not None and field in fields:
                key = (str(field), str(value))
                counts[key] = counts.get(key, 0) + 1
        return tuple(
            category_count(ObservationFieldId(_uuid(field)), value, examples)
            for (field, value), examples in sorted(counts.items())
        )

    def held_media(self, held: Mapping[MediaId, StationId]) -> HeldMediaReading:
        """Give the moved media, the absent count and the people that the test set."""
        return HeldMediaReading(
            moved=tuple(
                MovedMedia(
                    media=medium,
                    station_then=self.places.get(held[medium], _default_texts(held[medium])).name,
                    station_now=now,
                )
                for medium, now in sorted(self.now.items(), key=lambda item: str(item[0]))
                if medium in held
            ),
            absent=self._absent_of(held) if self.absences else self.absent,
            showing_people=sum(1 for medium in held if medium in self.people_media),
        )

    def _absent_of(self, held: Mapping[MediaId, StationId]) -> AbsentMedia | None:
        """Count each kind of absence among the held media, as a view of Media's rows does."""
        counts = Counter(kind for medium, kind in self.absences.items() if medium in held)
        if not counts:
            return None
        binned = counts[Absence.IN_BIN]
        return AbsentMedia(
            awaiting_restore=counts[Absence.AWAITING_RESTORE],
            lost=counts[Absence.LOST],
            in_bin=(BinnedMedia(count=binned, erase_on=self.erase_on),) if binned else (),
            erased=counts[Absence.ERASED],
            retained=counts[Absence.RETAINED],
        )


def category_count(field: ObservationFieldId, value: str, examples: int | None) -> CategoryCount:
    """Build the count of one category that only the examples of the answers fill."""
    return CategoryCount(
        category=CategoryRef(field=field, value=value),
        frames=None,
        crops=None,
        tracks=None,
        sequences=None,
        deployments=None,
        stations=None,
        examples=examples,
    )


def _uuid(text: str) -> uuid.UUID:
    """Read a UUID back from its text."""
    return uuid.UUID(text)


def _default_texts(station: StationId) -> StationTexts:
    """Name a station after the number in its identifier, as ``tests.support.datasets`` makes it."""
    number = station.int % 1000
    return StationTexts(name=f"ST{number:02d}", locality=f"localidad {number}", habitat="hábitat 1")


@dataclasses.dataclass
class FakeSequenceViews:
    """The sequences, cards, batches and proposals that the queries on results read.

    Attributes:
        sequences: The sequences of every scope with their deployments and cards.
        batches: The batch that holds each sequence, if one does.
        labels: What each run proposed, with the run that proposed it.
    """

    sequences: list[SequenceFacts] = dataclasses.field(default_factory=list)
    batches: dict[SequenceId, BatchId] = dataclasses.field(default_factory=dict)
    labels: list[tuple[InferenceRunId, SequenceLabel]] = dataclasses.field(default_factory=list)

    def in_scope(self, scope: PrioritisationScope) -> list[SequenceFacts]:
        """Give the sequences at the scope's deployments, or every sequence when it names none."""
        if not scope.deployments:
            return list(self.sequences)
        return [found for found in self.sequences if found.deployment in scope.deployments]

    def of_card(self, card: CardId) -> list[SequenceId]:
        """Give the sequences of the card."""
        return [found.sequence for found in self.sequences if found.card == card]

    def holding(self, sequences: Collection[SequenceId]) -> frozenset[BatchId]:
        """Give the batches that hold any of the sequences."""
        return frozenset(self.batches[found] for found in sequences if found in self.batches)

    def proposals_of(
        self, runs: Collection[InferenceRunId], sequences: Collection[SequenceId]
    ) -> list[SequenceLabel]:
        """Give what the runs proposed for the sequences."""
        return [label for run, label in self.labels if run in runs and label.sequence in sequences]
