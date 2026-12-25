"""A new key's files wait until a coordinator's countersignature arrives, over real files.

Each computer keeps a real SQLite file and exchanges real signed record files through a fake
store, and the Rust check judges every file (D-1046). The new computer's files wait on the others
until the countersignature of a coordinator's key arrives, then apply (UC-10 V6, D-954). Greta
founds the organisation, so the founding record names her as the holder of her key, and her
countersignature names the holder of every other key.
"""

import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import Role, RoleGrantState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ComputerId, ComputerKeyId, PersonId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import Interval
from pacha.synchronisation.act_check import ActCheck, MembershipCheck
from pacha.synchronisation.domain import ComputerKey, FoundingRecord, SpareKey
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.incoming import ActJudgement
from pacha.synchronisation.records import COMPUTER_KEY_REGISTRATION, RecordMaker
from tests.support.bus import PowerCutError
from tests.support.exchange_world import ORGANISATION, Computer, World, world_in
from tests.support.role_grants import GIVEN_AT

GRETA: Final = PersonId(uuid.UUID("3a1f0c2e-7b4d-4e8a-9c6f-1d2e3f4a5b6c"))
NADIA: Final = PersonId(uuid.UUID("5c2e1d3f-8a4b-4c7d-9e0f-2a3b4c5d6e7f"))
KURT: Final = PersonId(uuid.UUID("8e4a3f5b-0c6d-4e9f-a1b2-4c5d6e7f8091"))
LAPTOP: Final = ComputerId(uuid.UUID("7d3f2e4a-9b5c-4d8e-8f1a-3b4c5d6e7f80"))


def _founder(world: World) -> tuple[Computer, SpareKey]:
    """Add Greta's computer, whose first file carries the organisation's founding record.

    Trust starts from the founder's first key, and the founding record names its holder (D-954).
    """
    greta = world.computer("greta", countersigned=True)
    spare = SpareKey.create(GRETA)
    key = ComputerKey.registered(GRETA, ComputerId(uuid.uuid4()), greta.signer.public_key())
    maker = RecordMaker(world.clock, greta.key)
    founding = FoundingRecord.create(ORGANISATION, key, spare, None, None, maker=maker)
    greta.outbox.append(founding.made_record)
    greta.synchronise()
    world.advance()
    return greta, spare


def _member(
    world: World, greta: Computer, person: PersonId, *, claimed_by: PersonId | None = None
) -> Computer:
    """Add Kurt's computer, which registers its key and which Greta's computer countersigned.

    Every computer trusts the key from the test's registry, and Greta's countersignature names
    its holder (D-954). A claimed holder puts a registration that names that person before Kurt's
    own in the same first file, which a coordinator's computer never shows.
    """
    computer = world.computer("kurt", countersigned=True)
    public = computer.signer.public_key()
    maker = RecordMaker(world.clock, computer.key)
    if claimed_by is not None:
        claim = ComputerKey.registered(claimed_by, ComputerId(uuid.uuid4()), public)
        computer.outbox.append(claim.record_of(maker))
        world.advance()
    registered = ComputerKey.registered(person, ComputerId(uuid.uuid4()), public)
    computer.outbox.append(registered.record_of(maker))
    computer.synchronise()
    world.advance()
    _countersign(greta, registered)
    greta.synchronise()
    world.advance()
    return computer


def _coordinator(computer: Computer, person: PersonId) -> None:
    # A coordinator's countersignature counts only while its author holds the role (D-954).
    with computer.own.transaction() as connection:
        connection.execute(
            'INSERT INTO "role_grant" ("id", "role", "validity", "removed_at",'
            ' "escalation_days", "review_batch_days", "state", "person")'
            " VALUES (?, ?, ?, NULL, NULL, NULL, ?, ?)",
            (
                str(uuid.uuid4()),
                to_column(Role.COORDINATOR),
                to_column(Interval(GIVEN_AT, None)),
                to_column(RoleGrantState.GRANTED),
                to_column(person),
            ),
        )


