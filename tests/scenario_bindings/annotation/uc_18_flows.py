"""The steps of UC-18 for the flows that correct a Final field (V1, V2, V3, V6, V7, V8, E2, E3, E5).

Each scene seeds the earlier answers of the annotators, then the expert corrects through
``record_answer`` and the record arrives as every record does. The experts on hand come from a
fake of the people view, and the shell beside the module lists the notices (C12 of D-1066). The
Then steps read the field through ``get_field_outcome`` and the queue rows of the module's file.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from typing import Final

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.errors import AnswererLostRole, AnswerLocked
from pacha.shared_kernel.dtos import (
    Answer,
    AnswerLock,
    FieldOutcome,
    MessageDraft,
    TrackEdit,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerPlace,
    FieldKind,
    FieldReaders,
    FieldState,
    NotCountedReason,
    NoticeKind,
    PersonStatus,
    Role,
    Severity,
    TrackKind,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    PersonId,
    RecordId,
    TrackId,
)
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import ArrivalKey, KeptActs
from tests.scenario_bindings.annotation.uc_18_computers import Beside
from tests.support.annotation import wording_of
from tests.support.bus import stamp_at
from tests.support.consensus import FakeExperts
from tests.support.drawn_boxes import placed_box
from tests.support.people_beside import PeopleBeside
from tests.support.records import sample_record
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import seed_vote
from tests.support.scenario_worlds import ShellBeside

_SINCE: Final = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)
"""The instant from which the experts of a scene hold their role, before every answer."""
_EVERY_ROLE: Final = ArrivalKey(_SINCE, RecordId(uuid.UUID(int=0)))


def _points(millionths: int) -> float:
    return round(millionths / 1_000_000, 2)


class CorrectionScene:  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # Steps share it.
    """One scenario of UC-18 over a review queue, with the experts and the shell beside it.

    Attributes:
        queue: The review batch and its world, whose sequence the scene's fields belong to.
        experts: The fake of the experts on hand, which every arrival reads.
        shell: The shell that lists the notices.
        people: Each person of the scene, by the name the step uses.
        row: The field that the scenario corrects.
        values: The values of the latest field that lists each name, by the name.
        row_values: The values that each field lists, by their names.
        authors: The people whose seeded answers each field holds.
        before: The answers on the field before the correction, as the file held them.
        dependents: The fields that depend on the corrected species.
        photos: The photos of the sequence that show the person.
        refused: The rules that the latest consistency check named.
        notices: The notices of each person before the latest act.
    """

    def __init__(
        self,
        queue: ReviewQueue,
        experts: FakeExperts,
        shell: ShellBeside,
        beside: Beside,
    ) -> None:
        """Keep the queue, the experts and the shell of one scenario.

        Args:
            queue: The review batch and its world.
            experts: The fake of the experts on hand.
            shell: The shell beside the module.
            beside: Opens the computers of Synchronisation and membership beside the world.
        """
        self.queue = queue
        self.experts = experts
        self.shell = shell
        self._beside = beside
        self._computer: PeopleBeside | None = None
        self.people: dict[str, PersonId] = {}
        self.annotators: list[PersonId] = []
        self.row: FieldOfASequenceId | None = None
        self.rows: list[FieldOfASequenceId] = []
        self.values: dict[str, FieldValueId] = {}
        self.row_values: dict[FieldOfASequenceId, dict[str, FieldValueId]] = {}
        self.authors: dict[FieldOfASequenceId, list[PersonId]] = {}
        self.before: list[tuple[object, ...]] = []
        self.dependents: tuple[FieldOfASequenceId, ...] = ()
        self.photos: tuple[MediaId, ...] = ()
        self.refused: list[Severity] = []
        self.locked_as = ""

    def computer(self) -> PeopleBeside:
        """Give the computer of Synchronisation and membership, founded at its first use."""
        if self._computer is None:
            self._computer = self._beside.people()
        return self._computer

    # --- Arranging

    def person(self, name: str, *roles: Role) -> PersonId:
        """Make the person of a step, once, with her roles in force."""
        if name not in self.people:
            made = self.queue.scene.scene.person(name, *roles)
            self.people[name] = made
            self.queue.world.people.names[made] = name
        made = self.people[name]
        held = [role for role in roles if role in {Role.EXPERT, Role.COORDINATOR}]
        self.experts.grants += [(made, role, _SINCE, _EVERY_ROLE) for role in held]
        if Role.COORDINATOR in roles:
            self.shell.audience.coordinator_set |= {made}
        return made

    def animal(self) -> TrackId:
        """Add one animal's track to the scene's sequence."""
        track = TrackId(uuid.uuid4())
        with self.queue.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, ?, 'animal', 'drawn', ?, NULL)",
                (str(track), 10 + len(self.rows), str(self.queue.scene.sequence)),
            )
        return track

    def field(
        self,
        kind: FieldKind,
        *names: str,
        track: TrackId | None = None,
        sensitive: tuple[str, ...] = (),
        people: tuple[str, ...] = (),
    ) -> FieldOfASequenceId:
        """Add one field with its values to the sequence, for one animal when a track is given."""
        world = self.queue.world
        field = ObservationFieldId(uuid.uuid4())
        world.give_field(field, FieldReaders.EVERY_MEMBER)
        listed = {name: FieldValueId(uuid.uuid4()) for name in names}
        self.values.update(listed)
        with world.by_hand() as rows:
            rows.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?", (kind.value, str(field))
            )
            for position, name in enumerate(names):
                value = listed[name]
                rows.execute(
                    "INSERT OR IGNORE INTO field_value (id, name, definition, shown_first,"
                    " camtrap_term, added_at, retired, field, position)"
                    " VALUES (?, ?, NULL, 0, ?, ?, 0, ?, ?)",
                    (
                        str(value),
                        to_column(wording_of(name)),
                        "human" if name in people else None,
                        _SINCE.isoformat(),
                        str(field),
                        position,
                    ),
                )
                if kind is FieldKind.SPECIES:
                    rows.execute(
                        "INSERT OR IGNORE INTO species (id, scientific_name, rank, sensitive,"
                        " identified_individually) VALUES (?, ?, 'species', ?, 0)",
                        (str(value), name, int(name in sensitive)),
                    )
        return self._row(field, track, listed)

    def row_of_the_same_field(
        self, first: FieldOfASequenceId, track: TrackId
    ) -> FieldOfASequenceId:
        """Add the row that another animal has of the observation field of a row."""
        ((field,),) = self.queue.world.rows(
            "SELECT field FROM field_of_a_sequence WHERE id = ?", str(first)
        )
        listed = self.row_values[first]
        return self._row(ObservationFieldId(uuid.UUID(str(field))), track, listed)

    def _row(
        self, field: ObservationFieldId, track: TrackId | None, listed: dict[str, FieldValueId]
    ) -> FieldOfASequenceId:
        row = self.queue.scene.add_row(field, track)
        self.rows.append(row)
        self.row_values[row] = listed
        return row

    def vote(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A vote has these parts.
        self,
        row: FieldOfASequenceId,
        answers: int,
        *,
        value: str | None = None,
        number: int | None = None,
        role: Role = Role.ANNOTATOR,
        person: PersonId | None = None,
    ) -> None:
        """Seed the earlier answers of people for one value or count, and judge the field."""
        world = self.queue.world
        for _ in range(answers):
            author = person or self.queue.scene.scene.person(str(uuid.uuid4()), role)
            if role is Role.ANNOTATOR and person is None:
                self.annotators.append(author)
            if role is Role.EXPERT:
                self.experts.grants.append((author, Role.EXPERT, _SINCE, _EVERY_ROLE))
            answer = seed_vote(
                world,
                author,
                None if value is None else self.row_values[row][value],
                role=role,
                row=row,
            )
            self.authors.setdefault(row, []).append(author)
            with world.by_hand() as rows:
                rows.execute(
                    "UPDATE observation SET number_value = ? WHERE id = ?", (number, answer)
                )
        self.settle(row)

    def settle(self, row: FieldOfASequenceId) -> None:
        """Judge a field whose answers were seeded."""
        with self.queue.world.own.transaction() as connection:
            FieldStates(connection, self.experts).derive(row)

    def final(self, row: FieldOfASequenceId) -> None:
        """Check the premise of a scene: the field is Final before the correction."""
        assert self.state(row) is FieldState.FINAL, self.state(row)
        self.row = row
        self.before = self.answers(row)

    def sensitive_tapir(self) -> TrackId:
        """Add a tapir on one track, a sensitive species that two annotators and an expert made."""
        track = self.animal()
        species = self.field(FieldKind.SPECIES, "tapir", track=track, sensitive=("tapir",))
        # A sensitive species needs an expert: Nadia answered it, so the scene adds no other one.
        self.vote(species, 1, value="tapir", role=Role.EXPERT, person=self.people["Nadia"])
        self.vote(species, 2, value="tapir")
        assert self.state(species) is FieldState.FINAL
        self.annotators.clear()
        return track

    def tapir_life_stage(self) -> None:
        """A tapir's life stage, Final as adult from four annotators' answers of 5.55 points."""
        track = self.sensitive_tapir()
        species = self.rows[-1]
        row = self.field(FieldKind.LIST_OF_VALUES, "adult", "calf", track=track)
        self.depends(species, row)
        self.vote(row, 4, value="adult")
        self.final(row)
        assert self.points(row) == {"adult": 5.55}

    def life_stage(self, answers: int) -> None:
        """A deer's life stage, Final as adult from the annotators' answers."""
        row = self.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=self.animal())
        self.vote(row, answers, value="adult")
        self.final(row)

    def depends(self, species: FieldOfASequenceId, *rows: FieldOfASequenceId) -> None:
        """Make the fields of rows depend on the species field of another row (D-510)."""
        with self.queue.world.by_hand() as writer:
            for row in rows:
                writer.execute(
                    "INSERT INTO observation_field_dependents (depends_on, dependents)"
                    " SELECT s.field, d.field FROM field_of_a_sequence s, field_of_a_sequence d"
                    " WHERE s.id = ? AND d.id = ?",
                    (str(species), str(row)),
                )

    def activate(self, name: str) -> None:
        """Make an inactive person an active expert from the arrival of the change's record on."""
        self.computer().change(self.people[name], status=PersonStatus.ACTIVE)
        person = self.person(name)
        world = self.queue.world
        grant = sample_record(record_type="RoleGrant")
        landed = ArrivalKey(stamp_at(world.minutes + 1), grant.identifier)
        self.experts.grants.append((person, Role.EXPERT, _SINCE, landed))
        world.arrive(
            grant.model_copy(update={"body": {"person": str(person), "role": Role.EXPERT.value}})
        )

    def final_species(self) -> None:
        """A species Final as white-tailed deer from three annotators, on one animal."""
        row = self.field(
            FieldKind.SPECIES, "white-tailed deer", "puma", track=self.queue.scene.track
        )
        self.vote(row, 3, value="white-tailed deer")
        self.final(row)

    def _ivos_batch(self) -> None:
        self.person("Ivo", Role.ANNOTATOR)
        self.final_species()

    def _greta_on_the_bus(self) -> None:
        # Greta is a person of the computer of Synchronisation, so that Nadia can change her roles.
        self.people["Greta"] = self.computer().admit("Greta", Role.EXPERT)
        self.experts.grants.append((self.people["Greta"], Role.EXPERT, _SINCE, _EVERY_ROLE))
        self.person("Nadia", Role.COORDINATOR)

    def _ivo_is_offered_no_correction(self) -> bool:
        place = self.queue.world.service.get_answer_place(self.people["Ivo"], self.field_of(None))
        try:
            self.save("Ivo", value="puma")
        except AnswererLostRole:
            return place is AnswerPlace.ANNOTATE_SEQUENCE
        return False

    def _remove_role(self) -> None:
        greta = self.people["Greta"]
        self.computer().change(greta, roles_to_remove=frozenset({Role.EXPERT}))
        world = self.queue.world
        self.experts.removals[greta] = ArrivalKey(
            stamp_at(world.minutes), RecordId(uuid.UUID(int=0))
        )

    def _arrive_refused(self) -> None:
        # Synchronisation's arrival check refuses a record of a role that ended (D-370).
        self._beside.exchange().synchronise()
        written = [record for batch in self.queue.world.outbox.appended for record in batch]
        late = written[self.queue.landed :]
        for each in late:
            self._beside.kept.kept[each.identifier] = KeptActs(acts=1, cause="role removed")
        self.queue.world.arrive(*late, verdict=Verdict.NOT_COUNTED)
        self.queue.landed = len(written)

    def _kept_with_its_reason(self) -> bool:
        kept = self.queue.world.rows(
            "SELECT counted, not_counted_reason FROM answer WHERE classified_by = ?",
            str(self.people["Greta"]),
        )
        return kept == [(0, NotCountedReason.ROLE_OR_ACCESS_ENDED.value)] and (
            "Greta",
            False,
        ) in self.listed("Greta")

    def _is_told(self, name: str, kind: NoticeKind) -> bool:
        return any(notice.kind is kind for notice in self.shell.notices_of(self.people[name]))

    def person_track_of_deer(self) -> None:
        """A deer's species on the sequence's one track, with its count, sex and life stage."""
        track = self.queue.scene.track
        species = self.field(
            FieldKind.SPECIES,
            "white-tailed deer",
            "person",
            track=track,
            people=("person",),
        )
        self.vote(species, 3, value="white-tailed deer")
        self.final(species)
        assert self.points(species) == {"white-tailed deer": 4.16}
        count = self.field(FieldKind.NUMBER, track=track)
        self.vote(count, 3, number=1)
        sex = self.field(FieldKind.LIST_OF_VALUES, "female", "male", track=track)
        self.vote(sex, 3, value="female")
        stage = self.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=track)
        self.vote(stage, 3, value="adult")
        self.depends(species, count, sex, stage)
        for row in (count, sex, stage):
            assert self.state(row) is FieldState.FINAL
        self.dependents = (count, sex, stage)
        # The annotators answered one field each; the notices below name three people.
        del self.annotators[3:]
        self.row = species
        self.before = self.answers()

    # --- Acting

    def save(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One answer has these parts.
        self,
        name: str,
        *,
        row: FieldOfASequenceId | None = None,
        value: str | None = None,
        count: int | None = None,
        comment: str | None = None,
        tracks: tuple[TrackEdit, ...] = (),
    ) -> None:
        """Save a person's answer on the field through ``record_answer``, without sending it."""
        answer = Answer(
            kind=AnswerKind.VALUE,
            value=None if value is None else str(self.row_values[self.field_of(row)][value]),
            rank=None,
            count=count,
            comment=comment,
            tracks=tracks,
        )
        self.queue.world.service.record_answer(self.people[name], self.field_of(row), answer)

    def correct(self, name: str, **given: object) -> None:
        """Save a correction and let its record arrive."""
        self.save(name, **given)  # type: ignore[arg-type]  # The keys are those of save.
        self.queue.land()

    # --- Reading

    def field_of(self, row: FieldOfASequenceId | None) -> FieldOfASequenceId:
        """Give the row named, or the field that the scenario corrects."""
        chosen = row or self.row
        assert chosen is not None, "a Given step made the field"
        return chosen

    def state(self, row: FieldOfASequenceId | None = None) -> FieldState:
        """Read the field's state."""
        ((state,),) = self.queue.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(self.field_of(row))
        )
        return FieldState(str(state))

    def outcome(self, name: str, row: FieldOfASequenceId | None = None) -> FieldOutcome:
        """Read how the field stands after the person's answer."""
        return self.queue.world.service.get_field_outcome(self.people[name], self.field_of(row))

    def outcome_of_author(self) -> FieldOutcome:
        """Read how the field stands through the outcome of one of the people who answered it."""
        row = self.field_of(None)
        return self.queue.world.service.get_field_outcome(self.authors[row][0], row)

    def read_as_author(self, row: FieldOfASequenceId) -> FieldState:
        """Read a field through the outcome of one of the people who answered it."""
        return self.queue.world.service.get_field_outcome(self.authors[row][0], row).state

    def listed(self, name: str) -> list[tuple[str | None, bool]]:
        """Read the authors of the field's answers, each with whether the answer counts."""
        views = self.queue.world.service.list_answers_on_field(
            self.people[name], self.field_of(None)
        )
        return [(view.author, view.counted_as_vote) for view in views]

    def points(self, row: FieldOfASequenceId) -> dict[str, float]:
        """Read the points that each value holds, by the value's name, from the reading."""
        reading = FieldStates(self.queue.world.own.connection, self.experts).reading(row)
        assert reading is not None
        names = {str(value): name for name, value in self.values.items()}
        return {
            names.get(option.option, option.option): _points(option.points)
            for option in reading.judgement.options
        }

    def standing(self, name: str, row: FieldOfASequenceId | None = None) -> dict[str, float]:
        """Read the points of each value from the outcome of the person's answer."""
        names = {str(value): key for key, value in self.values.items()}
        return {
            names.get(option.value, option.value): _points(option.points)
            for option in self.outcome(name, row).standing.options
        }

    def answers(self, row: FieldOfASequenceId | None = None) -> list[tuple[object, ...]]:
        """Read the answers on the field with their authors, states and verdicts."""
        return self.queue.world.rows(
            "SELECT a.id, a.classified_by, a.state, a.counted FROM answer a JOIN observation o"
            " ON o.id = a.id WHERE o.field_of_a_sequence = ? ORDER BY a.id",
            str(self.field_of(row)),
        )

    def earlier_answers_stay(self) -> bool:
        """Tell whether every answer from before the correction is still there, unchanged."""
        now = self.answers()
        return bool(self.before) and all(each in now for each in self.before)

    def waiting(self, row: FieldOfASequenceId | None = None) -> list[str]:
        """Read the reasons for which the field waits in the review queue."""
        return [
            str(reason)
            for (reason,) in self.queue.world.rows(
                "SELECT reason FROM review_queue_entry WHERE field_of_a_sequence = ?"
                " AND waiting = 1",
                str(self.field_of(row)),
            )
        ]

    def reopened_notices(self, person: PersonId) -> int:
        """Count the notices of a reopened field that the person holds."""
        return sum(
            1
            for notice in self.shell.notices_of(person)
            if notice.kind is NoticeKind.FIELD_REOPENED
        )

    def told_authors_and_coordinators(self, authors: int) -> bool:
        """Tell whether each of the annotators and every coordinator holds a notice."""
        coordinators = self.shell.audience.coordinator_set
        assert len(self.annotators) == authors, self.annotators
        return bool(coordinators) and all(
            self.reopened_notices(person) >= 1 for person in (*self.annotators, *coordinators)
        )

    # --- The steps

    def _three_experts(self) -> None:
        self.person("Nadia", Role.COORDINATOR, Role.EXPERT)
        self.person("Henrik", Role.EXPERT)
        self.person("Greta", Role.EXPERT)

    def _guans(self) -> None:
        self.animal()

    def _guan_life_stages(self) -> None:
        self.person("Henrik", Role.EXPERT)
        # A second expert stays active, so the corrected field has somebody to go to (D-941).
        self.person("Greta", Role.EXPERT)
        self.person("Nadia", Role.COORDINATOR)
        rows = []
        for _ in range(3):
            row = self.field(FieldKind.LIST_OF_VALUES, "adult", "juvenile", track=self.animal())
            self.vote(row, 3, value="adult")
            assert self.points(row) == {"adult": 4.16}
            assert self.state(row) is FieldState.FINAL
            rows.append(row)
        self.rows = rows
        self.final(rows[2])

    def _only_expert(self) -> None:
        self.person("Nadia", Role.COORDINATOR, Role.EXPERT)

    def _inactive_experts(self) -> None:
        computer = self.computer()
        for name in ("Henrik", "Greta"):
            self.people[name] = computer.admit(name, Role.EXPERT)
            computer.set_inactive(self.people[name])

    def _tapir_adult_count(self) -> None:
        self.person("Henrik", Role.EXPERT)
        self.person("Nadia", Role.COORDINATOR, Role.EXPERT)
        track = self.sensitive_tapir()
        species = self.rows[-1]
        row = self.field(FieldKind.NUMBER, track=track)
        self.depends(species, row)
        self.vote(row, 4, number=1)
        self.final(row)

    def _one_track(self) -> None:
        # The review scene's own track goes, so that the tapir's track is the sequence's only one.
        with self.queue.world.own.transaction() as connection:
            connection.execute(
                "DELETE FROM track WHERE sequence = ? AND id NOT IN"
                " (SELECT track FROM field_of_a_sequence WHERE id = ?)",
                (str(self.queue.scene.sequence), str(self.field_of(None))),
            )

    def _count_check(self, count: int, name: str = "Henrik") -> list[Severity]:
        answer = Answer(
            kind=AnswerKind.VALUE, value=None, rank=None, count=count, comment=None, tracks=()
        )
        broken = self.queue.world.service.list_broken_consistency_rules(
            self.people[name], self.field_of(None), answer
        )
        return [rule.severity for rule in broken]

    def _henrik_locked(self) -> None:
        self.person("Henrik", Role.EXPERT)
        row = self.field(FieldKind.LIST_OF_VALUES, "female", "male", track=self.animal())
        self.vote(row, 1, value="female", role=Role.EXPERT, person=self.people["Henrik"])
        with self.queue.world.own.transaction() as connection:
            connection.execute(
                "UPDATE answer SET locked = 1, assignment = ? WHERE classified_by = ?",
                (str(uuid.uuid4()), str(self.people["Henrik"])),
            )
        self.row = row

    def _three_photos(self) -> None:
        third = MediaId(uuid.uuid4())
        world = self.queue.world
        self.photos = (*self.queue.scene.media, third)
        world.media.orders[self.queue.scene.sequence] = self.photos
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                " track) SELECT ?, box, kind, score, instant, ?, observation, track"
                " FROM bounding_box WHERE track = ? LIMIT 1",
                (str(uuid.uuid4()), str(third), str(self.queue.scene.track)),
            )

    def _guan_count(self) -> None:
        self.animal()
        self.animal()
        row = self.field(FieldKind.NUMBER, track=self.queue.scene.track)
        self.vote(row, 3, number=1)
        self.final(row)
        assert self.points(row) == {"1": 4.16}

    def _sex_final(self) -> None:
        self.vote(self.field_of(None), 3, value="female")
        self.final(self.field_of(None))

    def _write_comment(self) -> None:
        row = self.queue.world.rows(
            "SELECT field FROM field_of_a_sequence WHERE id = ?", str(self.field_of(None))
        )
        self.queue.world.service.write_message(
            self.people["Henrik"],
            MessageDraft(
                sequence=self.queue.scene.sequence,
                field=ObservationFieldId(uuid.UUID(str(row[0][0]))),
                text="photo 3 shows a male",
                addressed_to=None,
                reply_to=None,
                reference=None,
            ),
        )
        self.queue.land()

    def _box_answer(self) -> None:
        track = TrackId(
            uuid.UUID(
                str(
                    self.queue.world.rows(
                        "SELECT track FROM field_of_a_sequence WHERE id = ?", str(self.row)
                    )[0][0]
                )
            )
        )
        box = placed_box(self.queue.scene.media[1])
        edit = TrackEdit(track=track, kind=TrackKind.ANIMAL, boxes=(box,))
        self.correct("Greta", value="adult", comment="antlers fully grown", tracks=(edit,))

    def given_step(self, text: str) -> Callable[[], None] | None:
        """Give the act that arranges the state of a Given step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            '"Nadia", a coordinator who also holds the expert role, and the experts "Henrik" and'
            ' "Greta" are active': self._three_experts,
            'a clip from the station "ST13" shows three Andean guans': self._guans,
            "the life stage of each guan is Final as adult from three annotators' answers holding"
            " 4.16 points": self._guan_life_stages,
            'the life stage of a white-tailed deer from the station "ST16" is Final as adult': (
                self._greta_and_deer
            ),
            'the life stage of a white-tailed deer from the station "ST16" is Final as adult from'
            " five annotators' answers holding 6.93 points": lambda: self.life_stage(5),
            '"Nadia", a coordinator who also holds the expert role, is the only active expert': (
                self._only_expert
            ),
            'the experts "Henrik" and "Greta" are inactive': self._inactive_experts,
            'the life stage of the tapir in the sequence "ST03_R1-0412" is Final as adult from four'
            " annotators' answers holding 5.55 points": self.tapir_life_stage,
            'the count of a tapir from the station "ST03" is Final as 1 from four annotators\''
            " answers holding 5.55 points": self._tapir_adult_count,
            "the sequence has 1 track": self._one_track,
            'the expert "Henrik" answered the sex of a puma from the station "ST07" as female in a'
            " review batch and then saw the earlier answers": self._henrik_locked,
            "the sex later became Final as female": self._sex_final,
            'the life stage of the tapir in the sequence "ST03_R1-0412" is Final on the computer of'
            ' "Nadia" as adult from four annotators\' answers holding 5.55 points': (
                self.tapir_life_stage
            ),
            '"Nadia" opens that life stage': lambda: self.final(self.field_of(None)),
            'the species of the sequence "ST06_R1-0087" is Final as white-tailed deer from three'
            " annotators' answers holding 4.16 points": self.person_track_of_deer,
            "the sequence has three photos and one track, which shows a person crouching by the"
            " trail": self._three_photos,
            'the photos of the sequence "ST16_R1-0230" are on the computer of "Greta", because'
            ' another of its fields is in a review batch of "Greta"': lambda: None,
            "its count is Final as 1 white-tailed deer from three annotators' answers holding 4.16"
            " points": self._guan_count,
            "the sequence has 2 tracks": lambda: None,
            'the annotator "Ivo" has a batch with a sequence whose species is Final': (
                self._ivos_batch
            ),
            '"Nadia" is a coordinator': lambda: None,
            'the expert "Greta" is offline on a bus': self._greta_on_the_bus,
            'the computer of "Greta" is offline': lambda: None,
        }
        return steps.get(text)

    def _greta_and_deer(self) -> None:
        self.person("Greta", Role.EXPERT)
        self.life_stage(3)

    def when_step(self, text: str) -> Callable[[], None] | None:
        """Give the act of a When step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            'the expert "Henrik" corrects only the life stage of Animal 3 to juvenile': (
                lambda: self.correct("Henrik", value="juvenile")
            ),
            'the expert "Greta" answers adult, with a box on photo 2 and the comment "antlers fully'
            ' grown"': self._box_answer,
            '"Greta" answers juvenile, with a reason': (
                lambda: self.correct("Greta", value="juvenile", comment="the antlers are small")
            ),
            '"Nadia" corrects that life stage to calf': lambda: self.correct("Nadia", value="calf"),
            'the expert "Henrik" lowers the count to 0': self._lower,
            '"Henrik" raises the count to 2, with the reason "a smaller tapir stands behind the'
            ' adult"': self._raise,
            '"Henrik" saves again': lambda: self.correct(
                "Henrik", count=2, comment="a smaller tapir stands behind the adult"
            ),
            '"Henrik" opens the Final sex a month later to correct it to male': self._open_later,
            '"Henrik" writes the comment "photo 3 shows a male"': self._write_comment,
            '"Henrik" corrects the same life stage to calf on another computer': lambda: self.save(
                "Henrik", value="calf"
            ),
            'the answer of "Henrik" reaches the computer of "Nadia"': self._reach,
            '"Nadia" saves calf': lambda: self.correct("Nadia", value="calf"),
            '"Henrik" answers person for that track, with no species, count, sex or life stage': (
                lambda: self.correct("Henrik", value="person")
            ),
            '"Greta" answers 2 for the count at 09:50': lambda: self.save("Greta", count=2),
            'the connection returns at 10:20 and the answer arrives while "Greta" still holds the'
            " expert role": self._reach,
            '"Greta" becomes active again': lambda: self.activate("Greta"),
            '"Ivo" opens that sequence': lambda: None,
            '"Greta" corrects the Final species of a sequence from the station "ST16" at 09:50': (
                lambda: self.save("Greta", value="puma")
            ),
            '"Nadia" removes the expert role of "Greta" at 10:00': self._remove_role,
            'the answer of "Greta" arrives at 10:20': self._arrive_refused,
        }
        return steps.get(text)

    def _reach(self) -> None:
        # The computer exchanges what it holds, and the fake of the exchange lands the records in
        # Annotation, as Synchronisation hands them over.
        self._beside.exchange().synchronise()
        self.queue.land()

    def _lower(self) -> None:
        self.refused = self._count_check(0)

    def _raise(self) -> None:
        self.refused = self._count_check(2)

    def _lock(self) -> AnswerLock:
        return self.queue.world.service.get_answer_lock(self.people["Henrik"], self.field_of(None))

    def _open_later(self) -> None:
        self.queue.world.clock.advance(dt.timedelta(days=30))
        assert self._lock().locked
        with_answer = Answer(
            kind=AnswerKind.VALUE,
            value=str(self.row_values[self.field_of(None)]["male"]),
            rank=None,
            count=None,
            comment=None,
            tracks=(),
        )
        record = self.queue.world.service.record_answer
        try:
            record(self.people["Henrik"], self.field_of(None), with_answer)
        except AnswerLocked as refusal:
            self.locked_as = type(refusal).__name__

    def _both_current(self, *names: str) -> bool:
        authors = {str(self.people[name]) for name in names}
        states = {
            str(author): state
            for _, author, state, counted in self.answers()
            if str(author) in authors and counted
        }
        return states == dict.fromkeys(authors, "Current")

    def _people_counted(self) -> bool:
        value = self.row_values[self.field_of(None)]["person"]
        counted = self.queue.world.rows(
            "SELECT COUNT(DISTINCT f.track) FROM field_of_a_sequence f JOIN observation o ON"
            " o.field_of_a_sequence = f.id JOIN answer a ON a.id = o.id JOIN observation_values v"
            " ON v.observation = o.id WHERE f.sequence = ? AND v.field_value = ? AND a.counted = 1",
            str(self.queue.scene.sequence),
            str(value),
        )
        counts = self.queue.world.service.get_people_and_vehicles(
            self.people["Henrik"], self.field_of(None)
        )
        return (
            counted == [(1,)]
            and counts.people == 1
            and self.outcome("Henrik").answer.counted_as_vote
        )

    def _photos_marked(self) -> bool:
        # Publication reads these marks through Annotation's view and leaves their media out.
        shown = self.queue.world.service.get_people_and_vehicles(
            self.people["Henrik"], self.field_of(None)
        )
        return {str(each) for each in shown.media_not_public} == {str(each) for each in self.photos}

    def _photos_left_out(self) -> bool:
        # Publication leaves out each medium that Annotation's view holds a standing mark for.
        marked = self.queue.world.rows("SELECT medium FROM not_public_mark WHERE lifted = 0")
        return {str(medium) for (medium,) in marked} == {str(each) for each in self.photos}

    def _dependents_are_not_final(self) -> bool:
        return all(self.read_as_author(row) is not FieldState.FINAL for row in self.dependents)

    def _unsent(self) -> bool:
        arrived = self.queue.world.rows(
            "SELECT o.arrived_at FROM observation o JOIN answer a ON a.id = o.id"
            " WHERE a.classified_by = ?",
            str(self.people["Greta"]),
        )
        # Annotation appends its records to the outbox of Synchronisation, which counts them.
        computer = self.computer()
        summary = computer.sync.service.get_outbox_summary
        before = summary(computer.coordinator).answers_waiting
        written = [record for batch in self.queue.world.outbox.appended for record in batch]
        waiting = written[self.queue.landed :]
        computer.sync.outbox.append(*waiting)
        after = summary(computer.coordinator).answers_waiting
        return arrived == [(None,)] and after == before + len(waiting)

    def _open_on_her_copy(self) -> bool:
        return self.outcome("Greta").state is FieldState.OPEN and self.standing("Greta") == {
            "1": 4.16,
            "2": 3.48,
        }

    def _counts_everywhere(self) -> bool:
        return (
            self._both_current("Greta")
            and not self._count_check(2, "Greta")
            and self.outcome("Greta").answer.counted_as_vote
        )

    def then_step(self, text: str) -> Callable[[], bool] | None:
        """Give the check of a Then step, or None when none does."""
        steps: dict[str, Callable[[], bool]] = {
            "adult leads by 0.68 points, under the 2.94 of an ordinary species": (
                lambda: self.standing("Henrik") == {"adult": 4.16, "juvenile": 3.48}
            ),
            "PACHA shows the life stage of Animal 3 Open again, the answer saved and the field back"
            " in the review queue": lambda: (
                self.state() is FieldState.OPEN and self.outcome("Henrik").in_review_queue
            ),
            "the life stages of Animals 1 and 2 stay Final": lambda: all(
                self.read_as_author(row) is FieldState.FINAL for row in self.rows[:2]
            ),
            "PACHA shows one more agreeing answer": lambda: (
                ("Greta", True) in self.listed("Greta")
                and len(self.answers()) == len(self.before) + 1
            ),
            "the life stage stays Final": lambda: self.outcome("Greta").state is FieldState.FINAL,
            "nothing enters the review queue": lambda: (
                not self.outcome("Greta").in_review_queue and not self.waiting()
            ),
            "PACHA shows the answer saved and counted": lambda: (
                ("Greta", True) in self.listed("Greta")
            ),
            "adult still leads by 3.46 points, above the 2.94 the rule asks, with five people"
            " agreeing": lambda: (
                self.standing("Greta") == {"adult": 6.93, "juvenile": 3.48}
                and self.outcome("Greta").standing.agreeing_people >= 5
            ),
            "the life stage stays Final as adult": lambda: (
                self.outcome("Greta").state is FieldState.FINAL
            ),
            "PACHA puts the life stage in the review queue, still Final, with the reason that"
            ' answers disagree, for "Henrik" or "Nadia"': lambda: (
                self.waiting() == ["answers disagree"]
                and self.outcome("Greta").in_review_queue
                and self.outcome("Greta").state is FieldState.FINAL
            ),
            "no notice goes out": lambda: (
                not any(
                    self.reopened_notices(person)
                    for person in (*self.annotators, *self.shell.audience.coordinator_set)
                )
            ),
            "the five adult answers stay as they were": lambda: (
                len(self.listed("Greta")) == 6 and self.earlier_answers_stay()
            ),
            "PACHA saves the answer and says that no other expert can review the correction": (
                lambda: self.outcome("Nadia").waits_for_another_expert
            ),
            "PACHA shows the life stage Open, calf counted at 3.48 points beside adult at 5.55,"
            " with what the field still needs": lambda: (
                self.state() is FieldState.OPEN
                and self.standing("Nadia") == {"adult": 5.55, "calf": 3.48}
                and bool(self.outcome("Nadia").answers_needed)
            ),
            "the life stage does not enter the review queue": lambda: (
                not self.outcome("Nadia").in_review_queue and not self.waiting()
            ),
            "the life stage appears on the coordinators' first screen as \"necesita otro experto o"
            ' un especialista"': lambda: self.outcome("Nadia").waits_for_another_expert,
            'PACHA does not offer the life stage to "Nadia" again': lambda: (
                not self.outcome("Nadia").in_review_queue
            ),
            "PACHA tells the four annotators and the coordinators that the life stage reopened": (
                lambda: self.told_authors_and_coordinators(4)
            ),
            "the four adult answers stay as they were": lambda: (
                len(self.listed("Nadia")) == 5 and self.earlier_answers_stay()
            ),
            "PACHA names the rule, an animal with a count of zero, and saves nothing": (
                lambda: self._count_check(0) == [Severity.ERROR] and self.answers() == self.before
            ),
            'PACHA asks "Henrik" to look again': lambda: self._count_check(2) == [Severity.WARNING],
            "PACHA keeps the count of 2": lambda: (
                ("Henrik", True) in self.listed("Henrik")
                and self.outcome("Henrik").answer.count == 2
            ),
            "the four answers of 1 lead by 2.07 points, under the 4.18 that a tapir's count"
            " needs": (lambda: self.standing("Henrik") == {"1": 5.55, "2": 3.48}),
            "PACHA shows the count Open again, the answer saved and the field back in the review"
            " queue": lambda: (
                self.state() is FieldState.OPEN and self.outcome("Henrik").in_review_queue
            ),
            'PACHA says that the earlier answer of "Henrik" on the field is locked': (
                lambda: self._lock().locked and self.locked_as == "AnswerLocked"
            ),
            "PACHA offers to add a comment to that answer": lambda: self._lock().may_add_comment,
            "PACHA saves the comment with the earlier answer and adds no answer": (
                self._comment_saved
            ),
            "the sex stays Final as female": lambda: (
                self.outcome("Henrik").state is FieldState.FINAL
            ),
            'PACHA does not refuse the answer of "Nadia", because the field was Final when "Nadia"'
            " opened it": lambda: ("Nadia", True) in self.listed("Nadia"),
            'PACHA shows the answer of "Henrik" beside the answer of "Nadia", both Current': (
                lambda: (
                    self._both_current("Henrik", "Nadia")
                    and {name for name, counted in self.listed("Nadia") if counted}
                    >= {"Henrik", "Nadia"}
                )
            ),
            "calf leads adult by 1.41 points, 6.95 against 5.55, less than the 4.18 the rule"
            " asks": (lambda: self.standing("Nadia") == {"calf": 6.95, "adult": 5.55}),
            'the life stage is Open again and back in the review queue, for "Greta"': lambda: (
                self.state() is FieldState.OPEN and self.outcome("Nadia").in_review_queue
            ),
            "PACHA counts 1 person from the track": self._people_counted,
            "PACHA marks the three photos of the sequence not public at once": self._photos_marked,
            "white-tailed deer leads by 0.68 points, under the 2.94 the rule asks": lambda: (
                self.standing("Henrik") == {"white-tailed deer": 4.16, "person": 3.48}
            ),
            'the species is Open again and back in the review queue for "Greta" and "Nadia"': (
                lambda: self.state() is FieldState.OPEN and self.outcome("Henrik").in_review_queue
            ),
            "the deer's count, sex and life stage no longer count as Final while the species is"
            " Open": self._dependents_are_not_final,
            "PACHA tells the three annotators and the coordinators": lambda: (
                self.told_authors_and_coordinators(3)
            ),
            "no package for publication carries the three photos": self._photos_left_out,
            'PACHA shows the answer "por enviar"': self._unsent,
            'on the copy of "Greta", PACHA shows the count Open, with 1 ahead by 0.68 points, under'
            " the 2.94 the rule asks": self._open_on_her_copy,
            "nothing enters the review queue and no notice goes out yet": lambda: (
                self.waiting() == []
                and not any(self.reopened_notices(each) for each in self.annotators)
            ),
            "the answer passes the consistency rules and counts on every computer": (
                self._counts_everywhere
            ),
            'the count is Open again and back in the review queue for "Henrik" and "Nadia"': (
                lambda: self.state() is FieldState.OPEN and self.outcome("Greta").in_review_queue
            ),
            'PACHA offers "Ivo" no correction': self._ivo_is_offered_no_correction,
            'the answer waits in the outbox of "Greta"': self._unsent,
            "the answer stays in the history, not counted, with its reason": (
                self._kept_with_its_reason
            ),
            'PACHA tells "Greta"': lambda: self._is_told("Greta", NoticeKind.RECORD_NOT_COUNTED),
            '"Nadia" may count the answer': lambda: self._is_told(
                "Nadia", NoticeKind.RECORDS_KEPT_NOT_COUNTED
            ),
            "the species stays Final as it was": lambda: (
                self.outcome("Greta").state is FieldState.FINAL
            ),
            'the life stage enters the review queue for the review batches of "Greta"': lambda: (
                self.waiting() == ["answers disagree"] and self.outcome("Nadia").in_review_queue
            ),
        }
        return steps.get(text)

    def _comment_saved(self) -> bool:
        messages = self.queue.world.rows(
            "SELECT text FROM message WHERE author = ?", str(self.people["Henrik"])
        )
        listed = self.listed("Henrik")
        return (
            messages == [("photo 3 shows a male",)]
            and len(listed) == len(self.before)
            and self.answers() == self.before
        )
