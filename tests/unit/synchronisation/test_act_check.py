"""Unit tests of the arrival check of acts: each rule, and the same verdicts in any split.

The store judges each new file's records from its arrival on, folding only the counted
membership records before it. A property checks that this split gives the verdicts that one
pass over the whole history gives, so a late file changes nothing but what its arrival reaches
(D-370, D-694).
"""

import datetime as dt
import uuid
from collections.abc import Mapping
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.annotation.domain import BatchAssignment, Escalation
from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.enumerations import FolderKind, PersonStatus, RefusedActReason, Role
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.synchronisation import records
from pacha.synchronisation.act_check import ActRefusal, ArrivedAct, MembershipCheck
from tests.support.clock import START, FakeClock
from tests.support.folder_access import removed_link
from tests.support.records import signer_for_test

_OLGA: Final = PersonId(uuid.UUID("7a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"))
_IKER: Final = PersonId(uuid.UUID("8b2c3d4e-5f6a-4b7c-9d8e-0f1a2b3c4d5e"))
_OLGA_KEY: Final = signer_for_test()
_IKER_KEY: Final = signer_for_test()
_NADIA: Final = PersonId(uuid.UUID("9c3d4e5f-6a7b-4c8d-8e9f-1a2b3c4d5e6f"))
_NADIA_KEY: Final = signer_for_test()
_LINE: Final = Fingerprint("0" * 64)
_NO_ROLE: Final = "its author held no role that allows it when it arrived"
_ROLE_ENDED: Final = "its author's role that allows it had ended when it arrived"
_MEMBERSHIP_ENDED: Final = "its author's access had ended when it arrived"


def _record(kind: str, author: PersonId, key: ComputerKeyId, body: dict[str, JsonValue]) -> Record:
    return make_record(
        FakeClock(START), record_type=kind, version=1, author=author, key=key, body=body
    )


def _founding() -> Record:
    return _record(
        records.FOUNDING_RECORD,
        _OLGA,
        _OLGA_KEY.key,
        {
            "organisation": str(uuid.UUID(int=1)),
            "coordinator": str(_OLGA),
            "computer": str(uuid.UUID(int=2)),
            "computer_key": _OLGA_KEY.key,
            "computer_public_key": _OLGA_KEY.public_key().hex(),
            "spare_key": _IKER_KEY.key,
            "spare_public_key": _IKER_KEY.public_key().hex(),
            "join_code": False,
            "client": None,
        },
    )


def _grant(
    author: PersonId,
    key: ComputerKeyId,
    person: PersonId,
    role: Role,
    valid_from: dt.datetime = START,
) -> Record:
    body: dict[str, JsonValue] = {
        "person": str(person),
        "role": role.value,
        "valid_from": valid_from.isoformat(),
        "valid_to": (START + dt.timedelta(days=1)).isoformat(),
    }
    return _record(records.ROLE_GRANT, author, key, body)


def _grant_to_iker(role: Role, *, starts: int = 0, ends: int | None = None) -> Record:
    # The instants count in minutes from the founding; a grant without an end stays open.
    made = _grant(_OLGA, _OLGA_KEY.key, _IKER, role, START + dt.timedelta(minutes=starts))
    last = None if ends is None else (START + dt.timedelta(minutes=ends)).isoformat()
    return made.model_copy(update={"body": made.body | {"valid_to": last}})


def _removal(grant: Record) -> Record:
    # The record that ends a grant carries the grant's fields and names its record (D-265).
    body = grant.body | {"removed_at": START.isoformat()}
    made = _record(records.ROLE_GRANT, _OLGA, _OLGA_KEY.key, body)
    return made.model_copy(update={"superseded_record": grant.identifier})


def _iker_person(status: PersonStatus | None) -> Record:
    body: dict[str, JsonValue] = {"person": str(_IKER), "organisation": str(uuid.UUID(int=1))}
    if status is not None:
        body["status"] = status.value
    return _record(records.PERSON, _OLGA, _OLGA_KEY.key, body)


