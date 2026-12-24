"""The tests that no kind of waiting work is forgotten, and that each shows to its own roles alone.

``_SCENES`` arranges one waiting thing of each kind that the home serves, and ``_WAITS_FOR`` names
what each other kind waits for. A new value of ``PendingItemKind`` therefore fails a test until
its task adds it to one of the two.
"""

import datetime as dt
from collections.abc import Callable
from collections.abc import Set as AbstractSet
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import FieldState, PendingItemKind, Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.records import PERSON
from tests.support.module_files import ModuleFiles
from tests.support.waiting_membership import CLIENT, WaitingMembership
from tests.support.waiting_work import Held, WaitingWork, days_ago

type _Scene = Callable[[WaitingMembership, PersonId], None]

_CODE: Final = "EST26-0518-3c9e"


def _batch_to_annotate(membership: WaitingMembership, member: PersonId) -> None:
    work = membership.work
    work.annotation_batch(_CODE, member, [work.sequence()], [work.observation_field()])


def _answered_doubt(membership: WaitingMembership, member: PersonId) -> None:
    work = membership.work
    sequence = work.sequence()
    row = work.row_of(sequence, work.observation_field(), FieldState.FINAL, final_days_ago=1)
    work.answer(member, sequence, row, flagged=True)
    work.message(work.person("Elsa Prado", Role.EXPERT), row, days=2)


def _review_batch(membership: WaitingMembership, member: PersonId) -> None:
    work = membership.work
    row = work.row_of(work.sequence(), work.observation_field(), FieldState.OPEN)
    work.queue(row)
    work.review_batch(_CODE, member, [row])


def _message_naming_her(membership: WaitingMembership, member: PersonId) -> None:
    work = membership.work
    row = work.row_of(work.sequence(), work.observation_field())
    work.message(work.person("Elsa Prado", Role.EXPERT), row, to=member)


def _escalation(membership: WaitingMembership, member: PersonId) -> None:
    work = membership.work
    row = work.row_of(work.sequence(), work.observation_field(), FieldState.OPEN)
    work.queue(row)
    work.escalate(member, [row])


def _silent_assignment(membership: WaitingMembership, _: PersonId) -> None:
    work = membership.work
    holder = work.person("Lorena Castillo", Role.ANNOTATOR)
    work.annotation_batch(
        _CODE, holder, [work.sequence()], [work.observation_field()], Held(issued=30)
    )


def _field_without_an_expert(membership: WaitingMembership, _: PersonId) -> None:
    work = membership.work
    work.row_of(work.sequence(), work.observation_field(), needs_another_expert=True)


def _member_without_a_role(membership: WaitingMembership, _: PersonId) -> None:
    member = membership.work.person("Celso Rivas")
    membership.arrived(PERSON, member, 1, person=str(member))


def _client_of_google(membership: WaitingMembership, member: PersonId) -> None:
    membership.founded(member, client=CLIENT)
    membership.client(member, 365, expiry=dt.date(2030, 1, 31))


