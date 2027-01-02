"""The experts' check: when it starts, which Final sequences it draws and whom it asks (UC-47 V6).

The experts answer the same Final sequences blind, so PACHA measures their own error (D-726). A
check starts at one arrival, in the arrival order that every computer shares (D-1091), for one or
more of the following causes:

- the start: the organisation's Final sequences first reach the number that the setting asks, 100
  by default;
- an expert joined or left once the start had run, while the setting asks for it, as it does by
  default. A check whose time comes while fewer Final sequences exist waits until they do;
- a campaign, when the setting asks for it: a survey's Final sequences first reach that number
  (D-1114).

A judged record, a setting or a membership may bring the sequences to the number, so each of them
looks for a check that is due. The records of one file share a stamp and count as one arrival, at
which an organisation starts one check at most. A later record of the file that brings a cause, or
by which an expert joins or leaves, replaces the check that an earlier one started. The one check
then serves the causes of both records and asks the experts on hand after the later one, so each
expert receives the same fields in one batch (UC-06 V5.3).

The check counts, draws and holds only what every computer holds alike: the fields whose record
arrived, on tracks that no arrived removal ended. A field with restricted readers stays out, since
its answers reach only the computers of its readers (D-360, D-955). The file keeps each sequence
that is then Final, unless a coordinator withdrew it (D-537), and the surveys of the annotation
batches that hold it, so an arrival counts without reading every field again (QA-8).

Every active expert takes part by default. Once a coordinator chose, the experts she chose take
part, with every expert who joined after her setting arrived, since she could not choose them; a
specialist takes part only when chosen. Every active expert completes a group of fewer than three
(D-742). Fewer than two experts measure no error, so such a check draws nothing.

The draw leaves out every sequence with a Final field whose answers an expert taking part showed
as coordinator (D-782). Each other sequence hashes three texts joined by «|»: its identifier, the
arrival stamp of the record that set the check in force and the arrival stamp of the record that
started the check (D-1085, D-1092). The lowest hashes enter the check, as many as the setting asks.
Each expert taking part receives one review batch that holds every Final field of the drawn
sequences. Its mark gives each field the reason «Comprobación al azar» (UC-16, UC-47 V6). No
record carries a check, so a replay rebuilds the same rows (C52 of D-1079).
"""

import dataclasses
import datetime as dt
import hashlib
import json
import sqlite3
import uuid
from collections.abc import Iterable
from typing import Final, NewType

