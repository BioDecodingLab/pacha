"""Abuser tests of the arrival check: each tampered file and each act outside a role is refused.

Each test plays one exception flow of UC-10, E13 to E23, through real record files, the Rust
check and the exchange of two or three computers (QA-4, D-605, D-633). The world runs the
arrival check of acts over a founded organisation: Olga founds it and holds the coordinator
and annotator roles, and Iker signs up as an annotator (the people are invented).
"""

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import RefusedActReason, Role, SynchronisationTrigger
from pacha.shared_kernel.identifiers import OrganisationId, RecordId
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import last_line_of, lines_of
from tests.support.exchange_world import Computer, World, world_in
from tests.support.membership import found, grant, person_of, put, revoke, sign_up

REQUEST = SynchronisationTrigger.REQUEST


@dataclass
class _Organisation:
    world: World
    olga: Computer
    iker: Computer
    reader: Computer
    iker_grant: uuid.UUID


@contextmanager
def _organisation(folder: Path) -> Iterator[_Organisation]:
    """Found an organisation with a coordinator, an annotator and a reader, all exchanged."""
    with world_in(folder) as world:
        world.acts = MembershipCheck()
        olga = world.computer("olga", author=person_of("olga"))
        iker = world.computer("iker", author=person_of("iker"))
        reader = world.computer("reader", author=person_of("reader"))
        found(olga)
        grant(olga, olga.author, Role.COORDINATOR, world.clock.now())
        grant(olga, olga.author, Role.ANNOTATOR, world.clock.now())
        olga.synchronise(REQUEST)
        sign_up(iker)
        iker_grant = grant(olga, iker.author, Role.ANNOTATOR, world.clock.now())
        world.advance()
        iker.synchronise(REQUEST)
        olga.synchronise(REQUEST)
        # A request sends at most once a minute, so each test starts a few minutes later (D-589).
        world.advance()
        yield _Organisation(world, olga, iker, reader, iker_grant.identifier)


def _verdicts(computer: Computer) -> dict[str, tuple[Verdict | None, str | None]]:
    return {
        str(arrival.record.identifier): (arrival.record.verdict, arrival.record.reason)
        for arrival in computer.arrived()
    }


def _refused_acts(computer: Computer) -> dict[str, str]:
    rows = computer.own.connection.execute("SELECT record, reason FROM refused_act").fetchall()
    return {str(record): str(reason) for record, reason in rows}


def _files(world: World) -> dict[str, bytes]:
    return world.store.files


def _files_of(world: World, computer: Computer) -> list[str]:
    prefix = computer.key[:16]
    return sorted(path for path in _files(world) if prefix in path)


