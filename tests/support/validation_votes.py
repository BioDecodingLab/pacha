"""A season of random checks on which the four decision methods differ, for UC-47 V2.

The scenario gives how many of 412 sequences each method decides right. No single kind of vote
separates the four methods, so the season mixes the following ones, each on the type of
observation:

- Agreed: three reliable annotators give the reference, with or without a fourth who does not.
- Tied: two specialists give the reference and two weak annotators another value. The rule weighs
  a specialist more, and each model has learned who errs, while plain majority ties.
- Guessed: three annotators who guess give the reference and one reliable annotator does not. The
  rule and majority follow the three, and both models follow the reliable one.
- Confused: three annotators who always call a human a vehicle do so again. Only the hierarchical
  Dawid-Skene model, which learns who confuses what, finds the human.
- Missed: three reliable annotators err together, so every method errs.

The models learn who errs from 240 further sequences that arrived before the season and that no
check drew.
"""

import datetime as dt
import random
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from itertools import cycle
from sqlite3 import Connection
from typing import Final

from pacha.annotation.defaults import FieldRole
from pacha.annotation.domain import MediumFacts
from pacha.shared_kernel.enumerations import FileState, Role
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    PersonId,
    SequenceId,
)
from tests.support.answers import give_facts
from tests.support.calibration_fields import (
    Reply,
    add_replies,
    detect_animal,
    draw_at_random,
    start_experts_check,
    write_field,
)
from tests.support.clock import START
from tests.support.rule_contract import RuleScene

RELIABLE: Final = ("A1", "A2", "A3", "A4")
"""The annotators who give the reference on nearly every sequence."""

SPECIALISTS: Final = ("S1", "S2")
"""The specialists, whose answers weigh as an expert's."""

EXPERTS: Final = ("Valeria Montes", "Irene Vásquez", "Beatriz Lozano")
"""The experts who check the season blind."""

_MONTHS: Final = (
    (dt.datetime(2030, 8, 1, 8, tzinfo=dt.UTC), 128, 5),
    (dt.datetime(2030, 9, 1, 8, tzinfo=dt.UTC), 130, 4),
    (dt.datetime(2030, 10, 1, 8, tzinfo=dt.UTC), 154, 4),
)
"""Each month's start, its checked sequences and those that the rule decides wrong."""

_CHECKED_TOGETHER: Final = 100
"""The October sequences that the three experts all check."""

_DISSENTS: Final = (EXPERTS[0], *(EXPERTS[1],) * 2, *(EXPERTS[2],) * 5)
"""Who differs from the two others, on eight of those sequences."""


_SEED: Final = 6
"""The seed of the season's identifiers. The judge's own draw reads them, and a fixed seed repeats
the run; the season gives the counts of the scenario under any seed."""


@dataclass(frozen=True)
class _Kind:
    """One kind of vote: the reference and what each person gave before the draw, in order.

    A blank weighs less than an animal, so it takes a fourth annotator to become Final.
    """

    reference: str
    votes: Mapping[str, str]


_AGREED_ANIMAL: Final = _Kind("animal", {"A1": "animal", "A2": "animal", "A3": "animal"})
_DISPUTED_ANIMAL: Final = _Kind(
    "animal", {"A4": "human", "A1": "animal", "A2": "animal", "A3": "animal"}
)
_AGREED_BLANK: Final = _Kind("blank", dict.fromkeys(RELIABLE, "blank"))
_AGREED_HUMAN: Final = _Kind("human", {"A1": "human", "A2": "human", "A3": "human"})
_TIED_ANIMAL: Final = _Kind(
    "animal", {"B1": "blank", "B2": "blank", "S1": "animal", "S2": "animal"}
)
_TIED_HUMAN: Final = _Kind(
    "human", {"B1": "vehicle", "B2": "vehicle", "S1": "human", "S2": "human"}
)
_GUESSED: Final = _Kind("human", {"A1": "vehicle", "C1": "human", "C2": "human", "C3": "human"})
_CONFUSED: Final = _Kind("human", {"D1": "vehicle", "D2": "vehicle", "D3": "vehicle"})
_MISSED_ANIMAL: Final = _Kind("animal", dict.fromkeys(RELIABLE, "blank"))
_MISSED_HUMAN: Final = _Kind("human", {"A1": "animal", "A2": "animal", "A3": "animal"})

# The rule errs on 13 sequences: 3 missed animals, 6 missed humans and 4 confused ones.
_WRONG: Final = (*(_MISSED_ANIMAL,) * 3, *(_MISSED_HUMAN,) * 6, *(_CONFUSED,) * 4)
_RIGHT: Final = (
    *(_TIED_ANIMAL,) * 8,
    *(_TIED_HUMAN,) * 15,
    *(_GUESSED,) * 3,
    *(_DISPUTED_ANIMAL,) * 90,
    *(_AGREED_ANIMAL,) * 167,
    *(_AGREED_BLANK,) * 60,
    *(_AGREED_HUMAN,) * 56,
)