# Each step of a history: what it makes, by whom.
_STEPS: Final = {
    "iker signs up": lambda: _record(
        records.PERSON,
        _IKER,
        _IKER_KEY.key,
        {"person": str(_IKER), "organisation": str(uuid.UUID(int=1))},
    ),
    "olga makes iker an annotator": lambda: _grant(_OLGA, _OLGA_KEY.key, _IKER, Role.ANNOTATOR),
    "iker makes himself a coordinator": lambda: _grant(
        _IKER, _IKER_KEY.key, _IKER, Role.COORDINATOR
    ),
    "olga makes iker an expert for two minutes": lambda: _grant_to_iker(Role.EXPERT, ends=2),
    "iker answers": lambda: _record("Answer", _IKER, _IKER_KEY.key, {"n": 1}),
    "iker writes an unknown type": lambda: _record("Invented", _IKER, _IKER_KEY.key, {}),
    "iker writes an unreadable person": lambda: _record(
        records.PERSON, _IKER, _IKER_KEY.key, {"person": "no identifier"}
    ),
    "olga sets iker inactive": lambda: _iker_person(PersonStatus.INACTIVE),
    "olga sets iker active": lambda: _iker_person(PersonStatus.ACTIVE),
    "olga revokes iker's key": lambda: _record(
        records.COMPUTER_KEY_REVOCATION, _OLGA, _OLGA_KEY.key, {"computer_key": _IKER_KEY.key}
    ),
    "iker revokes his own key": lambda: _record(
        records.COMPUTER_KEY_REVOCATION, _IKER, _IKER_KEY.key, {"computer_key": _IKER_KEY.key}
    ),
    "iker revokes olga's key": lambda: _record(
        records.COMPUTER_KEY_REVOCATION, _IKER, _IKER_KEY.key, {"computer_key": _OLGA_KEY.key}
    ),
    "iker sets himself active": lambda: _record(
        records.PERSON,
        _IKER,
        _IKER_KEY.key,
        {
            "person": str(_IKER),
            "organisation": str(uuid.UUID(int=1)),
            "status": PersonStatus.ACTIVE.value,
        },
    ),
    "olga deletes iker": lambda: _record(
        records.PERSON_REMOVAL,
        _OLGA,
        _OLGA_KEY.key,
        {"person": str(_IKER), "organisation": str(uuid.UUID(int=1))},
    ),
    "iker founds again": lambda: _record(
        records.FOUNDING_RECORD,
        _IKER,
        _IKER_KEY.key,
        _founding().body | {"coordinator": str(_IKER)},
    ),
}


# The step that ends the last role that Olga gave Iker, so it names no record of its own.
_ROLE_REMOVAL: Final = "olga removes iker's last role"


def _made(history: list[tuple[str, int]]) -> list[tuple[Record, int]]:
    made: list[tuple[Record, int]] = []
    given_by_olga: list[Record] = []
    for step, minute in history:
        if step != _ROLE_REMOVAL:
            record = _STEPS[step]()
            made.append((record, minute))
            if record.type == records.ROLE_GRANT and record.author == _OLGA:
                given_by_olga.append(record)
        elif given_by_olga:
            made.append((_removal(given_by_olga.pop()), minute))
    return made


# Steps with the minute at which each one's file arrives, in any order of arrival.
_HISTORIES: Final = st.lists(
    st.tuples(st.sampled_from([*sorted(_STEPS), _ROLE_REMOVAL]), st.integers(1, 6)), max_size=12
)