_SCENES: Final[dict[PendingItemKind, tuple[AbstractSet[Role], _Scene]]] = {
    PendingItemKind.BATCH_SEQUENCES_LEFT: ({Role.ANNOTATOR}, _batch_to_annotate),
    PendingItemKind.ANSWER_TO_DOUBT: ({Role.ANNOTATOR}, _answered_doubt),
    PendingItemKind.REVIEW_BATCH_DOUBTS: ({Role.EXPERT}, _review_batch),
    PendingItemKind.CONVERSATION_NAMING_HER: ({Role.EXPERT, Role.SPECIALIST}, _message_naming_her),
    PendingItemKind.ESCALATED_SEQUENCE: ({Role.EXPERT, Role.SPECIALIST}, _escalation),
    PendingItemKind.NAMED_REVIEW_BATCH: ({Role.SPECIALIST}, _review_batch),
    PendingItemKind.ACCESS_ENDING: (
        {Role.SPECIALIST},
        lambda membership, member: membership.specialist_until(member, days_ago(-9)),
    ),
    PendingItemKind.WORK_BY_STAGE: ({Role.COORDINATOR}, lambda _membership, _member: None),
    PendingItemKind.IDLE_ASSIGNMENT: ({Role.COORDINATOR}, _silent_assignment),
    PendingItemKind.LATE_ACTS_GROUP: (
        {Role.COORDINATOR},
        lambda membership, member: _discard(membership.refused(member, 1, may_count=True)),
    ),
    PendingItemKind.REFUSED_ACTS: (
        {Role.COORDINATOR},
        lambda membership, member: _discard(membership.refused(member, 1, may_count=False)),
    ),
    PendingItemKind.MEMBER_AWAITING_ROLE: ({Role.COORDINATOR}, _member_without_a_role),
    PendingItemKind.FIELD_NEEDING_ANOTHER_EXPERT: ({Role.COORDINATOR}, _field_without_an_expert),
    PendingItemKind.CLIENT_PLACES_USED: ({Role.COORDINATOR}, _client_of_google),
    PendingItemKind.FOUNDING_STEPS_LEFT: ({Role.COORDINATOR}, _client_of_google),
    PendingItemKind.CLIENT_SECRET_RENEWAL: ({Role.COORDINATOR}, _client_of_google),
    PendingItemKind.REGISTER_NOTES_YEARLY_LINE: (
        {Role.COORDINATOR},
        lambda membership, _member: membership.kept_answers(1),
    ),
}
"""One waiting thing of each kind that the home serves, with the roles that see it.

UC-51 main.2 gives each kind one role, and another flow gives two kinds a second one: an expert
too may receive an escalated sequence (UC-19 main.1), and a message may name a specialist too
(UC-45 V1).
"""

_OF_MODELS: Final = "task D-PENDING-M (#439), which writes the reads of Models and datasets"
_WAITS_FOR: Final[dict[PendingItemKind, str]] = {
    PendingItemKind.SEQUENCES_TO_PRIORITISE: "a read of Media, the one file that lists them",
    PendingItemKind.CORRECTION_ASKED: "a record that asks an expert for a correction",
    PendingItemKind.EVALUATION_AWAITING_DECISION: _OF_MODELS,
    PendingItemKind.MODEL_AWAITING_DECISION: _OF_MODELS,
    PendingItemKind.UNTESTED_MODEL_REMINDER: _OF_MODELS,
    PendingItemKind.RUN_IN_PROGRESS: _OF_MODELS,
    PendingItemKind.EVALUATION_FINISHED: _OF_MODELS,
    PendingItemKind.PENDING_RETRAINING_REQUEST: _OF_MODELS,
    PendingItemKind.FAILED_RUN_OR_EVALUATION: _OF_MODELS,
    PendingItemKind.INTERRUPTED_RUN_OR_EVALUATION: _OF_MODELS,
}
"""What each kind without a read waits for."""


def _discard(_: object) -> None:
    """Drop the record that a scene's method returns, which these scenes do not need."""


@pytest.mark.parametrize("kind", PendingItemKind)
def test_every_kind_has_a_read_or_names_what_it_waits_for(kind: PendingItemKind) -> None:
    assert (kind in _SCENES) is not (kind in _WAITS_FOR)


@pytest.mark.parametrize("kind", _SCENES)
def test_each_kind_shows_in_its_own_roles_alone(
    module_files: ModuleFiles, kind: PendingItemKind
) -> None:
    roles, arrange = _SCENES[kind]
    membership = WaitingMembership(WaitingWork(module_files))
    member = membership.work.person("Beatriz Lozano")

    arrange(membership, member)

    kinds = {role: {item.kind for item in membership.work.home(member, role)} for role in Role}
    assert {role for role, shown in kinds.items() if kind in shown} == roles
