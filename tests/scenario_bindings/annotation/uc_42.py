"""The scenario binding of UC-42, Report on assignments, for the main flow, V2, E1 and E2.

The world wires the real service over a file of its own and arranges the rows that the
subscribers derive from the records of the cloud store: three batches, seven assignments and the
answers that they hold (``seeded_row``). The calendar of the scenario, today the 28th of
October 2026, shifts onto the fake clock, so a date in a step becomes the same number of days
before the clock's day.

Flow V2 asks ``get_answer_summary`` for the assignment that Assign batch opens on, the query
that its step file names, and checks that no assignment changes before she confirms there.
Flow E2 opens a second computer of Synchronisation, logs one exchange at 07:40 in its file
and asks its real service for the time.
"""

import datetime as dt
import hashlib
import json
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

from pacha.shared_kernel.dtos import (
    AnswerSummary,
    AssignmentFilter,
    AssignmentRow,
    BatchHistory,
    Period,
)
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    HandBackReason,
    ReadBy,
    Role,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import AssignmentId, ObservationFieldId, PersonId, SequenceId
from pacha.synchronisation.exchange_store import ExchangeOutcome
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.exchange_queries import key_of, log
from tests.support.founding import DETAILS, PLACE, FoundingWorld, access, founding_world
from tests.support.rows import seeded_row
from tests.support.take import Scene

_CALENDAR: Final = dt.date(2026, 10, 28)
"""The day that the scenario calls today."""