def _arrivals(made: list[tuple[Record, int]]) -> list[ArrivedAct]:
    # Each record arrives in a file that its envelope's key signed, unless a test says otherwise.
    arrived = [
        ArrivedAct(
            Arrival(
                ArrivalKey(START + dt.timedelta(minutes=minute), record.identifier),
                record.model_copy(update={"verdict": Verdict.COUNTS}),
                _LINE,
            ),
            record.key,
        )
        for record, minute in made
    ]
    return sorted(arrived, key=lambda act: (act.arrival.key.stamp, act.arrival.key.record))


def _judged(
    earlier: list[ArrivedAct],
    acts: list[ArrivedAct],
    holders: Mapping[ComputerKeyId, PersonId] | None = None,
) -> list[ActRefusal | None]:
    # The check yields the acts of one arrival founding first, so the verdicts go back in order.
    verdicts = {
        act.arrival.record.identifier: refusal
        for act, refusal in MembershipCheck().judge(earlier, acts, holders or {})
    }
    return [verdicts[act.arrival.record.identifier] for act in acts]


def _founded() -> list[tuple[Record, int]]:
    return [
        (_founding(), 0),
        (_grant(_OLGA, _OLGA_KEY.key, _OLGA, Role.COORDINATOR), 0),
    ]


def _reasons(arrivals: list[ArrivedAct]) -> list[str | None]:
    return [None if refusal is None else refusal.words for refusal in _judged([], arrivals)]


def test_the_founders_grant_counts_by_the_founding_and_a_second_founding_counts_for_nothing() -> (
    None
):
    arrivals = _arrivals([*_founded(), (_STEPS["iker founds again"](), 5)])

    kinds = (act.arrival.record.type for act in arrivals)
    reasons = dict(zip(kinds, _reasons(arrivals), strict=True))

    assert reasons == {
        records.FOUNDING_RECORD: "the organisation was already founded when it arrived",
        records.ROLE_GRANT: None,
    }


def test_an_inactive_member_acts_for_nothing_until_she_is_active_again() -> None:
    steps = [
        "iker signs up",
        "olga makes iker an annotator",
        "olga sets iker inactive",
        "iker answers",
        "olga sets iker active",
        "iker answers",
    ]
    arrivals = _arrivals([*_founded(), *((_STEPS[step](), 5 + n) for n, step in enumerate(steps))])

    reasons = _reasons(arrivals)[2:]

    assert reasons == [
        None,
        None,
        None,
        "its author's access had ended when it arrived",
        None,
        None,
    ]


def test_a_deleted_member_acts_for_nothing_once_the_deletion_arrived() -> None:
    steps = ["iker signs up", "olga makes iker an annotator", "iker answers", "olga deletes iker"]
    arrivals = _arrivals(
        [
            *_founded(),
            *((_STEPS[step](), 5 + n) for n, step in enumerate(steps)),
            (_STEPS["iker answers"](), 10),
        ]
    )

    reasons = _reasons(arrivals)[2:]

    # Iker's first answer arrives before Olga's deletion. UC-36 E2 cannot stop that history,
    # since another computer may record Iker's answer while Olga chooses (exception X1 of
    # delete_person). The arrival check judges only the key, access and roles of the deletion's
    # author (D-370), and the role matrix lets a coordinator delete a person (UC-36, its Delete
    # path; D-190). Iker's answer that follows the deletion therefore arrives with his access
    # ended.
    assert reasons == [None, None, None, None, "its author's access had ended when it arrived"]


def test_an_act_of_a_person_who_never_signed_up_counts_for_nothing() -> None:
    arrivals = _arrivals([*_founded(), (_STEPS["iker answers"](), 5)])

    assert _reasons(arrivals)[-1] == "its author was no member of the organisation when it arrived"


