"""A refused act leaves its author's computer as every other computer (D-370, UC-10 E18, QA-4).

Olga founds the organisation, Nadia is its second coordinator and Alba an annotator, and each has
her own computer. Olga removes Nadia's role, and Nadia acts as a coordinator three minutes later,
before her computer hears of the removal. Her computer shows her act at once. The act arrives after
the end of her role, so it does not count, and her computer must lose every effect of it. Each test
plays the scene through real record files, the arrival check of acts and three module files. The
people are invented.

The last tests play the replay that a late file starts while the record of a new person stands
neither in the history nor among the waiting records. No record carries her full name and contact,
so the replay must leave both on the computer where a coordinator typed them (D-770, D-577).
"""

import dataclasses
import datetime as dt
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import NoReturn

import keyring
import pytest
from pydantic import JsonValue

from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import BEFORE_SYNCHRONISATION, Core, CoreThread
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import OwnerFile
from pacha.synchronisation import records
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.ports import CloudStoreUnreachableError, StoredFile
from pacha.synchronisation.records import BundleBody, BundledFile
from pacha.synchronisation.store import MembershipRows
from tests.support.bus import PowerCutError
from tests.support.derived_state import derived_digest
from tests.support.exchange_world import ORGANISATION, SHARED, Computer, World, world_in
from tests.support.membership import found, grant, person_of, put, revoke, set_status, sign_up
from tests.support.synchronisation import InMemoryKeyring

_ALBA_NAMES = ("Alba Reyes", "alba@example.org")
_NUNO_NAMES = ("Nuno Vidal", "nuno@example.org")


@dataclasses.dataclass(frozen=True)
class _Organisation:
    """The three computers, once each of them holds every record of the others."""

    world: World
    olga: Computer
    nadia: Computer
    alba: Computer
    nadia_grant: RecordId
    alba_grant: RecordId

    @property
    def computers(self) -> tuple[Computer, Computer, Computer]:
        return self.olga, self.nadia, self.alba

    def exchange(self, *computers: Computer) -> None:
        # A request sends at most once a minute, so each exchange starts minutes later (D-589).
        for computer in computers:
            self.world.advance()
            computer.synchronise()

    def now(self) -> dt.datetime:
        return self.world.clock.now()


@contextmanager
def _organisation(folder: Path) -> Iterator[_Organisation]:
    """Found the organisation, join the two members, and type Alba's names on Nadia's computer."""
    with world_in(folder) as world:
        world.acts = MembershipCheck()
        olga, nadia, alba = (
            world.computer(name, author=person_of(name), reacts=True)
            for name in ("olga", "nadia", "alba")
        )
        found(olga)
        grant(olga, olga.author, Role.COORDINATOR, world.clock.now())
        sign_up(nadia)
        sign_up(alba)
        nadia_grant = grant(olga, nadia.author, Role.COORDINATOR, world.clock.now())
        alba_grant = grant(olga, alba.author, Role.ANNOTATOR, world.clock.now())
        org = _Organisation(world, olga, nadia, alba, nadia_grant.identifier, alba_grant.identifier)
        org.exchange(*org.computers, *org.computers)
        with nadia.own.transaction() as connection:
            MembershipRows(connection).put_person_names(alba.author, *_ALBA_NAMES)
        yield org


def _act_after_losing_the_role(
    org: _Organisation, act: Callable[[_Organisation], list[Record]]
) -> list[Record]:
    """Remove Nadia's role on Olga's computer, then let Nadia act before she hears of it."""
    since = org.now()
    grant(org.olga, org.nadia.author, Role.COORDINATOR, since, removing=org.nadia_grant)
    org.exchange(org.olga)
    org.world.advance(3)
    made = act(org)
    org.nadia.bus.hand_on_waiting(made)
    return made


def _digests(*computers: Computer) -> set[Fingerprint]:
    module = Module.SYNCHRONISATION
    return {derived_digest(OwnerFile.of(each.folder, module), module) for each in computers}


def _rows(computer: Computer, table: str) -> set[tuple[object, ...]]:
    rows = computer.own.connection.execute(f'SELECT * FROM "{table}"')  # noqa: S608  # A table named below.
    return {tuple(row) for row in rows}


def _person(org: _Organisation, **fields: JsonValue) -> Record:
    body: dict[str, JsonValue] = {
        "person": str(org.alba.author),
        "organisation": str(ORGANISATION),
        **fields,
    }
    return put(org.nadia, records.PERSON, body)


