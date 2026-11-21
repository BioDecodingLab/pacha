"""The contract binding of save_form_mapping: the form's questions fill the visit's answers."""

from pacha.field_register.imports import NEEDED_MEANINGS
from pacha.field_register.tables import MappedQuestionRow
from pacha.shared_kernel.dtos import QuestionMatch
from pacha.shared_kernel.enumerations import VisitAnswerKind
from tests.contract_bindings.field_register.epicollect import MAPPING
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, ORGANISATION, RegisterWorld

EARLIER = frozenset(
    {
        QuestionMatch(question="Accion", meaning=VisitAnswerKind.ACTION),
        QuestionMatch(question="Fecha", meaning=VisitAnswerKind.DATE_AND_TIME),
        QuestionMatch(question="Camara", meaning=VisitAnswerKind.CAMERA),
    }
)


def _call(_world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "matches": set(MAPPING)}


def _over_earlier(world: RegisterWorld) -> Arguments:
    world.service.save_form_mapping(COORDINATOR, set(EARLIER))
    return _call(world)


def _lines(world: RegisterWorld) -> set[tuple[str, str, str]]:
    return {(row.question, row.meaning, row.organisation) for row in world.rows(MappedQuestionRow)}


def _needs_met(arguments: Arguments) -> bool:
    matches = arguments["matches"]
    assert isinstance(matches, set)  # The arrangement passes a set of QuestionMatch values.
    return {m.meaning for m in matches if isinstance(m, QuestionMatch)} >= NEEDED_MEANINGS


def _matched(world: RegisterWorld) -> bool:
    wanted = {(m.question, m.meaning.value, str(ORGANISATION)) for m in MAPPING}
    return _lines(world) == wanted


open_world = opener(
    Binding(
        plain=_call,
        arranged={"Q2": _over_earlier},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda _world, args: _needs_met(args),
        },
        holds={
            "Q1": lambda world, _args: _matched(world),
            # The earlier lines leave one record of removal each (D-228).
            "Q2": lambda world, _args: (
                _matched(world)
                and sum(r.type == "MappedQuestionRemoval" for r in world.outbox.waiting.made)
                == len(EARLIER)
            ),
        },
    )
)