@pytest.mark.parametrize(
    ("act", "reason"),
    [
        pytest.param("iker revokes his own key", None, id="his own key"),
        pytest.param("iker revokes olga's key", _NO_ROLE, id="another person's key"),
        pytest.param("iker sets himself active", _NO_ROLE, id="his status"),
    ],
)
def test_without_a_coordinators_role_an_annotator_may_revoke_his_own_key_alone(
    act: str, reason: str | None
) -> None:
    steps = ["iker signs up", "olga makes iker an annotator", act]
    arrivals = _arrivals([*_founded(), *((_STEPS[step](), 5 + n) for n, step in enumerate(steps))])
    holders = {_IKER_KEY.key: _IKER, _OLGA_KEY.key: _OLGA}

    # Disconnecting his own computer concerns him alone, while a change of his status or of
    # another person's key asks for a coordinator's role (UC-36 E2).
    assert _judged([], arrivals, holders)[-1] == (
        None if reason is None else ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, reason)
    )


def test_a_grant_holds_from_its_first_instant() -> None:
    starts = START + dt.timedelta(minutes=2)
    grant = (_grant(_OLGA, _OLGA_KEY.key, _IKER, Role.ANNOTATOR, valid_from=starts), 1)
    on_time = (_STEPS["iker answers"](), 2)
    arrivals = _arrivals([*_founded(), (_STEPS["iker signs up"](), 1), grant, on_time])

    assert _reasons(arrivals)[-1] is None


def test_a_grant_holds_through_its_last_instant_and_not_after() -> None:
    grant = (_STEPS["olga makes iker an annotator"](), 1)
    on_time = (_STEPS["iker answers"](), 24 * 60)
    late = (_STEPS["iker answers"](), 24 * 60 + 1)
    arrivals = _arrivals([*_founded(), (_STEPS["iker signs up"](), 1), grant, on_time, late])

    assert _reasons(arrivals)[-2:] == [
        None,
        _ROLE_ENDED,
    ]


def _refusal_after(act: str, *before: Record, signed_up: bool = True) -> ActRefusal | None:
    # One record arrives each minute from minute 1: Iker's sign-up, what Olga recorded, his act.
    signing_up = (_STEPS["iker signs up"](),) if signed_up else ()
    made = [*signing_up, *before, _STEPS[act]()]
    arrivals = _arrivals([*_founded(), *((record, 1 + n) for n, record in enumerate(made))])
    return _judged([], arrivals)[-1]


def test_a_coordinator_may_count_an_experts_review_that_arrived_after_her_role_was_removed() -> (
    None
):
    expert = _grant_to_iker(Role.EXPERT)

    refusal = _refusal_after("iker answers", expert, _removal(expert))

    # UC-10 E9.1: the review reached the store after the removal, and only its arrival was late.
    assert refusal == ActRefusal(
        RefusedActReason.ACT_NOT_ALLOWED, _ROLE_ENDED, coordinator_may_count=True
    )


def test_a_coordinator_may_count_an_answer_that_arrived_after_a_specialists_end_date() -> None:
    specialist = _grant_to_iker(Role.SPECIALIST, ends=2)

    refusal = _refusal_after("iker answers", specialist)

    # The grant arrives at minute 2, its last instant, and the answer at minute 3 (D-278).
    assert refusal == ActRefusal(
        RefusedActReason.ACT_NOT_ALLOWED, _ROLE_ENDED, coordinator_may_count=True
    )


@pytest.mark.parametrize("ending", ["olga sets iker inactive", "olga deletes iker"])
def test_a_coordinator_may_count_an_act_that_arrived_after_its_authors_access_ended(
    ending: str,
) -> None:
    refusal = _refusal_after("iker answers", _grant_to_iker(Role.ANNOTATOR), _STEPS[ending]())

    # CE-7: the person was inactive, or deleted, before the act arrived.
    assert refusal == ActRefusal(
        RefusedActReason.ACT_NOT_ALLOWED, _MEMBERSHIP_ENDED, coordinator_may_count=True
    )


def test_no_coordinator_may_count_an_act_that_no_role_of_its_author_ever_allowed() -> None:
    annotator = _grant_to_iker(Role.ANNOTATOR)

    refusal = _refusal_after("iker makes himself a coordinator", annotator)

    assert refusal == ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _NO_ROLE)


