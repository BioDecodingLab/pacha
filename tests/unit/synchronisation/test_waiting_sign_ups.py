"""The sign-ups that a coordinator may confirm on a network drive: which waiting files hold one.

Each test keeps a newcomer's first record file as the exchange keeps a file that waits for its
key, then reads the sign-ups (UC-44 E2.4, D-1003). A file proves only that its author holds its
key, so each condition closes one way to claim a person whom somebody else already is. The
integration tests bring such files through the exchange.
"""

import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.record_files import Ed25519Signer, write_record_file
from pacha.shared_kernel.records import Record, Verdict, decode_record
from pacha.synchronisation import exchange_store
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.exchange_store import ExchangeStore, FileState, ReceivedFile
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.key_trust import (
    WaitingSignUp,
    waiting_registrations,
    waiting_sign_ups,
)
from pacha.synchronisation.records import (
    COMPUTER_KEY_REGISTRATION,
    FOUNDING_RECORD,
    PERSON,
    PERSON_REMOVAL,
    AddedComputerAct,
    PersonBody,
    PersonRemovalBody,
    RecordMaker,
)
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import FakeClock
from tests.support.exchange_world import FakeStampChecker
from tests.support.founding import waiting_records
from tests.support.key_registrations import (
    keep_arrived_in_file,
    keep_waiting,
    keep_waiting_records,
    record_file_of,
)
from tests.support.people import founded_world, keep_arrived, key_of, maker_of
from tests.support.record_check import first_line_for
from tests.support.waiting_sign_ups import MATEO, NADIA, SignUp, sign_up_of

_BIRDS: Final = "3d4e5f6a-7b8c-4d9e-8f0a-1b2c3d4e5f6a"

type _Copy = tuple[int, int | None]
"""One file in the folder: which of three keys signed it, and the minute of its second stamp.

None stands for a file that lacks its second stamp.
"""


def _given(own: OwnFile) -> Sequence[WaitingSignUp]:
    return waiting_sign_ups(own, FakeStampChecker())


def _people(own: OwnFile) -> list[PersonId]:
    return [sign_up.person for sign_up in _given(own)]


def _keep_first_file(
    own: OwnFile,
    key: ComputerKey,
    record: Record,
    *,
    act: AddedComputerAct | None = None,
    name: str | None = None,
) -> None:
    """Keep a key's first file, which carries its registration and one Person record."""
    clock = FakeClock()
    registration = key.record_of(RecordMaker(clock, key.computer_key), act=act)
    keep_waiting(own, key, record_file_of(key, [registration, record]), clock, name=name)


def _claims() -> Sequence[SignUp]:
    """Sign one person up with three keys, as a newcomer and two members who claim her do."""
    return [sign_up_of(MATEO) for _ in range(3)]


def _claimed(
    own: OwnFile, claims: Sequence[SignUp], copies: Sequence[_Copy]
) -> ComputerKeyId | None:
    """Keep the copies in the order given, and give the key of the one sign-up, if any."""
    for place, (claim, second) in enumerate(copies):
        minutes = (0,) if second is None else (0, second)
        claims[claim].wait_in(own, *minutes, name=f"copy-{place}")
    found = _given(own)
    assert len(found) <= 1, "one person signs up once"
    return found[0].key if found else None


def test_a_sign_up_gives_its_person_its_key_and_the_line_of_her_record(tmp_path: Path) -> None:
    sign_up = sign_up_of(NADIA, display_name="Nadia S.")
    with open_own_file(tmp_path) as own:
        sign_up.wait_in(own)

        (found,) = _given(own)

    assert (found.person, found.key) == (NADIA, sign_up.key.computer_key)
    assert found.record.record == sign_up.record
    # The bus knows a waiting record by the line of its file, so the arrival finds it (D-1092).
    assert found.record.fingerprint in sign_up.file.content.decode()