@dataclass
class ValidationSeason:
    """A founded organisation with a season of answers and the experts' checks on it.

    Attributes:
        rules: The founded organisation, with its coordinator and a sensitive species.
        people: Every annotator, specialist and expert, by name.
        values: The values of the type of observation, by their Camtrap DP term.
        minute: The minutes between one sequence of a month and the next.
        coordinator_expert: The coordinator who is Valeria, an expert too; a new expert by default.
        ids: Where the identifiers come from; the judge's own draw reads them, so a seed repeats it.
    """

    rules: RuleScene
    people: dict[str, PersonId] = field(default_factory=dict)
    values: dict[str, FieldValueId] = field(default_factory=dict)
    minute: int = 20
    coordinator_expert: PersonId | None = None
    ids: random.Random = field(
        default_factory=lambda: random.Random(_SEED),  # noqa: S311  # A seed repeats it.
        repr=False,
    )

    def answer_the_season(self) -> None:
        """Write the season, its draws, the experts' blind answers and the detector's boxes.

        The version of the season asks 90% of an ordinary field and the version in force now 95%.
        The rule in force therefore finds the disputed fields and the blanks less sure than it asks.
        """
        world = self.rules.world
        self.rules.change(1, ordinary_target=0.90, detector_blank_weight=1.0)
        self.values = {
            str(term): FieldValueId(uuid.UUID(str(value)))
            for value, term in world.rows(
                "SELECT id, camtrap_term FROM field_value WHERE field = ?",
                str(self.rules.field(FieldRole.OBSERVATION_TYPE)),
            )
        }
        with world.own.transaction() as connection:
            self._teach(connection)
            sequences = self._check(connection)
        self._see(sequences)
        world.minutes = _minutes_until(dt.datetime(2030, 11, 2, tzinfo=dt.UTC))
        self.rules.change(2, ordinary_target=0.95)

    def _next_id(self) -> uuid.UUID:
        return uuid.UUID(int=self.ids.getrandbits(128), version=4)

    def person(self, name: str) -> PersonId:
        """Give a person by name, who joins with her role at the first call.

        Args:
            name: The name.

        Returns:
            The person.
        """
        if name not in self.people:
            role = _role_of(name)
            person = self.coordinator_expert if name == EXPERTS[0] else None
            joined = person or PersonId(self._next_id())
            self.people[name] = self.rules.world.people.give(joined, role)
            self.rules.world.people.names[self.people[name]] = name
        return self.people[name]

    def _teach(self, connection: Connection) -> None:
        moment = dt.datetime(2030, 2, 1, tzinfo=dt.UTC)
        for number, kind in enumerate(_lessons()):
            self._write(connection, kind, moment + dt.timedelta(minutes=10 * number))

    def _check(self, connection: Connection) -> list[tuple[SequenceId, _Kind]]:
        wrong, right = iter(_WRONG), iter(_shuffled(_RIGHT))
        written: list[tuple[SequenceId, _Kind]] = []
        together: list[tuple[SequenceId, FieldOfASequenceId, _Kind]] = []
        species = iter(range(6))
        for start, held, errs in _MONTHS:
            for number in range(held):
                kind = next(wrong) if number < errs else next(right)
                at = start + dt.timedelta(minutes=self.minute * number)
                sequence, asked = self._write(connection, kind, at)
                written.append((sequence, kind))
                if start.month == 10 and number >= held - _CHECKED_TOGETHER:  # October.
                    together.append((sequence, asked, kind))
                    continue
                self._confirm(connection, asked, kind, at + dt.timedelta(minutes=9))
                if kind is _AGREED_ANIMAL and next(species, None) is not None:
                    self._name_two_species(connection, sequence, at)
        self._check_together(connection, together)
        return written

    def _write(
        self, connection: Connection, kind: _Kind, at: dt.datetime
    ) -> tuple[SequenceId, FieldOfASequenceId]:
        sequence = SequenceId(self._next_id())
        replies = [
            Reply(
                self.person(name),
                self.values[value],
                at + dt.timedelta(minutes=place),
                _role_of(name),
            )
            for place, (name, value) in enumerate(kind.votes.items())
        ]
        asked = self.rules.field(FieldRole.OBSERVATION_TYPE)
        return sequence, write_field(connection, sequence, asked, replies)

    def _confirm(
        self, connection: Connection, asked: FieldOfASequenceId, kind: _Kind, at: dt.datetime
    ) -> None:
        # One expert confirms what the rule decided. Three together overrule three annotators.
        draw_at_random(connection, asked, at)
        experts = EXPERTS if kind in _WRONG else EXPERTS[:1]
        add_replies(
            connection,
            asked,
            [
                Reply(
                    self.person(name),
                    self.values[kind.reference],
                    at + dt.timedelta(minutes=1 + place),
                    Role.EXPERT,
                )
                for place, name in enumerate(experts)
            ],
        )

    def _name_two_species(
        self, connection: Connection, sequence: SequenceId, at: dt.datetime
    ) -> None:
        # One annotator names the sensitive species, and everyone else an ordinary one, so only
        # the strict rule for any named sensitive species sends the field to the experts (D-948).
        ordinary, sensitive = FieldValueId(self._ordinary_species(connection)), self.rules.species
        given = {"A4": FieldValueId(sensitive), "S1": ordinary, "A1": ordinary, "A2": ordinary}
        replies = [
            Reply(self.person(name), value, at + dt.timedelta(minutes=place), _role_of(name))
            for place, (name, value) in enumerate(given.items())
        ]
        asked = write_field(connection, sequence, self.rules.field(FieldRole.SPECIES), replies)
        drawn = at + dt.timedelta(minutes=9)
        draw_at_random(connection, asked, drawn)
        checked = Reply(
            self.person(EXPERTS[0]), ordinary, drawn + dt.timedelta(minutes=1), Role.EXPERT
        )
        add_replies(connection, asked, [checked])

    def _ordinary_species(self, connection: Connection) -> uuid.UUID:
        ((species,),) = connection.execute(
            "SELECT id FROM species WHERE scientific_name = ?", ("Odocoileus inventus",)
        ).fetchall()
        return uuid.UUID(str(species))

    def _check_together(
        self,
        connection: Connection,
        together: list[tuple[SequenceId, FieldOfASequenceId, _Kind]],
    ) -> None:
        started = dt.datetime(2030, 10, 30, tzinfo=dt.UTC)
        organisation = self.rules.world.people.organisation
        drawn = {asked: sequence for sequence, asked, _ in together}
        experts = [self.person(name) for name in EXPERTS]
        start_experts_check(connection, organisation, drawn, experts, started)
        dissents: Iterator[str | None] = iter((*_DISSENTS, *(None,) * len(together)))
        for (_, asked, kind), dissenter in zip(together, dissents, strict=False):
            other = "vehicle" if kind.reference != "vehicle" else "human"
            add_replies(
                connection,
                asked,
                [
                    Reply(
                        self.person(name),
                        self.values[other if name == dissenter else kind.reference],
                        started + dt.timedelta(minutes=1 + place),
                        Role.EXPERT,
                    )
                    for place, name in enumerate(EXPERTS)
                ],
            )

    def _see(self, sequences: list[tuple[SequenceId, _Kind]]) -> None:
        # The detector misses 6 of the 268 animals, 2 by day and 4 at night. The annotators and
        # the detector both miss 3 of them.
        world = self.rules.world
        give_facts(world, [sequence for sequence, _ in sequences])
        animals = sorted(
            (each for each in sequences if each[1].reference == "animal"),
            key=lambda each: each[1] is not _MISSED_ANIMAL,
        )
        with world.own.transaction() as connection:
            for place, (sequence, _) in enumerate(animals):
                missed = place < 6  # The animals that the detector misses.
                night = 2 <= place < 6 + 83
                facts = world.reads.facts[sequence]
                photo = MediumFacts(state=FileState.AVAILABLE, is_night=night)
                world.reads.facts[sequence] = replace(facts, confidence=0.5, media=(photo,))
                # A box under the threshold in force is a miss too (D-965).
                detect_animal(connection, sequence, 0.1 if missed else 0.9)