def test_no_coordinator_may_count_an_act_that_an_ended_role_did_not_allow_either() -> None:
    annotator = _grant_to_iker(Role.ANNOTATOR)

    refusal = _refusal_after("iker makes himself a coordinator", annotator, _removal(annotator))

    # Iker lost a role, but the annotator role never allowed him to grant one (UC-10 E23.1).
    assert refusal == ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _NO_ROLE)


def test_the_ended_role_of_another_member_lets_no_coordinator_count_an_act() -> None:
    ends = START + dt.timedelta(minutes=1)
    expired = _grant(_OLGA, _OLGA_KEY.key, _NADIA, Role.COORDINATOR)
    expired = expired.model_copy(update={"body": expired.body | {"valid_to": ends.isoformat()}})
    removed = _grant(_OLGA, _OLGA_KEY.key, _NADIA, Role.COORDINATOR)

    refusal = _refusal_after(
        "iker makes himself a coordinator", expired, removed, _removal(removed)
    )

    # Nadia held a role that allows the grant, and Iker never did.
    assert refusal == ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _NO_ROLE)


def test_no_coordinator_may_count_a_grant_to_oneself_that_arrives_after_ones_access_ended() -> None:
    refusal = _refusal_after(
        "iker makes himself a coordinator",
        _grant_to_iker(Role.ANNOTATOR),
        _STEPS["olga sets iker inactive"](),
    )

    # Two causes hold, and the one that no coordinator can lift decides the mark (UC-10 E23.1).
    assert refusal == ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, _NO_ROLE)


@pytest.mark.parametrize(("starts", "held"), [(3, True), (4, False)])
def test_a_coordinator_may_count_an_act_under_a_removed_role_only_when_the_role_had_begun(
    starts: int, *, held: bool
) -> None:
    expert = _grant_to_iker(Role.EXPERT, starts=starts)

    refusal = _refusal_after("iker answers", expert, _removal(expert))

    # The removal arrives at minute 3. A role that begins then lasted that one instant, and Iker
    # never held a role that begins at minute 4 (D-265).
    assert refusal == ActRefusal(
        RefusedActReason.ACT_NOT_ALLOWED,
        _ROLE_ENDED if held else _NO_ROLE,
        coordinator_may_count=held,
    )


def test_no_coordinator_may_count_an_act_of_a_person_who_was_never_a_member() -> None:
    refusal = _refusal_after("iker answers", signed_up=False)

    assert refusal == ActRefusal(
        RefusedActReason.ACT_NOT_ALLOWED,
        "its author was no member of the organisation when it arrived",
    )


@pytest.mark.parametrize(
    ("act", "reason"),
    [
        ("iker answers", RefusedActReason.KEY_REVOKED),
        ("iker writes an unknown type", RefusedActReason.UNREADABLE),
        ("iker writes an unreadable person", RefusedActReason.UNREADABLE),
        ("iker founds again", RefusedActReason.ACT_NOT_ALLOWED),
    ],
)
def test_a_cause_of_its_own_keeps_an_act_apart_after_its_authors_access_ended(
    act: str, reason: RefusedActReason
) -> None:
    revoked = (
        [_STEPS["olga revokes iker's key"]()] if reason is RefusedActReason.KEY_REVOKED else []
    )
    ended = _STEPS["olga sets iker inactive"]()

    refusal = _refusal_after(act, _grant_to_iker(Role.EXPERT), *revoked, ended)

    # UC-10 E18, E23: a revoked key, a record that PACHA cannot read and a second founding are
    # no late arrival, so the end of the author's access lifts none of them.
    assert refusal is not None
    assert (refusal.reason, refusal.coordinator_may_count) == (reason, False)


