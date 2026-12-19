"""The experts' check: when it starts, which Final sequences it draws and whom it asks (UC-47 V6).

The experts answer the same Final sequences blind, so PACHA measures their own error (D-726). A
check starts at one of the following arrivals, in the arrival order that every computer shares
(D-1091):

- the start: the record whose judgement first brings the organisation's Final sequences to the
  number that the setting asks, 100 by default;
- an expert who joins or leaves, once the start has run and while the setting asks for it, as it
  does by default: the arrival of her grant's record or of its removal;
- a campaign, when the setting asks for it: the record whose judgement first brings a survey's
  Final sequences to that number (D-1114).

A Final sequence is one whose fields are all Final, as the random check reads it (D-1085), and a
sequence belongs to the survey of the annotation batch that holds it. Every active expert takes
part by default. Once a coordinator chose, the experts she chose take part, with every expert who
joined after her setting arrived, since she could not choose them; a specialist takes part only
when chosen (D-742). Fewer than two experts measure no error, so such a check draws nothing.

The draw leaves out every sequence with a Final field whose answers an expert taking part showed
as coordinator (D-782). Each other sequence hashes three texts joined by «|»: its identifier, the
arrival stamp of the settings in force and the arrival stamp of the record that started the
check (D-1085, D-1092). The lowest hashes enter the check, as many as the setting asks. Each
expert taking part receives one review batch that holds every Final field of the drawn sequences.
The batch is marked as an experts' check, which gives each field the reason «Comprobación al
azar» (UC-47 V6). No record carries a check, so a replay rebuilds the same rows (C52 of D-1079).
"""

import dataclasses
import datetime as dt
import hashlib
import json
import sqlite3
import uuid
from collections.abc import Iterable
from typing import Final