@pytest.mark.parametrize(
    ("author", "changed"),
    [
        pytest.param(NADIA, {}, id="another member wrote her record"),
        pytest.param(MATEO, {"specialties": [_BIRDS]}, id="she gives herself a specialty"),
        pytest.param(MATEO, {"display_name": ""}, id="her record does not read"),
    ],
)
def test_a_registration_without_a_sign_ups_own_record_gives_nothing(
    tmp_path: Path, author: PersonId, changed: dict[str, JsonValue]
) -> None:
    sign_up = sign_up_of(MATEO)
    body = {**sign_up.record.body, **changed}
    record = sign_up.record.model_copy(update={"author": author, "body": body})
    with open_own_file(tmp_path) as own:
        _keep_first_file(own, sign_up.key, record)

        assert _people(own) == []


def test_a_registration_that_names_another_key_than_its_files_gives_no_sign_up(
    tmp_path: Path,
) -> None:
    clock = FakeClock()
    sign_up = sign_up_of(MATEO)
    registration = sign_up.key.record_of(RecordMaker(clock, sign_up.key.computer_key))
    other = ComputerKey.create(NADIA, clock=clock).computer_key
    misnamed = registration.model_copy(
        update={"body": {**registration.body, "computer_key": other}}
    )
    with open_own_file(tmp_path) as own:
        keep_waiting_records(own, sign_up.key, [misnamed, sign_up.record], clock)

        assert _people(own) == []


@pytest.mark.parametrize(
    ("place", "record_type"),
    [
        pytest.param(0, PERSON, id="the registration under the type Person"),
        pytest.param(1, COMPUTER_KEY_REGISTRATION, id="her record under the type of a key"),
    ],
)
def test_the_body_of_a_sign_up_under_another_type_gives_no_sign_up(
    tmp_path: Path, place: int, record_type: str
) -> None:
    # A file may carry any body under any type, and the bus picks a record's handler by its type, so
    # a body alone makes no sign-up.
    clock = FakeClock()
    sign_up = sign_up_of(MATEO)
    registration = sign_up.key.record_of(RecordMaker(clock, sign_up.key.computer_key))
    written = [registration, sign_up.record]
    written[place] = written[place].model_copy(update={"type": record_type})
    with open_own_file(tmp_path) as own:
        keep_waiting_records(own, sign_up.key, written, clock)

        assert _people(own) == []


def test_the_key_of_a_computer_that_she_added_gives_no_sign_up(tmp_path: Path) -> None:
    sign_up = sign_up_of(MATEO)
    with open_own_file(tmp_path) as own:
        _keep_first_file(own, sign_up.key, sign_up.record, act="register_computer_key")

        assert _people(own) == []


def test_a_key_that_a_coordinators_computer_refused_gives_no_sign_up(tmp_path: Path) -> None:
    sign_up = sign_up_of(MATEO)
    with founded_world(tmp_path) as (world, greta):
        # Trust starts from the founding record, so her refusal counts only once that record
        # arrived in a file of her key (D-954).
        greta_key = key_of(world, greta).computer_key
        keep_arrived_in_file(world.own, waiting_records(world)[FOUNDING_RECORD], greta_key)
        sign_up.wait_in(world.own)
        refusal = sign_up.key.reject(greta_key, "nobody asked for this sign-up")
        record = refusal.record_of(maker_of(world, greta), sign_up.key, greta)
        keep_arrived_in_file(world.own, record, greta_key)

        assert _people(world.own) == []


