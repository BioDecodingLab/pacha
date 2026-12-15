"""The rules of countersigning a computer key: spare keys, recovery codes and trust (D-954)."""

import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ComputerId, ComputerKeyId, PersonId
from pacha.shared_kernel.record_files import computer_key_of
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of, make_record
from pacha.synchronisation.domain import (
    ComputerKey,
    FoundingRecord,
    SpareKey,
    spare_signature_holds,
)
from pacha.synchronisation.exchange_sources import (
    FolderList,
    FounderKey,
    NoExtraKeys,
    this_computer,
)
from pacha.synchronisation.key_trust import (
    TrustedKeys,
    founder_key,
    refused,
    spare_keys,
    vouched_key,
    waiting_registrations,
)
from pacha.synchronisation.records import (
    COMPUTER_KEY_REGISTRATION,
    COUNTERSIGNATURE,
    FOUNDING_RECORD,
    ComputerKeyRegistrationBody,
    CountersignatureBody,
    RecordMaker,
    read_body,
)
from pacha.synchronisation.subscriber import FoundingHandler
from tests.support.clock import START
from tests.support.countersigning import NewKeyWaits, new_key_waits
from tests.support.founding import SHARED, FoundingWorld, founding_world, waiting_records
from tests.support.key_registrations import (
    keep_arrived_in_file,
    keep_waiting,
    keep_waiting_records,
    new_key_file,
    record_file_of,
)
from tests.support.people import founded_world, keep_arrived, key_of

GRETA: Final = PersonId(uuid.UUID("3a1f0c2e-7b4d-4e8a-9c6f-1d2e3f4a5b6c"))
KURT: Final = PersonId(uuid.UUID("8e4a3f5b-0c6d-4e9f-a1b2-4c5d6e7f8091"))
LAPTOP: Final = ComputerId(uuid.UUID("7d3f2e4a-9b5c-4d8e-8f1a-3b4c5d6e7f80"))
seeds = st.binary(min_size=32, max_size=32)


def _spare(seed: bytes) -> SpareKey:
    return SpareKey(GRETA, Ed25519PrivateKey.from_private_bytes(seed))


def _key_of(seed: bytes) -> ComputerKeyId:
    private = Ed25519PrivateKey.from_private_bytes(seed)
    return computer_key_of(ComputerKey(GRETA, LAPTOP, private).public_key)


@given(spare_seed=seeds, key_seed=seeds, other_seed=seeds)
def test_a_spare_signature_holds_for_its_key_and_spare_alone(
    spare_seed: bytes, key_seed: bytes, other_seed: bytes
) -> None:
    spare = _spare(spare_seed)
    key = _key_of(key_seed)
    signature = spare.countersign(key).spare_signature
    assert signature is not None

    assert spare_signature_holds(spare.public_key, key, signature)
    if other_seed not in (key_seed, spare_seed):
        assert not spare_signature_holds(spare.public_key, _key_of(other_seed), signature)
        assert not spare_signature_holds(_spare(other_seed).public_key, key, signature)


@given(seed=seeds, other=seeds)
def test_a_spare_key_spells_its_own_code_only(seed: bytes, other: bytes) -> None:
    spare = _spare(seed)
    stored = SpareKey.registered(GRETA, spare.public_key)

    assert stored.spells(spare.recovery_code)
    assert stored.spells(spare.recovery_code.lower().replace("-", " "))
    assert stored.spells(_spare(other).recovery_code) is (other == seed)


@pytest.mark.parametrize("typed", ["", "not a recovery code", "AAAA-AAAA", "0" * 52])
def test_a_text_that_is_no_recovery_code_spells_nothing(typed: str) -> None:
    spare = SpareKey.create(GRETA)

    assert not SpareKey.registered(GRETA, spare.public_key).spells(typed)


def test_a_spare_key_without_its_code_cannot_countersign() -> None:
    spare = SpareKey.registered(GRETA, SpareKey.create(GRETA).public_key)

    with pytest.raises(ValueError, match="no private part"):
        spare.countersign(_key_of(b"\x01" * 32))


