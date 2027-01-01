"""Abuser tests of the arrival check: each tampered file and each act outside a role is refused.

Each test plays one exception flow of UC-10, E13 to E23, through real record files, the Rust
check and the exchange of two or three computers (QA-4, D-605, D-633). The world runs the
arrival check of acts over a founded organisation: Olga founds it and holds the coordinator
and annotator roles, and Iker signs up as an annotator (the people are invented).
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest
from pydantic import JsonValue

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.desktop_shell.tables import open_own_file as open_shell_file
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import (
    NoticeKind,
    RefusedActReason,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId
from pacha.shared_kernel.records import Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import OwnerFile, RefusedActView
from pacha.synchronisation import records
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.answer_copies import ANSWER_COPY, AnswerCopyBody
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import last_line_of, lines_of
from pacha.synchronisation.stamps import encode_stamp
from pacha.synchronisation.written_types import WRITTEN_AS
from tests.support.exchange_world import Computer, World, world_in
from tests.support.membership import found, grant, person_of, put, revoke, sign_up
from tests.support.notice_audience import FakeAudience
from tests.support.store_room import KeptNotices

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
    # A copy that reused an identifier shares it with the counted record, so it stays out.
    return {
        str(arrival.record.identifier): (arrival.record.verdict, arrival.record.reason)
        for arrival in computer.arrived()
        if arrival.reused is None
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


def _shell_on(world: World, computer: Computer, coordinators: set[PersonId]) -> OwnFile:
    """Subscribe the shell of a computer to its bus, with the coordinators that its views name."""
    folder = computer.folder / "shell"
    folder.mkdir()
    own = world.stack.enter_context(open_shell_file(folder))
    audience = FakeAudience(coordinator_set=frozenset(coordinators))
    kept = RefusedActView(OwnerFile.of(computer.folder, Module.SYNCHRONISATION))
    computer.bus.subscribe(DesktopShellSubscriber(own, audience, kept=kept).subscriber)
    return own


def _notices(own: OwnFile) -> list[tuple[str, str, str | None, str]]:
    rows = own.connection.execute("SELECT person, kind, text, record FROM notice").fetchall()
    return sorted(
        (str(person), str(kind), text, str(record)) for person, kind, text, record in rows
    )


def test_an_annotators_grant_of_a_role_to_herself_reaches_her_notices_as_not_counted(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        shell = _shell_on(org.world, org.iker, {org.olga.author})
        own_grant = grant(org.iker, org.iker.author, Role.COORDINATOR, org.world.clock.now())
        org.iker.synchronise(REQUEST)
        org.world.advance()
        org.iker.synchronise(REQUEST)

        notices = _notices(shell)

    # The shell lists no type of Synchronisation's for its reactions, yet the author learns
    # that her act did not count, with its reason (UC-10 E23.1, D-370).
    assert notices == [
        (
            str(org.iker.author),
            NoticeKind.RECORD_NOT_COUNTED.value,
            "its author held no role that allows it when it arrived",
            str(own_grant.identifier),
        )
    ]


def _join_with_role(org: _Organisation, name: str, role: Role) -> tuple[Computer, RecordId]:
    """Add a member of one role to the organisation, and give her computer and her grant."""
    computer = org.world.computer(name, author=person_of(name))
    sign_up(computer)
    given = grant(org.olga, computer.author, role, org.world.clock.now())
    _exchange_all(org, computer, org.olga, computer)
    return computer, given.identifier


def _exchange_all(org: _Organisation, *computers: Computer) -> None:
    for computer in computers:
        org.world.advance()
        computer.synchronise(REQUEST)


def _kept_groups(
    notices: list[tuple[str, str, str | None, str]],
) -> list[tuple[str, dict[str, object]]]:
    return [
        (person, json.loads(text or "{}"))
        for person, kind, text, _ in notices
        if kind == NoticeKind.RECORDS_KEPT_NOT_COUNTED
    ]


def test_reviews_that_arrive_after_an_experts_role_was_removed_wait_for_a_coordinator_to_count(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        shell = _shell_on(org.world, org.olga, {org.olga.author})
        lena, given = _join_with_role(org, "lena", Role.EXPERT)
        grant(org.olga, lena.author, Role.EXPERT, org.world.clock.now(), removing=given)
        _exchange_all(org, org.olga)
        own_grant = grant(lena, lena.author, Role.COORDINATOR, org.world.clock.now()).identifier
        # An identifier starts with its record's time, so the grant is handled before the reviews.
        org.world.advance(1)
        reviews = [put(lena, "Answer", {"n": n}).identifier for n in range(3)]

        _exchange_all(org, lena, org.olga)
        notices = _notices(shell)
        listed = org.olga.service.list_refused_acts(org.olga.author)
        report = org.olga.service.get_exchange_report(org.olga.author)
        # The last exchange receives nothing new, so no notice may join the ones above.
        _exchange_all(org, org.olga)
        again = _notices(shell)

    # UC-10 E9: the author hears of each act, and the coordinators of the three reviews at once.
    # The grant to herself came in the same file, and no coordinator may ever count it (E23.1).
    told = {record for person, kind, _, record in notices if kind == NoticeKind.RECORD_NOT_COUNTED}
    assert told == {str(act) for act in [*reviews, own_grant]}
    cause = "its author's role that allows it had ended when it arrived"
    group = {"author": str(lena.author), "acts": 3, "cause": cause}
    assert _kept_groups(notices) == [(str(org.olga.author), group)]
    # The grant came first in the file, and the notice still names a review.
    named = {
        record for _, kind, _, record in notices if kind == NoticeKind.RECORDS_KEPT_NOT_COUNTED
    }
    assert named <= {str(review) for review in reviews}
    assert [act.record for act in listed] == [own_grant]
    assert report.records_not_counted == 4
    assert again == notices


def test_the_acts_of_each_author_and_each_stamp_give_a_notice_of_their_own(tmp_path: Path) -> None:
    with _organisation(tmp_path) as org:
        shell = _shell_on(org.world, org.olga, {org.olga.author})
        lena, given = _join_with_role(org, "lena", Role.EXPERT)
        now = org.world.clock.now()
        grant(org.olga, lena.author, Role.EXPERT, now, removing=given)
        grant(org.olga, org.iker.author, Role.ANNOTATOR, now, removing=RecordId(org.iker_grant))
        _exchange_all(org, org.olga)
        late = [put(computer, "Answer", {"n": 1}) for computer in (lena, org.iker, org.iker)]
        org.world.advance()
        for computer in (lena, org.iker):
            computer.synchronise(REQUEST)
        _exchange_all(org, org.olga)

        stamps = {_arrived_at(org.olga, answer.identifier) for answer in late}
        put(lena, "Answer", {"n": 2})
        _exchange_all(org, lena, org.olga)
        groups = _kept_groups(_notices(shell))

    # Lena's first answer and Iker's two share a stamp, and her second answer came later.
    assert len(stamps) == 1
    assert sorted((str(group["author"]), group["acts"]) for _, group in groups) == sorted(
        [(str(lena.author), 1), (str(lena.author), 1), (str(org.iker.author), 2)]
    )


def test_a_reused_identifier_reaches_the_coordinators_notices_and_the_first_copy_counts(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        shell = _shell_on(org.world, org.olga, {org.olga.author})
        (answer,) = org.iker.append(1)
        org.iker.synchronise(REQUEST)
        counted_in = _files_of(org.world, org.iker)[-1]
        org.world.advance()
        # Another computer sends a record under the same identifier with other content.
        reuse = org.reader.record("Answer", n=99).model_copy(
            update={"identifier": answer.identifier}
        )
        org.reader.outbox.append(reuse)
        org.reader.synchronise(REQUEST)
        kept_in = _files_of(org.world, org.reader)[-1]
        org.world.advance()

        org.olga.synchronise(REQUEST)

        notices = _notices(shell)
        verdicts = _verdicts(org.olga)
        refused = _refused_acts(org.olga)

    # The copy with the earliest stamp counts, and the other tells the coordinators without a
    # row among the acts they may count (UC-10 E17.2, D-583).
    assert verdicts[str(answer.identifier)] == (Verdict.COUNTS, None)
    assert str(answer.identifier) not in refused
    named = {"identifier": str(answer.identifier), "counted_in": counted_in, "kept_in": kept_in}
    text = json.dumps(named)
    assert notices == [
        (
            str(org.olga.author),
            NoticeKind.REUSED_IDENTIFIER.value,
            text,
            str(answer.identifier),
        )
    ]


def test_a_reused_identifier_that_arrives_alone_reaches_the_coordinators_notices(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        shell = _shell_on(org.world, org.olga, {org.olga.author})
        (answer,) = org.iker.append(1)
        org.iker.synchronise(REQUEST)
        org.world.advance()
        org.olga.synchronise(REQUEST)
        reuse = org.reader.record("Answer", n=99).model_copy(
            update={"identifier": answer.identifier}
        )
        org.reader.outbox.append(reuse)
        org.world.advance()
        org.reader.synchronise(REQUEST)
        org.world.advance()

        # This exchange keeps the copy and adds no record, since the counted one arrived before.
        org.olga.synchronise(REQUEST)

        kinds = [kind for _person, kind, _text, _record in _notices(shell)]

    # The copy still joins the arrival order, so the shell hears of it (UC-10 E17.2, D-583).
    assert kinds == [NoticeKind.REUSED_IDENTIFIER.value]


def test_a_record_of_a_type_that_no_version_writes_is_kept_as_unreadable(tmp_path: Path) -> None:
    with _organisation(tmp_path) as org:
        odd = put(org.iker, "InventedType", {"value": 1})
        org.world.advance()
        org.iker.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        assert _verdicts(org.reader)[str(odd.identifier)][0] is Verdict.NOT_COUNTED
        assert _refused_acts(org.reader) == {str(odd.identifier): RefusedActReason.UNREADABLE.value}


@pytest.mark.parametrize("names_her_key", [False, True], ids=["own key", "her key"])
def test_a_record_in_another_persons_name_signed_with_ones_own_key_counts_for_nothing(
    tmp_path: Path, *, names_her_key: bool
) -> None:
    with _organisation(tmp_path) as org:
        envelope = {"author": org.olga.author} | ({"key": org.olga.key} if names_her_key else {})
        forged = put(org.iker, "Answer", {"n": 1}, **envelope)
        org.world.advance()
        org.iker.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # The key that signed the file is Iker's, so a record that names Olga as its author is
        # no act of hers, even when its envelope names her key too (UC-10 E15). The coordinators
        # find it among the acts that nobody can count (CE-7).
        assert _verdicts(org.reader)[str(forged.identifier)] == (
            Verdict.NOT_COUNTED,
            "the key that signed it is registered to another person",
        )
        listed = org.reader.service.list_refused_acts(org.olga.author)
        assert [act.record for act in listed] == [forged.identifier]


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


def test_a_grant_in_a_coordinators_name_from_a_revoked_key_counts_for_nothing(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        revoke(org.olga, org.iker.key)
        org.olga.synchronise(REQUEST)
        org.world.advance()
        body: dict[str, JsonValue] = {
            "person": str(org.iker.author),
            "role": Role.COORDINATOR.value,
            "valid_from": org.world.clock.now().isoformat(),
            "valid_to": None,
        }
        forged = put(org.iker, records.ROLE_GRANT, body, author=org.olga.author, key=org.olga.key)
        org.iker.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # Iker's revoked key signed the file, whatever author and key its envelope names, so
        # the grant gives him no role (UC-10 E15, E18, E23).
        assert _verdicts(org.reader)[str(forged.identifier)] == (
            Verdict.NOT_COUNTED,
            "the key that signed it was revoked before it arrived",
        )
        assert _refused_acts(org.reader) == {
            str(forged.identifier): RefusedActReason.KEY_REVOKED.value
        }


def test_every_type_that_a_module_writes_under_its_own_name_counts_from_a_member_with_its_role(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        for role in (Role.EXPERT, Role.SPECIALIST, Role.ML_PRACTITIONER):
            grant(org.olga, org.olga.author, role, org.world.clock.now())
        org.olga.synchronise(REQUEST)
        org.world.advance()
        made = {
            # A report on media that do not fit counts only from the person whom it names.
            kind: put(
                org.olga, kind, {"id": str(uuid.uuid4()), "person": str(org.olga.author)}
            ).identifier
            # An answer copy counts only with a body that reads, so its own test writes one.
            for kind in sorted(WRITTEN_AS.keys() - {ANSWER_COPY})
        }
        org.olga.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # Each type stands for the contract types whose operations write it, such as a removed
        # model for «Model removal», so the production check counts it (D-370, UC-10 E23).
        verdicts = _verdicts(org.reader)
        counted = dict.fromkeys(made, (Verdict.COUNTS, None))
        assert {kind: verdicts[str(record)] for kind, record in made.items()} == counted


def test_a_copy_stamped_later_and_read_first_gives_way_to_its_original_on_every_computer(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        (answer,) = org.iker.append(1)
        org.iker.synchronise(REQUEST)
        original = _files_of(org.world, org.iker)[-1]
        org.world.advance()
        org.reader.synchronise(REQUEST)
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
        # A notary stamps any fingerprint on request, so someone may upload a copy whose genuine
        # stamps come after the end of Iker's role, under a path that sorts first.
        copy = "shared/records/2000-01-01/000000-copy-0001.jsonl"
        org.world.store.write_file(
            copy, _stamped_at(_files(org.world)[original], org.world.clock.now())
        )
        newcomer = org.world.computer("newcomer")

        org.world.advance()
        newcomer.synchronise(REQUEST)
        org.reader.synchronise(REQUEST)

        # The copy with the earliest stamp counts on every computer, whichever it read first, so
        # the answer counts from its original arrival (UC-10 E17.1, D-601).
        for computer in (org.reader, newcomer):
            kept, later = computer.store.file_at(original), computer.store.file_at(copy)
            assert kept is not None
            assert later is not None
            assert (kept.state, later.state) == (FileState.ACCEPTED, FileState.REJECTED)
            assert later.reason == (
                "the file is a copy of an applied file whose stamps were removed or changed"
            )
            assert _verdicts(computer)[str(answer.identifier)] == (Verdict.COUNTS, None)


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
            "its author's role that allows it had ended when it arrived",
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


def test_a_members_registration_of_another_persons_key_hands_him_nothing(tmp_path: Path) -> None:
    with _organisation(tmp_path) as org:
        nadia = org.world.computer("nadia", author=person_of("nadia"))
        sign_up(nadia)
        org.world.silence_notaries()
        nadia.synchronise(REQUEST)
        org.world.silence_notaries(silent=False)
        org.world.advance()
        # Iker copies her key from the store into a registration under his own person, which
        # his own key signs and the notaries stamp before her sign-up's file.
        claim = put(
            org.iker,
            records.COMPUTER_KEY_REGISTRATION,
            {
                "person": str(org.iker.author),
                "computer": str(uuid.UUID(int=7)),
                "computer_key": nadia.key,
                "public_key": nadia.signer.public_key().hex(),
            },
        )
        org.iker.synchronise(REQUEST)
        org.world.advance()
        nadia.synchronise(REQUEST)
        org.world.advance()
        nadia.synchronise(REQUEST)
        grant(org.olga, nadia.author, Role.ANNOTATOR, org.world.clock.now())
        org.olga.synchronise(REQUEST)
        org.world.advance()
        (answer,) = nadia.append(1)
        nadia.synchronise(REQUEST)

        org.world.advance()
        org.reader.synchronise(REQUEST)

        # Only a file that her key signed says whose key it is, so the claim arrives first and
        # still hands Iker nothing: her sign-up, her registration and her answer count (UC-10
        # E15, D-954).
        verdicts = _verdicts(org.reader)
        hers = [
            arrival.record.identifier
            for arrival in org.reader.arrived()
            if arrival.record.author == nadia.author
        ]
        assert _arrived_at(org.reader, claim.identifier) < _arrived_at(org.reader, hers[0])
        assert len(hers) == 3
        assert {verdicts[str(identifier)] for identifier in hers} == {(Verdict.COUNTS, None)}
        assert verdicts[str(answer.identifier)] == (Verdict.COUNTS, None)


def test_a_claim_on_her_key_counted_a_turn_before_her_files_hands_him_nothing_on_any_computer(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        nadia = org.world.computer("nadia", author=person_of("nadia"))
        sign_up(nadia)
        # Iker's own key signs a registration of her key under his person, and its envelope
        # names her key, so only the key that signed its file tells the claim from her own.
        claim = put(
            org.iker,
            records.COMPUTER_KEY_REGISTRATION,
            {
                "person": str(org.iker.author),
                "computer": str(uuid.UUID(int=7)),
                "computer_key": nadia.key,
                "public_key": nadia.signer.public_key().hex(),
            },
            key=nadia.key,
        )
        org.iker.synchronise(REQUEST)
        org.world.advance()
        # The reader counts the claim before her sign-up goes up, so its next turn reads the
        # claim among the earlier records that build the membership.
        org.reader.synchronise(REQUEST)
        assert _verdicts(org.reader)[str(claim.identifier)] == (Verdict.COUNTS, None)
        nadia.synchronise(REQUEST)
        org.world.advance()
        newcomer = org.world.computer("newcomer")

        org.reader.synchronise(REQUEST)
        newcomer.synchronise(REQUEST)

        # The earlier records take a key's holder from the key that signed each record's file,
        # as the records of the pass do. The reader therefore counts her sign-up as a newcomer
        # that reads every file in one pass does (UC-10 E15, D-694, D-954).
        for computer in (org.reader, newcomer):
            verdicts = _verdicts(computer)
            hers = [
                arrival.record.identifier
                for arrival in computer.arrived()
                if arrival.record.author == nadia.author
            ]
            assert len(hers) == 2
            assert _arrived_at(computer, claim.identifier) < _arrived_at(computer, hers[0])
            assert {verdicts[str(identifier)] for identifier in hers} == {(Verdict.COUNTS, None)}


@pytest.mark.parametrize(
    "place",
    ["before the file", "between the file and its author's next file"],
)
def test_stamps_that_another_members_file_carries_for_a_file_date_it_on_no_computer(
    tmp_path: Path, place: str
) -> None:
    with _organisation(tmp_path) as org:
        pedro = org.world.computer("pedro", author=person_of("pedro"))
        sign_up(pedro)
        pedro.synchronise(REQUEST)
        org.world.advance()
        (answer,) = org.iker.append(1)
        org.world.silence_notaries()
        org.iker.synchronise(REQUEST)
        (stampless,) = _files_of(org.world, org.iker)[-1:]
        org.world.silence_notaries(silent=False)
        org.world.advance()
        org.iker.synchronise(REQUEST)
        org.world.advance()
        org.iker.synchronise(REQUEST)
        org.world.advance()
        org.reader.synchronise(REQUEST)
        grant(
            org.olga,
            org.iker.author,
            Role.ANNOTATOR,
            org.world.clock.now(),
            removing=RecordId(org.iker_grant),
        )
        org.olga.synchronise(REQUEST)
        org.world.advance(30)
        # A notary stamps any fingerprint on request, so Pedro sends genuine later stamps of
        # Iker's file in a record whose envelope names Iker's key.
        fingerprint = _fingerprint_of(org.reader, stampless)
        stamps: list[JsonValue] = [
            encode_stamp(notary.stamp_fingerprint(fingerprint)) for notary in org.world.notaries
        ]
        put(pedro, records.FILE_STAMPS, {"file": fingerprint, "stamps": stamps}, key=org.iker.key)
        pedro.synchronise(REQUEST)
        (sent,) = _files_of(org.world, pedro)[-1:]
        # Paths sort by their text, so the first name comes before every file and the second
        # right after Iker's own file, which then already waits for its stamps.
        path = (
            "shared/records/2000-01-01/000000-pedro-0001.jsonl"
            if place == "before the file"
            else f"{stampless}.pedro.jsonl"
        )
        org.world.store.write_file(path, _files(org.world).pop(sent))
        newcomer = org.world.computer("newcomer")

        org.world.advance()
        newcomer.synchronise(REQUEST)
        org.reader.synchronise(REQUEST)

        # Only the next file of Iker's own key carries his file's stamps, so every computer
        # dates the file alike and counts the answer (D-597, D-694).
        for computer in (org.reader, newcomer):
            file = computer.store.file_at(stampless)
            assert file is not None
            assert file.arrived_at == _arrived_at(org.reader, answer.identifier)
            assert _verdicts(computer)[str(answer.identifier)] == (Verdict.COUNTS, None)


def _arrived_at(computer: Computer, identifier: RecordId) -> dt.datetime:
    (stamp,) = (
        arrival.key.stamp
        for arrival in computer.arrived()
        if arrival.record.identifier == identifier
    )
    return stamp


def _fingerprint_of(computer: Computer, path: str) -> Fingerprint:
    file = computer.store.file_at(path)
    assert file is not None
    assert file.fingerprint is not None
    return file.fingerprint


def _stamped_at(content: bytes, later: dt.datetime) -> bytes:
    """Give a file the stamps of a later time, as the notaries would give its fingerprint."""
    stamps = []
    for text in last_line_of(content).stamps:
        stamp = json.loads(text)
        stamp["stamped_at"] = later.isoformat()
        stamps.append(json.dumps(stamp))
    return _with_stamps(content, stamps)


def _with_stamps(content: bytes, stamps: list[str]) -> bytes:
    last = json.loads(last_line_of(content).model_dump_json())
    last["stamps"] = stamps
    lines = lines_of(content)
    lines[-1] = json.dumps(last, separators=(",", ":")).encode()
    return b"\n".join(lines) + b"\n"


def _copy_of_an_answer(org: _Organisation) -> dict[str, JsonValue]:
    """Write the body of a true copy of an annotator's answer."""
    (answer,) = org.iker.append(1)
    line = encode_record(answer)
    body: dict[str, JsonValue] = AnswerCopyBody(
        answer=answer.identifier,
        fingerprint=fingerprint_of(line),
        line=line.decode(),
        arrived_at=org.world.clock.now(),
    ).model_dump(mode="json")
    return body