def _removal_by_iker(role: Role) -> list[ArrivedAct]:
    # Iker holds one role when his computer removes a copy of Olga's file 12 from the shared
    # folder, as the first coordinator's computer that found it would (UC-10 E22, D-970).
    removal = records.MisplacedCopyRemovalBody(
        computer_key=_OLGA_KEY.key,
        folder="PACHA coordinators",
        number=12,
        found_in=FolderKind.SHARED_FOLDER,
    )
    made = [
        *_founded(),
        (_STEPS["iker signs up"](), 1),
        (_grant(_OLGA, _OLGA_KEY.key, _IKER, role), 2),
        (
            _record(
                records.MISPLACED_COPY_REMOVAL,
                _IKER,
                _IKER_KEY.key,
                removal.model_dump(mode="json"),
            ),
            3,
        ),
    ]
    return _arrivals(made)


def test_a_coordinators_removal_of_a_misplaced_copy_counts() -> None:
    reasons = _reasons(_removal_by_iker(Role.COORDINATOR))

    assert reasons[-1] is None


@pytest.mark.parametrize("role", sorted(set(Role) - {Role.COORDINATOR}))
def test_a_removal_of_a_misplaced_copy_by_any_other_role_counts_for_nothing(role: Role) -> None:
    reasons = _reasons(_removal_by_iker(role))

    assert reasons[-1] == "its author held no role that allows it when it arrived"


def _access_removal_by_iker(role: Role) -> list[ArrivedAct]:
    # Iker holds one role when his computer's access check records a link that it removed from
    # the shared folder (UC-10 E10.2, D-877).
    removal = records.FolderAccessRemovalBody(
        accesses=(removed_link(FolderKind.SHARED_FOLDER),),
        sharing_turned_off=(),
    )
    return _act_by_iker(role, records.FOLDER_ACCESS_REMOVAL, removal.model_dump(mode="json"))


def _act_by_iker(role: Role, kind: str, body: dict[str, JsonValue]) -> list[ArrivedAct]:
    """Arrange a founding, Iker's one role and then a record of his."""
    made = [
        *_founded(),
        (_STEPS["iker signs up"](), 1),
        (_grant(_OLGA, _OLGA_KEY.key, _IKER, role), 2),
        (_record(kind, _IKER, _IKER_KEY.key, body), 3),
    ]
    return _arrivals(made)


@pytest.mark.parametrize("role", sorted(Role))
def test_a_record_of_removed_accesses_counts_only_from_a_coordinator(role: Role) -> None:
    reasons = _reasons(_access_removal_by_iker(role))

    refused = "its author held no role that allows it when it arrived"
    assert reasons[-1] == (None if role is Role.COORDINATOR else refused)


@pytest.mark.parametrize("role", sorted(Role))
def test_a_blanking_of_records_counts_only_from_a_coordinator(role: Role) -> None:
    reasons = _reasons(_act_by_iker(role, "RecordBlanking", {"records": [str(uuid.uuid4())]}))

    refused = "its author held no role that allows it when it arrived"
    assert reasons[-1] == (None if role is Role.COORDINATOR else refused)


def test_an_answer_copy_without_its_body_is_no_false_copy() -> None:
    # A blanking takes the body, and the record keeps its place in the history (D-953).
    assert _reasons(_act_by_iker(Role.COORDINATOR, "AnswerCopy", {}))[-1] is None


def _commitment_by_iker(role: Role) -> list[ArrivedAct]:
    # Iker holds one role when his computer writes the text that members accept at sign-up, as
    # the founding checklist offers a coordinator (UC-46 main.4, D-959).
    commitment = records.ConfidentialityCommitmentBody(
        organisation=OrganisationId(uuid.UUID(int=1)),
        text="I keep private every person whom a photo shows.",
    )
    made = [
        *_founded(),
        (_STEPS["iker signs up"](), 1),
        (_grant(_OLGA, _OLGA_KEY.key, _IKER, role), 2),
        (
            _record(
                records.CONFIDENTIALITY_COMMITMENT,
                _IKER,
                _IKER_KEY.key,
                commitment.model_dump(mode="json"),
            ),
            3,
        ),
    ]
    return _arrivals(made)