def test_an_annotator_who_grants_herself_a_role_sees_the_grant_refused_and_her_answers_count(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        own_grant = grant(org.iker, org.iker.author, Role.COORDINATOR, org.world.clock.now())
        (answer,) = org.iker.append(1)
        org.world.advance()
        org.iker.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # Every computer checks the act against the state at its arrival: an annotator cannot
        # grant roles, and her other records count as usual (UC-10 E23).
        verdicts = _verdicts(org.reader)
        assert verdicts[str(own_grant.identifier)] == (
            Verdict.NOT_COUNTED,
            "its author held no role that allows it when it arrived",
        )
        assert verdicts[str(answer.identifier)] == (Verdict.COUNTS, None)
        assert _refused_acts(org.reader) == {
            str(own_grant.identifier): RefusedActReason.ACT_NOT_ALLOWED.value
        }


def test_a_record_of_a_type_that_no_version_writes_is_kept_as_unreadable(tmp_path: Path) -> None:
    with _organisation(tmp_path) as org:
        odd = put(org.iker, "InventedType", {"value": 1})
        org.world.advance()
        org.iker.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        assert _verdicts(org.reader)[str(odd.identifier)][0] is Verdict.NOT_COUNTED
        assert _refused_acts(org.reader) == {str(odd.identifier): RefusedActReason.UNREADABLE.value}


def test_a_record_in_another_persons_name_signed_with_ones_own_key_counts_for_nothing(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        forged = put(org.iker, "Answer", {"n": 1}, author=org.olga.author)
        org.world.advance()
        org.iker.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # The key that signed the file is Iker's, so a record that names Olga as its author is
        # no act of hers (UC-10 E15).
        assert _verdicts(org.reader)[str(forged.identifier)] == (
            Verdict.NOT_COUNTED,
            "the key that signed it is registered to another person",
        )


def test_a_file_of_a_revoked_key_that_arrives_after_the_revocation_counts_for_nothing(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        before = org.iker.append(1)
        org.iker.synchronise(REQUEST)
        org.world.advance()
        revoke(org.olga, org.iker.key)
        org.olga.synchronise(REQUEST)
        org.world.advance()
        after = org.iker.append(2)
        org.iker.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # The stamps date the file after the revocation, so its records count for nothing and
        # stay listed for the coordinators; what arrived before still counts (UC-10 E18, D-603).
        verdicts = _verdicts(org.reader)
        assert verdicts[str(before[0].identifier)] == (Verdict.COUNTS, None)
        assert {verdicts[str(record.identifier)][0] for record in after} == {Verdict.NOT_COUNTED}
        assert set(_refused_acts(org.reader).values()) == {RefusedActReason.KEY_REVOKED.value}


def test_an_act_dated_before_a_role_removal_by_a_clock_set_back_is_judged_by_its_arrival(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        claimed = org.world.clock.now()
        org.world.advance()
        grant(
            org.olga,
            org.iker.author,
            Role.ANNOTATOR,
            org.world.clock.now(),
            removing=RecordId(org.iker_grant),
        )
        org.olga.synchronise(REQUEST)
        org.world.advance()
        answer = put(org.iker, "Answer", {"n": 1}, time=claimed)
        org.iker.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # The record claims a time before the removal, yet its file's stamps date it after, and
        # the stamps decide (UC-10 E19, IFR-7).
        assert _verdicts(org.reader)[str(answer.identifier)] == (
            Verdict.NOT_COUNTED,
            "its author held no role that allows it when it arrived",
        )


def test_a_file_whose_signature_is_not_its_computers_applies_nothing(tmp_path: Path) -> None:
    with _organisation(tmp_path) as org:
        org.iker.append(2)
        org.iker.synchronise(REQUEST)
        path = _files_of(org.world, org.iker)[-1]
        content = _files(org.world)[path]
        last = json.loads(last_line_of(content).model_dump_json())
        last["signature"] = ("0" if last["signature"][0] != "0" else "1") + last["signature"][1:]
        lines = lines_of(content)
        lines[-1] = json.dumps(last, separators=(",", ":")).encode()
        org.world.store.write_file(path, b"\n".join(lines) + b"\n")

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # A file in Iker's name without his key's signature stays in the store, marked rejected
        # (UC-10 E15, D-267).
        file = org.reader.store.file_at(path)
        assert file is not None
        assert (file.state, file.reason) == (
            FileState.REJECTED,
            "the signature of the file does not check",
        )


def test_a_file_with_a_forged_stamp_counts_as_an_edited_one(tmp_path: Path) -> None:
    with _organisation(tmp_path) as org:
        org.iker.append(1)
        org.iker.synchronise(REQUEST)
        path = _files_of(org.world, org.iker)[-1]
        content = _files(org.world)[path]
        stamps = list(last_line_of(content).stamps)
        forged = json.loads(stamps[0])
        forged["response"] = "00" + forged["response"][2:]
        stamps[0] = json.dumps(forged)
        org.world.store.write_file(path, _with_stamps(content, stamps))

        org.world.advance()
        org.reader.synchronise(REQUEST)

        file = org.reader.store.file_at(path)
        assert file is not None
        assert (file.state, file.reason) == (
            FileState.REJECTED,
            "a stamp of the file does not verify against its notary's certificate",
        )


def test_a_copy_whose_stamps_were_removed_stays_rejected_beside_the_original(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        org.iker.append(1)
        org.iker.synchronise(REQUEST)
        path = _files_of(org.world, org.iker)[-1]
        copy = "shared/records/2030-01-08/copy.jsonl"
        org.world.store.write_file(copy, _with_stamps(_files(org.world)[path], []))

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # The copy would count from a later time without its stamps, so it adds nothing and the
        # original counts from its own stamps (UC-10 E16).
        original, altered = org.reader.store.file_at(path), org.reader.store.file_at(copy)
        assert original is not None
        assert altered is not None
        assert (original.state, altered.state) == (FileState.ACCEPTED, FileState.REJECTED)


def test_a_missing_file_is_named_and_the_rest_of_its_series_applies(tmp_path: Path) -> None:
    with _organisation(tmp_path) as org:
        org.iker.append(1)
        org.iker.synchronise(REQUEST)
        org.world.advance()
        later = org.iker.append(1)
        org.iker.synchronise(REQUEST)
        first, second = _files_of(org.world, org.iker)[-2:]
        del _files(org.world)[first]

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # The reader names the missing file by its key and number and applies the next one
        # (UC-10 E14, D-581).
        held = org.reader.store.file_at(second)
        assert held is not None
        assert held.number is not None
        assert org.reader.store.missing_files() == [(org.iker.key, "shared", held.number - 1)]
        assert _verdicts(org.reader)[str(later[0].identifier)] == (Verdict.COUNTS, None)


def test_a_renamed_file_applies_in_its_place_and_is_listed_for_the_coordinators(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        (answer,) = org.iker.append(1)
        org.iker.synchronise(REQUEST)
        path = _files_of(org.world, org.iker)[-1]
        renamed = "shared/records/2030-01-07/renamed.jsonl"
        _files(org.world)[renamed] = _files(org.world).pop(path)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # The file's key and number come from its signed first line, never from its name
        # (UC-10 E21, D-582).
        assert _verdicts(org.reader)[str(answer.identifier)] == (Verdict.COUNTS, None)
        assert [file.path for file in org.reader.store.misnamed_files()] == [renamed]


def test_a_copy_of_another_folders_file_in_the_shared_folder_applies_nothing(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        coordinators = SharedFolder(folder="coordinators", shared_by="the founder")
        olga = world.computer("olga", plan=FolderList((coordinators,)))
        reader = world.computer("reader")
        olga.append(1)
        olga.synchronise(REQUEST)
        (path,) = list(_files(world))
        moved = path.replace("coordinators/", "shared/", 1)
        _files(world)[moved] = _files(world)[path]

        world.advance()
        reader.synchronise(REQUEST)

        # The first line names the coordinators' folder, so the copy reaches no wider readers
        # (UC-10 E22, D-354).
        file = reader.store.file_at(moved)
        assert file is not None
        assert (file.state, file.reason) == (
            FileState.REJECTED,
            "the file's first line names another folder than the one that holds it",
        )
        assert not reader.arrived()


def test_a_file_of_another_organisation_applies_nothing(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        other = OrganisationId(uuid.UUID("1c2d3e4f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"))
        stranger = world.computer("stranger", organisation=other)
        reader = world.computer("reader")
        stranger.append(1)
        stranger.synchronise(REQUEST)

        world.advance()
        reader.synchronise(REQUEST)

        (path,) = list(_files(world))
        file = reader.store.file_at(path)
        assert file is not None
        assert (file.state, file.reason) == (
            FileState.REJECTED,
            "the file's first line names another organisation",
        )


def test_a_grant_that_arrives_late_changes_the_verdict_of_the_acts_after_it(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        newcomer = org.world.computer("nadia", author=person_of("nadia"))
        sign_up(newcomer)
        newcomer.synchronise(REQUEST)
        grant(org.olga, newcomer.author, Role.ANNOTATOR, org.world.clock.now())
        org.olga.synchronise(REQUEST)
        grant_path = _files_of(org.world, org.olga)[-1]
        held = _files(org.world).pop(grant_path)
        org.world.advance()
        (answer,) = newcomer.append(1)
        newcomer.synchronise(REQUEST)
        org.world.advance()
        org.reader.synchronise(REQUEST)
        refused_first = _verdicts(org.reader)[str(answer.identifier)][0]

        org.world.store.write_file(grant_path, held)
        org.world.advance()
        org.reader.synchronise(REQUEST)

        # The grant's stamps date it before the answer, so once it arrives, the answer counts on
        # this computer as on every other (D-370, D-694).
        assert refused_first is Verdict.NOT_COUNTED
        assert _verdicts(org.reader)[str(answer.identifier)] == (Verdict.COUNTS, None)
        assert str(answer.identifier) not in _refused_acts(org.reader)


def _with_stamps(content: bytes, stamps: list[str]) -> bytes:
    last = json.loads(last_line_of(content).model_dump_json())
    last["stamps"] = stamps
    lines = lines_of(content)
    lines[-1] = json.dumps(last, separators=(",", ":")).encode()
    return b"\n".join(lines) + b"\n"