def _with_a_false_line(body: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return {**body, "line": str(body["line"]).replace('"n":0', '"n":9')}


_FALSE_LINE = "the answer that it carries is not the one that its fingerprint names"


def test_an_answer_copy_counts_only_while_its_line_matches_its_fingerprint(tmp_path: Path) -> None:
    with _organisation(tmp_path) as org:
        body = _copy_of_an_answer(org)
        true = put(org.olga, ANSWER_COPY, body)
        false = put(org.olga, ANSWER_COPY, _with_a_false_line(body))

        org.olga.synchronise(REQUEST)

        verdicts = _verdicts(org.olga)
        assert verdicts[str(true.identifier)] == (Verdict.COUNTS, None)
        assert verdicts[str(false.identifier)] == (Verdict.NOT_COUNTED, _FALSE_LINE)
        assert _refused_acts(org.olga) == {str(false.identifier): RefusedActReason.UNREADABLE.value}
        # Nothing proves the answer of the false copy, so no coordinator may count it (CE-7).
        listed = org.olga.service.list_refused_acts(org.olga.author)
        assert [act.reason for act in listed] == [RefusedActReason.UNREADABLE]


@pytest.mark.parametrize("role", [Role.ANNOTATOR, Role.EXPERT, Role.SPECIALIST])
def test_an_answer_copy_of_a_member_who_is_no_coordinator_counts_for_nothing(
    tmp_path: Path, role: Role
) -> None:
    with _organisation(tmp_path) as org:
        grant(org.olga, org.iker.author, role, org.world.clock.now())
        org.olga.synchronise(REQUEST)
        org.world.advance()

        # An expert manages a field, but only a coordinator changes who reads it (UC-43 V7.1).
        his = put(org.iker, ANSWER_COPY, _copy_of_an_answer(org))
        org.iker.synchronise(REQUEST)
        org.olga.synchronise(REQUEST)

        refused = {str(his.identifier): RefusedActReason.ACT_NOT_ALLOWED.value}
        assert _refused_acts(org.olga) == refused


def test_the_coordinators_hear_of_each_false_answer_copy_and_of_no_other_refused_act(
    tmp_path: Path,
) -> None:
    notices = KeptNotices()
    with _organisation(tmp_path) as org:
        body = _copy_of_an_answer(org)
        false = [put(org.olga, ANSWER_COPY, _with_a_false_line(body)) for _ in range(2)]
        # The author alone hears of an act that her role does not allow or that no version of
        # PACHA can read (UC-10 E18, E23).
        his = put(org.iker, ANSWER_COPY, body)
        unknown = put(org.olga, "NoSuchType", {})
        nadia = org.world.computer("nadia", author=org.olga.author, reacts=True, notices=notices)
        org.olga.synchronise(REQUEST)
        org.iker.synchronise(REQUEST)

        nadia.service.synchronise(org.olga.author, REQUEST, SynchronisationScope.RECORDS_AND_MEDIA)

        assert _refused_acts(nadia).keys() == {
            str(record.identifier) for record in (*false, his, unknown)
        }
        # Each notice names its copy's file, as for an edited file (UC-10 E13).
        text = f"{_FALSE_LINE}: {_files_of(org.world, org.olga)[-1]}"
        told = {(kind, occasion): words for (_, kind, occasion), words in notices.told.items()}
        assert told == {
            (NoticeKind.RECORD_NOT_COUNTED, str(copy.identifier)): text for copy in false
        }