from pacha.annotation.consensus.draw import notary_form
from pacha.annotation.consensus.experts import ExpertsInForce, ExpertsOnHand
from pacha.annotation.domain import (
    ExpertsCheckChoice,
    OrganisationSettings,
    batch_code,
    interval_to_json,
)
from pacha.annotation.field_records import FieldRows
from pacha.shared_kernel.enumerations import (
    BatchDifficulty,
    BatchState,
    ExpertsCheckTrigger,
    FieldReaders,
    FieldState,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.sequence_states import RowState, is_complete, rows_by_field
from pacha.shared_kernel.values import ArrivalKey, Interval

ExpertsCheckId = NewType("ExpertsCheckId", uuid.UUID)
"""The identifier of one experts' check, the same on every computer."""

CHECK_CODE: Final = "EXP"
"""The start of an experts' check batch's code, where a cut batch has its survey's code (D-348)."""

FEWEST_EXPERTS: Final = 2
"""The experts who must take part, since one expert alone measures no error (D-742)."""

FEWEST_ASKED: Final = 3
"""The experts who take part at least while the organisation has as many active ones (D-742)."""

CHECK_TABLES: Final = (
    "experts_check",
    "experts_check_waiting",
    "final_sequence",
    "final_sequence_surveys",
)
"""The tables that only the experts' check writes, which a replay clears and rebuilds."""

# A field that waits is on its author's computer alone, and a refused record creates none
# (D-370). A field therefore counts from its arrival on, which a record of the field gives or,
# after a refusal, the first answer to it that counts.
_FIELDS_OF_SEQUENCE: Final = (
    "SELECT f.id, f.field, f.state, f.final_blank, f.track IS NOT NULL, o.organisation"
    " FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
    " WHERE f.sequence = ? AND f.arrived_at IS NOT NULL"
    " AND NOT EXISTS (SELECT 1 FROM removal_record r"
    " WHERE r.removed = f.track AND r.arrived_at IS NOT NULL)"
    " ORDER BY f.id"
)
_WITHDRAWN: Final = "SELECT 1 FROM sequence_withdrawal WHERE sequence = ?"
# A membership or a batch that waits is on its author's computer alone. A sequence stays in the
# campaign of the batch that asked it, even after the batch freed it as complete.
_SURVEYS_OF_SEQUENCE: Final = (
    "SELECT DISTINCT b.survey FROM batch_membership m"
    " JOIN annotation_batch a ON a.id = m.batch AND a.arrived = 1 JOIN batch b ON b.id = m.batch"
    " WHERE m.sequence = ? AND m.arrived = 1 AND b.survey IS NOT NULL"
)
# Each count stops at the number that the check needs, so it costs the same in a large store.
_COUNT_IN_ORGANISATION: Final = (
    "SELECT COUNT(*) FROM (SELECT 1 FROM final_sequence WHERE organisation = ? LIMIT ?)"
)
_COUNT_IN_SURVEY: Final = (
    "SELECT COUNT(*) FROM (SELECT 1 FROM final_sequence_surveys WHERE survey = ? LIMIT ?)"
)
_FINAL_IN_ORGANISATION: Final = (
    "SELECT sequence FROM final_sequence WHERE organisation = ? ORDER BY sequence"
)
_FINAL_IN_SURVEYS: Final = (
    "SELECT DISTINCT sequence FROM final_sequence_surveys"
    " WHERE survey IN (SELECT value FROM json_each(?)) ORDER BY sequence"
)
_SURVEYS_IN_ORGANISATION: Final = (
    "SELECT DISTINCT s.survey FROM final_sequence_surveys s"
    " JOIN final_sequence f ON f.sequence = s.sequence WHERE f.organisation = ?"
)
_SERVED_SURVEY: Final = (
    "SELECT 1 FROM experts_check c, json_each(c.surveys) s WHERE c.organisation = ? AND s.value = ?"
)
_SHOWN: Final = (
    "SELECT DISTINCT sequence, field_of_a_sequence FROM shown_field"
    " WHERE arrived_at IS NOT NULL AND person IN (SELECT value FROM json_each(?))"
)
_CHECKS: Final = (
    "SELECT id, started_at, started_record, experts FROM experts_check WHERE organisation = ?"
    " ORDER BY started_at, started_record"
)
_DRAWN: Final = (
    "SELECT DISTINCT field_of_a_sequence FROM held_field"
    " WHERE review_batch IN (SELECT value FROM json_each(?)) ORDER BY field_of_a_sequence"
)
_SETTINGS: Final = (
    "SELECT experts_check_size, experts_check, check_arrived_at, check_arrived_record"
    " FROM organisation_settings WHERE organisation = ?"
)
# The starting check takes effect with the organisation, whose founding record also gives
# version 1 of the consensus rule, so that version's arrival stands for the check's.
_FOUNDED: Final = (
    "SELECT arrived_at, arrived_record FROM consensus_rule WHERE organisation = ? AND number = 1"
)


def check_text(sequence: SequenceId, settings: dt.datetime, started: dt.datetime) -> str:
    """Write the three texts that the draw of an experts' check hashes, joined by «|».

    Args:
        sequence: The sequence's identifier.
        settings: The arrival stamp of the record that set the check in force.
        started: The arrival stamp of the record that started the check.

    Returns:
        The text, such as ``0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57|2026-05-04T14:05:09Z|``
        followed by the second stamp in the same form (D-1092).
    """
    return f"{str(sequence).lower()}|{notary_form(settings)}|{notary_form(started)}"


def drawn_for_the_check(
    candidates: Iterable[SequenceId], settings: dt.datetime, started: dt.datetime, size: int
) -> tuple[SequenceId, ...]:
    """Take the sequences whose hashes are lowest, as many as the check asks.

    Every computer holds the same candidates and the same two stamps, so every computer takes
    the same sequences, whatever order it lists them in (D-1085).

    Args:
        candidates: The Final sequences that the check may draw.
        settings: The arrival stamp of the record that set the check in force.
        started: The arrival stamp of the record that started the check.
        size: How many sequences the experts check, 100 by default (D-743).

    Returns:
        The drawn sequences, lowest hash first; every candidate when fewer exist.
    """

    def hashed(sequence: SequenceId) -> bytes:
        return hashlib.sha256(check_text(sequence, settings, started).encode("utf-8")).digest()

    return tuple(sorted(set(candidates), key=hashed)[:size])


def taking_part(
    choice: ExpertsCheckChoice, now: ExpertsOnHand, at_settings: ExpertsOnHand
) -> frozenset[PersonId]:
    """Name the experts and specialists who take part in a check (D-742).

    Args:
        choice: The setting in force when the check started.
        now: The active experts and specialists at the record that started the check.
        at_settings: Those active when the record that set the check in force arrived.

    Returns:
        Every active expert when nobody chose. Otherwise the chosen people who are still active
        and every expert who joined after the setting arrived, completed by every active expert
        while they are fewer than three.
    """
    if choice.experts is None:
        return now.experts
    joined = now.experts - at_settings.experts
    part = (choice.experts & (now.experts | now.specialists)) | joined
    # The screen keeps three people chosen, and one of them may leave afterwards. Nothing ranks
    # the experts she left out, so all of them complete the group (D-742, D-1114).
    return part if len(part) >= FEWEST_ASKED else part | now.experts


@dataclasses.dataclass(frozen=True)
class _Settings:
    """The experts' check in force, with the arrival of the record that set it."""

    size: int
    choice: ExpertsCheckChoice
    arrival: ArrivalKey

    @property
    def follows_the_experts(self) -> bool:
        """Whether an expert who joins or leaves starts a check (D-726)."""
        return ExpertsCheckTrigger.EXPERT_JOINS_OR_LEAVES in self.choice.when


@dataclasses.dataclass(frozen=True)
class _StartedCheck:
    """A check as its row keeps it, which a later record of the same file may replace.

    Attributes:
        identifier: The check.
        whole: Whether it draws from every Final sequence of the organisation, as the start and
            the check of an expert who joined or left do.
        campaigns: The surveys whose campaign it serves.
        experts: The people it asks, each through one review batch while it drew a sequence.
        last_record: The last record that started or replaced it.
    """

    identifier: ExpertsCheckId
    whole: bool
    campaigns: frozenset[SurveyId]
    experts: frozenset[PersonId]
    last_record: RecordId


@dataclasses.dataclass(frozen=True)
class DrawnFields:
    """The fields that one experts' check gave to its experts.

    Attributes:
        start: The arrival that started the check, at which each of the fields was Final.
        fields: The fields, the same in every expert's batch.
    """

    start: ArrivalKey
    fields: tuple[FieldOfASequenceId, ...]


@dataclasses.dataclass(frozen=True)
class _CheckedField:
    """One field of a sequence that the check reads, since every computer holds it alike."""

    field: FieldOfASequenceId
    observation_field: ObservationFieldId
    state: RowState
    organisation: OrganisationId


class ExpertsChecks:
    """Keeps the Final sequences, starts each check that an arrival makes due, writes its batches.

    Every method takes the arrival of the record being handled, since a record that waits is on
    its author's computer alone and the draw hashes the arrival's stamp (UC-47 V6, D-1085).
    """

    def __init__(self, connection: sqlite3.Connection, experts: ExpertsInForce | None) -> None:
        """Keep the connection to the module's file and the reader of the experts.

        Args:
            connection: The connection to Annotation's own file, inside the subscriber's
                transaction.
            experts: Reads the active experts at an arrival; None where none is wired, and then
                no check starts, since nobody would take part.
        """
        self._connection = connection
        self._experts = experts
        self._fields = FieldRows(connection)
        self._open_fields: dict[ObservationFieldId, bool] = {}

    def follow(self, sequences: Iterable[SequenceId], arrival: ArrivalKey) -> None:
        """Keep which of the sequences are Final, and start the check that they make due.

        Args:
            sequences: The sequences that the record may have made Final, or taken out of Final.
            arrival: The record's arrival key.
        """
        reached: dict[OrganisationId, set[SurveyId]] = {}
        for sequence in sequences:
            organisation = self._final_in(sequence)
            entered = self._keep(sequence, organisation)
            if organisation is not None and entered is not None:
                reached.setdefault(organisation, set()).update(entered)
        for organisation in sorted(reached, key=str):
            self._start_due(organisation, reached[organisation], arrival)

    def start_on_setting(self, organisation: OrganisationId, arrival: ArrivalKey) -> None:
        """Start the check that a new setting makes due, as one that asks a lower number does.

        Args:
            organisation: The organisation whose settings changed.
            arrival: The arrival key of the settings' record.
        """
        settings = self._settings(organisation)
        if settings is not None and not settings.follows_the_experts:
            # The coordinator turned the cause off, so the check that waited for it goes.
            self._forget_waiting(organisation)
        surveys = self._connection.execute(_SURVEYS_IN_ORGANISATION, (str(organisation),))
        self._start_due(
            organisation, {SurveyId(uuid.UUID(str(survey))) for (survey,) in surveys}, arrival
        )

    def start_on_change_of_experts(self, organisation: OrganisationId, arrival: ArrivalKey) -> None:
        """Start the check that an expert's joining or leaving brings, or keep it waiting.

        A check that waits before the start has run goes with the start, which asks the experts of
        its own arrival. When an earlier record of the same file started a check, that check asks
        the experts anew, even while the setting leaves this cause out, so no batch goes to an
        expert who left in that file.

        Args:
            organisation: The expert's organisation.
            arrival: The arrival key of the record by which she joined or left.
        """
        settings = self._settings(organisation)
        started = self._started_at(organisation, arrival.stamp)
        # A record handed twice finds the check that it, or a later record of its file, started,
        # and changes nothing (C52 of D-1079).
        if settings is None or (started is not None and started.last_record >= arrival.record):
            return
        if settings.follows_the_experts:
            self._connection.execute(
                "INSERT OR IGNORE INTO experts_check_waiting (organisation) VALUES (?)",
                (str(organisation),),
            )
        self._start_due(organisation, (), arrival, experts_changed=True)

    def _final_in(self, sequence: SequenceId) -> OrganisationId | None:
        # The organisation of a Final sequence, or None while the check may not draw it.
        if self._connection.execute(_WITHDRAWN, (str(sequence),)).fetchone() is not None:
            return None
        fields = self._final_fields_of(sequence)
        return fields[0].organisation if fields else None

    def _final_fields_of(self, sequence: SequenceId) -> list[_CheckedField]:
        """Give the fields that the check asks on a sequence, none while it is not Final.

        A sequence that is Final as blank may keep the rows of an animal that its author or a
        coordinator took back. They hold no answer that an expert's own one could be compared
        with, so the check asks the blank alone (D-277, UC-02 V10).
        """
        rows = [
            _CheckedField(
                FieldOfASequenceId(uuid.UUID(str(field))),
                ObservationFieldId(uuid.UUID(str(observation_field))),
                RowState(
                    FieldState(str(state)), final_blank=bool(blank), names_track=bool(on_track)
                ),
                OrganisationId(uuid.UUID(str(organisation))),
            )
            for field, observation_field, state, blank, on_track, organisation in (
                self._connection.execute(_FIELDS_OF_SEQUENCE, (str(sequence),)).fetchall()
            )
            if self._is_open(ObservationFieldId(uuid.UUID(str(observation_field))))
        ]
        states = rows_by_field((each.observation_field, each.state) for each in rows)
        if not is_complete(states, states):
            return []
        return [each for each in rows if each.state.state is FieldState.FINAL]

    def _is_open(self, field: ObservationFieldId) -> bool:
        # The field's row shows its author a restriction that still waits, so the versions that
        # arrived decide who reads the field (D-370, D-577). A field without a version keeps the
        # readers that PACHA gave it, every member.
        if field not in self._open_fields:
            chain = self._fields.chain(field, arrived_only=True)
            readers = chain[-1][1].get("readers") if chain else None
            self._open_fields[field] = readers in (None, FieldReaders.EVERY_MEMBER.value)
        return self._open_fields[field]

    def _keep(
        self, sequence: SequenceId, organisation: OrganisationId | None
    ) -> frozenset[SurveyId] | None:
        """Write whether the sequence is Final, and in which surveys.

        Args:
            sequence: The sequence.
            organisation: Its organisation while it is Final, or None.

        Returns:
            The surveys that count it from now on, empty when only the organisation does; None
            when no count grew, so nothing can be due.
        """
        before = self._kept(sequence)
        now = None if organisation is None else self._surveys_of(sequence)
        if now == before:
            return None
        for table in ("final_sequence", "final_sequence_surveys"):
            self._connection.execute(
                f"DELETE FROM {table} WHERE sequence = ?",  # noqa: S608  # nosec B608  # The two names above.
                (str(sequence),),
            )
        if now is None:
            return None
        self._connection.execute(
            "INSERT INTO final_sequence (sequence, organisation) VALUES (?, ?)",
            (str(sequence), str(organisation)),
        )
        self._connection.executemany(
            "INSERT INTO final_sequence_surveys (survey, sequence) VALUES (?, ?)",
            [(str(survey), str(sequence)) for survey in sorted(now, key=str)],
        )
        return now if before is None else (now - before) or None

    def _kept(self, sequence: SequenceId) -> frozenset[SurveyId] | None:
        kept = self._connection.execute(
            "SELECT 1 FROM final_sequence WHERE sequence = ?", (str(sequence),)
        ).fetchone()
        if kept is None:
            return None
        surveys = self._connection.execute(
            "SELECT survey FROM final_sequence_surveys WHERE sequence = ?", (str(sequence),)
        )
        return frozenset(SurveyId(uuid.UUID(str(survey))) for (survey,) in surveys)

    def _surveys_of(self, sequence: SequenceId) -> frozenset[SurveyId]:
        # Batches of two surveys may hold one sequence, which then counts in both (D-609).
        surveys = self._connection.execute(_SURVEYS_OF_SEQUENCE, (str(sequence),))
        return frozenset(SurveyId(uuid.UUID(str(survey))) for (survey,) in surveys)

    def _start_due(
        self,
        organisation: OrganisationId,
        surveys: Iterable[SurveyId],
        arrival: ArrivalKey,
        *,
        experts_changed: bool = False,
    ) -> None:
        settings = self._settings(organisation)
        if settings is None:
            return
        needed = settings.choice.final_needed
        whole = self._waits_for_the_number(organisation) and self._holds(
            _COUNT_IN_ORGANISATION, organisation, needed
        )
        asked = surveys if ExpertsCheckTrigger.EVERY_CAMPAIGN in settings.choice.when else ()
        campaigns = frozenset(
            survey
            for survey in asked
            if not self._served(organisation, survey)
            and self._holds(_COUNT_IN_SURVEY, survey, needed)
        )
        if not (whole or campaigns or experts_changed):
            return
        # The draw hashes the stamp, which every record of one file shares, so a second check at
        # the stamp would give each expert the same fields again (UC-06 V5.3, D-1091).
        started = self._started_at(organisation, arrival.stamp)
        if started is not None:
            self._remove(started)
            whole, campaigns = whole or started.whole, campaigns | started.campaigns
        if whole or campaigns:
            self._start(organisation, campaigns, arrival, settings, whole=whole)

    def _waits_for_the_number(self, organisation: OrganisationId) -> bool:
        # The start waits until it has run, and then the check of an expert who joined or left
        # waits from her arrival on.
        waiting = self._connection.execute(
            "SELECT 1 FROM experts_check_waiting WHERE organisation = ?", (str(organisation),)
        ).fetchone()
        return waiting is not None or not self._started(organisation)

    def _holds(self, count: str, scope: OrganisationId | SurveyId, needed: int) -> bool:
        (found,) = self._connection.execute(count, (str(scope), needed)).fetchone()
        return int(found) >= needed

    def _start(
        self,
        organisation: OrganisationId,
        campaigns: frozenset[SurveyId],
        arrival: ArrivalKey,
        settings: _Settings,
        *,
        whole: bool,
    ) -> None:
        if self._experts is None:
            return
        check = _check_of(organisation, arrival.stamp)
        part = taking_part(
            settings.choice,
            self._experts.active_experts_at(organisation, arrival),
            self._experts.active_experts_at(organisation, settings.arrival),
        )
        finals = self._finals(organisation, None if whole else campaigns)
        drawn = (
            drawn_for_the_check(
                finals - self._shown_by(part, finals),
                settings.arrival.stamp,
                arrival.stamp,
                settings.size,
            )
            if len(part) >= FEWEST_EXPERTS
            else ()
        )
        self._connection.execute(
            "INSERT INTO experts_check (id, organisation, whole, surveys, started_at,"
            " started_record, experts, sequences) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(check),
                str(organisation),
                int(whole),
                _json_list(campaigns),
                to_column(arrival.stamp),
                str(arrival.record),
                _json_list(part),
                _json_list(drawn),
            ),
        )
        if whole:
            self._forget_waiting(organisation)
        if drawn:
            # A batch names one survey at most, so a check of several names none.
            survey = next(iter(campaigns)) if not whole and len(campaigns) == 1 else None
            fields = [each.field for one in drawn for each in self._final_fields_of(one)]
            for expert in sorted(part, key=str):
                self._write_batch(check, expert, survey, arrival, fields)

    def _finals(
        self, organisation: OrganisationId, campaigns: frozenset[SurveyId] | None
    ) -> frozenset[SequenceId]:
        found = (
            self._connection.execute(_FINAL_IN_ORGANISATION, (str(organisation),))
            if campaigns is None
            else self._connection.execute(_FINAL_IN_SURVEYS, (_json_list(campaigns),))
        )
        return frozenset(SequenceId(uuid.UUID(str(sequence))) for (sequence,) in found)

    def _shown_by(
        self, part: frozenset[PersonId], finals: frozenset[SequenceId]
    ) -> frozenset[SequenceId]:
        # Only a field that the check would ask loses its blind answer, so a shown field that the
        # check leaves out, such as a restricted one, keeps its sequence in the draw (D-782).
        shown: dict[SequenceId, set[FieldOfASequenceId]] = {}
        for sequence, field in self._connection.execute(_SHOWN, (_json_list(part),)).fetchall():
            of_sequence = shown.setdefault(SequenceId(uuid.UUID(str(sequence))), set())
            of_sequence.add(FieldOfASequenceId(uuid.UUID(str(field))))
        return frozenset(
            sequence
            for sequence in finals & shown.keys()
            if any(each.field in shown[sequence] for each in self._final_fields_of(sequence))
        )

    def _write_batch(
        self,
        check: ExpertsCheckId,
        expert: PersonId,
        survey: SurveyId | None,
        arrival: ArrivalKey,
        fields: list[FieldOfASequenceId],
    ) -> None:
        # The batch goes to one expert, so it is never on offer, and every member may read its
        # fields. They are Final, which makes them the easy fields that the random checks teach
        # the calibration (D-738).
        batch = batch_of(check, expert)
        self._connection.execute(
            "INSERT INTO batch (id, code, cancel_reason, deleted_at, difficulty_override,"
            " computed_difficulty, completed_at, state, on_offer, coordinators_only, survey,"
            " partition_lock) VALUES (?, ?, NULL, NULL, NULL, ?, NULL, ?, 0, 0, ?, NULL)",
            (
                str(batch),
                batch_code(CHECK_CODE, arrival.stamp, batch),
                BatchDifficulty.EASY.value,
                BatchState.OPEN.value,
                None if survey is None else str(survey),
            ),
        )
        self._connection.execute(
            "INSERT INTO review_batch (id, is_experts_check, cut_by, checked_by)"
            " VALUES (?, 1, NULL, ?)",
            (str(batch), str(expert)),
        )
        period = to_column(interval_to_json(Interval(arrival.stamp, None)))
        self._connection.executemany(
            "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
            " VALUES (?, ?, 1, ?, ?)",
            [
                (str(uuid.uuid5(batch, str(field))), period, str(batch), str(field))
                for field in fields
            ],
        )

    def _settings(self, organisation: OrganisationId) -> _Settings | None:
        founded = self._connection.execute(_FOUNDED, (str(organisation),)).fetchone()
        row = self._connection.execute(_SETTINGS, (str(organisation),)).fetchone()
        if row is None:
            starting = OrganisationSettings.starting(organisation)
            size, choice, set_by = starting.experts_check_size, starting.experts_check, founded
        else:
            size = int(row[0])
            choice = ExpertsCheckChoice.from_body(json.loads(str(row[1])))
            # A coordinator who changed only other settings leaves the starting check in force.
            set_by = founded if row[2] is None else row[2:]
        return None if set_by is None else _Settings(size, choice, _key(*set_by))

    def _started(self, organisation: OrganisationId) -> bool:
        # The start is always the first check, since a survey never holds more Final sequences than
        # its organisation, so any check shows that the start has run.
        row = self._connection.execute(
            "SELECT 1 FROM experts_check WHERE organisation = ?", (str(organisation),)
        ).fetchone()
        return row is not None

    def _served(self, organisation: OrganisationId, survey: SurveyId) -> bool:
        row = self._connection.execute(_SERVED_SURVEY, (str(organisation), str(survey))).fetchone()
        return row is not None

    def _started_at(self, organisation: OrganisationId, stamp: dt.datetime) -> _StartedCheck | None:
        check = _check_of(organisation, stamp)
        row = self._connection.execute(
            "SELECT whole, surveys, experts, started_record FROM experts_check WHERE id = ?",
            (str(check),),
        ).fetchone()
        if row is None:
            return None
        whole, surveys, experts, last_record = row
        return _StartedCheck(
            identifier=check,
            whole=bool(whole),
            campaigns=frozenset(SurveyId(each) for each in _listed(surveys)),
            experts=frozenset(PersonId(each) for each in _listed(experts)),
            last_record=RecordId(uuid.UUID(str(last_record))),
        )

    def _remove(self, check: _StartedCheck) -> None:
        # Nobody holds a batch of the check yet: a person takes one only once the file arrived,
        # and the record of that take comes in a later file.
        batches = [(str(batch_of(check.identifier, expert)),) for expert in check.experts]
        for deletion in (
            "DELETE FROM held_field WHERE review_batch = ?",
            "DELETE FROM review_batch WHERE id = ?",
            "DELETE FROM batch WHERE id = ?",
        ):
            self._connection.executemany(deletion, batches)
        self._connection.execute("DELETE FROM experts_check WHERE id = ?", (str(check.identifier),))

    def _forget_waiting(self, organisation: OrganisationId) -> None:
        self._connection.execute(
            "DELETE FROM experts_check_waiting WHERE organisation = ?", (str(organisation),)
        )