def test_a_key_takes_exactly_one_of_its_two_parts() -> None:
    private = Ed25519PrivateKey.generate()
    public = ComputerKey(GRETA, LAPTOP, private).public_key

    with pytest.raises(ValueError, match="exactly one"):
        ComputerKey(GRETA, LAPTOP, None)
    with pytest.raises(ValueError, match="exactly one"):
        ComputerKey(GRETA, LAPTOP, private, public_key=public)
    with pytest.raises(ValueError, match="no private part"):
        _ = ComputerKey.registered(GRETA, LAPTOP, public).private


def test_a_coordinators_answers_name_the_key_and_her_own_key() -> None:
    registered = ComputerKey.registered(GRETA, LAPTOP, SpareKey.create(GRETA).public_key)
    signer = _key_of(b"\x02" * 32)

    countersignature = registered.countersign(signer)
    rejection = registered.reject(signer, "another account wrote it")

    assert (countersignature.key, countersignature.signed_by) == (registered.computer_key, signer)
    assert countersignature.spare_signature is None
    assert (rejection.key, rejection.signed_by, rejection.reason) == (
        registered.computer_key,
        signer,
        "another account wrote it",
    )


def test_a_restored_computer_signs_with_its_new_key_alone(tmp_path: Path) -> None:
    with new_key_waits(tmp_path) as state:
        computer = this_computer(state.world.own, state.world.secrets)

        assert computer is not None
        assert computer.key == state.new_key