@pytest.mark.parametrize("role", sorted(Role))
def test_a_commitment_counts_only_when_a_coordinator_wrote_it(role: Role) -> None:
    reasons = _reasons(_commitment_by_iker(role))

    assert reasons[-1] == (None if role is Role.COORDINATOR else _NO_ROLE)


@given(history=_HISTORIES, split=st.integers(min_value=1, max_value=7))
def test_judging_from_a_later_arrival_gives_the_verdicts_of_one_pass_over_the_whole_history(
    history: list[tuple[str, int]], split: int
) -> None:
    arrivals = _arrivals([*_founded(), *_made(history)])
    whole = _judged([], arrivals)
    cut = next(
        (
            n
            for n, act in enumerate(arrivals)
            if act.arrival.key.stamp >= START + dt.timedelta(minutes=split)
        ),
        len(arrivals),
    )
    earlier = [
        act
        for act, refusal in zip(arrivals[:cut], whole[:cut], strict=True)
        if refusal is None and act.arrival.record.type in MembershipCheck().types
    ]

    later = _judged(earlier, arrivals[cut:])

    assert later == whole[cut:]
    assert all(refusal is None or isinstance(refusal, ActRefusal) for refusal in whole)


@given(history=_HISTORIES, last=st.integers(min_value=0, max_value=6))
def test_records_that_arrive_later_change_no_refusal_and_no_mark(
    history: list[tuple[str, int]], last: int
) -> None:
    arrivals = _arrivals([*_founded(), *_made(history)])
    before = [
        act for act in arrivals if act.arrival.key.stamp <= START + dt.timedelta(minutes=last)
    ]

    # A removal of a role that arrives after an act leaves the act's verdict and its mark alone.
    assert _judged([], before) == _judged([], arrivals)[: len(before)]


def test_a_record_that_names_a_coordinators_key_counts_by_the_key_that_signed_its_file() -> None:
    steps = ["iker signs up", "olga makes iker an annotator", "olga revokes iker's key"]
    made = [*_founded(), *((_STEPS[step](), 1 + n) for n, step in enumerate(steps))]
    forged = _grant(_OLGA, _OLGA_KEY.key, _IKER, Role.COORDINATOR)
    signed_by_olga = _arrivals([*made, (forged, 5)])
    signed_by_iker = [
        *signed_by_olga[:-1],
        ArrivedAct(signed_by_olga[-1].arrival, _IKER_KEY.key),
    ]

    # Olga's own file counts her grant; the same envelope in a file that Iker's revoked key
    # signed counts for nothing, whatever key it names (UC-10 E15, E18).
    assert _reasons(signed_by_olga)[-1] is None
    assert _reasons(signed_by_iker)[-1] == "the key that signed it was revoked before it arrived"


def test_a_record_signed_by_its_authors_key_that_names_another_persons_key_counts_for_nothing() -> (
    None
):
    made = [*_founded(), (_STEPS["iker signs up"](), 1)]
    answer = _record("Answer", _IKER, _OLGA_KEY.key, {"n": 1})
    arrivals = _arrivals([*made, (answer, 2)])
    signed = [*arrivals[:-1], ArrivedAct(arrivals[-1].arrival, _IKER_KEY.key)]

    assert _judged([], signed)[-1] == ActRefusal(
        RefusedActReason.ACT_NOT_ALLOWED, "the key that it names is registered to another person"
    )