_OFFLINE: Final = re.compile(r"Celia, a coordinator, works at a field station without internet")
_OFFLINE_BATCH: Final = "RIO26-0625-a71f"
_LAST_EXCHANGE: Final = re.compile(
    r"her computer last synchronised at (?P<hour>\d\d):(?P<minute>\d\d)"
)
_HUGO_SILENT: Final = re.compile(
    r"Hugo, an annotator, has not answered batch (?P<code>\S+) for 16 days, past the notice of 14, "
    r"and his assignment is Being worked"
)
_IKER_DONE: Final = re.compile(
    r"Iker, an annotator, completed his assignment on batch (?P<code>\S+) and counted from the "
    r"wrong photos"
)
_READ_BY: Final = re.compile(
    r"Celia (?:opens \"Seguimiento del trabajo\" and )?asks for the "
    r"(?:assignments (?P<every>in every state|Being worked),|same assignments) read by "
    r"(?P<by>person|batch)"
)
_ASKS_BEING_WORKED: Final = "Celia asks for the assignments Being worked"
_OPENS_ASSIGN_BATCH: Final = re.compile(
    r"Celia asks to (?:replace (?P<replaced>Hugo) on his assignment|discard (?P<discarded>Iker)'s "
    r"answers from his Complete assignment)"
)
_CHOOSES: Final = "Celia chooses there to keep Iker's species answers and discard his counts"
_STARTS_IN_ASSIGN_BATCH: Final = re.compile(
    r"PACHA starts the (?P<act>replacement|discard) in Assign batch"
)
_IKER_STAYS: Final = (
    "Iker's assignment stays Complete, with his species answers and his counts still counting, "
    "until Celia confirms in Assign batch"
)
_AS_RECEIVED: Final = re.compile(
    r"PACHA shows them as her computer last received them, at (?P<time>\d\d:\d\d)"
)
_MONTHS: Final = {"September": 9, "October": 10}
_LIMIT: Final = dt.timedelta(days=14)
"""The days of the specialist's time limit, of which she has 4 left."""
_PEOPLE: Final = {
    "Celia": Role.COORDINATOR,
    "Alba": Role.ANNOTATOR,
    "Hugo": Role.ANNOTATOR,
    "Iker": Role.ANNOTATOR,
    "Noa": Role.ANNOTATOR,
    "Sara": Role.SPECIALIST,
    "Irene": Role.EXPERT,
    "Nuria": Role.EXPERT,
}
_DAY: Final = r"\d+ (?:September|October)"
_SHOWS: Final = re.compile(
    rf"PACHA shows that (?P<who>\w+) holds batch (?P<code>[\w-]+), issued by (?P<by>\w+)"
    rf"(?: from the offer)? on (?P<issued>{_DAY}), with (?:(?P<done>\d+) of (?P<total>\d+)"
    rf" sequences answered and )?(?:her|his) last answer on (?P<last>{_DAY})"
)
_PAST: Final = re.compile(
    r"PACHA marks (?P<who>\w+)'s assignment past the notice of (?P<days>\d+) days"
)
_UNMARKED: Final = re.compile(
    r"PACHA leaves (?P<who>\w+)'s assignment unmarked, (?P<days>\d+) days after her last answer"
)
_REVIEW: Final = re.compile(
    r"PACHA shows that (?P<who>\w+) holds the birds review batch, with (?P<done>\d+) of"
    r" (?P<total>\d+) doubtful fields answered and (?P<left>\d+) days left of her time limit"
)
_ESCALATION: Final = re.compile(
    rf"PACHA shows the escalation by (?P<who>\w+) on (?P<day>{_DAY}), with the mammals review"
    r" batch that its (?P<total>\d+) fields left and (?P<done>\d+) of the \d+ answered"
)
_HANDED: Final = re.compile(
    rf"batch (?P<code>[\w-]+) also shows that (?P<who>\w+) handed it back on (?P<day>{_DAY}),"
    r' with the reason that it was too hard for her and her note "(?P<note>[^"]+)"'
)
_IDENTIFIED: Final = re.compile(r"(?P<who>\w+), an? \w+, is identified")
_ALBA: Final = re.compile(
    rf"Alba, an annotator, took batch (?P<code>[\w-]+) from the offer on (?P<day>{_DAY})"
    r" and has answered (?P<done>\d+) of its (?P<total>\d+) sequences"
)
_ALBA_LAST: Final = re.compile(rf"Alba's last answer came on (?P<day>{_DAY})")
_HUGO: Final = re.compile(
    rf"Celia issued batch (?P<code>[\w-]+) to Hugo, an annotator, on (?P<day>{_DAY}), and"
    rf" Hugo's last answer came on (?P<last>{_DAY})"
)
_SARA: Final = re.compile(
    r"Sara, a specialist, holds the birds review batch, has answered (?P<done>\d+) of its"
    r" (?P<total>\d+) doubtful fields and has (?P<left>\d+) days left of her time limit"
)
_IRENE: Final = re.compile(
    r"Irene, an expert, escalated (?P<n>\d+) fields of the mammals review batch to Sara on"
    rf" (?P<day>{_DAY}), and Sara has answered (?P<done>\d+) of the \d+"
)
_NOA: Final = re.compile(
    rf"Noa, an annotator, handed batch (?P<code>[\w-]+) back on (?P<day>{_DAY}), because it was"
    r' too hard for her, with the note "(?P<note>[^"]+)"'
)
_NURIA: Final = re.compile(
    rf"the only Complete assignment of Nuria, an expert, was issued on (?P<issued>{_DAY})"
    rf" and became Complete on (?P<done>{_DAY})"
)
_UNCHANGED: Final = (
    "the notice for an assignment without answers is 14 days",
    "today is 28 October 2026, 8 days after Alba's last answer and 22 days after Hugo's",
)
"""The Given steps that arrange nothing: the notice reads its 14 days when no setting exists
(D-519), and the fake clock stands for the day that the scenario calls today."""


def _covered(sequences: list[SequenceId]) -> str:
    """Write the column that keeps the sequences an assignment covers, with no arrival yet."""
    return json.dumps({"sequences": [str(each) for each in sequences], "arrival": None})