@pytest.mark.parametrize(
    ("line", "signed", "changed"),
    [
        pytest.param(1, str(MATEO), str(NADIA), id="the registration"),
        pytest.param(2, "Mateo R.", "Martha R", id="the Person record"),
    ],
)
def test_a_line_that_someone_changed_in_the_folder_gives_no_sign_up(
    tmp_path: Path, line: int, signed: str, changed: str
) -> None:
    # The signature covers the fingerprints of the lines, so the file still passes its check and
    # only the comparison of each line shows the change (UC-10 E13, D-953).
    sign_up = sign_up_of(MATEO)
    lines = sign_up.file.content.split(b"\n")
    assert signed.encode() in lines[line]
    lines[line] = lines[line].replace(signed.encode(), changed.encode())
    with open_own_file(tmp_path) as own:
        forged = replace(sign_up.file, content=b"\n".join(lines))
        keep_waiting(own, sign_up.key, forged, FakeClock())

        assert _people(own) == []
        assert (sign_up.key.computer_key in waiting_registrations(own)) == (line == 2)


@pytest.mark.parametrize("names", [("a", "b"), ("b", "a")])
def test_a_key_that_registers_two_people_signs_up_only_the_one_whose_registration_is_listed(
    tmp_path: Path, names: tuple[str, str]
) -> None:
    # A coordinator's computer answers a key under its one listed registration, so a second
    # person of the key would have it countersigned for the first (D-954).
    mateo = sign_up_of(MATEO)
    second = ComputerKey(NADIA, mateo.key.computer, mateo.key.private)
    with open_own_file(tmp_path) as own:
        mateo.wait_in(own, name=names[0])
        _keep_first_file(own, second, sign_up_of(NADIA).record, name=names[1])

        assert _people(own) == [waiting_registrations(own)[second.computer_key].body.person]


def test_a_record_beside_another_persons_registration_gives_no_sign_up(tmp_path: Path) -> None:
    mateo = sign_up_of(MATEO)
    second = ComputerKey(NADIA, mateo.key.computer, mateo.key.private)
    with open_own_file(tmp_path) as own:
        # The key's listed registration is Nadia's, and her record lies in the file of Mateo's.
        _keep_first_file(own, mateo.key, sign_up_of(NADIA).record, name="a")
        _keep_first_file(own, second, mateo.record, name="b")

        assert waiting_registrations(own)[second.computer_key].body.person == NADIA
        assert _people(own) == []


@pytest.mark.parametrize("act", [PERSON, PERSON_REMOVAL])
def test_a_person_whom_a_file_names_that_waits_only_for_its_stamps_has_no_sign_up(
    tmp_path: Path, act: str
) -> None:
    # A forger who opens the folder reads the coordinator's file before the notaries stamp it.
    clock = FakeClock()
    key = ComputerKey.create(NADIA, clock=clock)
    maker = RecordMaker(clock, key.computer_key)
    sign_up = sign_up_of(MATEO)
    created = PersonBody.model_validate_json(json.dumps(sign_up.record.body))
    body = (
        created
        if act == PERSON
        else PersonRemovalBody(person=MATEO, organisation=created.organisation)
    )
    # The record before it names nobody, and the reading of the file passes over it.
    named = record_file_of(key, [key.record_of(maker), maker.make(act, body, author=NADIA)])
    with open_own_file(tmp_path) as own:
        sign_up.wait_in(own)
        assert _people(own) == [MATEO]

        ExchangeStore(own).note_file(
            ReceivedFile(
                path="shared-folder/records/coordinator-0002.jsonl",
                key=key.computer_key,
                folder="shared-folder",
                number=2,
                fingerprint=named.fingerprint,
                state=FileState.WAITING_FOR_STAMPS,
                reason="one notary did not answer",
                arrived_at=None,
                seen_at=clock.now(),
                content=named.content,
            )
        )

        assert _people(own) == []


def test_a_record_that_every_computer_refused_leaves_the_sign_up_to_stand(tmp_path: Path) -> None:
    # Any member can write a Person record about a newcomer whose file she reads in the folder. The
    # arrival check refuses it, so it hides nobody from the coordinators (D-370).
    sign_up = sign_up_of(MATEO)
    forged = sign_up.record.model_copy(
        update={"author": NADIA, "verdict": Verdict.NOT_COUNTED, "reason": "an act outside a role"}
    )
    with open_own_file(tmp_path) as own:
        sign_up.wait_in(own)
        keep_arrived(own, forged)

        assert _people(own) == [MATEO]