def _role_of(name: str) -> Role:
    if name in EXPERTS:
        return Role.EXPERT
    return Role.SPECIALIST if name in SPECIALISTS else Role.ANNOTATOR


def _minutes_until(moment: dt.datetime) -> int:
    return int((moment - START).total_seconds() // 60)


def _shuffled(kinds: tuple[_Kind, ...]) -> list[_Kind]:
    # A step coprime with the number of sequences spreads every kind over the months, always in
    # the same order.
    step = 101
    return [kinds[(step * place) % len(kinds)] for place in range(len(kinds))]


def _lessons() -> Iterator[_Kind]:
    def with_reliable(reference: str, **others: str) -> _Kind:
        # The judge draws random checks from these sequences too. The specialists answer first,
        # so none of their answers follows a draw and passes for a check.
        given = dict.fromkeys((*SPECIALISTS, *RELIABLE), reference)
        return _Kind(reference, given | others)

    for _ in range(20):
        yield with_reliable("animal", B1="blank", B2="blank")
        yield with_reliable("human", B1="vehicle", B2="vehicle")
        yield with_reliable("blank", B1="blank", B2="animal")
        yield with_reliable("vehicle", B1="animal", B2="vehicle")
    for _ in range(10):
        yield with_reliable("animal", B1="animal", B2="animal")
        yield with_reliable("human", B1="human", B2="human")
    for _ in range(30):
        yield with_reliable("human", D1="vehicle", D2="vehicle", D3="vehicle")
        yield with_reliable("animal", D1="animal", D2="animal", D3="animal")
    terms = ("animal", "blank", "human", "vehicle")
    for number, reference in zip(range(80), cycle(terms), strict=False):
        guesses = {
            f"C{guesser}": terms[(number * (guesser + 2) // 3 + guesser) % len(terms)]
            for guesser in (1, 2, 3)
        }
        yield with_reliable(reference, **guesses)
