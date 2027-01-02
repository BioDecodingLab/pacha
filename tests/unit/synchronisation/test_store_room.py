"""The rule that decides which acts save while the store refuses writes or is silent (CE-4, D-594).

The tests read the table of acts, the room's boundaries around the reserve, the count's timing
and rclone's replies of each storage. A property runs every operation of the catalog through the
rule in every state of the store. The test of every operation over a silent store runs through the
enforcement point, in tests/unit/local_api/test_enforcement.py.
"""

import datetime as dt
import importlib
from pathlib import Path
from typing import Final
from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.local_api.operations import catalog_operations
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    FileState,
    PersonStatus,
    Role,
    StoreWrites,
)
from pacha.shared_kernel.identifiers import ComputerKeyId, RecordId
from pacha.shared_kernel.records import Record, make_record
from pacha.synchronisation.adapters.store_replies import STORE_REPLIES, StoreReply, error_of
from pacha.synchronisation.ports import (
    ClientNotRecognisedError,
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    ProgramInterfaceNotSwitchedOnError,
)
from pacha.synchronisation.room_ports import Room
from pacha.synchronisation.silent_store_acts import SILENT_STORE_ACTS
from pacha.synchronisation.store_room import (
    STORE_ACTS,
    ActWhileStoreRefuses,
    RoomPolicy,
    act_while_store_refuses,
    goes_into_reserve,
    is_query,
    refuses_while,
    refuses_while_silent,
)
from pacha.synchronisation.store_silence import ActWhileStoreSilent, is_silence
from tests.support.clock import FakeClock
from tests.support.exchange_world import PERSON
from tests.support.people import grant_of, no_changes
from tests.support.waiting_sign_ups import NADIA

POLICY = RoomPolicy()
LIMIT = 500_000
NOW = dt.datetime(2030, 1, 7, 10, 0, tzinfo=dt.UTC)
KEY = ComputerKeyId("a" * 64)
OPERATIONS = tuple(sorted(op.name for op in catalog_operations()))
CONTRACTS = Path(__file__).parents[2] / "contracts" / "operations"
NOT_ACCEPTED = (StoreWrites.RESERVE_ONLY, StoreWrites.FULL, StoreWrites.REFUSED)


def _changes(**fields: object) -> dict[str, object]:
    return {"changes": PersonChanges.model_validate({**no_changes(), **fields})}


def _record(record_type: str, **body: JsonValue) -> Record:
    return make_record(
        FakeClock(), record_type=record_type, version=1, author=PERSON, key=KEY, body=dict(body)
    )


@pytest.mark.parametrize(
    ("operation", "behaviour"),
    [
        ("record_answer", ActWhileStoreRefuses.WAITS),
        ("record_sequence_answers", ActWhileStoreRefuses.WAITS),
        ("write_message", ActWhileStoreRefuses.WAITS),
        ("revoke_computer_key", ActWhileStoreRefuses.RESERVE),
        ("disconnect_computer", ActWhileStoreRefuses.RESERVE),
        ("erase_message_text", ActWhileStoreRefuses.RESERVE),
        ("remove_misplaced_copy", ActWhileStoreRefuses.RESERVE),
        ("synchronise", ActWhileStoreRefuses.GOES_ON),
        ("mark_notices_read", ActWhileStoreRefuses.GOES_ON),
        ("keep_partial_answer", ActWhileStoreRefuses.GOES_ON),
        ("keep_partial_work", ActWhileStoreRefuses.GOES_ON),
        ("cancel_batch", ActWhileStoreRefuses.NEEDS_THE_CLOUD),
        ("create_person", ActWhileStoreRefuses.NEEDS_THE_CLOUD),
    ],
)
def test_each_act_of_the_table_behaves_as_its_row_says(
    operation: str, behaviour: ActWhileStoreRefuses
) -> None:
    assert act_while_store_refuses(operation, {}) is behaviour


