"""The contract binding of confirm_visit_changes: a later import changes the visits she accepts.

Each scene imports one season of CAM 301 with the saved mapping and then changes the project:
the team retypes the revision as a retrieval, corrects its answers and the retrieval's time, and
changes the placement's time, which she had corrected too; a visit leaves Epicollect, or she
deletes the revision and moves its cards to the retrieval (UC-13 V14, V16, D-656, D-678).
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

from pacha.field_register.domain import Deployment, EpicollectEntry, KeptAnswer, Visit
from pacha.field_register.records import RecordWriter
from pacha.field_register.tables import DeploymentRow, EpicollectEntryRow, KeptAnswerRow, VisitRow
from pacha.shared_kernel.dtos import AnswerChoice, VisitChanges, VisitDeletion
from pacha.shared_kernel.enumerations import AnswerSource, VisitAction
from pacha.shared_kernel.identifiers import CardId, VisitId
from tests.contract_bindings.field_register.epicollect import (
    MAPPING,
    NOTES,
    confirm_all,
    one,
    season,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, KEY, RegisterWorld, typed_time

CARD_OUT: Final = CardId(uuid.UUID(int=41))
CARD_IN: Final = CardId(uuid.UUID(int=42))
REVISED_AT: Final = dt.datetime(2026, 3, 20, 15, 30, tzinfo=dt.UTC)
RETRIEVED_AT: Final = dt.datetime(2026, 4, 15, 17, 0, tzinfo=dt.UTC)
HER_PLACED_AT: Final = dt.datetime(2026, 3, 2, 13, 0, tzinfo=dt.UTC)


def _imported(world: RegisterWorld) -> dict[VisitAction, Visit]:
    """Import one season with the saved mapping and give its visits by action."""
    world.service.save_form_mapping(COORDINATOR, set(MAPPING))
    entries = season(world)
    world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset({world.survey()})))
    visits: dict[VisitAction, Visit] = {}
    for entry in entries:
        found = one(world, EpicollectEntryRow, EpicollectEntry, EpicollectEntryRow.id == entry.id)
        visit = one(world, VisitRow, Visit, VisitRow.id == str(found.visit))
        visits[visit.action] = visit
    return visits


def _call(world: RegisterWorld) -> Arguments:
    visits = _imported(world)
    placement, revision, retrieval = list(world.epicollect.entries.values())
    # She corrected the placement's time in PACHA, and the team changed it in Epicollect too.
    her_placement = dataclasses.replace(visits[VisitAction.PLACEMENT], moment=HER_PLACED_AT)
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, her_placement)
    world.epicollect.add(
        dataclasses.replace(
            placement,
            typed_moment=typed_time(2026, 3, 3, 9, 0),
            kept_answers=(dataclasses.replace(placement.kept_answers[0], text="Dry week"),),
        ),
        dataclasses.replace(
            revision,
            action=VisitAction.RETRIEVAL,
            typed_moment=typed_time(2026, 3, 20, 10, 30),
            camera_on=True,
            clock_found_wrong=False,
            camera_time_before_correction=typed_time(2026, 3, 20, 10, 10),
        ),
        dataclasses.replace(retrieval, typed_moment=typed_time(2026, 4, 15, 12, 0)),
    )
    questions = sorted(match.question for match in MAPPING if match.question != "5_Camara")
    choices = [
        *(_choice(visits[VisitAction.REVISION], question) for question in questions),
        _choice(visits[VisitAction.PLACEMENT], NOTES),
        _choice(visits[VisitAction.RETRIEVAL], "4_Fecha"),
        # Her own time of the placement stays: PACHA holds it already (V14.2).
        AnswerChoice(
            visit=visits[VisitAction.PLACEMENT].id,
            question="4_Fecha",
            chosen_source=AnswerSource.COORDINATOR,
        ),
    ]
    return _changes(tuple(choices), ())


def _choice(visit: Visit, question: str) -> AnswerChoice:
    return AnswerChoice(visit=visit.id, question=question, chosen_source=AnswerSource.EPICOLLECT)


def _changes(choices: tuple[AnswerChoice, ...], deletions: tuple[VisitDeletion, ...]) -> Arguments:
    changes = VisitChanges(answer_choices=choices, visit_deletions=deletions, doubt_resolutions=())
    return {"coordinator": COORDINATOR, "visit_changes": changes}


def _deleting(world: RegisterWorld) -> Arguments:
    visits = _imported(world)
    revision = dataclasses.replace(
        visits[VisitAction.REVISION], card_taken_out=CARD_OUT, card_put_in=CARD_IN
    )
    # A revision that swapped cards names both, as its card import would record them.
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, revision)
    deletion = VisitDeletion(
        visit=revision.id, delete=True, move_card_to=visits[VisitAction.RETRIEVAL].id
    )
    return _changes((), (deletion,))


def _keeping(world: RegisterWorld) -> Arguments:
    visits = _imported(world)
    placement = next(iter(world.epicollect.entries))
    del world.epicollect.entries[placement]
    kept = VisitDeletion(visit=visits[VisitAction.PLACEMENT].id, delete=False, move_card_to=None)
    return _changes((), (kept,))


def _visit_changes(arguments: Arguments) -> VisitChanges:
    changes = arguments["visit_changes"]
    assert isinstance(changes, VisitChanges)  # Every arrangement passes one.
    return changes


def _visits_exist(world: RegisterWorld, arguments: Arguments) -> bool:
    changes = _visit_changes(arguments)
    named: set[VisitId] = {c.visit for c in changes.answer_choices}
    for deletion in changes.visit_deletions:
        named |= {deletion.visit, *([deletion.move_card_to] if deletion.move_card_to else [])}
    return all(world.rows(VisitRow, VisitRow.id == str(visit)) for visit in named)


def _visit(world: RegisterWorld, action: VisitAction) -> Visit:
    return one(world, VisitRow, Visit, VisitRow.action == action.value)


def _revision(world: RegisterWorld) -> Visit:
    """Give the visit of the revision's entry, whatever action the change gave it."""
    entry = list(world.epicollect.entries.values())[1]
    found = one(world, EpicollectEntryRow, EpicollectEntry, EpicollectEntryRow.id == entry.id)
    return one(world, VisitRow, Visit, VisitRow.id == str(found.visit))