@dataclass
class ReportWorld:  # pylint: disable=too-many-instance-attributes  # One world of the report.
    """A world with a coordinator, the people whose work she follows and their assignments.

    Attributes:
        scene: The wired module with the people it made.
        codes: The code of each batch, by the word that a step calls it.
        asked: The rows and histories that the last When step read, or None before any.
        recorded: How many records the outbox held before the last When step.
        alba_batch: The batch of Alba's assignment, which Noa handed back before her.
        alba_sequences: Its sequences.
        folder: The folder of the scenario.
        opened: The worlds that a step opens, closed with this one.
        assignments: The assignment of Hugo and of Iker in flow V2, by name.
        summaries: What Assign batch read of each of those two assignments, by name.
        office: The computer of Synchronisation that flow E2 asks for its last exchange.
    """

    scene: Scene
    codes: dict[str, str] = field(default_factory=dict)
    asked: tuple[list[AssignmentRow], list[BatchHistory]] | None = None
    recorded: int = 0
    alba_batch: str = ""
    alba_sequences: list[SequenceId] = field(default_factory=list)
    folder: Path = Path()
    opened: ExitStack = field(default_factory=ExitStack)
    assignments: dict[str, AssignmentId] = field(default_factory=dict)
    summaries: dict[str, AnswerSummary] = field(default_factory=dict)
    office: FoundingWorld | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with PartitionWorld.open(folder) as world, ExitStack() as opened:
            yield cls(Scene(world), folder=folder, opened=opened)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    # --- Arranging

    def _on(self, text: str) -> dt.date:
        """Turn a day of the scenario's calendar into the day of the fake clock."""
        day, month = text.split()
        shift = self.world.clock.now().date() - _CALENDAR
        return dt.date(2026, _MONTHS[month], int(day)) + shift

    def _moment(self, day: dt.date) -> str:
        """Write the moment at the clock's hour of a day, as the file keeps it."""
        at = dt.datetime.combine(day, self.world.clock.now().time(), tzinfo=dt.UTC)
        return at.isoformat(timespec="microseconds")

    def _person(self, name: str) -> PersonId:
        if name not in self.scene.people:
            person = self.scene.person(name, _PEOPLE[name])
            self.world.people.names[person] = name
        return self.scene.people[name]

    def _identify(self, name: str) -> None:
        """Make the person that a step names and say nothing of her."""
        self._person(name)

    def _batch(
        self, word: str, code: str, *, review: bool, count: int
    ) -> tuple[str, list[SequenceId]]:
        """Seed a batch of the sequences, keep its code by the word that a step calls it."""
        batch = str(uuid.uuid4())
        sequences = [SequenceId(uuid.uuid4()) for _ in range(count)]
        self.codes[word] = code
        with self.world.own.transaction() as connection:
            seeded_row(connection, "batch", id=batch, code=code, state="Open", on_offer=0)
            if review:
                seeded_row(connection, "review_batch", id=batch)
            else:
                held = json.dumps([str(each) for each in sequences])
                seeded_row(
                    connection, "annotation_batch", id=batch, sequences=held, recorded_fields="[]"
                )
        return batch, sequences

    def _assignment(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword each.
        self,
        holder: str,
        batch: str | None,
        sequences: list[SequenceId],
        *,
        kind: AssignmentKind,
        state: AssignmentState = AssignmentState.BEING_WORKED,
        issued: tuple[str, str],
        last_answer: str | None = None,
        time_limit: dt.timedelta | None = None,
    ) -> str:
        """Seed an assignment of a person, issued by a person on a day of the calendar."""
        assignment = str(uuid.uuid4())
        with self.world.own.transaction() as connection:
            seeded_row(
                connection,
                "assignment",
                id=assignment,
                issued_at=self._moment(self._on(issued[1])),
                kind=kind.value,
                state=state.value,
                holder=str(self._person(holder)),
                assigned_by=str(self._person(issued[0])),
                last_answer_at=None if last_answer is None else self._moment(self._on(last_answer)),
                time_limit=None
                if time_limit is None
                else time_limit // dt.timedelta(microseconds=1),
            )
            if batch is not None:
                covered = json.dumps(
                    {"sequences": [str(each) for each in sequences], "arrival": None}
                )
                seeded_row(
                    connection,
                    "batch_assignment",
                    id=assignment,
                    covered_sequences=covered,
                    batch=batch,
                )
        return assignment

    def _answers(
        self,
        who: str,
        assignment: str,
        rows: list[tuple[SequenceId, ObservationFieldId]],
    ) -> None:
        for sequence, observation_field in rows:
            self.scene.seed_answer(
                self._person(who),
                sequence,
                observation_field,
                assignment=AssignmentId(uuid.UUID(assignment)),
            )

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        text = step.text
        if text in _UNCHANGED:
            return
        arrangers: list[tuple[re.Pattern[str], Callable[[re.Match[str]], None]]] = [
            (_IDENTIFIED, lambda m: self._identify(m["who"])),
            (_ALBA, lambda m: self._alba(m["code"], m["day"], int(m["done"]), int(m["total"]))),
            (_ALBA_LAST, lambda m: self._set_last("Alba", m["day"])),
            (_HUGO, lambda m: self._hugo(m["code"], m["day"], m["last"])),
            (_SARA, lambda m: self._sara(int(m["done"]), int(m["total"]), int(m["left"]))),
            (_IRENE, lambda m: self._irene(int(m["n"]), m["day"], int(m["done"]))),
            (_NOA, lambda m: self._noa(m["day"], m["note"])),
            (_NURIA, lambda m: self._nuria(m["issued"], m["done"])),
            (_HUGO_SILENT, lambda m: self._hugo_silent(m["code"])),
            (_IKER_DONE, lambda m: self._iker(m["code"])),
            (_OFFLINE, lambda _: self._hugo_silent(_OFFLINE_BATCH)),
            (_LAST_EXCHANGE, lambda m: self._last_exchange(int(m["hour"]), int(m["minute"]))),
        ]
        for pattern, arrange in arrangers:
            if (found := pattern.fullmatch(text)) is not None:
                arrange(found)
                return
        self._unknown(step)

    def _hugo_silent(self, code: str) -> None:
        # The calendar's today is the 28th of October, so the 12th is the 16 days of the step.
        self._hugo(code, "8 October", "12 October")
        [row] = self.world.rows(
            "SELECT id FROM assignment WHERE holder = ?", str(self._person("Hugo"))
        )
        self.assignments["Hugo"] = AssignmentId(uuid.UUID(str(row[0])))

    def _iker(self, code: str) -> None:
        batch, sequences = self._batch("iker", code, review=False, count=2)
        assignment = self._assignment(
            "Iker",
            batch,
            sequences,
            kind=AssignmentKind.ANNOTATION,
            state=AssignmentState.COMPLETE,
            issued=("Celia", "8 October"),
            last_answer="12 October",
        )
        species, counts = (ObservationFieldId(uuid.uuid4()) for _ in range(2))
        self._answers(
            "Iker", assignment, [(each, asked) for each in sequences for asked in (species, counts)]
        )
        self.assignments["Iker"] = AssignmentId(uuid.UUID(assignment))

    def _last_exchange(self, hour: int, minute: int) -> None:
        folder = self.folder / "office"
        folder.mkdir()
        office = self.opened.enter_context(founding_world(folder))
        office.service.found_organisation(access(), PLACE, DETAILS)
        ended = dt.datetime.combine(
            self.world.clock.now().date(), dt.time(hour, minute), tzinfo=dt.UTC
        )
        log(office, (ended - dt.timedelta(minutes=1), ended), ExchangeOutcome.COMPLETED)
        self.office = office

    def _last_synchronised(self) -> dt.datetime | None:
        assert self.office is not None, "no step said when her computer last synchronised"
        return self.office.service.get_last_synchronisation_time(key_of(self.office))

    def _alba(self, code: str, day: str, done: int, total: int) -> None:
        batch, sequences = self._batch("alba", code, review=False, count=total)
        self.alba_batch = batch
        assignment = self._assignment(
            "Alba", batch, sequences, kind=AssignmentKind.ANNOTATION, issued=("Alba", day)
        )
        asked = ObservationFieldId(uuid.uuid4())
        self._answers("Alba", assignment, [(each, asked) for each in sequences[:done]])
        self.alba_sequences = sequences

    def _set_last(self, who: str, day: str) -> None:
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET last_answer_at = ? WHERE holder = ? AND state = ?",
                (
                    self._moment(self._on(day)),
                    str(self._person(who)),
                    AssignmentState.BEING_WORKED.value,
                ),
            )

    def _hugo(self, code: str, day: str, last: str) -> None:
        batch, sequences = self._batch("hugo", code, review=False, count=3)
        assignment = self._assignment(
            "Hugo",
            batch,
            sequences,
            kind=AssignmentKind.ANNOTATION,
            issued=("Celia", day),
            last_answer=last,
        )
        self._answers("Hugo", assignment, [(sequences[0], ObservationFieldId(uuid.uuid4()))])

    def _review_batch(
        self, word: str, code: str, count: int, *, left_on: str | None = None
    ) -> tuple[str, list[SequenceId], list[tuple[SequenceId, ObservationFieldId, str]]]:
        """Seed a review batch whose doubtful fields are one in each of the sequences.

        The batch still holds the fields, unless they left it on a day of the calendar.
        """
        batch, sequences = self._batch(word, code, review=True, count=count)
        period = {
            "start": self._moment(self._on("1 September")),
            "end": None if left_on is None else self._moment(self._on(left_on)),
        }
        observation_field = ObservationFieldId(uuid.uuid4())
        rows = []
        for sequence in sequences:
            self.world.give_field_of_a_sequence(sequence, observation_field)
            row = str(
                self.world.rows(
                    "SELECT id FROM field_of_a_sequence WHERE sequence = ?", str(sequence)
                )[0][0]
            )
            with self.world.own.transaction() as connection:
                seeded_row(
                    connection,
                    "held_field",
                    id=str(uuid.uuid4()),
                    held=int(left_on is None),
                    period=json.dumps(period),
                    review_batch=batch,
                    field_of_a_sequence=row,
                )
            rows.append((sequence, observation_field, row))
        return batch, sequences, rows

    def _sara(self, done: int, total: int, left: int) -> None:
        batch, sequences, rows = self._review_batch("birds", "RIO26-0701-bd01", total)
        issued = self._moment(self.world.clock.now().date() - (_LIMIT - dt.timedelta(days=left)))
        assignment = str(uuid.uuid4())
        with self.world.own.transaction() as connection:
            seeded_row(
                connection,
                "assignment",
                id=assignment,
                issued_at=issued,
                kind=AssignmentKind.REVIEW.value,
                state=AssignmentState.BEING_WORKED.value,
                holder=str(self._person("Sara")),
                assigned_by=str(self._person("Celia")),
                time_limit=_LIMIT // dt.timedelta(microseconds=1),
            )
            seeded_row(
                connection,
                "batch_assignment",
                id=assignment,
                batch=batch,
                covered_sequences=_covered(sequences),
            )
        self._answers("Sara", assignment, [(s, f) for s, f, _ in rows[:done]])

    def _irene(self, count: int, day: str, done: int) -> None:
        batch, _, rows = self._review_batch("mammals", "RIO26-0701-md02", count, left_on=day)
        escalation = self._assignment(
            "Sara", None, [], kind=AssignmentKind.ESCALATION, issued=("Irene", day)
        )
        with self.world.own.transaction() as connection:
            seeded_row(connection, "escalation", id=escalation, arrived=1)
            for _, _, row in rows:
                seeded_row(
                    connection,
                    "escalation_escalated_fields",
                    escalation=escalation,
                    field_of_a_sequence=row,
                )
        self._answers("Sara", escalation, [(s, f) for s, f, _ in rows[:done]])
        assert batch

    def _noa(self, day: str, note: str) -> None:
        assignment = self._assignment(
            "Noa",
            self.alba_batch,
            self.alba_sequences,
            kind=AssignmentKind.ANNOTATION,
            state=AssignmentState.HANDED_BACK,
            issued=("Noa", day),
        )
        closing = str(uuid.uuid4())
        with self.world.own.transaction() as connection:
            seeded_row(
                connection,
                "assignment_closing",
                id=closing,
                assignment=assignment,
                closed_at=self._moment(self._on(day)),
            )
            seeded_row(
                connection, "hand_back", id=closing, reason=HandBackReason.TOO_HARD.value, note=note
            )

    def _nuria(self, issued: str, done: str) -> None:
        batch, sequences = self._batch("nuria", "RIO25-0925-aa11", review=False, count=2)
        assignment = self._assignment(
            "Nuria",
            batch,
            sequences,
            kind=AssignmentKind.ANNOTATION,
            state=AssignmentState.COMPLETE,
            issued=("Nuria", issued),
        )
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET completed_at = ? WHERE id = ?",
                (self._moment(self._on(done)), assignment),
            )

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        coordinator = self._person("Celia")
        if (opened := _OPENS_ASSIGN_BATCH.fullmatch(step.text)) is not None:
            who = opened["replaced"] or opened["discarded"]
            self.summaries[who] = self.world.service.get_answer_summary(
                coordinator, self.assignments[who]
            )
            return
        if step.text == _CHOOSES:
            # She chooses in the window of Assign batch, which asks nothing of the core until
            # she confirms.
            return
        # The report records nothing from the moment she first asks for it, whatever she opens.
        self.recorded = len(self.world.outbox.appended)
        if (read := _READ_BY.fullmatch(step.text)) is not None:
            asked = AssignmentFilter(
                read_by=ReadBy.PERSON if read["by"] == "person" else ReadBy.BATCH,
                batch=None,
                person=None,
                state=None if read["every"] == "in every state" else AssignmentState.BEING_WORKED,
                period=None,
            )
        elif step.text == _ASKS_BEING_WORKED:
            asked = AssignmentFilter(
                read_by=ReadBy.PERSON,
                batch=None,
                person=None,
                state=AssignmentState.BEING_WORKED,
                period=None,
            )
        elif (
            month := re.fullmatch(
                r"Celia, a coordinator, asks for the assignments of Nuria that became Complete in "
                r"September",
                step.text,
            )
        ) is not None:
            del month
            asked = AssignmentFilter(
                read_by=ReadBy.PERSON,
                batch=None,
                person=self._person("Nuria"),
                state=AssignmentState.COMPLETE,
                period=Period(start=self._on("1 September"), end=self._on("30 September")),
            )
        else:
            self._unknown(step)
        service = self.world.service
        self.asked = (
            service.list_assignments(coordinator, asked),
            service.list_batch_histories(coordinator, asked),
        )

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        assert self.asked is not None, f"«{step.text}» comes before the report was asked for"
        rows, histories = self.asked
        text = step.text
        fixed = {
            "PACHA records nothing and offers no way to save the list as a file": (
                len(self.world.outbox.appended) == self.recorded
            ),
            "PACHA shows an empty list": rows == [],
            (
                "Noa's hand-back appears although her assignment is Handed back and Celia asked"
                " for Being worked"
            ): all(each.person != "Noa" for each in rows),
        }
        if text in fixed:
            return fixed[text]
        if (kept := self._kept(rows, text)) is not None:
            return kept
        checks: list[tuple[re.Pattern[str], Callable[[re.Match[str]], bool]]] = [
            (_SHOWS, lambda m: self._shows(rows, m)),
            (_PAST, lambda m: self._row(rows, m["who"], AssignmentKind.ANNOTATION).past_notice),
            (
                _UNMARKED,
                lambda m: not self._row(rows, m["who"], AssignmentKind.ANNOTATION).past_notice,
            ),
            (_REVIEW, lambda m: self._review_shows(rows, m)),
            (_ESCALATION, lambda m: self._escalation_shows(rows, m)),
            (_HANDED, lambda m: self._history_shows(histories, m)),
        ]
        for pattern, check in checks:
            if (found := pattern.fullmatch(text)) is not None:
                return check(found)
        return self._unknown(step)

    def _kept(self, rows: list[AssignmentRow], text: str) -> bool | None:
        """Read a Then step of flow V2 or E2, or give None for a step of another flow."""
        holds: bool | None = None
        if (started := _STARTS_IN_ASSIGN_BATCH.fullmatch(text)) is not None:
            who, answers = ("Hugo", 1) if started["act"] == "replacement" else ("Iker", 4)
            shown = self.summaries.get(who)
            holds = shown is not None and shown.answer_count == answers
        elif text == "the report itself records nothing":
            holds = len(self.world.outbox.appended) == self.recorded
        elif text == "Hugo's assignment stays Being worked until Celia confirms in Assign batch":
            holds = self._state("Hugo") == AssignmentState.BEING_WORKED.value
        elif text == _IKER_STAYS:
            summary = self.world.service.get_answer_summary(
                self.scene.people["Celia"], self.assignments["Iker"]
            )
            complete = self._state("Iker") == AssignmentState.COMPLETE.value
            holds = complete and summary.answer_count == 4
        elif (received := _AS_RECEIVED.fullmatch(text)) is not None:
            last = self._last_synchronised()
            holds = (
                last is not None
                and f"{last:%H:%M}" == received["time"]
                and any(each.person == "Hugo" for each in rows)
            )
        elif text == "PACHA says that their states and progress may have changed since":
            # The window says it under the time: the time is all that the core owes it.
            last = self._last_synchronised()
            holds = last is not None and last < self.world.clock.now()
        return holds

    def _state(self, who: str) -> str:
        [row] = self.world.rows(
            "SELECT state FROM assignment WHERE id = ?", str(self.assignments[who])
        )
        return str(row[0])

    def _shows(self, rows: list[AssignmentRow], shown: re.Match[str]) -> bool:
        row = self._row(rows, shown["who"], AssignmentKind.ANNOTATION)
        by = shown["who"] if shown["by"] == "herself" else shown["by"]
        progress = None if shown["done"] is None else (int(shown["done"]), int(shown["total"]))
        return (
            row.batch == shown["code"]
            and row.issued_by == by
            and row.issued_on == self._on(shown["issued"])
            and row.last_answer_on == self._on(shown["last"])
            and (progress is None or (row.progress.answered, row.progress.total) == progress)
        )

    def _review_shows(self, rows: list[AssignmentRow], review: re.Match[str]) -> bool:
        row = self._row(rows, review["who"], AssignmentKind.REVIEW)
        return (
            row.batch == self.codes["birds"]
            and (row.progress.answered, row.progress.total)
            == (int(review["done"]), int(review["total"]))
            and row.time_left == dt.timedelta(days=int(review["left"]))
        )

    def _escalation_shows(self, rows: list[AssignmentRow], shown: re.Match[str]) -> bool:
        row = self._row(rows, "Sara", AssignmentKind.ESCALATION)
        return (
            row.issued_by == shown["who"]
            and row.issued_on == self._on(shown["day"])
            and row.escalated_from == self.codes["mammals"]
            and (row.progress.answered, row.progress.total)
            == (int(shown["done"]), int(shown["total"]))
        )

    def _history_shows(self, histories: list[BatchHistory], handed: re.Match[str]) -> bool:
        history = next(each for each in histories if each.batch == handed["code"])
        return any(
            entry.person == handed["who"]
            and entry.handed_back_on == self._on(handed["day"])
            and entry.reason is HandBackReason.TOO_HARD
            and entry.note == handed["note"]
            for entry in history.hand_backs
        )

    @staticmethod
    def _row(rows: list[AssignmentRow], who: str, kind: AssignmentKind) -> AssignmentRow:
        return next(each for each in rows if each.person == who and each.kind is kind)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        kept = (database_digest(self.world.own.connection), len(self.world.outbox.appended))
        return hashlib.sha256(repr(kept).encode()).digest()

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-42 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)


open_world = ReportWorld.open
__all__ = ["ReportWorld", "open_world"]