def test_a_change_of_a_person_goes_into_the_reserve_only_when_it_removes_roles_or_ends_access() -> (
    None
):
    removal = _changes(roles_to_remove=frozenset({Role.ANNOTATOR}))
    ending = _changes(status=PersonStatus.INACTIVE)
    grant = _changes(roles_to_grant=(grant_of(Role.ANNOTATOR),))
    reactivation = _changes(status=PersonStatus.ACTIVE)
    join = _changes(recorded_as=NADIA)

    assert act_while_store_refuses("update_person", removal) is ActWhileStoreRefuses.RESERVE
    assert act_while_store_refuses("update_person", ending) is ActWhileStoreRefuses.RESERVE
    assert act_while_store_refuses("update_person", grant) is ActWhileStoreRefuses.NEEDS_THE_CLOUD
    assert (
        act_while_store_refuses("update_person", reactivation)
        is ActWhileStoreRefuses.NEEDS_THE_CLOUD
    )
    assert act_while_store_refuses("update_person", join) is ActWhileStoreRefuses.NEEDS_THE_CLOUD


@pytest.mark.parametrize(
    ("state", "behaviour"),
    [
        (FileState.ERASED, ActWhileStoreRefuses.RESERVE),
        (FileState.IN_THE_RECYCLE_BIN, ActWhileStoreRefuses.NEEDS_THE_CLOUD),
        (FileState.AVAILABLE, ActWhileStoreRefuses.NEEDS_THE_CLOUD),
    ],
)
def test_a_change_of_a_file_goes_into_the_reserve_only_when_it_erases_the_file(
    state: FileState, behaviour: ActWhileStoreRefuses
) -> None:
    assert act_while_store_refuses("change_file_state", {"state": state}) is behaviour


@pytest.mark.parametrize("writes", NOT_ACCEPTED)
def test_a_restriction_goes_into_the_reserve_only_when_it_blanks_the_earlier_answers(
    writes: StoreWrites,
) -> None:
    refused = [
        refuses_while(writes, "restrict_observation_field", {"blank_answers": blanks})
        for blanks in (True, False)
    ]

    assert refused == [False, True]


@given(operation=st.sampled_from(OPERATIONS), writes=st.sampled_from(StoreWrites))
def test_a_store_that_takes_no_write_refuses_exactly_the_commands_outside_the_table(
    operation: str, writes: StoreWrites
) -> None:
    refused = refuses_while(writes, operation, {})

    # These two commands go into the reserve only for some values of their parameters.
    conditional = {"update_person", "restrict_observation_field"}
    row = STORE_ACTS.get(operation)
    needs = row is None or row.behaviour is ActWhileStoreRefuses.NEEDS_THE_CLOUD
    outside = needs or operation in conditional
    assert refused == (writes is not StoreWrites.ACCEPTED and not is_query(operation) and outside)


def test_every_row_of_the_table_names_an_operation_of_the_catalog() -> None:
    assert set(STORE_ACTS) <= set(OPERATIONS)


def test_a_query_with_a_row_answers_while_the_store_refuses_writes() -> None:
    queries = {STORE_ACTS[name].behaviour for name in STORE_ACTS if is_query(name)}

    assert queries == {ActWhileStoreRefuses.GOES_ON}


@pytest.mark.parametrize(
    ("operation", "behaviour"),
    [
        ("take_batch", ActWhileStoreSilent.REFUSES),
        ("list_offered_batches", ActWhileStoreSilent.REFUSES),
        ("import_card", ActWhileStoreSilent.WAITS),
        ("import_archive", ActWhileStoreSilent.WAITS),
        ("get_medium", ActWhileStoreSilent.ANSWERS),
        # Acts of the reserve, which serves a full store alone. The contract of
        # erase_message_text names no failure of the store, and the act refuses all the same.
        ("update_person", ActWhileStoreSilent.REFUSES),
        ("revoke_computer_key", ActWhileStoreSilent.REFUSES),
        ("disconnect_computer", ActWhileStoreSilent.REFUSES),
        ("erase_message_text", ActWhileStoreSilent.REFUSES),
        ("restrict_observation_field", ActWhileStoreSilent.REFUSES),
        ("remove_misplaced_copy", ActWhileStoreSilent.REFUSES),
    ],
)
def test_each_operation_of_a_silent_store_refuses_waits_or_answers(
    operation: str, behaviour: ActWhileStoreSilent
) -> None:
    assert STORE_ACTS[operation].while_silent is behaviour


