"""The experts' check against the module's real file and the records that land (UC-47 V6).

A coordinator's setting arrives as a record, Final fields stand in the file, and each start of a
check writes its row, one review batch per expert and the Final fields that each batch holds.
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from pacha.annotation.experts_check import ROLE_GRANT, ExpertsChecks, drawn_for_the_check
from pacha.shared_kernel.dtos import ExpertsCheckSetting
from pacha.shared_kernel.enumerations import ExpertsCheckTrigger, Role
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId, RecordId, SequenceId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.consensus import FakeExperts
from tests.support.take import Scene

_ROW = (
    "SELECT b.code, b.on_offer, b.survey, r.is_experts_check, r.checked_by"
    " FROM batch b JOIN review_batch r ON r.id = b.id ORDER BY r.checked_by"
)


@dataclass
class _Check:
    """A founded organisation with a coordinator, the experts' fake and its observation field."""

    world: PartitionWorld
    experts: FakeExperts
    coordinator: PersonId
    field: str

    def expert(self) -> PersonId:
        return self.experts.grant(Role.EXPERT, self.world.clock.now() - dt.timedelta(days=1))

    def joiner(self) -> PersonId:
        # Her grant lands just after the setting, so the coordinator could not have chosen her.
        (settings,) = self.world.rows("SELECT arrived_at FROM organisation_settings")
        landed = dt.datetime.fromisoformat(str(settings[0])) + dt.timedelta(seconds=1)
        return self.experts.grant(Role.EXPERT, landed, arrived=landed)

    def set_check(self, *, needed: int, size: int, when: frozenset[ExpertsCheckTrigger]) -> None:
        setting = ExpertsCheckSetting(
            triggers=when,
            final_sequences_needed=needed,
            experts=frozenset(person for person, *_ in self.experts.grants),
            sequences=size,
        )
        self.world.service.set_experts_check(self.coordinator, setting)
        self.world.arrive(*self.world.outbox.appended[-1])

    def final(self, *, survey: uuid.UUID | None = None) -> SequenceId:
        sequence = SequenceId(uuid.uuid4())
        field = uuid.uuid4()
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
                " needs_another_expert, final_under_waiver, names_sensitive_species,"
                " disputed_blank, sequence, shown_by, field, final_stamp, final_record)"
                " VALUES (?, 'Final', 1.0, 0, 0, 0, 0, 0, ?, '[]', ?, ?, ?)",
                (str(field), str(sequence), self.field, "2026-01-01T00:00:00+00:00", str(field)),
            )
            if survey is not None:
                batch = str(uuid.uuid4())
                connection.execute(
                    "INSERT INTO batch (id, code, computed_difficulty, state, on_offer,"
                    " coordinators_only, survey) VALUES (?, 'S-1', 'easy', 'Open', 1, 0, ?)",
                    (batch, str(survey)),
                )
                connection.execute(
                    "INSERT INTO batch_membership (id, period, held, sequence, batch, arrived)"
                    " VALUES (?, '{}', 1, ?, ?, 1)",
                    (str(uuid.uuid4()), str(sequence), batch),
                )
        return sequence

    def wait(self) -> None:
        # A record that waits for its stamp starts nothing, since the draw hashes the stamp.
        with self.world.own.transaction() as connection:
            ExpertsChecks(connection, self.experts).start_due(self._fields(connection), None)

    def start(self, minute: int) -> ArrivalKey:
        # The judged record arrives some minutes after the setting, as every record does.
        (settings,) = self.world.rows("SELECT arrived_at FROM organisation_settings")
        arrival = ArrivalKey(
            dt.datetime.fromisoformat(str(settings[0])) + dt.timedelta(minutes=minute),
            RecordId(uuid.uuid4()),
        )
        with self.world.own.transaction() as connection:
            ExpertsChecks(connection, self.experts).start_due(self._fields(connection), arrival)
        return arrival

    @staticmethod
    def _fields(connection: sqlite3.Connection) -> list[FieldOfASequenceId]:
        rows = connection.execute("SELECT id FROM field_of_a_sequence").fetchall()
        return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows]

    def checks(self) -> list[tuple[object, ...]]:
        return self.world.rows(
            "SELECT survey, experts, sequences FROM experts_check ORDER BY started_at"
        )


@contextmanager
def _founded(folder: Path) -> Iterator[_Check]:
    experts = FakeExperts()
    with PartitionWorld.open(folder, experts=experts) as world:
        experts.organisation = world.people.organisation
        coordinator = Scene(world).person("valeria", Role.COORDINATOR)
        world.arrive(founding_record(world.clock, organisation=world.people.organisation))
        (field,) = world.rows("SELECT id FROM observation_field ORDER BY id LIMIT 1")
        yield _Check(world, experts, coordinator, str(field[0]))