def test_a_line_too_short_for_a_record_is_never_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An unsigned file of millions of short lines would otherwise slow every exchange of a
    # coordinator's computer (RF-5 of the threat model).
    read: list[bytes] = []

    def _note(line: bytes) -> Record:
        read.append(line)
        return decode_record(line)

    monkeypatch.setattr(exchange_store, "decode_record", _note)
    too_short, long_enough = b"x" * 199, b"x" * 200
    sign_up = sign_up_of(MATEO)
    content = b"\n".join([b"first", too_short, long_enough, b"last", b""])
    with open_own_file(tmp_path) as own:
        keep_waiting(own, sign_up.key, replace(sign_up.file, content=content), FakeClock())

        assert _people(own) == []

    assert read == [long_enough]


@pytest.mark.parametrize(
    "no_record",
    [
        pytest.param(b"{}", id="too short to be read"),
        pytest.param(b"x" * 300, id="long enough to be read"),
    ],
)
def test_a_signed_line_that_is_no_record_leaves_the_sign_up_around_it_to_stand(
    tmp_path: Path, no_record: bytes
) -> None:
    # The file passes its check, which answers for each line by its place. A reading that left the
    # line out would stop there, and no coordinator would see any newcomer.
    sign_up = sign_up_of(MATEO)
    registration, person = record_lines_of(sign_up.file.content)
    signer = Ed25519Signer(sign_up.key.private)
    first = first_line_for(signer, 1, None)
    file = write_record_file(first, [registration, no_record, person], signer)
    with open_own_file(tmp_path) as own:
        keep_waiting(own, sign_up.key, file, FakeClock())

        assert _people(own) == [MATEO]


@pytest.mark.parametrize(
    ("copies", "first"),
    [
        pytest.param([(0, 1), (1, 2)], 0, id="the first file in the list arrived first"),
        pytest.param([(0, 2), (1, 1)], 1, id="the second file in the list arrived first"),
        pytest.param([(0, 1), (1, None)], None, id="one file lacks its second stamp"),
        pytest.param([(0, 1), (1, 1)], None, id="both arrived at one instant"),
        pytest.param([(0, None), (0, 1), (1, 2)], 0, id="a copy without its stamps comes first"),
        pytest.param([(0, 1), (0, 3), (1, 2)], 0, id="a copy with later stamps comes last"),
        pytest.param([(0, None)], 0, id="nobody else claims her"),
    ],
)
def test_of_two_keys_that_claim_one_person_the_file_that_arrived_first_holds_the_sign_up(
    tmp_path: Path, copies: Sequence[_Copy], first: int | None
) -> None:
    claims = _claims()
    with open_own_file(tmp_path) as own:
        assert _claimed(own, claims, copies) == (
            None if first is None else claims[first].key.computer_key
        )


@st.composite
def _one_folder_in_two_orders(draw: st.DrawFn) -> tuple[Sequence[_Copy], Sequence[_Copy]]:
    seconds = st.none() | st.integers(0, 3)
    copies = draw(st.lists(st.tuples(st.integers(0, 2), seconds), min_size=2, max_size=5))
    return copies, draw(st.permutations(copies))


@settings(max_examples=25)
@given(orders=_one_folder_in_two_orders())
def test_the_order_in_which_the_files_are_read_never_changes_the_sign_up(
    tmp_path_factory: pytest.TempPathFactory,
    orders: tuple[Sequence[_Copy], Sequence[_Copy]],
) -> None:
    # Two coordinators' computers can meet the same files in another order, and both must confirm
    # the same key or none (D-694).
    claims = _claims()
    found: list[ComputerKeyId | None] = []
    for copies in orders:
        with open_own_file(tmp_path_factory.mktemp("claims")) as own:
            found.append(_claimed(own, claims, copies))

    assert found[0] == found[1]