def test_an_answer_waits_while_the_store_is_silent_whatever_its_contract_says() -> None:
    waiting = {
        name for name, row in STORE_ACTS.items() if row.behaviour is ActWhileStoreRefuses.WAITS
    }

    # The contract of this answer alone lists the failure of an act that cannot be recorded.
    contradicted = {
        name for name in waiting if SILENT_STORE_ACTS.get(name) is ActWhileStoreSilent.REFUSES
    }
    assert contradicted == {"record_individual_answer"}
    assert not any(refuses_while_silent(name) for name in waiting)


def test_the_query_rule_agrees_with_the_contract_test_of_every_operation() -> None:
    disagree = []
    for path in sorted(CONTRACTS.glob("bc*/test_*.py")):
        name = ".".join(path.relative_to(CONTRACTS.parents[2]).with_suffix("").parts)
        contract = importlib.import_module(name).CONTRACT
        if is_query(contract.operation) != contract.query:
            disagree.append(contract.operation)

    assert not disagree


def test_only_the_records_of_security_and_privacy_acts_go_into_the_reserve() -> None:
    assert goes_into_reserve(_record("ComputerKeyRevocation"))
    assert goes_into_reserve(_record("MessageErasure"))
    assert goes_into_reserve(_record("BlankingAct"))
    assert goes_into_reserve(_record("MisplacedCopyRemoval"))
    assert goes_into_reserve(_record("Person", status=PersonStatus.INACTIVE.value))
    assert goes_into_reserve(_record("RoleGrant", removed_at=NOW.isoformat()))
    assert not goes_into_reserve(_record("RoleGrant", removed_at=None))
    assert not goes_into_reserve(_record("Person", status=PersonStatus.ACTIVE.value))
    assert goes_into_reserve(_record("CardMedium", file_state=FileState.ERASED.value))
    assert not goes_into_reserve(
        _record("CardMedium", file_state=FileState.IN_THE_RECYCLE_BIN.value)
    )
    # A repair copies the state of a file that was erased before, so it is no privacy act.
    assert not goes_into_reserve(
        _record("CardMedium", file_state=FileState.ERASED.value, act="send_sequence_to_repair")
    )
    assert goes_into_reserve(_record("RecordBlanking"))
    assert goes_into_reserve(_record("Answer", blanked=True))
    assert goes_into_reserve(_record("AnswerCopy"))
    assert not goes_into_reserve(_record("Answer"))


def test_the_records_that_a_blanking_needs_go_into_the_reserve_with_it() -> None:
    coordinators, everyone = FieldReaders.COORDINATORS_ONLY, FieldReaders.EVERY_MEMBER
    replacement = _record("Station").model_copy(update={"superseded_record": RecordId(uuid4())})

    assert goes_into_reserve(_record("ObservationField", readers=coordinators.value))
    assert goes_into_reserve(_record("FieldConsensusSetting"))
    assert goes_into_reserve(replacement)
    assert not goes_into_reserve(_record("ObservationField", readers=everyone.value))
    assert not goes_into_reserve(_record("ObservationField", deleted=True))
    assert not goes_into_reserve(_record("Station"))


@pytest.mark.parametrize(
    ("free", "full"),
    [
        (POLICY.reserve_bytes - 1, True),
        (POLICY.reserve_bytes, True),
        (POLICY.reserve_bytes + 1, False),
    ],
)
def test_the_store_counts_as_full_once_only_the_reserve_of_room_is_left(
    free: int, *, full: bool
) -> None:
    assert POLICY.only_reserve_left(Room(free=free, total=10**12), None, None) is full


@pytest.mark.parametrize(
    ("items", "full"),
    [
        (LIMIT - POLICY.reserve_items - 1, False),
        (LIMIT - POLICY.reserve_items, True),
        (LIMIT - POLICY.reserve_items + 1, True),
    ],
)
def test_the_store_counts_as_full_once_only_the_reserve_of_items_is_left(
    items: int, *, full: bool
) -> None:
    assert POLICY.only_reserve_left(Room(free=None, total=None), items, LIMIT) is full


def test_the_items_that_remain_show_from_80_percent_of_the_limit() -> None:
    assert POLICY.items_remaining(399_999, LIMIT) is None
    assert POLICY.items_remaining(400_000, LIMIT) == 100_000
    assert POLICY.items_remaining(None, LIMIT) is None
    assert POLICY.items_remaining(400_000, None) is None