def test_the_check_starts_once_the_final_sequences_reach_the_number_and_draws_alike(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as check:
        irene, bea = check.expert(), check.expert()
        check.set_check(needed=3, size=2, when=frozenset())
        sequences = [check.final(), check.final()]
        check.start(1)
        assert check.checks() == []
        sequences.append(check.final())
        check.wait()
        assert check.checks() == []

        started = check.start(2)
        check.start(3)

        (settings,) = check.world.rows("SELECT arrived_at FROM organisation_settings")
        drawn = drawn_for_the_check(
            sequences, dt.datetime.fromisoformat(str(settings[0])), started.stamp, 2
        )
        assert check.checks() == [
            (None, json.dumps(sorted([str(irene), str(bea)])), json.dumps(sorted(map(str, drawn))))
        ]
        rows = check.world.rows(_ROW)
        assert [row[1:] for row in rows] == [
            (0, None, 1, str(person)) for person in sorted([irene, bea], key=str)
        ]
        assert all(str(row[0]).startswith(f"EXP-{started.stamp:%m%d}-") for row in rows)
        held = check.world.rows(
            "SELECT f.sequence FROM held_field h"
            " JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence WHERE h.held = 1"
        )
        assert sorted(str(row[0]) for row in held) == sorted(2 * [str(s) for s in drawn])


def test_the_draw_leaves_out_a_sequence_whose_final_field_an_expert_showed(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as check:
        irene, _ = check.expert(), check.expert()
        check.set_check(needed=2, size=2, when=frozenset())
        shown, kept = check.final(), check.final()
        with check.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO shown_field (id, shown_at, field_of_a_sequence, person, sequence,"
                " closes_answers) SELECT ?, '2026-01-02T00:00:00+00:00', id, ?, sequence, 0"
                " FROM field_of_a_sequence WHERE sequence = ?",
                (str(uuid.uuid4()), str(irene), str(shown)),
            )

        check.start(1)

        assert [json.loads(str(row[2])) for row in check.checks()] == [[str(kept)]]


def test_one_expert_alone_starts_a_check_that_draws_nothing(tmp_path: Path) -> None:
    with _founded(tmp_path) as check:
        irene = check.expert()
        check.set_check(needed=1, size=5, when=frozenset())
        check.final()

        check.start(1)

        assert check.checks() == [(None, json.dumps([str(irene)]), "[]")]
        assert check.world.rows("SELECT id FROM review_batch") == []


def test_an_expert_who_joins_after_the_start_starts_a_check_through_her_grant(
    tmp_path: Path,
) -> None:
    with _founded(tmp_path) as check:
        check.expert()
        check.expert()
        check.set_check(
            needed=1, size=1, when=frozenset({ExpertsCheckTrigger.EXPERT_JOINS_OR_LEAVES})
        )
        early = _grant(check, check.expert())
        check.world.arrive(early)
        assert check.checks() == []
        check.final()
        check.start(1)

        joined = check.joiner()
        landed = _grant(check, joined)
        check.world.arrive(landed)
        check.world.arrive(landed)
        check.world.arrive(_grant(check, check.expert(), role=Role.SPECIALIST))
        check.world.arrive(_grant(check, check.expert()), verdict=Verdict.NOT_COUNTED)

        assert len(check.checks()) == 2
        assert str(joined) in json.loads(str(check.checks()[-1][1]))


def test_a_campaign_starts_once_its_survey_holds_the_final_sequences(tmp_path: Path) -> None:
    with _founded(tmp_path) as check:
        check.expert()
        check.expert()
        check.set_check(needed=2, size=5, when=frozenset({ExpertsCheckTrigger.EVERY_CAMPAIGN}))
        survey, other = uuid.uuid4(), uuid.uuid4()
        first = check.final(survey=survey)
        check.final(survey=other)
        check.start(1)
        second = check.final(survey=survey)

        check.start(2)

        campaign = [row for row in check.checks() if row[0] is not None]
        assert [(row[0], sorted(json.loads(str(row[2])))) for row in campaign] == [
            (str(survey), sorted([str(first), str(second)]))
        ]
        assert {row[2] for row in check.world.rows(_ROW)} == {None, str(survey)}


def test_a_campaign_and_a_joining_start_nothing_unless_she_asks_for_them(tmp_path: Path) -> None:
    with _founded(tmp_path) as check:
        check.expert()
        check.expert()
        check.set_check(needed=1, size=5, when=frozenset())
        check.final(survey=uuid.uuid4())
        check.start(1)

        check.world.arrive(_grant(check, check.joiner()))

        assert [row[0] for row in check.checks()] == [None]


def test_a_setting_carries_the_whole_check_into_the_next_change(tmp_path: Path) -> None:
    with _founded(tmp_path) as check:
        irene = check.expert()
        when = frozenset({ExpertsCheckTrigger.EVERY_CAMPAIGN})
        check.set_check(needed=40, size=460, when=when)

        check.world.service.set_assignment_idle_days(check.coordinator, 20)

        (changed,) = check.world.outbox.appended[-1]
        assert changed.body["experts_check_size"] == 460
        assert changed.body["experts_check"] == {
            "when": ["EveryCampaign"],
            "final_needed": 40,
            "experts": [str(irene)],
        }


def _grant(check: _Check, person: PersonId, *, role: Role = Role.EXPERT) -> Record:
    now = check.world.clock.now()
    return Record(
        identifier=RecordId(new_record_id(now)),
        type=ROLE_GRANT,
        version=1,
        author=check.coordinator,
        key=check.world.key,
        time=now,
        superseded_record=None,
        body={"person": str(person), "role": role.value, "valid_from": now.isoformat()},
    )
