"""Unit tests of the arrival check of acts: each rule, and the same verdicts in any split.

The store judges each new file's records from its arrival on, folding only the counted
membership records before it. A property checks that this split gives the verdicts that one
pass over the whole history gives, so a late file changes nothing but what its arrival reaches
(D-370, D-694).
"""

import datetime as dt
import uuid
from typing import Final

from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.synchronisation import records
from pacha.synchronisation.act_check import ActRefusal, MembershipCheck
from tests.support.clock import START, FakeClock
from tests.support.records import signer_for_test

_OLGA: Final = PersonId(uuid.UUID("7a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"))
_IKER: Final = PersonId(uuid.UUID("8b2c3d4e-5f6a-4b7c-9d8e-0f1a2b3c4d5e"))
_OLGA_KEY: Final = signer_for_test()
_IKER_KEY: Final = signer_for_test()
_LINE: Final = Fingerprint("0" * 64)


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


def _grant(author: PersonId, key: ComputerKeyId, person: PersonId, role: Role) -> Record:
    body: dict[str, JsonValue] = {
        "person": str(person),
        "role": role.value,
        "valid_from": START.isoformat(),
        "valid_to": (START + dt.timedelta(days=1)).isoformat(),
    }
    return _record(records.ROLE_GRANT, author, key, body)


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
    "iker answers": lambda: _record("Answer", _IKER, _IKER_KEY.key, {"n": 1}),
    "olga sets iker inactive": lambda: _iker_person(PersonStatus.INACTIVE),
    "olga sets iker active": lambda: _iker_person(PersonStatus.ACTIVE),
    "olga revokes iker's key": lambda: _record(
        records.COMPUTER_KEY_REVOCATION, _OLGA, _OLGA_KEY.key, {"computer_key": _IKER_KEY.key}
    ),
    "iker founds again": lambda: _record(
        records.FOUNDING_RECORD,
        _IKER,
        _IKER_KEY.key,
        _founding().body | {"coordinator": str(_IKER)},
    ),
}


def _arrivals(made: list[tuple[Record, int]]) -> list[Arrival]:
    arrived = [
        Arrival(
            ArrivalKey(START + dt.timedelta(minutes=minute), record.identifier),
            record.model_copy(update={"verdict": Verdict.COUNTS}),
            _LINE,
        )
        for record, minute in made
    ]
    return sorted(arrived, key=lambda arrival: (arrival.key.stamp, arrival.key.record))


def _founded() -> list[tuple[Record, int]]:
    return [
        (_founding(), 0),
        (_grant(_OLGA, _OLGA_KEY.key, _OLGA, Role.COORDINATOR), 0),
    ]


def _reasons(arrivals: list[Arrival]) -> list[str | None]:
    verdicts = MembershipCheck().judge([], arrivals)
    return [None if refusal is None else refusal.words for refusal in verdicts]


def test_the_founders_grant_counts_by_the_founding_and_a_second_founding_counts_for_nothing() -> (
    None
):
    arrivals = _arrivals([*_founded(), (_STEPS["iker founds again"](), 5)])

    reasons = dict(zip((a.record.type for a in arrivals), _reasons(arrivals), strict=True))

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


def test_a_grant_holds_through_its_last_instant_and_not_after() -> None:
    grant = (_STEPS["olga makes iker an annotator"](), 1)
    on_time = (_STEPS["iker answers"](), 24 * 60)
    late = (_STEPS["iker answers"](), 24 * 60 + 1)
    arrivals = _arrivals([*_founded(), (_STEPS["iker signs up"](), 1), grant, on_time, late])

    assert _reasons(arrivals)[-2:] == [
        None,
        "its author held no role that allows it when it arrived",
    ]


@given(
    history=st.lists(
        st.tuples(st.sampled_from(sorted(_STEPS)), st.integers(min_value=1, max_value=6)),
        max_size=12,
    ),
    split=st.integers(min_value=1, max_value=7),
)
def test_judging_from_a_later_arrival_gives_the_verdicts_of_one_pass_over_the_whole_history(
    history: list[tuple[str, int]], split: int
) -> None:
    arrivals = _arrivals([*_founded(), *((_STEPS[step](), minute) for step, minute in history)])
    check = MembershipCheck()
    whole = check.judge([], arrivals)
    cut = next(
        (
            n
            for n, arrival in enumerate(arrivals)
            if arrival.key.stamp >= START + dt.timedelta(minutes=split)
        ),
        len(arrivals),
    )
    earlier = [
        arrival.record
        for arrival, refusal in zip(arrivals[:cut], whole[:cut], strict=True)
        if refusal is None and arrival.record.type in check.types
    ]

    later = check.judge(earlier, arrivals[cut:])

    assert later == whole[cut:]
    assert all(refusal is None or isinstance(refusal, ActRefusal) for refusal in whole)