def test_room_runs_out_when_the_room_outside_the_reserve_falls_under_its_share() -> None:
    total = 10**12
    edge = int(POLICY.warn_share * total) + POLICY.reserve_bytes

    assert POLICY.room_running_out(Room(free=edge - 1, total=total))
    assert not POLICY.room_running_out(Room(free=edge, total=total))
    assert not POLICY.room_running_out(Room(free=1, total=None))


def test_a_count_serves_a_day_and_an_hour_once_near_the_limit() -> None:
    day, hour = dt.timedelta(days=1), dt.timedelta(hours=1)

    assert POLICY.count_due(None, None, LIMIT, NOW)
    assert not POLICY.count_due(NOW - day + dt.timedelta(seconds=1), 1_000, LIMIT, NOW)
    assert POLICY.count_due(NOW - day, 1_000, LIMIT, NOW)
    assert not POLICY.count_due(NOW - hour + dt.timedelta(seconds=1), 400_000, LIMIT, NOW)
    assert POLICY.count_due(NOW - hour, 400_000, LIMIT, NOW)


def test_the_reserve_holds_a_thousand_estimated_files_of_one_act_with_two_real_stamps() -> None:
    stamps = sorted(
        (
            path.stat().st_size
            for path in (Path(__file__).parents[2] / "fixtures" / "notaries").glob("*.tsr")
        ),
        reverse=True,
    )
    # The test estimates the file and builds none. A file of one act holds its first line, the
    # record, and the last line with the signature and two stamps in base64, which grows each
    # stamp by a third; 4 KiB covers the lines.
    file_bytes = 4 * 1024 + 2 * (stamps[0] * 4 // 3 + 4)

    assert POLICY.reserve_bytes >= 1_000 * file_bytes


@pytest.mark.parametrize("row", STORE_REPLIES, ids=lambda row: f"{row.storage}-{row.words}")
def test_each_reply_of_rclone_becomes_its_case(row: StoreReply) -> None:
    words = row.words
    reply = f"failed to upload: googleapi: Error 403: {words.upper()}, reason"

    assert error_of(reply) is row.error


# rclone v1.76.0 writes this reply when it cannot renew the token of a web storage.
_EXPIRED_CLIENT: Final = (
    "couldn't fetch token: invalid_client: if you're using your own client id/secret, make"
    " sure they're properly set up following the docs"
)
_TOO_LITTLE_ACCESS_ALLOWED: Final = (
    "googleapi: Error 403: Request had insufficient authentication scopes., insufficientPermissions"
)


@pytest.mark.parametrize("reply", [_EXPIRED_CLIENT, _TOO_LITTLE_ACCESS_ALLOWED])
def test_a_refused_sign_in_is_no_silence_and_takes_nobody_s_access(reply: str) -> None:
    error = error_of(reply)(reply)

    # A silence would refuse the act that renews the secret (UC-46 V3.3), and a refusal of the
    # person would tell her that she lost the organisation's folder (D-769).
    assert not is_silence(error)
    assert not isinstance(error, CloudStoreRefusedError)


@pytest.mark.parametrize(
    "error",
    [
        ClientNotRecognisedError("the storage does not accept the client"),
        ProgramInterfaceNotSwitchedOnError("the storage's interface is off"),
    ],
    ids=["the client", "the interface"],
)
def test_a_client_that_the_storage_refuses_is_no_silence(error: CloudStoreError) -> None:
    # A silence would refuse the act that renews the client's secret (UC-46 V3.3).
    assert not is_silence(error)


def test_a_token_that_no_network_renews_is_a_silence() -> None:
    # rclone v1.76.0 starts this reply with the same words as the one of a refused client.
    reply = (
        'couldn\'t fetch token: Post "https://login.microsoftonline.com/common/oauth2/v2.0/token":'
        " dial tcp: lookup login.microsoftonline.com: no such host"
    )

    # An act that needs the store then says that it does not answer, and saves nothing (D-370).
    assert is_silence(error_of(reply)(reply))


def test_a_reply_that_no_row_names_stays_a_plain_failure_of_the_store() -> None:
    assert error_of("userRateLimitExceeded") is CloudStoreError
    assert issubclass(CloudStoreFullError, CloudStoreRefusedError)