def _set_inactive(org: _Organisation) -> list[Record]:
    return [set_status(org.nadia, org.alba.author, PersonStatus.INACTIVE)]


def _give_specialties(org: _Organisation) -> list[Record]:
    return [_person(org, specialties=["7f0c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90"])]


def _give_a_display_name(org: _Organisation) -> list[Record]:
    return [_person(org, display_name="Albita")]


def _create_a_person(org: _Organisation) -> list[Record]:
    nuno = person_of("nuno")
    return [_person(org, person=str(nuno)), grant(org.nadia, nuno, Role.EXPERT, org.now())]


def _grant_a_role(org: _Organisation) -> list[Record]:
    return [grant(org.nadia, org.alba.author, Role.EXPERT, org.now())]


def _remove_a_grant(org: _Organisation) -> list[Record]:
    return [grant(org.nadia, org.alba.author, Role.ANNOTATOR, org.now(), removing=org.alba_grant)]


def _anonymise(org: _Organisation) -> list[Record]:
    blanking = put(org.nadia, records.BLANKING_ACT, {"person": str(org.alba.author)})
    return [_person(org, anonymised=True), blanking]


def _delete(org: _Organisation) -> list[Record]:
    body: dict[str, JsonValue] = {
        "person": str(org.alba.author),
        "organisation": str(ORGANISATION),
    }
    blanking = put(org.nadia, records.BLANKING_ACT, {"person": str(org.alba.author)})
    return [put(org.nadia, records.PERSON_REMOVAL, body), blanking]


def _revoke_a_key(org: _Organisation) -> list[Record]:
    return [revoke(org.nadia, org.alba.key)]


@pytest.mark.parametrize(
    ("act", "table"),
    [
        (_set_inactive, "person"),
        (_give_specialties, "person"),
        (_give_a_display_name, "person"),
        (_create_a_person, "person"),
        (_grant_a_role, "role_grant"),
        (_remove_a_grant, "role_grant"),
        (_anonymise, "person"),
        (_delete, "person"),
        (_revoke_a_key, "computer_key_revocation"),
    ],
)
def test_an_act_made_after_its_authors_role_ended_leaves_three_computers_with_one_digest(
    tmp_path: Path, act: Callable[[_Organisation], list[Record]], table: str
) -> None:
    with _organisation(tmp_path) as org:
        before = _rows(org.nadia, table)
        made = _act_after_losing_the_role(org, act)
        while_it_waited = _rows(org.nadia, table)

        org.exchange(org.nadia, org.olga, org.alba)

        # Her computer showed the act while it waited, so the equal digests are its undoing.
        assert while_it_waited != before
        verdicts = {
            arrival.record.identifier: arrival.record.verdict for arrival in org.alba.arrived()
        }
        assert {verdicts[record.identifier] for record in made} == {Verdict.NOT_COUNTED}
        assert _rows(org.nadia, "role_grant") == _rows(org.olga, "role_grant")
        assert len(_digests(*org.computers)) == 1


def test_a_person_set_inactive_by_a_former_coordinator_is_active_everywhere_and_keeps_her_names(
    tmp_path: Path,
) -> None:
    with _organisation(tmp_path) as org:
        _act_after_losing_the_role(org, _set_inactive)
        alba = org.alba.author
        shown = _status_and_names(org.nadia, alba)

        org.exchange(org.nadia, org.olga, org.alba)

        assert shown == (PersonStatus.INACTIVE.value, *_ALBA_NAMES)
        # Nadia typed the names here. No record carries them, and these exchanges read no person
        # file, so only her computer holds them and the replay leaves them (D-770).
        assert _status_and_names(org.nadia, alba) == (PersonStatus.ACTIVE.value, *_ALBA_NAMES)
        for other in (org.olga, org.alba):
            assert _status_and_names(other, alba) == (PersonStatus.ACTIVE.value, None, None)


