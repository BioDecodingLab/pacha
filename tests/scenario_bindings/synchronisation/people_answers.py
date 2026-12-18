"""The steps of UC-36 V12, which exclude the answers of a person who loses the expert role.

The flow crosses two modules. Synchronisation and membership holds the people and removes the
role through ``update_person``. Annotation holds the answers, and its world stands for the same
computer: it lists the fields that would leave Final, excludes the answers and judges the fields
again. The Desktop shell sits beside Annotation and lists the notices that the exclusion owes the
authors and the coordinators (UC-36 V12.4, D-943).
"""

import dataclasses
import json
import uuid
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import Final

from pacha.annotation.batch_records import EXCLUDE_PERSON_ANSWERS
from pacha.desktop_shell.audience import ReopenedField
from pacha.shared_kernel.dtos import FieldLeavingFinal
from pacha.shared_kernel.enumerations import NoticeKind, Role
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.synchronisation.people_media import do_nothing, handler_of
from tests.support.annotation import PartitionWorld
from tests.support.founding import FoundingWorld
from tests.support.people_beside import PeopleBeside
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes
from tests.support.scenario_worlds import ShellBeside, digest_of

FLOWS: Final = frozenset({"V12"})
"""The flows of UC-36 that this module's steps run."""

_LEAVING: Final = 12
"""The fields that leave Final when Raúl's answers are excluded."""
_STAYING: Final = 1
"""The field that stays Final, since other answers keep it so."""
_VOTERS: Final = 4
"""The annotators whose votes keep the staying field Final without the expert's answer."""