def drawn_fields(connection: sqlite3.Connection, organisation: OrganisationId) -> list[DrawnFields]:
    """Read which fields each experts' check of an organisation drew.

    A checked sequence may gain fields after the draw, such as those of a second animal, and it may
    hold a restricted one. No check asked for them, so the batches decide what was checked. A
    coordinator who withdraws a sequence stops the check of its fields, and they stay here, since
    the draw took them (D-537).

    Args:
        connection: The connection to Annotation's own file.
        organisation: The organisation.

    Returns:
        One entry for each check, in arrival order.
    """
    found: list[DrawnFields] = []
    for check, stamp, record, experts in connection.execute(_CHECKS, (str(organisation),)):
        identifier = ExpertsCheckId(uuid.UUID(str(check)))
        batches = _json_list(batch_of(identifier, PersonId(each)) for each in _listed(experts))
        fields = tuple(
            FieldOfASequenceId(uuid.UUID(str(field)))
            for (field,) in connection.execute(_DRAWN, (batches,))
        )
        found.append(DrawnFields(_key(stamp, record), fields))
    return found


def _check_of(organisation: OrganisationId, stamp: dt.datetime) -> ExpertsCheckId:
    # An organisation starts one check at most at each arrival stamp, whichever records of the file
    # cause it, so the organisation and the stamp name the check on every computer.
    name = f"annotation: experts check: {notary_form(stamp)}"
    return ExpertsCheckId(uuid.uuid5(organisation, name))


def batch_of(check: ExpertsCheckId, expert: PersonId) -> BatchId:
    """Give the review batch through which a check asks an expert.

    Args:
        check: The check.
        expert: One of the people whom it asks.

    Returns:
        The batch's identifier, the same on every computer.
    """
    # A check gives each expert one batch at most, so the two name it on every computer.
    return BatchId(uuid.uuid5(check, f"annotation: experts check batch: {expert}"))


def _listed(column: object) -> list[uuid.UUID]:
    return [uuid.UUID(str(each)) for each in json.loads(str(column))]


def _json_list(identifiers: Iterable[uuid.UUID]) -> str:
    return json.dumps(sorted(str(each) for each in identifiers))


def _key(stamp: object, record: object) -> ArrivalKey:
    return ArrivalKey(dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record))))