def test_a_person_who_signs_up_after_a_refused_creation_keeps_his_names_through_each_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Nadia's computer creates Nuno after her role ended. He signs up under the identifier that
    # his person file gives him (UC-44 main.3), and his own record counts. The refused creation
    # comes first in the arrival order. Elsa has no display name, because a coordinator's record
    # of a person carries none (D-810).
    with _organisation(tmp_path) as org:
        elsa: dict[str, JsonValue] = {
            "person": str(person_of("elsa")),
            "organisation": str(ORGANISATION),
        }
        put(org.olga, records.PERSON, elsa)
        org.exchange(org.olga, org.nadia)
        _act_after_losing_the_role(org, _create_a_person)
        nuno = org.world.computer("nuno", author=person_of("nuno"), reacts=True)
        with org.nadia.own.transaction() as connection:
            MembershipRows(connection).put_person_names(nuno.author, *_NUNO_NAMES)
        with monkeypatch.context() as cut:
            cut.setattr(org.nadia.incoming, "receive", _lose_the_connection)
            org.exchange(org.nadia)
        sign_up(nuno)
        nuno.bus.hand_on_waiting(nuno.waiting())
        with nuno.own.transaction() as connection:
            MembershipRows(connection).keep_full_name(nuno.author, _NUNO_NAMES[0])

        # Nadia's computer replays when it receives the refusal of her creation. Nuno's computer
        # replays when it receives the refusal of an act that his missing role does not allow.
        org.exchange(nuno, org.nadia)
        set_status(nuno, org.alba.author, PersonStatus.INACTIVE)
        nuno.bus.hand_on_waiting(nuno.waiting())
        org.exchange(nuno, *org.computers)

        active = PersonStatus.ACTIVE.value
        assert _status_and_names(org.nadia, nuno.author) == (active, *_NUNO_NAMES)
        assert _status_and_names(nuno, nuno.author) == (active, _NUNO_NAMES[0], None)
        assert _status_and_names(nuno, org.alba.author) == (active, None, None)
        assert len(_digests(*org.computers, nuno)) == 1


def _keep_a_late_file_back(org: _Organisation) -> None:
    """Stamp a file on Olga's computer and cut its upload, so it lands before Nadia's next file."""
    set_status(org.olga, org.olga.author, PersonStatus.ACTIVE)
    org.world.store.refuse = lambda: CloudStoreUnreachableError("the connection stopped")
    org.exchange(org.olga)
    org.world.store.refuse = None


def _create_nuno_inactive(org: _Organisation) -> None:
    """Create Nuno on Nadia's computer, type his full name and contact, and set him inactive."""
    made = [*_create_a_person(org), set_status(org.nadia, person_of("nuno"), PersonStatus.INACTIVE)]
    org.nadia.bus.hand_on_waiting(made)
    with org.nadia.own.transaction() as connection:
        MembershipRows(connection).put_person_names(person_of("nuno"), *_NUNO_NAMES)


@pytest.fixture(autouse=True)
def _own_secure_store(monkeypatch: pytest.MonkeyPatch) -> None:
    # A started core reads the computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)


def _start_pacha(computer: Computer) -> None:
    """Open PACHA's core over a computer's files, as its next start does, and close it."""
    with CoreThread(lambda: Core.open(computer.folder, BEFORE_SYNCHRONISATION, ChangeFeed())):
        pass