@dataclasses.dataclass
class PeopleAnswers:  # pylint: disable=too-many-instance-attributes  # Each fact that a step keeps.
    """The worlds of one scenario of V12, and what its steps keep.

    Attributes:
        sync: The computer of Synchronisation and membership, whose founder is Beatriz.
        beside: The same computer beside Annotation's world, which follows its people.
        queue: Annotation's review batch of 13 sequences, one field each.
        shell: The Desktop shell beside Annotation, which lists the notices.
        raul: The expert who loses the role, once recorded.
        sara: The annotator who answered the first field, once recorded.
        authors: The authors of the answers on each field.
        preview: What the coordinator saw before she confirmed, once she asked.
        raul_answers: How many answers Raúl gave, counted when his role went.
    """

    sync: FoundingWorld
    beside: PeopleBeside
    queue: ReviewQueue
    shell: ShellBeside
    raul: PersonId | None = None
    sara: PersonId | None = None
    authors: dict[FieldOfASequenceId, set[PersonId]] = dataclasses.field(default_factory=dict)
    preview: list[FieldLeavingFinal] = dataclasses.field(default_factory=list)
    raul_answers: int = 0

    @classmethod
    def open(
        cls, sync: FoundingWorld, beatriz: PersonId, folder: Path, stack: ExitStack
    ) -> "PeopleAnswers":
        """Open Annotation's world and the shell in folders of their own, which the stack closes.

        Args:
            sync: The founded computer of the scenario.
            beatriz: Its founder.
            folder: The scenario's folder, which holds the new worlds beside the first.
            stack: Closes the new worlds at the scenario's end.

        Returns:
            The worlds, joined.
        """
        (folder / "annotation").mkdir()
        world = stack.enter_context(PartitionWorld.open(folder / "annotation"))
        shell = stack.enter_context(ShellBeside.beside(world, folder / "shell"))
        queue = ReviewQueue.take(world, doubts=_LEAVING + _STAYING)
        beside = PeopleBeside.over(sync, world, beatriz)
        shell.audience.coordinator_set = frozenset({beatriz})
        return cls(sync, beside, queue, shell)

    @property
    def world(self) -> PartitionWorld:
        """Annotation's world."""
        return self.queue.world

    @property
    def _rows(self) -> tuple[FieldOfASequenceId, ...]:
        return self.queue.scene.fields

    def given(self, step: Step) -> None:
        """Arrange the expert and the answers that make fields Final."""
        handler_of(self._givens(), step, "Given")()

    def when(self, step: Step) -> None:
        """Remove the role through ``update_person``, or confirm the exclusion."""
        handler_of(self._whens(), step, "When")()

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through Annotation's queries and rows."""
        return handler_of(self._thens(), step, "Then")()

    def snapshot(self) -> bytes:
        """Digest Annotation's world, which a Then step must leave as it found it."""
        return digest_of(self.world)

    def _givens(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (r"is an identified coordinator of the organisation$", do_nothing),
            (r"^the coordinators opened the restricted field", do_nothing),
            (r"^Raúl Ibáñez holds the expert role", self._raul_is_an_expert),
            (r"^excluding Raúl Ibáñez's answers would take 12 fields out of Final", self._twelve),
            (r"^Sara Gil, an annotator, answered the species of LOM03_R1-0437", self._sara),
            (r"^Raúl Ibáñez answered the species of LOM03_R1-0440", self._the_staying_field),
        ]

    def _whens(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (r"^Beatriz removes the expert role of Raúl Ibáñez", self._remove_the_role),
            (r"^Beatriz confirms$", self._confirm),
        ]

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        return [
            (r"^PACHA previews the 12 fields that would leave Final", self._previews_twelve),
            (r"^the preview leaves out the species of LOM03_R1-0440", self._leaves_out_the_last),
            (r"^PACHA records the exclusion, signed by Beatriz$", self._records_the_exclusion),
            (r"^the 12 fields go back for the answers they still need", self._fields_go_back),
            (r"^PACHA tells the authors of their answers and the coordinators", self._tells_all),
            (r"^PACHA tells Sara Gil, as the author", self._tells_sara),
            (r"^Raúl Ibáñez's answers stay in the history$", self._answers_stay),
            (r"^the species of LOM03_R1-0440 stays Final as puma", self._last_stays_final),
        ]

    # -- Arrangements ---------------------------------------------------------------------------

    def _raul_is_an_expert(self) -> None:
        self.raul = self.beside.admit("Raúl Ibáñez", Role.EXPERT)

    def _vote(self, person: PersonId, row: FieldOfASequenceId, role: Role) -> None:
        scene = self.queue.scene
        ReviewVotes(self.queue).cast(person, scene.values[0], role=role, row=row)
        self.authors.setdefault(row, set()).add(person)

    def _twelve(self) -> None:
        # Each field has Raúl's expert answer, and the other eleven an annotator's answer too:
        # the annotator's alone does not meet the rule's lead, so the field leaves Final without
        # his. The first field waits for Sara's answer in the next step.
        assert self.raul is not None, "a Given records Raúl first"
        votes = ReviewVotes(self.queue)
        for place, row in enumerate(self._rows[:_LEAVING]):
            self._vote(self.raul, row, Role.EXPERT)
            if place > 0:
                self._vote(
                    self.queue.scene.scene.person(f"voter-{place}", Role.ANNOTATOR),
                    row,
                    Role.ANNOTATOR,
                )
                votes.settle(row)
        self.raul_answers = _LEAVING

    def _sara(self) -> None:
        self.sara = self.queue.scene.scene.person("sara", Role.ANNOTATOR)
        self.world.people.names[self.sara] = "Sara Gil"
        self._vote(self.sara, self._rows[0], Role.ANNOTATOR)
        ReviewVotes(self.queue).settle(self._rows[0])

    def _the_staying_field(self) -> None:
        # Four annotators and Raúl agree on one value, so four answers alone keep the field Final.
        assert self.raul is not None, "a Given records Raúl first"
        row = self._rows[_LEAVING]
        for place in range(_VOTERS):
            voter = self.queue.scene.scene.person(f"carrier-{place}", Role.ANNOTATOR)
            self._vote(voter, row, Role.ANNOTATOR)
        self._vote(self.raul, row, Role.EXPERT)
        ReviewVotes(self.queue).settle(row)
        self.raul_answers += 1

    def _remove_the_role(self) -> None:
        assert self.raul is not None, "a Given records Raúl first"
        self.beside.change(self.raul, roles_to_remove=frozenset({Role.EXPERT}))

    def _confirm(self) -> None:
        assert self.raul is not None, "a Given records Raúl first"
        service = self.world.service
        service.exclude_person_answers(self.beside.coordinator, self.raul, Role.EXPERT)
        (record,) = self.world.outbox.appended[-1]
        # Annotation's view of the fields that the record reopened is the preview that Beatriz saw,
        # with the authors that the file holds, so the shell tells them as it will (D-943).
        self.shell.audience.reopened[record.identifier] = tuple(
            ReopenedField(field=row, authors=frozenset(self.authors[row]))
            for row in self._rows
            if self._leaves(row)
        )
        self.world.arrive(record)

    def _leaves(self, row: FieldOfASequenceId) -> bool:
        sequence = self._sequence_of(row)
        return any(each.sequence == sequence for each in self.preview)

    def _sequence_of(self, row: FieldOfASequenceId) -> uuid.UUID:
        found = self.world.rows("SELECT sequence FROM field_of_a_sequence WHERE id = ?", str(row))
        return uuid.UUID(str(found[0][0]))

    # -- Readings -------------------------------------------------------------------------------

    def _previews_twelve(self) -> bool:
        assert self.raul is not None, "a Given records Raúl first"
        self.preview = self.world.service.list_fields_leaving_final(
            self.beside.coordinator, self.raul, Role.EXPERT
        )
        first = self._sequence_of(self._rows[0])
        return len(self.preview) == _LEAVING and any(
            each.sequence == first for each in self.preview
        )

    def _leaves_out_the_last(self) -> bool:
        last = self._sequence_of(self._rows[_LEAVING])
        return len(self.preview) == _LEAVING and all(each.sequence != last for each in self.preview)

    def _records_the_exclusion(self) -> bool:
        (record,) = self.world.outbox.appended[-1]
        return (
            record.type == "Discard"
            and record.author == self.beside.coordinator
            and record.body.get("act") == EXCLUDE_PERSON_ANSWERS
        )

    def _states(self, state: str, rows: tuple[FieldOfASequenceId, ...]) -> bool:
        found = self.world.rows(
            "SELECT id, state FROM field_of_a_sequence"
            " WHERE id IN (SELECT value FROM json_each(?))",
            _json_of(rows),
        )
        return len(found) == len(rows) and all(str(each[1]) == state for each in found)

    def _fields_go_back(self) -> bool:
        return self._states("Open", self._rows[:_LEAVING]) and all(
            self._still_needs_answers(row) for row in self._rows[:_LEAVING]
        )

    def _still_needs_answers(self, row: FieldOfASequenceId) -> bool:
        # The field's screen reads its outcome as one of the authors who stay, since the query
        # asks for her own answer first (P3 of get_field_outcome). Raúl's answers are excluded.
        assert self.raul is not None, "a Given records Raúl first"
        (author, *_) = sorted(self.authors[row] - {self.raul}, key=str)
        return bool(self.world.service.get_field_outcome(author, row).answers_needed)

    def _tells_all(self) -> bool:
        told = {
            (author, notice.field)
            for row in self._rows[:_LEAVING]
            for author in self.authors[row]
            for notice in self.shell.notices_of(author)
            if notice.kind is NoticeKind.FIELD_REOPENED
        }
        owed = {(author, row) for row in self._rows[:_LEAVING] for author in self.authors[row]}
        coordinator = [
            notice
            for notice in self.shell.notices_of(self.beside.coordinator)
            if notice.kind is NoticeKind.FIELD_REOPENED and notice.text == str(_LEAVING)
        ]
        return owed <= told and len(coordinator) == 1

    def _tells_sara(self) -> bool:
        assert self.sara is not None, "a Given records Sara first"
        return any(
            notice.kind is NoticeKind.FIELD_REOPENED and notice.field == self._rows[0]
            for notice in self.shell.notices_of(self.sara)
        )

    def _answers_stay(self) -> bool:
        assert self.raul is not None, "a Given records Raúl first"
        kept = self.world.rows(
            "SELECT COUNT(*) FROM answer a JOIN discard_discarded_answers d ON d.answer = a.id"
            " WHERE a.classified_by = ?",
            str(self.raul),
        )
        return kept == [(self.raul_answers,)]

    def _last_stays_final(self) -> bool:
        return self._states("Final", self._rows[_LEAVING:])


def _json_of(rows: tuple[FieldOfASequenceId, ...]) -> str:
    return json.dumps([str(each) for each in rows])