def test_a_record_sent_again_under_its_authors_new_key_counts_though_its_old_key_was_revoked() -> (
    None
):
    new_key = signer_for_test()
    registration = _record(
        records.COMPUTER_KEY_REGISTRATION,
        _IKER,
        new_key.key,
        {
            "person": str(_IKER),
            "computer": str(uuid.UUID(int=3)),
            "computer_key": new_key.key,
            "public_key": new_key.public_key().hex(),
        },
    )
    steps = ["iker signs up", "olga makes iker an annotator", "olga revokes iker's key"]
    made = [*_founded(), *((_STEPS[step](), 1 + n) for n, step in enumerate(steps))]
    answer = _STEPS["iker answers"]()
    arrivals = _arrivals([*made, (registration, 5), (answer, 6)])
    resent = [*arrivals[:-1], ArrivedAct(arrivals[-1].arrival, new_key.key)]

    # The answer still names the revoked key, which is Iker's own, and his new key signed the
    # file that carried it again after the loss of his computer (UC-10 E12).
    assert _reasons(resent)[-2:] == [None, None]


def _registration_of_nadias_key(author: PersonId, key: ComputerKeyId) -> Record:
    body: dict[str, JsonValue] = {
        "person": str(author),
        "computer": str(uuid.UUID(int=4)),
        "computer_key": _NADIA_KEY.key,
        "public_key": _NADIA_KEY.public_key().hex(),
    }
    return _record(records.COMPUTER_KEY_REGISTRATION, author, key, body)


def _nadia_signs_up() -> Record:
    body: dict[str, JsonValue] = {"person": str(_NADIA), "organisation": str(uuid.UUID(int=1))}
    return _record(records.PERSON, _NADIA, _NADIA_KEY.key, body)


def test_a_registration_that_another_key_signed_hands_the_registered_key_to_nobody() -> None:
    claim = _registration_of_nadias_key(_IKER, _IKER_KEY.key)
    own = _registration_of_nadias_key(_NADIA, _NADIA_KEY.key)
    made = [
        *_founded(),
        (_STEPS["iker signs up"](), 1),
        (claim, 2),
        (own, 3),
        (_nadia_signs_up(), 3),
    ]

    # Iker's own key signed his registration of Nadia's key, which proves nothing about who holds
    # it; her own key's file names her (UC-10 E15, D-954).
    assert _reasons(_arrivals(made))[-3:] == [None, None, None]


def test_the_holder_that_the_chain_of_trust_names_wins_over_the_keys_own_registration() -> None:
    claim = _registration_of_nadias_key(_IKER, _NADIA_KEY.key)
    sign_up = _nadia_signs_up()
    arrivals = _arrivals([*_founded(), (claim, 1), (sign_up, 2)])

    refusals = _judged([], arrivals, {_NADIA_KEY.key: _NADIA})

    # The countersignature that made her key trusted names her, so a registration of the key
    # under Iker, even before her own records, is no act of his (D-954). No coordinator may count
    # an act that another person's key signed (UC-10 E15, CE-7).
    other_key = "the key that signed it is registered to another person"
    assert refusals[-2:] == [ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, other_key), None]


@pytest.mark.parametrize(
    ("role", "kind", "reason"),
    [
        (Role.SPECIALIST, Escalation.change_record_type, None),
        (Role.EXPERT, Escalation.change_record_type, None),
        (Role.SPECIALIST, BatchAssignment.change_record_type, None),
        (Role.EXPERT, Escalation.record_type, None),
        (Role.SPECIALIST, Escalation.record_type, _NO_ROLE),
    ],
)
def test_a_specialist_opens_what_she_received_but_issues_no_escalation(
    role: Role, kind: str, reason: str | None
) -> None:
    made = [
        *_founded(),
        (_STEPS["iker signs up"](), 1),
        (_grant(_OLGA, _OLGA_KEY.key, _IKER, role), 2),
        (_record(kind, _IKER, _IKER_KEY.key, {"n": 1}), 5),
    ]

    # The holder of an escalation opens it by answering or setting aside a field, which the
    # contracts write as an «Assignment» that an expert or a specialist may write (UC-19, D-190).
    assert _reasons(_arrivals(made))[-1] == reason