def test_a_spare_countersignature_vouches_for_her_new_key_on_every_computer(
    tmp_path: Path,
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        record = _spare_countersignature(state.spare, state.new_key, world)
        keep_arrived(world.own, record)

        assert vouched_key(world.own, state.new_key) is not None
        assert state.spare.fingerprint in spare_keys(world.own)


def test_a_spare_countersignature_with_a_broken_signature_vouches_for_nothing(
    tmp_path: Path,
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        record = _spare_countersignature(state.spare, state.new_key, world)
        broken = {**record.body, "spare_signature": "0" * 128}
        keep_arrived(world.own, record.model_copy(update={"body": broken}))

        assert vouched_key(world.own, state.new_key) is None


def test_a_spare_key_vouches_for_no_key_of_another_person(tmp_path: Path) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        record = _spare_countersignature(state.spare, state.new_key, world)
        other = {**record.body, "person": str(uuid.UUID(int=9))}
        keep_arrived(world.own, record.model_copy(update={"body": other}))

        assert vouched_key(world.own, state.new_key) is None


@pytest.mark.parametrize(
    "waits", [False, True], ids=["a file of Kurt's trusted key", "Kurt's waiting file"]
)
def test_a_spare_countersignature_copied_beside_a_members_public_part_vouches_for_nothing(
    tmp_path: Path, *, waits: bool
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        genuine = _spare_countersignature(state.spare, state.new_key, world)
        his_key = (
            ComputerKey.create(KURT, clock=world.clock) if waits else _kurts_trusted_key(state)
        )
        # Her spare key signs only her new key's fingerprint, so Kurt can copy that signature
        # into a record of his own key that carries his public part (D-1004).
        body = read_body(CountersignatureBody, genuine).model_copy(
            update={"public_key": his_key.public_key.hex()}
        )
        maker = RecordMaker(world.clock, his_key.computer_key)
        copied = maker.make(COUNTERSIGNATURE, body, author=state.coordinator)
        if waits:
            keep_waiting_records(world.own, his_key, [copied], world.clock)
        else:
            keep_arrived_in_file(world.own, copied, his_key.computer_key)

        assert vouched_key(world.own, state.new_key) is None

        keep_arrived(world.own, genuine)

        assert vouched_key(world.own, state.new_key) == _registered(state).public_key


@pytest.mark.parametrize(
    "public_part", ["hers", "his"], ids=["the new key's public part", "Kurt's public part"]
)
def test_a_registration_of_a_new_key_in_a_file_that_another_key_signed_does_not_wait(
    tmp_path: Path, public_part: str
) -> None:
    with founded_world(tmp_path) as (world, founder):
        hers, her_file = new_key_file(founder, world.clock)
        his_key = ComputerKey.create(KURT, clock=world.clock)
        signer = key_of(world, founder).computer_key
        # Kurt's file, kept under her new key's name, registers her key as his. Its public part
        # either did not sign the file or lacks her key's fingerprint.
        part = hers.public_key if public_part == "hers" else his_key.public_key
        body = ComputerKeyRegistrationBody(
            person=KURT,
            computer=LAPTOP,
            computer_key=hers.computer_key,
            public_key=part.hex(),
        )
        claim = RecordMaker(world.clock, hers.computer_key).make(
            COMPUTER_KEY_REGISTRATION, body, author=KURT
        )
        keep_waiting(world.own, hers, record_file_of(his_key, [claim]), world.clock)

        assert hers.computer_key not in waiting_registrations(world.own)
        with pytest.raises(UnknownIdentifierError, match="no registration of key"):
            world.service.countersign_key_registration(signer, hers.computer_key)

        keep_waiting(world.own, hers, her_file, world.clock)

        registration = waiting_registrations(world.own)[hers.computer_key]
        assert registration.body.person == founder
        # A coordinator answers the key of the computer that the registration names (UC-10 V6.1).
        assert (registration.key().person, registration.key().computer) == (founder, hers.computer)


def test_a_registration_whose_body_does_not_read_waits_for_no_answer(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        hers = ComputerKey.create(founder, clock=world.clock)
        unreadable = make_record(
            world.clock,
            record_type=COMPUTER_KEY_REGISTRATION,
            version=1,
            author=founder,
            key=hers.computer_key,
            body={"person": str(founder)},
        )
        keep_waiting_records(world.own, hers, [unreadable], world.clock)

        # A body that does not read registers no key, as the arrival check refuses it (D-370).
        assert hers.computer_key not in waiting_registrations(world.own)


def test_no_key_is_the_founders_before_the_founding_record_arrives(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        assert founder_key(world.own) is None


@pytest.mark.parametrize(
    ("named_signer", "file_signer", "author", "counts"),
    [
        pytest.param("kurt", "kurt", "kurt", True, id="his own refusal, as no coordinator"),
        pytest.param("kurt", "kurt", "coordinator", True, id="his key, in the coordinator's name"),
        pytest.param(
            "first", "kurt", "coordinator", True, id="her key named, in a file of his key"
        ),
        pytest.param("first", "first", "kurt", True, id="her key and file, in his name"),
        pytest.param("first", "first", "coordinator", False, id="her key and file, not counted"),
    ],
)
def test_a_refusal_counts_only_from_a_file_of_a_coordinators_own_key(
    tmp_path: Path, named_signer: str, file_signer: str, author: str, *, counts: bool
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        registered = _registered(state)
        keys = {"kurt": _kurts_trusted_key(state).computer_key, "first": state.first_key}
        authors = {"kurt": KURT, "coordinator": state.coordinator}
        forged = registered.reject(keys[named_signer], "no reason").record_of(
            RecordMaker(world.clock, keys[named_signer]), registered, authors[author]
        )
        keep_arrived_in_file(world.own, forged, keys[file_signer], counts=counts)
        keep_arrived(world.own, _spare_countersignature(state.spare, state.new_key, world))

        assert not refused(world.own, state.new_key)
        assert vouched_key(world.own, state.new_key) is not None

        refusal = registered.reject(state.first_key, "another account wrote it")
        maker = RecordMaker(world.clock, state.first_key)
        keep_arrived_in_file(
            world.own, refusal.record_of(maker, registered, state.coordinator), state.first_key
        )

        assert refused(world.own, state.new_key)
        assert vouched_key(world.own, state.new_key) is None


@pytest.mark.parametrize(
    ("named_signer", "file_signer", "author", "counts"),
    [
        pytest.param("kurt", "kurt", "coordinator", True, id="his key, in her name"),
        pytest.param("first", "kurt", "coordinator", True, id="her key named, in his file"),
        pytest.param("first", "first", "kurt", True, id="her key and file, in his name"),
        pytest.param("first", "first", "coordinator", False, id="her key and file, not counted"),
    ],
)
def test_a_countersignature_counts_only_from_a_file_of_its_authors_own_key(
    tmp_path: Path, named_signer: str, file_signer: str, author: str, *, counts: bool
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        keys = {"kurt": _kurts_trusted_key(state).computer_key, "first": state.first_key}
        authors = {"kurt": KURT, "coordinator": state.coordinator}
        registered = _registered(state)
        forged = registered.countersign(keys[named_signer]).record_of(
            RecordMaker(world.clock, keys[named_signer]), registered, authors[author]
        )
        keep_arrived_in_file(world.own, forged, keys[file_signer], counts=counts)

        assert vouched_key(world.own, state.new_key) is None

        countersignature = registered.countersign(state.first_key).record_of(
            RecordMaker(world.clock, state.first_key), registered, state.coordinator
        )
        keep_arrived_in_file(world.own, countersignature, state.first_key)

        assert vouched_key(world.own, state.new_key) == registered.public_key


@pytest.mark.parametrize(
    ("arrival_after_removal", "vouches"),
    [
        pytest.param(dt.timedelta(seconds=-1), True, id="a second before"),
        pytest.param(dt.timedelta(0), False, id="at the removal"),
        pytest.param(dt.timedelta(minutes=5), False, id="after, though written before"),
    ],
)
def test_a_coordinators_countersignature_counts_by_her_role_when_its_file_arrived(
    tmp_path: Path, arrival_after_removal: dt.timedelta, *, vouches: bool
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        registered = _registered(state)
        maker = RecordMaker(world.clock, state.first_key)
        countersignature = registered.countersign(state.first_key).record_of(
            maker, registered, state.coordinator
        )
        removed_at = world.clock.now() + dt.timedelta(minutes=10)
        with world.own.transaction() as connection:
            connection.execute(
                'UPDATE "role_grant" SET "removed_at" = ? WHERE "person" = ?',
                (to_column(removed_at), to_column(state.coordinator)),
            )
        keep_arrived_in_file(
            world.own,
            countersignature,
            state.first_key,
            arrived_at=removed_at + arrival_after_removal,
        )

        assert (vouched_key(world.own, state.new_key) is not None) is vouches


def test_a_countersignature_counts_from_a_file_that_arrived_before_its_signers_own(
    tmp_path: Path,
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        registered = _registered(state)
        second = ComputerKey.create(state.coordinator, clock=world.clock)
        now = world.clock.now()
        # Her second computer's file waited for her first key's countersignature of its key, so
        # its own countersignature of the new key arrived a minute earlier.
        early = registered.countersign(second.computer_key).record_of(
            RecordMaker(world.clock, second.computer_key), registered, state.coordinator
        )
        keep_arrived_in_file(
            world.own,
            early,
            second.computer_key,
            arrived_at=now + dt.timedelta(minutes=1),
        )
        late = second.countersign(state.first_key).record_of(
            RecordMaker(world.clock, state.first_key), second, state.coordinator
        )
        keep_arrived_in_file(
            world.own,
            late,
            state.first_key,
            arrived_at=now + dt.timedelta(minutes=2),
        )

        assert vouched_key(world.own, state.new_key) == registered.public_key


def test_a_spare_countersignature_in_her_new_keys_waiting_file_vouches_for_that_key(
    tmp_path: Path,
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        key = ComputerKey.create(state.coordinator, clock=world.clock)
        maker = RecordMaker(world.clock, key.computer_key)
        registration = key.record_of(maker, act="make_computer_key")
        countersignature = state.spare.countersign(key.computer_key).record_of(
            maker, key, state.coordinator
        )
        keep_waiting_records(world.own, key, [registration, countersignature], world.clock)

        assert vouched_key(world.own, key.computer_key) == key.public_key


def test_a_key_that_countersigns_itself_in_its_waiting_file_stays_untrusted(
    tmp_path: Path,
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        key = ComputerKey.create(KURT, clock=world.clock)
        maker = RecordMaker(world.clock, key.computer_key)
        own_word = key.countersign(key.computer_key).record_of(maker, key, state.coordinator)
        keep_waiting_records(world.own, key, [key.record_of(maker), own_word], world.clock)

        assert vouched_key(world.own, key.computer_key) is None


@pytest.mark.parametrize(
    ("claim", "after_his_registration"),
    [
        pytest.param("registration", dt.timedelta(minutes=-1), id="registration, his first file"),
        pytest.param("registration", dt.timedelta(minutes=1), id="registration, a later file"),
        pytest.param("founding record", dt.timedelta(minutes=-1), id="founding, his first file"),
        pytest.param("founding record", dt.timedelta(minutes=1), id="founding, a later file"),
    ],
)
def test_a_member_who_names_a_coordinator_as_his_keys_holder_vouches_for_nothing(
    tmp_path: Path, claim: str, after_his_registration: dt.timedelta
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        world.clock.advance(dt.timedelta(minutes=10))
        kurt = _kurts_trusted_key(state)
        maker = RecordMaker(world.clock, kurt.computer_key)
        now = world.clock.now()
        # A file of his key names her as its holder, while her countersignature names him.
        claimed = ComputerKey.registered(state.coordinator, kurt.computer, kurt.public_key)
        planted = (
            claimed.record_of(maker)
            if claim == "registration"
            else _founding_of(state, claimed, SpareKey.create(state.coordinator), maker)
        )
        keep_arrived_in_file(
            world.own,
            planted,
            kurt.computer_key,
            arrived_at=now + after_his_registration,
        )
        registered = _registered(state)
        forged_countersignature = registered.countersign(kurt.computer_key).record_of(
            maker, registered, state.coordinator
        )
        forged_refusal = registered.reject(kurt.computer_key, "forged").record_of(
            maker, registered, state.coordinator
        )
        later = now + dt.timedelta(minutes=2)
        keep_arrived_in_file(
            world.own, forged_countersignature, kurt.computer_key, arrived_at=later
        )
        keep_arrived_in_file(world.own, forged_refusal, kurt.computer_key, arrived_at=later)

        assert vouched_key(world.own, state.new_key) is None
        assert not refused(world.own, state.new_key)


@pytest.mark.parametrize(
    ("names_his_key", "arrival"),
    [
        pytest.param(True, dt.timedelta(minutes=1), id="his key, in a later file"),
        pytest.param(False, -dt.timedelta(days=1), id="another key, before the founding"),
    ],
)
def test_a_spare_key_of_a_founding_record_that_his_key_signed_vouches_for_nothing(
    tmp_path: Path, *, names_his_key: bool, arrival: dt.timedelta
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        kurt = _kurts_trusted_key(state)
        maker = RecordMaker(world.clock, kurt.computer_key)
        first_key = kurt if names_his_key else ComputerKey.create(KURT, clock=world.clock)
        claimed = ComputerKey.registered(
            state.coordinator, first_key.computer, first_key.public_key
        )
        planted_spare = SpareKey.create(state.coordinator)
        planted = _founding_of(state, claimed, planted_spare, maker)
        arrived_at = (world.clock.now() if names_his_key else START) + arrival
        keep_arrived_in_file(world.own, planted, kurt.computer_key, arrived_at=arrived_at)
        keep_arrived_in_file(
            world.own,
            _spare_countersignature(planted_spare, state.new_key, world),
            kurt.computer_key,
            arrived_at=arrived_at,
        )

        assert vouched_key(world.own, state.new_key) is None
        assert set(spare_keys(world.own)) == {state.spare.fingerprint}


@pytest.mark.parametrize("her_refusal", [False, True], ids=["no refusal", "her refusal"])
def test_only_the_organisations_founding_record_trusts_a_key_without_a_countersignature(
    tmp_path: Path, *, her_refusal: bool
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        kurt = _kurts_trusted_key(state)
        laptop = ComputerKey.create(KURT, clock=world.clock)
        planted = _founding_of(
            state, laptop, SpareKey.create(KURT), RecordMaker(world.clock, kurt.computer_key)
        )
        later = world.clock.now() + dt.timedelta(minutes=1)
        keep_arrived_in_file(world.own, planted, kurt.computer_key, arrived_at=later)
        keys = TrustedKeys(world.own, NoExtraKeys())
        founder = keys.public_key_of(state.first_key)
        assert founder is not None
        if her_refusal:
            # Her first key never waits, so no command refuses it; a refusal of it still counts
            # for nothing, since trust starts there.
            first = ComputerKey.registered(state.coordinator, LAPTOP, founder)
            maker = RecordMaker(world.clock, state.first_key)
            for refused_key in (laptop, first):
                refusal = refused_key.reject(state.first_key, "another account wrote it")
                record = refusal.record_of(maker, refused_key, state.coordinator)
                keep_arrived_in_file(world.own, record, state.first_key, arrived_at=later)

        assert keys.public_key_of(laptop.computer_key) is None
        assert keys.public_key_of(state.first_key) == founder
        assert computer_key_of(founder) == state.first_key


def test_a_founding_record_that_a_member_planted_leaves_the_coordinators_recovery_code_working(
    tmp_path: Path,
) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        kurt = _kurts_trusted_key(state)
        maker = RecordMaker(world.clock, kurt.computer_key)
        planted = _founding_of(state, _registered(state), SpareKey.create(KURT), maker)
        keep_arrived_in_file(world.own, planted, kurt.computer_key)
        # The subscriber writes the rows of every counted founding record, as on its arrival.
        with world.own.transaction():
            FoundingHandler(world.own).handle_line(
                planted.model_copy(update={"verdict": Verdict.COUNTS}),
                None,
                fingerprint_of(encode_record(planted)),
            )

        world.service.enter_recovery_code(state.coordinator, state.spare.recovery_code)

        sent = world.outbox.records_for(SHARED)
        countersigned = [
            record.body["computer_key"] for record in sent if record.type == COUNTERSIGNATURE
        ]
        assert countersigned == [state.new_key]


def test_her_recovery_code_countersigns_nothing_on_the_computer_that_holds_her_first_key(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        founding = waiting_records(world)[FOUNDING_RECORD]
        keep_arrived_in_file(world.own, founding, founding.key)
        spare = world.secrets.recovery_codes_shown[-1]

        with pytest.raises(UnknownIdentifierError, match="waits for a countersignature"):
            world.service.enter_recovery_code(founder, spare.recovery_code)


def test_her_founding_record_in_the_outbox_trusts_its_first_key_alone(tmp_path: Path) -> None:
    with new_key_waits(tmp_path) as state:
        world = state.world
        first = ComputerKey.create(state.coordinator, clock=world.clock)
        other = ComputerKey.create(KURT, clock=world.clock)
        maker = RecordMaker(world.clock, first.computer_key)
        world.outbox.append(_founding_of(state, first, SpareKey.create(KURT), maker))
        keys = FounderKey(world.outbox, FolderList([SHARED]), NoExtraKeys())

        assert keys.public_key_of(first.computer_key) == first.public_key
        assert keys.public_key_of(other.computer_key) is None


def _registered(state: NewKeyWaits) -> ComputerKey:
    public = state.world.secrets.signer_of(state.new_key).public_key()
    return ComputerKey.registered(state.coordinator, LAPTOP, public)


def _kurts_trusted_key(state: NewKeyWaits) -> ComputerKey:
    """Make a key of Kurt, who is no coordinator, which her first key countersigned.

    His registration counts in a file of his key and her countersignature in a file of hers, as
    on a computer that received both. Her countersignature names him as the key's holder.
    """
    world = state.world
    key = ComputerKey.create(KURT, clock=world.clock)
    registration = key.record_of(RecordMaker(world.clock, key.computer_key))
    keep_arrived_in_file(world.own, registration, key.computer_key)
    countersignature = key.countersign(state.first_key).record_of(
        RecordMaker(world.clock, state.first_key), key, state.coordinator
    )
    keep_arrived_in_file(world.own, countersignature, state.first_key)
    return key


def _founding_of(
    state: NewKeyWaits, claimed: ComputerKey, spare: SpareKey, maker: RecordMaker
) -> Record:
    """Make a founding record of the state's organisation that names a claimed first key."""
    computer = this_computer(state.world.own, state.world.secrets)
    assert computer is not None
    founding = FoundingRecord.create(computer.organisation, claimed, spare, None, None, maker=maker)
    return founding.made_record


def _spare_countersignature(spare: SpareKey, key: ComputerKeyId, world: FoundingWorld) -> Record:
    public = world.secrets.signer_of(key).public_key()
    registered = ComputerKey.registered(spare.person, LAPTOP, public)
    maker = RecordMaker(world.clock, key)
    return spare.countersign(key).record_of(maker, registered, spare.person)