def _new_laptop(world: World) -> tuple[Computer, ComputerKey]:
    """Add Nadia's second laptop, whose key no computer trusts, with its registration waiting."""
    laptop = world.computer("nadia-laptop", register=False)
    registered = ComputerKey.registered(NADIA, LAPTOP, laptop.signer.public_key())
    maker = RecordMaker(world.clock, laptop.key)
    laptop.outbox.append(registered.record_of(maker, act="make_computer_key"))
    return laptop, registered


def _countersign(greta: Computer, registered: ComputerKey) -> None:
    countersignature = registered.countersign(greta.key)
    maker = RecordMaker(greta.clock, greta.key)
    greta.outbox.append(countersignature.record_of(maker, registered, GRETA))


def _signer(kurt: Computer, greta: Computer, named: str) -> ComputerKeyId:
    return kurt.key if named == "kurt" else greta.key


def test_the_files_of_a_new_key_apply_once_a_coordinators_countersignature_arrives(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        greta, _ = _founder(world)
        iker = world.computer("iker", countersigned=True)
        _coordinator(iker, GRETA)
        laptop, registered = _new_laptop(world)
        answers = laptop.append(14)
        laptop.synchronise()
        world.advance()
        iker.synchronise()
        greta.synchronise()
        waiting_before = [file.path for file in iker.store.files_in(FileState.WAITING_FOR_KEY)]
        _countersign(greta, registered)
        world.advance()
        greta.synchronise()
        world.advance()
        iker.synchronise()

        arrived = {arrival.record.identifier for arrival in iker.arrived()}
        assert len(waiting_before) == 1
        assert {answer.identifier for answer in answers} <= arrived
        assert iker.store.files_in(FileState.WAITING_FOR_KEY) == []


def test_a_countersignature_of_someone_who_is_no_coordinator_leaves_the_files_waiting(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        greta, _ = _founder(world)
        iker = world.computer("iker", countersigned=True)
        laptop, registered = _new_laptop(world)
        laptop.append(3)
        laptop.synchronise()
        _countersign(greta, registered)
        greta.synchronise()
        world.advance()
        iker.synchronise()

        assert len(iker.store.files_in(FileState.WAITING_FOR_KEY)) == 1
        assert not any(arrival.record.type == "Answer" for arrival in iker.arrived())


def test_a_refusal_keeps_the_key_untrusted_even_after_a_countersignature(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        greta, _ = _founder(world)
        iker = world.computer("iker", countersigned=True)
        _coordinator(iker, GRETA)
        laptop, registered = _new_laptop(world)
        laptop.append(2)
        laptop.synchronise()
        refusal = registered.reject(greta.key, "another account wrote the registration")
        greta.outbox.append(
            refusal.record_of(RecordMaker(greta.clock, greta.key), registered, GRETA)
        )
        _countersign(greta, registered)
        greta.synchronise()
        world.advance()
        iker.synchronise()

        assert len(iker.store.files_in(FileState.WAITING_FOR_KEY)) == 1


@pytest.mark.parametrize("claimed_by", [None, GRETA], ids=["his own file", "a claim of hers"])
@pytest.mark.parametrize("named", ["kurt", "greta"], ids=["his own key", "her key"])
def test_a_countersignature_forged_in_a_coordinators_name_leaves_the_files_waiting(
    tmp_path: Path, named: str, claimed_by: PersonId | None
) -> None:
    with world_in(tmp_path) as world:
        greta, _ = _founder(world)
        kurt = _member(world, greta, KURT, claimed_by=claimed_by)
        iker = world.computer("iker", countersigned=True)
        _coordinator(iker, GRETA)
        laptop, registered = _new_laptop(world)
        laptop.append(5)
        laptop.synchronise()
        # Kurt's computer is trusted, but he is no coordinator: his file names Greta as author,
        # and her key or his own as the signer.
        signer = _signer(kurt, greta, named)
        forged = registered.countersign(signer).record_of(
            RecordMaker(world.clock, signer), registered, GRETA
        )
        kurt.outbox.append(forged)
        kurt.synchronise()
        world.advance()
        iker.synchronise()

        assert len(iker.store.files_in(FileState.WAITING_FOR_KEY)) == 1
        assert not any(arrival.record.type == "Answer" for arrival in iker.arrived())


@pytest.mark.parametrize("claimed_by", [None, GRETA], ids=["his own file", "a claim of hers"])
def test_a_refusal_forged_in_a_coordinators_name_blocks_no_key(
    tmp_path: Path, claimed_by: PersonId | None
) -> None:
    with world_in(tmp_path) as world:
        greta, _ = _founder(world)
        kurt = _member(world, greta, KURT, claimed_by=claimed_by)
        iker = world.computer("iker", countersigned=True)
        _coordinator(iker, GRETA)
        laptop, registered = _new_laptop(world)
        answers = laptop.append(5)
        laptop.synchronise()
        forged = registered.reject(kurt.key, "another account wrote the registration")
        kurt.outbox.append(forged.record_of(RecordMaker(world.clock, kurt.key), registered, GRETA))
        kurt.synchronise()
        world.advance()
        _countersign(greta, registered)
        greta.synchronise()
        world.advance()
        iker.synchronise()

        arrived = {arrival.record.identifier for arrival in iker.arrived()}
        assert {answer.identifier for answer in answers} <= arrived
        assert iker.store.files_in(FileState.WAITING_FOR_KEY) == []


@pytest.mark.parametrize("her_refusal", [False, True], ids=["no refusal", "her refusal"])
def test_a_founding_record_in_a_file_of_a_members_key_frees_no_files(
    tmp_path: Path, *, her_refusal: bool
) -> None:
    with world_in(tmp_path) as world:
        greta, _ = _founder(world)
        kurt = _member(world, greta, KURT)
        iker = world.computer("iker", countersigned=True)
        _coordinator(iker, GRETA)
        laptop, registered = _new_laptop(world)
        # Kurt's computer is trusted, but he is no coordinator: his file carries a later founding
        # record whose first key is Nadia's new laptop, which no coordinator countersigned.
        maker = RecordMaker(world.clock, kurt.key)
        planted = FoundingRecord.create(
            ORGANISATION, registered, SpareKey.create(NADIA), None, None, maker=maker
        ).made_record
        kurt.outbox.append(planted)
        kurt.synchronise()
        world.advance()
        if her_refusal:
            refusal = registered.reject(greta.key, "another account wrote the registration")
            greta.outbox.append(
                refusal.record_of(RecordMaker(greta.clock, greta.key), registered, GRETA)
            )
            greta.synchronise()
            world.advance()
        answers = laptop.append(5)
        laptop.synchronise()
        world.advance()
        iker.synchronise()

        verdicts = {arrival.record.identifier: arrival.record.verdict for arrival in iker.arrived()}
        assert verdicts[planted.identifier] is Verdict.COUNTS
        assert not {answer.identifier for answer in answers} & set(verdicts)
        assert len(iker.store.files_in(FileState.WAITING_FOR_KEY)) == 1


def test_her_spare_keys_countersignature_frees_her_new_keys_files_in_one_exchange(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        _, spare = _founder(world)
        iker = world.computer("iker", countersigned=True)
        # Her first computer is gone, so her new laptop's first file carries its registration and
        # the countersignature that her spare key signed through her recovery code (UC-10 E30).
        laptop = world.computer("greta-laptop", register=False)
        registered = ComputerKey.registered(GRETA, LAPTOP, laptop.signer.public_key())
        maker = RecordMaker(world.clock, laptop.key)
        laptop.outbox.append(registered.record_of(maker, act="make_computer_key"))
        laptop.outbox.append(spare.countersign(laptop.key).record_of(maker, registered, GRETA))
        answers = laptop.append(4)
        laptop.synchronise()
        world.advance()
        iker.synchronise()

        arrived = {arrival.record.identifier for arrival in iker.arrived()}
        assert {answer.identifier for answer in answers} <= arrived
        assert iker.store.files_in(FileState.WAITING_FOR_KEY) == []


def _exchange_whole(reader: Computer) -> None:
    reader.synchronise()


def _start_after_a_cut(reader: Computer) -> None:
    """Cut the power before the last judgement of an exchange, then judge as PACHA's start does.

    The first judgement counts the countersignature, which frees the file of the new key, so the
    cut leaves the records of that file without a verdict (D-577).
    """
    judge_acts, judgements = reader.store.judge_acts, iter([True, False])

    def judge_until_the_cut(acts: ActCheck, holders: Mapping[ComputerKeyId, PersonId]) -> int:
        if not next(judgements):
            message = "the power went out before the last judgement"
            raise PowerCutError(message)
        return judge_acts(acts, holders)

    with pytest.MonkeyPatch.context() as cut:
        cut.setattr(reader.store, "judge_acts", judge_until_the_cut)
        with pytest.raises(PowerCutError):
            reader.synchronise()
    ActJudgement.of_membership(reader.own).judge()


@pytest.mark.parametrize("judge", [_exchange_whole, _start_after_a_cut])
def test_the_person_whom_the_countersignature_names_holds_the_key_though_its_file_claims_another(
    tmp_path: Path, judge: Callable[[Computer], None]
) -> None:
    with world_in(tmp_path) as world:
        world.acts = MembershipCheck()
        greta, _ = _founder(world)
        laptop = world.computer("nadia-laptop", register=False)
        maker = RecordMaker(world.clock, laptop.key)
        public = laptop.signer.public_key()
        # The laptop's first file registers its key under Kurt before Nadia's own registration.
        claim = ComputerKey.registered(KURT, ComputerId(uuid.uuid4()), public).record_of(maker)
        laptop.outbox.append(claim)
        world.advance()
        registered = ComputerKey.registered(NADIA, LAPTOP, public)
        own = registered.record_of(maker, act="make_computer_key")
        laptop.outbox.append(own)
        laptop.synchronise()
        world.advance()
        _countersign(greta, registered)
        greta.synchronise()
        world.advance()
        reader = world.computer("reader", countersigned=True)
        _coordinator(reader, GRETA)

        judge(reader)

        # Greta's countersignature makes the key trusted and names Nadia, so the claim in the
        # key's own first file is no act of Kurt's, wherever it stands (D-954, UC-10 E15).
        verdicts = {
            arrival.record.identifier: (arrival.record.verdict, arrival.record.reason)
            for arrival in reader.arrived()
            if arrival.record.type == COMPUTER_KEY_REGISTRATION
        }
        assert verdicts == {
            claim.identifier: (
                Verdict.NOT_COUNTED,
                "the key that signed it is registered to another person",
            ),
            own.identifier: (Verdict.COUNTS, None),
        }


def test_a_key_that_a_freed_file_countersigns_frees_its_own_files_in_the_same_exchange(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        greta, _ = _founder(world)
        second = world.computer("greta-laptop", register=False)
        second_key = ComputerKey.registered(
            GRETA, ComputerId(uuid.uuid4()), second.signer.public_key()
        )
        laptop, registered = _new_laptop(world)
        answers = laptop.append(3)
        laptop.synchronise()
        # Greta's second computer, which no computer trusts yet, vouches for Nadia's laptop.
        maker = RecordMaker(world.clock, second.key)
        second.outbox.append(second_key.record_of(maker, act="make_computer_key"))
        countersignature = registered.countersign(second.key)
        second.outbox.append(countersignature.record_of(maker, registered, GRETA))
        second.synchronise()
        world.advance()
        _countersign(greta, second_key)
        greta.synchronise()
        world.advance()
        iker = world.computer("iker", countersigned=True)
        _coordinator(iker, GRETA)

        iker.synchronise()

        # The first countersignature frees the second computer's file, whose countersignature
        # then frees the laptop's, all within one exchange (UC-10 V6.2, D-954).
        arrived = {arrival.record.identifier for arrival in iker.arrived()}
        assert {answer.identifier for answer in answers} <= arrived
        assert iker.store.files_in(FileState.WAITING_FOR_KEY) == []