def test_a_start_after_a_cut_before_the_judgement_keeps_the_whole_row_of_a_person(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Nuno's record arrived and counts. The power goes out once Olga's late file was kept and
    # before anything judged it, so the history ends before Nuno's record until the start.
    with _organisation(tmp_path) as org:
        _keep_a_late_file_back(org)
        _create_nuno_inactive(org)
        org.exchange(org.nadia, org.olga)
        grants = _rows(org.nadia, "role_grant")
        with monkeypatch.context() as cut:
            cut.setattr(org.nadia.store, "judge_acts", _cut_the_power)
            with pytest.raises(PowerCutError):
                org.exchange(org.nadia)

        _start_pacha(org.nadia)

        inactive = PersonStatus.INACTIVE.value
        assert _status_and_names(org.nadia, person_of("nuno")) == (inactive, *_NUNO_NAMES)
        # The start hands the modules every record, so no grant waits for the next file either.
        assert _rows(org.nadia, "role_grant") == grants
        assert len(_digests(org.nadia, org.olga)) == 1


def _pack_the_week(computer: Computer) -> Record:
    """Record a bundle of the shared folder's first week, as each coordinator's computer may."""
    body = BundleBody(
        week=dt.date(2030, 1, 7),
        folder=SHARED.folder,
        path=f"{SHARED.folder}/bundles/{computer.name}.zip",
        hash="0" * 64,
        quick_xor="0" * 40,
        sha1="0" * 40,
        md5="0" * 32,
        size=1,
        files=(BundledFile(path="records/2030-01-07/one.jsonl", fingerprint="0" * 64, blanked=0),),
    )
    return put(computer, records.BUNDLE, body.model_dump(mode="json"))


def test_a_start_after_a_cut_gives_each_act_the_verdict_of_a_computer_without_a_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Olga's and Nadia's computers pack the same week while both are coordinators, and Olga's record
    # arrives first (UC-10 V4). Nadia then acts after her role ended (UC-10 E18). The power goes
    # out on Alba's computer once it kept every file and before anything judged the acts.
    with _organisation(tmp_path) as org:
        first = _pack_the_week(org.olga)
        org.exchange(org.olga)
        second = _pack_the_week(org.nadia)
        org.exchange(org.nadia)
        (inactive,) = _act_after_losing_the_role(org, _set_inactive)
        org.exchange(org.nadia, org.olga, org.nadia)
        with monkeypatch.context() as cut:
            cut.setattr(org.alba.store, "judge_acts", _cut_the_power)
            with pytest.raises(PowerCutError):
                org.exchange(org.alba)

        _start_pacha(org.alba)

        verdicts = {item.record.identifier: item.record.verdict for item in org.alba.arrived()}
        assert verdicts[first.identifier] is Verdict.COUNTS
        refused = {verdicts[act.identifier] for act in (second, inactive)}
        assert refused == {Verdict.NOT_COUNTED}
        assert len(_digests(*org.computers)) == 1


def _stop_before_her_own_file(org: _Organisation, cut: pytest.MonkeyPatch) -> None:
    """Lose the connection before Nadia's computer reads back the file that it has just sent."""
    read_file = org.world.store.read_file

    def read_until_hers(path: str) -> bytes:
        if org.nadia.key[:16] in path:
            _lose_the_connection()
        return read_file(path)

    cut.setattr(org.world.store, "read_file", read_until_hers)


def _list_all_but_her_new_file(org: _Organisation, cut: pytest.MonkeyPatch) -> None:
    """Leave the file that Nadia's computer has just sent out of the store's listing."""
    list_files = org.world.store.list_files
    known = set(org.world.store.files)

    def list_without_hers(folder: str) -> Sequence[StoredFile]:
        listed = list_files(folder)
        return [
            file for file in listed if file.path in known or org.nadia.key[:16] not in file.path
        ]

    cut.setattr(org.world.store, "list_files", list_without_hers)


@pytest.mark.parametrize("interrupt", [_stop_before_her_own_file, _list_all_but_her_new_file])
def test_a_replay_before_a_sent_file_comes_back_keeps_the_names_of_the_person_that_it_gives(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    interrupt: Callable[[_Organisation, pytest.MonkeyPatch], None],
) -> None:
    # The file with Nuno's record went up, so the outbox let the record go, and it has not
    # arrived. Olga's file was stamped before a file that Nadia's computer already handled, so it
    # lands late and starts a replay in which no record gives Nuno.
    nuno = person_of("nuno")
    with _organisation(tmp_path) as org:
        _keep_a_late_file_back(org)
        set_status(org.nadia, org.nadia.author, PersonStatus.ACTIVE)
        org.exchange(org.nadia)
        _create_nuno_inactive(org)
        org.exchange(org.olga)
        with monkeypatch.context() as cut:
            interrupt(org, cut)
            org.exchange(org.nadia)
        _start_pacha(org.nadia)
        sent_and_missing = str(nuno) not in _people_given(org.nadia)
        meanwhile = _status_and_names(org.nadia, nuno)

        org.exchange(org.nadia, org.olga)

        assert sent_and_missing
        # The replay ran, since the column of the status holds its default again.
        assert meanwhile == (PersonStatus.ACTIVE.value, *_NUNO_NAMES)
        assert _status_and_names(org.nadia, nuno) == (PersonStatus.INACTIVE.value, *_NUNO_NAMES)
        assert len(_digests(org.nadia, org.olga)) == 1


def _people_given(computer: Computer) -> set[str]:
    """Name the people whom the records of the history and of the waiting list give."""
    known = [arrival.record for arrival in computer.arrived()] + computer.waiting()
    return {str(record.body["person"]) for record in known if record.type == records.PERSON}


def _cut_the_power(*_judged: object) -> NoReturn:
    message = "the power went out before the judgement"
    raise PowerCutError(message)


def _lose_the_connection() -> NoReturn:
    message = "the connection stopped after the upload"
    raise CloudStoreUnreachableError(message)


def _status_and_names(computer: Computer, person: object) -> tuple[object, ...]:
    row = computer.own.connection.execute(
        'SELECT "status", "full_name", "contact" FROM "person" WHERE "id" = ?', (str(person),)
    ).fetchone()
    return tuple(row)