def _deleted(world: RegisterWorld) -> bool:
    removals = [r for r in world.outbox.waiting.made if r.type == "VisitRemoval"]
    gone = not world.rows(VisitRow, VisitRow.action == VisitAction.REVISION.value)
    return gone and len(removals) == 1


def _no_longer_in_epicollect(world: RegisterWorld) -> bool:
    placement = _visit(world, VisitAction.PLACEMENT)
    where = EpicollectEntryRow.visit == str(placement.id)
    return one(world, EpicollectEntryRow, EpicollectEntry, where).no_longer_in_epicollect


def _kept_text(world: RegisterWorld) -> str | None:
    return one(world, KeptAnswerRow, KeptAnswer, KeptAnswerRow.question == NOTES).text


def _end(world: RegisterWorld) -> dt.datetime | None:
    return one(world, DeploymentRow, Deployment).period.end


open_world = opener(
    Binding(
        plain=_call,
        arranged={"Q7": _deleting, "Q8": _deleting, "Q9": _deleting, "Q10": _keeping},
        meets={
            "P1": coordinator_holds_role,
            "P2": _visits_exist,
            "P3": lambda _world, args: all(
                c.chosen_source in AnswerSource for c in _visit_changes(args).answer_choices
            ),
        },
        holds={
            "Q1": lambda world, _args: (
                _revision(world).moment == REVISED_AT
                and _visit(world, VisitAction.PLACEMENT).moment == HER_PLACED_AT
            ),
            "Q2": lambda world, _args: _revision(world).action is VisitAction.RETRIEVAL,
            "Q3": lambda world, _args: _revision(world).camera_on is True,
            "Q4": lambda world, _args: _revision(world).clock_found_wrong is False,
            "Q5": lambda world, _args: (
                _revision(world).camera_time_before_correction
                == REVISED_AT - dt.timedelta(minutes=20)
            ),
            "Q6": lambda world, _args: _kept_text(world) == "Dry week",
            "Q7": lambda world, _args: _deleted(world),
            "Q8": lambda world, _args: (
                _visit(world, VisitAction.RETRIEVAL).card_taken_out == CARD_OUT
            ),
            "Q9": lambda world, _args: _visit(world, VisitAction.RETRIEVAL).card_put_in == CARD_IN,
            "Q10": lambda world, _args: _no_longer_in_epicollect(world),
            "Q11": lambda world, _args: _end(world) == RETRIEVED_AT,
        },
    )
)
