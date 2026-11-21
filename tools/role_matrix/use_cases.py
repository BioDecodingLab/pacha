"""Read who may make each act from the actors of the use cases that call it.

A contract that holds no role precondition leaves its operation's roles to the use cases: the
operation takes the actors of every flow that calls it, as the operations catalog lists the flows
in ``called_by`` (the planner's rule for task TM-LA6 under D-1114). A role may do only part of a
use case (D-606), so each flow takes the actors that it names itself, in the first of the
following places that names someone:

1. The flow itself: a clause of the line «Actors:» that names the flow, such as «an Expert, when
   she takes a review batch (V1)» of UC-01; the subject of a variant's title, such as «V5: The
   coordinator changes the acceptance targets» of UC-25; or a step «2. Actor, the coordinator,
   types …», as in UC-10 E30.
2. The flows whose steps lead to it, such as UC-45 V3, whose step 1 leads to E5.
3. The clauses that name no flow. A clause that limits its role in words, such as «an Annotator
   writes only the doubt of her own flag» of UC-45, drops out here when a flow names that role.

A flow that names no actor itself also takes the roles that open its steps, such as «1. Expert
accepts the model».

A few flows admit more roles than the line «Actors:» names, because the use case's text and a
decision open them read-only: UC-12 opens its list and Retrieve to every role (D-635), and UC-13
opens them to the expert and the specialist (D-672). ``OPENED_FLOWS`` names each such flow, the
roles that it adds and its decision, so another such flow takes one line there (C13 of D-1066).
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.enumerations import Role

_ACTORS: Final = "Actors:"
# The text after a colon or after «, that is,» explains the actor named before it, as in
# «Annotator, that is, any person who holds the annotator role: a volunteer, or an expert …» of
# UC-01, so only the text before it names actors.
_EXPLANATION: Final = re.compile(r":|, that is,")
_FLOW_TAG: Final = re.compile(r"\(([VE]\d+)\)")
# A step names the flow it leads to in brackets, such as «[E5]» at the end of UC-45 V3.1.
_LEADS_TO: Final = re.compile(r"\[([VE]\d+)\]")
# UC-36 serves «any person» for her own computers, and UC-44 an «invited person» who holds no
# role yet; either may hold no role in force.
_ANY_PERSON: Final = re.compile(r"\b(?:any|invited) person\b")
# UC-45 limits its annotator with «only», since she reads only the answers to her own doubt.
_LIMITED: Final = re.compile(r"\bonly\b")
_ROLE_NAMES: Final = {role: re.compile(rf"\b{re.escape(role.value.lower())}\b") for role in Role}
_ROLE_OF_NAME: Final = {role.value.lower(): role for role in Role}
_ANY_ROLE: Final = "|".join(re.escape(role.value) for role in Role)
# A title gives its flow to the role that opens it, such as «An expert takes a review batch», and
# a role right after «also» joins her, as in «A coordinator who is also an expert asks …».
_SUBJECT: Final = re.compile(rf"^(?:An?|The) ({_ANY_ROLE})\b(?P<rest>.*)", re.IGNORECASE)
_ALSO: Final = re.compile(rf"\balso (?:holds |is )?(?:an? |the )?({_ANY_ROLE})\b", re.IGNORECASE)
# A use case's text opens its main flow with a heading such as «### 25.1 Main flow», each other
# flow with its code and title, such as «V5: The coordinator changes the acceptance targets», and
# each step with its number, such as «1. Coordinator opens …», «2a. System shows …» or «2. Actor,
# the coordinator, types …» of UC-10 E30.
_MAIN_FLOW: Final = re.compile(r"^### \d+\.1 Main flow")
_FLOW: Final = re.compile(r"^([VE]\d+): (.*)")
_STEP: Final = re.compile(r"^\d+[a-z]?\. ")
_ROLE_OF_STEP: Final = {role.value[0].upper() + role.value[1:]: role for role in Role}
_STEP_ACTOR: Final = re.compile(rf"^\d+[a-z]?\. ({'|'.join(map(re.escape, _ROLE_OF_STEP))})\b")
# «2. Actor, the coordinator, types …» of UC-10 E30 names the one actor of its flow.
_NAMED_ACTOR: Final = re.compile(rf"^\d+[a-z]?\. Actor, the ({_ANY_ROLE}),")
# A call names its use case, then its flow and step, such as «UC-08 E8.1a». A call of a main
# flow may name one of its paths too, such as «list» of «UC-12 main.list.1».
_CALL: Final = re.compile(r"^(?P<use_case>UC-\d+) (?P<path>(?P<flow>main|[VE]\d+)(?:\.[a-z]+)?)\b")


@dataclass(frozen=True, slots=True)
class Callers:
    """The people who may make an act: those who hold one of some roles, or any person.

    Attributes:
        roles: The roles that let a person make the act alone.
        any_person: True when a person who holds no role in force may make the act too.
        combined: The sets of roles that let a person make the act only when she holds every
            role of the set, such as the coordinator who also holds the expert role of UC-09 V3.
    """

    roles: frozenset[Role]
    any_person: bool = False
    combined: frozenset[frozenset[Role]] = frozenset()

    def __or__(self, other: Self) -> Self:
        """Join the people of two rows, for an act that two flows call."""
        return type(self)(
            self.roles | other.roles,
            self.any_person or other.any_person,
            self.combined | other.combined,
        )

    def names_someone(self) -> bool:
        """Tell whether the row names any person at all."""
        return self.any_person or bool(self.roles) or bool(self.combined)

    def admits(self, role: Role | None) -> bool:
        """Tell whether a person who holds one role in force, or none, may make the act.

        Args:
            role: Her one role in force, or None when she holds none.

        Returns:
            True when the row lets her make the act.
        """
        return self.any_person or (role is not None and role in self.roles)

    @property
    def kinds(self) -> frozenset[frozenset[Role]]:
        """Give each kind of person in the row as the set of roles she must hold together."""
        return frozenset(frozenset({role}) for role in self.roles) | self.combined


EVERYONE: Final = Callers(frozenset(Role), any_person=True)
"""Any person, whatever roles she holds in force, including none."""

NOBODY: Final = Callers(frozenset())
"""No person: the row of an act that no flow calls."""


def named_roles(roles: frozenset[Role]) -> Callers:
    """Give the people whom a list of roles names.

    Args:
        roles: The roles, such as those of a clause of the line «Actors:».

    Returns:
        Any person when the roles are all five, as ``clauses_of`` explains; else the roles.
    """
    return EVERYONE if roles == frozenset(Role) else Callers(roles)


@dataclass(frozen=True, slots=True)
class OpenedFlow:
    """A flow that its use case's text and a decision open to roles beyond the line «Actors:».

    Attributes:
        use_case: The use case's code, such as ``UC-12``.
        flow: The flow as ``called_by`` names it, such as ``main.list``.
        roles: The roles that the flow adds to its actors.
        decision: The decision that opens the flow to them, such as ``D-635``.
    """

    use_case: str
    flow: str
    roles: frozenset[Role]
    decision: str

    @property
    def callers(self) -> Callers:
        """Give the people whom the flow adds to its actors."""
        return named_roles(self.roles)


# UC-12 names only the coordinator in its line «Actors:», yet its opening line, step 2 of
# Retrieve and its paragraph «Listing» let every role see the list and a camera's history
# read-only (D-635). Both contracts ask only that the person exist in the organisation (P1), so
# a person whose roles lapsed reads them too, as for a clause that names the five roles.
_EVERY_ROLE: Final = frozenset(Role)
# UC-13 lets the expert and the specialist read the list of deployments and each deployment,
# with the station's generalised position (D-672).
_DEPLOYMENT_READERS: Final = frozenset({Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST})
OPENED_FLOWS: Final = (
    OpenedFlow("UC-12", "main.list", _EVERY_ROLE, "D-635"),
    OpenedFlow("UC-12", "main.retrieve", _EVERY_ROLE, "D-635"),
    OpenedFlow("UC-13", "main.list", _DEPLOYMENT_READERS, "D-672"),
    OpenedFlow("UC-13", "main.retrieve", _DEPLOYMENT_READERS, "D-672"),
)
"""The flows that admit more roles than their use case's line «Actors:» names (the planner's
ruling for task TM-LA6 under D-1114)."""


@dataclass(frozen=True, slots=True)
class ActorClause:
    """One clause of a use case's line «Actors:», the text between two semicolons.

    Attributes:
        callers: The people whom the clause names.
        flows: The flows that the clause names, such as ``V6``; empty when the clause names none.
        limited: True when the clause limits its role in words, with «only».
    """

    callers: Callers
    flows: frozenset[str]
    limited: bool = False


@dataclass(frozen=True, slots=True)
class Flow:
    """What one flow of a use case says about its actors.

    Attributes:
        named: The people to whom the flow gives itself: the subject of a variant's title, such
            as the coordinator of «V5: The coordinator changes the acceptance targets» of UC-25,
            or of a step «Actor, the coordinator, …».
        steps: The roles that open its steps, such as the coordinator of «1. Coordinator opens
            the acceptance targets».
        leads_to: The flows that its steps name in brackets, such as ``E5`` of UC-45 V3.1.
    """

    named: Callers = NOBODY
    steps: frozenset[Role] = frozenset()
    leads_to: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class UseCase:
    """The actors that one expanded use case names.

    Attributes:
        clauses: The clauses of its line «Actors:», in the line's order.
        flows: What each flow says about its actors, by the flow, such as ``main`` or ``V5``.
    """

    clauses: tuple[ActorClause, ...]
    flows: Mapping[str, Flow] = field(default_factory=dict)

    def callers_of(self, flow: str) -> Callers:
        """Name the actors of one flow, from the first place that names someone.

        Args:
            flow: The flow, such as ``main``, ``V6`` or ``E8``.

        Returns:
            The people whom the flow names itself; else those of the flows that lead to it, or
            of the clauses that name no flow, with the roles that open its steps.
        """
        return self._callers_of(flow, frozenset())

    def _callers_of(self, flow: str, seen: frozenset[str]) -> Callers:
        found = self.flows.get(flow, Flow())
        own = found.named
        for clause in self.clauses:
            if flow in clause.flows:
                own |= clause.callers
        if own.names_someone():
            return own
        # Two flows may lead to each other, so the walk never returns to a flow it has passed.
        leading = [
            name
            for name, other in self.flows.items()
            if flow in other.leads_to and name not in seen | {flow}
        ]
        callers = NOBODY
        for name in leading:
            callers |= self._callers_of(name, seen | {flow})
        if not callers.names_someone():
            callers = self._unnamed()
        return callers | Callers(found.steps)

    def _unnamed(self) -> Callers:
        # UC-45 limits its annotator in words, and its V3 names her, so her clause stays out of
        # the flows that name no actor, such as the main flow, where a person writes a message.
        named: set[Role] = set()
        for flow in self.flows.values():
            named.update(flow.steps, *flow.named.kinds)
        callers = NOBODY
        for clause in self.clauses:
            if clause.flows or (clause.limited and clause.callers.roles <= named):
                continue
            callers |= clause.callers
        return callers


def use_case_of(text: str) -> UseCase:
    """Read the actors of one use case from its text.

    Args:
        text: The text of ``in/uc/UC-xx.md``.

    Returns:
        The clauses of its line «Actors:» and what each flow says about its actors.

    Raises:
        ValueError: When the text has no line «Actors:».
    """
    lines = text.splitlines()
    line = next((line for line in lines if line.startswith(_ACTORS)), None)
    if line is None:
        message = "the use case names no actors"
        raise ValueError(message)
    return UseCase(tuple(clauses_of(line)), _flows(lines))


def _flows(lines: Iterable[str]) -> dict[str, Flow]:
    named: dict[str, Callers] = {}
    steps: dict[str, set[Role]] = {}
    leads_to: dict[str, set[str]] = {}
    flow: str | None = None
    for line in lines:
        heading = _FLOW.match(line)
        if _MAIN_FLOW.match(line):
            flow = "main"
            named[flow] = NOBODY
            continue
        if heading is not None:
            flow = heading[1]
            # An exception's title states what interrupts the flow, such as «E4: The coordinator
            # replaced her while she worked» of UC-02, so only a variant's title names its actor.
            named[flow] = title_people(heading[2]) if flow.startswith("V") else NOBODY
            continue
        if flow is None or _STEP.match(line) is None:
            continue
        actor = _STEP_ACTOR.match(line)
        if actor is not None:
            steps.setdefault(flow, set()).add(_ROLE_OF_STEP[actor[1]])
        apposed = _NAMED_ACTOR.match(line)
        if apposed is not None:
            named[flow] |= Callers(frozenset({_ROLE_OF_NAME[apposed[1].lower()]}))
        leads_to.setdefault(flow, set()).update(_LEADS_TO.findall(line))
    return {
        name: Flow(people, frozenset(steps.get(name, ())), frozenset(leads_to.get(name, ())))
        for name, people in named.items()
    }


def title_people(title: str) -> Callers:
    """Read the person whom a flow's title gives the flow to.

    Only a title whose subject is a role names the flow's actor, such as «An expert takes a
    review batch» of UC-01 V1; a role later in a title is what the flow acts on, such as the
    specialist of «She names a specialist». A role named right after «also» joins the subject in
    one person, as in «The coordinator also holds the expert role» of UC-45 V8.

    Args:
        title: The title, such as «The coordinator changes the acceptance targets».

    Returns:
        The person of the title; nobody when its subject is no role.
    """
    subject = _SUBJECT.match(title)
    if subject is None:
        return NOBODY
    actor = _ROLE_OF_NAME[subject[1].lower()]
    also = _ALSO.search(subject["rest"])
    if also is None:
        return Callers(frozenset({actor}))
    together = frozenset({actor, _ROLE_OF_NAME[also[1].lower()]})
    return Callers(frozenset(), combined=frozenset({together}))


def _people(text: str) -> Callers:
    roles = frozenset(role for role, name in _ROLE_NAMES.items() if name.search(text))
    if _ANY_PERSON.search(text) is not None:
        return EVERYONE
    return named_roles(roles)


def clauses_of(line: str) -> list[ActorClause]:
    """Read the clauses of one line «Actors:».

    A clause that names all five roles names any person. UC-10, UC-50 and UC-51 name the five
    for what each person does on her own computer, and a member awaiting a role does it too: she
    synchronises the shared folder (UC-44 E2) and learns that she awaits a role (UC-51 V5).
    The Clock of UC-10 and UC-47 is no person, so its clause names nobody.

    Args:
        line: The line, with or without its leading «Actors:».

    Returns:
        One clause per part of the line between semicolons, in the line's order.
    """
    clauses: list[ActorClause] = []
    for part in line.removeprefix(_ACTORS).split(";"):
        named = _EXPLANATION.split(part, maxsplit=1)[0]
        flows = frozenset(_FLOW_TAG.findall(named))
        limited = _LIMITED.search(named) is not None
        clauses.append(ActorClause(_people(named.lower()), flows, limited))
    return clauses


def read_use_cases(design: Path) -> dict[str, UseCase]:
    """Read the actors of every expanded use case of the design folder.

    Args:
        design: The design folder, which holds ``in/uc/UC-xx.md``.

    Returns:
        The actors of each use case, by its code, such as ``UC-36``.
    """
    return {
        path.stem: use_case_of(path.read_text(encoding="utf-8"))
        for path in sorted((design / "in" / "uc").glob("UC-*.md"))
    }


def callers_of(
    calls: Iterable[str],
    use_cases: Mapping[str, UseCase],
    opened: Iterable[OpenedFlow] = OPENED_FLOWS,
) -> Callers:
    """Join the actors of every flow that calls an operation.

    Args:
        calls: The flows' steps that call the operation, as ``called_by`` lists them, such as
            ``UC-36 V6.1``.
        use_cases: The actors of each use case, as ``read_use_cases`` gives them.
        opened: The flows that admit more roles than their line «Actors:» names.

    Returns:
        Every actor of one of the flows.

    Raises:
        ValueError: When a call names no flow in the catalog's form.
        KeyError: When a call names a use case that the design folder lacks.
    """
    added = {(flow.use_case, flow.flow): flow.callers for flow in opened}
    callers = NOBODY
    for call in calls:
        found = _CALL.match(call)
        if found is None:
            message = f"the call {call!r} names no use case and flow"
            raise ValueError(message)
        callers |= use_cases[found["use_case"]].callers_of(found["flow"])
        callers |= added.get((found["use_case"], found["path"]), NOBODY)
    return callers