from pacha.annotation.consensus.draw import notary_form
from pacha.annotation.consensus.experts import ExpertsInForce, ExpertsOnHand
from pacha.annotation.domain import (
    ExpertsCheckChoice,
    OrganisationSettings,
    batch_code,
    interval_to_json,
)
from pacha.shared_kernel.enumerations import (
    BatchDifficulty,
    BatchState,
    ExpertsCheckTrigger,
    FieldState,
    Role,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    OrganisationId,
    PersonId,
    RecordId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Interval

ROLE_GRANT: Final = "RoleGrant"
"""The type that Synchronisation and membership writes to grant a role or remove its grant."""

CHECK_CODE: Final = "EXP"
"""The start of an experts' check batch's code, where a cut batch has its survey's code (D-348)."""

FEWEST_EXPERTS: Final = 2
"""The experts who must take part, since one expert alone measures no error (D-742)."""

# A field leaves the draw with its track once a counted removal ended the track (UC-02 V7.4), and
# a field is Final as the random check reads it: the state, with the stamp of the arrival that
# made it Final. Each query below repeats both conditions in full.
_FINAL_SEQUENCES: Final = (
    "SELECT f.sequence FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
    " WHERE o.organisation = ? AND NOT EXISTS (SELECT 1 FROM removal_record r"
    " WHERE r.removed = f.track AND r.arrived_at IS NOT NULL)"
    " GROUP BY f.sequence HAVING MIN(f.state = ? AND f.final_stamp IS NOT NULL) = 1"
    " ORDER BY f.sequence"
)
_SURVEYS: Final = (
    "SELECT DISTINCT m.sequence, b.survey FROM batch_membership m JOIN batch b ON b.id = m.batch"
    " WHERE b.survey IS NOT NULL AND m.sequence IN (SELECT value FROM json_each(?))"
)
_SHOWN: Final = (
    "SELECT DISTINCT f.sequence FROM shown_field s"
    " JOIN field_of_a_sequence f ON f.id = s.field_of_a_sequence"
    " WHERE f.state = ? AND f.final_stamp IS NOT NULL"
    " AND s.person IN (SELECT value FROM json_each(?))"
)
_FINAL_FIELDS: Final = (
    "SELECT f.id FROM field_of_a_sequence f"
    " WHERE f.sequence IN (SELECT value FROM json_each(?))"
    " AND f.state = ? AND f.final_stamp IS NOT NULL AND NOT EXISTS (SELECT 1 FROM removal_record r"
    " WHERE r.removed = f.track AND r.arrived_at IS NOT NULL)"
    " ORDER BY f.sequence, f.id"
)
_ORGANISATIONS: Final = (
    "SELECT DISTINCT o.organisation FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field WHERE f.id IN (SELECT value FROM json_each(?))"
    " ORDER BY o.organisation"
)
_SETTINGS: Final = (
    "SELECT experts_check_size, experts_check, arrived_at, arrived_record"
    " FROM organisation_settings WHERE organisation = ?"
)
# The starting settings take effect with the organisation, whose founding record also gives
# version 1 of the consensus rule, so that version's arrival stands for theirs.
_FOUNDED: Final = (
    "SELECT arrived_at, arrived_record FROM consensus_rule WHERE organisation = ? AND number = 1"
)


def check_text(sequence: SequenceId, settings: dt.datetime, started: dt.datetime) -> str:
    """Write the three texts that the draw of an experts' check hashes, joined by «|».

    Args:
        sequence: The sequence's identifier.
        settings: The arrival stamp of the settings in force when the check started.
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
        settings: The arrival stamp of the settings in force when the check started.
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
        now: The experts and specialists on hand at the record that started the check.
        at_settings: Those on hand when the setting in force arrived.

    Returns:
        Every expert on hand when nobody chose; otherwise the chosen people still on hand, and
        every expert who joined after the setting arrived.
    """
    if choice.experts is None:
        return now.experts
    joined = now.experts - at_settings.experts
    return (choice.experts & (now.experts | now.specialists)) | joined


class ExpertGrantHandler:
    """Starts the experts' check that an expert's joining or leaving brings (UC-47 V6, D-726).

    Synchronisation and membership owns the grants, so the handler reads the record's body
    through the kernel's Record and the people through the reader of the experts (D-1056).
    """

    def __init__(self, own: OwnFile, experts: ExpertsInForce | None = None) -> None:
        """Keep the module's file and the reader of the experts.

        Args:
            own: The module's own file, which the subscriber's transaction has open.
            experts: Reads the experts on hand at an arrival; None where none is wired, and then
                a grant starts no check.
        """
        self._connection = own.connection
        self._experts = experts

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Start a check when an expert's grant, or its removal, arrives and counts.

        Args:
            record: The grant's record, or the record that removes the grant.
            arrival: The record's arrival key, or None while it waits.
        """
        if arrival is None or record.verdict is Verdict.NOT_COUNTED or self._experts is None:
            return
        # Only an expert's grant changes who takes part by default; a specialist takes part only
        # when a coordinator chooses her (D-742).
        if record.body["role"] != Role.EXPERT.value:
            return
        person = PersonId(uuid.UUID(str(record.body["person"])))
        organisation = self._experts.organisation_of(person)
        if organisation is not None:
            ExpertsChecks(self._connection, self._experts).start_on_grant(organisation, arrival)


@dataclasses.dataclass(frozen=True)
class _Settings:
    """The experts' check in force, with the arrival of the record that set it."""

    size: int
    choice: ExpertsCheckChoice
    arrival: ArrivalKey


class ExpertsChecks:
    """Starts each experts' check that an arrival brings, and writes its batches (UC-47 V6)."""

    def __init__(self, connection: sqlite3.Connection, experts: ExpertsInForce | None) -> None:
        """Keep the connection to the module's file and the reader of the experts.

        Args:
            connection: The connection to Annotation's own file, inside the subscriber's
                transaction.
            experts: Reads the experts on hand at an arrival; None where none is wired, and then
                no check starts, since nobody would take part.
        """
        self._connection = connection
        self._experts = experts

    def start_due(self, fields: Iterable[FieldOfASequenceId], arrival: ArrivalKey | None) -> None:
        """Start the checks that the judgement of some fields brings: the start and campaigns.

        Args:
            fields: The fields that the record's judgement wrote.
            arrival: The record's arrival key, or None while it waits; a waiting record starts
                nothing, since the draw hashes its stamp.
        """
        if arrival is None:
            return
        judged = json.dumps(sorted(str(field) for field in fields))
        for (organisation,) in self._connection.execute(_ORGANISATIONS, (judged,)).fetchall():
            self._start_due(OrganisationId(uuid.UUID(str(organisation))), arrival)

    def start_on_grant(self, organisation: OrganisationId, arrival: ArrivalKey) -> None:
        """Start the check that an expert's joining or leaving brings, once the start has run.

        Args:
            organisation: The expert's organisation.
            arrival: The arrival key of her grant's record or of its removal.
        """
        settings = self._settings(organisation)
        if (
            settings is None
            or ExpertsCheckTrigger.EXPERT_JOINS_OR_LEAVES not in settings.choice.when
        ):
            return
        if self._started(organisation, None):
            self._start(organisation, None, arrival, settings)

    def _start_due(self, organisation: OrganisationId, arrival: ArrivalKey) -> None:
        settings = self._settings(organisation)
        if settings is None:
            return
        needed = settings.choice.final_needed
        started = self._started(organisation, None)
        campaigns = ExpertsCheckTrigger.EVERY_CAMPAIGN in settings.choice.when
        # Counting the Final sequences reads every field of the organisation, so a judgement
        # counts them only while a start or a campaign may still be due.
        if started and not campaigns:
            return
        finals = self._final_sequences(organisation)
        if not started and len(finals) >= needed:
            self._start(organisation, None, arrival, settings)
        if not campaigns:
            return
        by_survey: dict[SurveyId, int] = {}
        for survey in self._surveys_of(finals).values():
            by_survey[survey] = by_survey.get(survey, 0) + 1
        for survey, count in sorted(by_survey.items()):
            if count >= needed and not self._started(organisation, survey):
                self._start(organisation, survey, arrival, settings)

    def _start(
        self,
        organisation: OrganisationId,
        survey: SurveyId | None,
        arrival: ArrivalKey,
        settings: _Settings,
    ) -> None:
        label = "organisation" if survey is None else str(survey)
        check = uuid.uuid5(arrival.record, f"annotation: experts check: {label}")
        if self._exists(check) or self._experts is None:
            return
        now = self._experts.experts_at(organisation, arrival)
        part = taking_part(
            settings.choice, now, self._experts.experts_at(organisation, settings.arrival)
        )
        candidates = self._candidates(organisation, survey, part)
        drawn = (
            drawn_for_the_check(candidates, settings.arrival.stamp, arrival.stamp, settings.size)
            if len(part) >= FEWEST_EXPERTS
            else ()
        )
        self._connection.execute(
            "INSERT INTO experts_check (id, organisation, survey, started_at, started_record,"
            " experts, sequences) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                str(check),
                str(organisation),
                None if survey is None else str(survey),
                to_column(arrival.stamp),
                str(arrival.record),
                json.dumps(sorted(str(person) for person in part)),
                json.dumps(sorted(str(sequence) for sequence in drawn)),
            ),
        )
        if drawn:
            fields = self._final_fields(drawn)
            for expert in sorted(part, key=str):
                self._write_batch(check, expert, survey, arrival, fields)

    def _candidates(
        self, organisation: OrganisationId, survey: SurveyId | None, part: frozenset[PersonId]
    ) -> list[SequenceId]:
        finals = self._final_sequences(organisation)
        if survey is not None:
            surveys = self._surveys_of(finals)
            finals = [sequence for sequence in finals if surveys.get(sequence) == survey]
        shown = self._shown_by(part)
        return [sequence for sequence in finals if sequence not in shown]

    def _write_batch(
        self,
        check: uuid.UUID,
        expert: PersonId,
        survey: SurveyId | None,
        arrival: ArrivalKey,
        fields: list[FieldOfASequenceId],
    ) -> None:
        # The batch goes to one expert, so it is never on offer. Its fields are Final, which makes
        # them the easy fields that the random checks teach the calibration (D-738).
        batch = BatchId(uuid.uuid5(check, f"annotation: experts check batch: {expert}"))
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
        row = self._connection.execute(_SETTINGS, (str(organisation),)).fetchone()
        if row is not None:
            size, choice, stamp, record = row
            return _Settings(
                int(size),
                ExpertsCheckChoice.from_body(json.loads(str(choice))),
                _key(stamp, record),
            )
        founded = self._connection.execute(_FOUNDED, (str(organisation),)).fetchone()
        if founded is None:
            return None
        starting = OrganisationSettings.starting(organisation)
        return _Settings(starting.experts_check_size, starting.experts_check, _key(*founded))

    def _started(self, organisation: OrganisationId, survey: SurveyId | None) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM experts_check WHERE organisation = ? AND survey IS ?",
            (str(organisation), None if survey is None else str(survey)),
        ).fetchone()
        return row is not None

    def _exists(self, check: uuid.UUID) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM experts_check WHERE id = ?", (str(check),)
        ).fetchone()
        return row is not None

    def _final_sequences(self, organisation: OrganisationId) -> list[SequenceId]:
        rows = self._connection.execute(
            _FINAL_SEQUENCES, (str(organisation), FieldState.FINAL.value)
        ).fetchall()
        return [SequenceId(uuid.UUID(str(row[0]))) for row in rows]

    def _surveys_of(self, sequences: list[SequenceId]) -> dict[SequenceId, SurveyId]:
        listed = json.dumps([str(sequence) for sequence in sequences])
        return {
            SequenceId(uuid.UUID(str(sequence))): SurveyId(uuid.UUID(str(survey)))
            for sequence, survey in self._connection.execute(_SURVEYS, (listed,)).fetchall()
        }

    def _shown_by(self, people: frozenset[PersonId]) -> frozenset[SequenceId]:
        listed = json.dumps(sorted(str(person) for person in people))
        rows = self._connection.execute(_SHOWN, (FieldState.FINAL.value, listed)).fetchall()
        return frozenset(SequenceId(uuid.UUID(str(row[0]))) for row in rows)

    def _final_fields(self, sequences: tuple[SequenceId, ...]) -> list[FieldOfASequenceId]:
        listed = json.dumps([str(sequence) for sequence in sequences])
        rows = self._connection.execute(_FINAL_FIELDS, (listed, FieldState.FINAL.value)).fetchall()
        return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows]


def _key(stamp: object, record: object) -> ArrivalKey:
    return ArrivalKey(dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record))))
