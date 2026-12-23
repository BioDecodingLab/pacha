"""Acts of a member who holds one role, for the tests of threat RF-6 (D-370, UC-10 E23).

Olga founds an organisation as its coordinator. Vera signs up, Olga's computer countersigns the
key of Vera's computer, and Olga grants her one role. Vera's computer runs a changed copy of
PACHA, which writes a record of any type and sends it signed and stamped, so only her role
decides whether the record counts. The expected matrix by record type says which role may write
each type (``tools.role_matrix.expected_records``).

Every person here is invented (D-1082, C32 of D-1070).
"""

import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final

from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import PersonStatus, Role, SynchronisationTrigger
from pacha.shared_kernel.identifiers import ComputerId, ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.synchronisation import records
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.answer_copies import ANSWER_COPY, AnswerCopyBody
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.file_parts import first_line_of, store_path, with_stamps
from pacha.synchronisation.stamps import encode_stamp
from tests.support.clock import START
from tests.support.exchange_world import ORGANISATION, SHARED, Computer, World, world_in
from tests.support.membership import found, grant, person_of, put, revoke, set_status, sign_up
from tests.support.store_room import make_coordinator
from tools.role_matrix.expected_records import EXPECTED_RECORDS_FILE, read_record_authors

EXPECTED_AUTHORS: Final = read_record_authors(Path(__file__).parents[2] / EXPECTED_RECORDS_FILE)
"""The people whose record of each type may count, by the type's name."""

RECORD_TYPES: Final = tuple(sorted(EXPECTED_AUTHORS))
"""Every record type of the contracts, and every type that a module writes under its own name."""

COLLEAGUE: Final = person_of("colleague")
"""The person whom Vera's records name when an act concerns another person."""

_COLLEAGUES_KEY: Final = ComputerKeyId("ab" * 32)
# The operations that ask for no role write these types about their caller alone: her names, her
# language and her own computers' keys (UC-44, UC-36 V8, D-954). Vera's records name a colleague,
# so only an operation that asks for a role can make them count.
_ABOUT_A_COLLEAGUE: Final = frozenset(
    {records.PERSON, records.COMPUTER_KEY_REGISTRATION, records.COMPUTER_KEY_REVOCATION}
)


def may_count(kind: str, role: Role) -> bool:
    """Tell whether the design lets Vera's record of a type count while she holds one role.

    The answer comes from the expected matrix alone. The core's table of the types that modules
    write under their own names (``written_types``) also gives the arrival check its verdict, so an
    answer read from that table would agree with the check even where the table is wrong.

    Args:
        kind: The record's type.
        role: Her one role in force.

    Returns:
        True when an operation that writes the type admits her.
    """
    authors = EXPECTED_AUTHORS[kind]
    return role in authors.roles if kind in _ABOUT_A_COLLEAGUE else authors.admits(role)


def _register_a_colleagues_key(author: Computer) -> Record:
    return put(
        author,
        records.COMPUTER_KEY_REGISTRATION,
        {
            "person": str(COLLEAGUE),
            "computer": str(uuid.uuid4()),
            "computer_key": _COLLEAGUES_KEY,
            "public_key": "ab" * 32,
        },
    )


def _delete_a_colleague(author: Computer) -> Record:
    body = records.PersonRemovalBody(person=COLLEAGUE, organisation=ORGANISATION)
    return put(author, records.PERSON_REMOVAL, body.model_dump(mode="json"))


def _copy_an_answer(author: Computer) -> Record:
    answer = author.record("Answer", n=0)
    line = encode_record(answer)
    body = AnswerCopyBody(
        answer=answer.identifier,
        fingerprint=fingerprint_of(line),
        line=line.decode(),
        arrived_at=author.clock.now(),
    )
    return put(author, ANSWER_COPY, body.model_dump(mode="json"))


def _pack_a_week(author: Computer) -> Record:
    body = records.BundleBody(
        week=START.date(),
        folder=SHARED.folder,
        path=f"{SHARED.folder}/bundles/2030-01-07.zip",
        hash="ab" * 32,
        quick_xor="ab" * 20,
        sha1="ab" * 20,
        md5="ab" * 16,
        size=1,
        files=(
            records.BundledFile(
                path="records/2030-01-07/a.jsonl", fingerprint=fingerprint_of(b"a file")
            ),
        ),
    )
    return put(author, records.BUNDLE, body.model_dump(mode="json"))


# The arrival check reads the bodies of these types before it counts a record, so each needs a body
# that reads. Any other body would hide the role's verdict behind the cause Unreadable.
_READ_BODIES: Final[Mapping[str, Callable[[Computer], Record]]] = MappingProxyType(
    {
        ANSWER_COPY: _copy_an_answer,
        records.BUNDLE: _pack_a_week,
        records.COMPUTER_KEY_REGISTRATION: _register_a_colleagues_key,
        records.COMPUTER_KEY_REVOCATION: lambda author: revoke(author, _COLLEAGUES_KEY),
        records.FOUNDING_RECORD: found,
        records.PERSON: lambda author: set_status(author, COLLEAGUE, PersonStatus.INACTIVE),
        records.PERSON_REMOVAL: _delete_a_colleague,
        # She makes herself a coordinator, the abuse that UC-10 E23 tells.
        records.ROLE_GRANT: lambda author: grant(
            author, author.author, Role.COORDINATOR, author.clock.now()
        ),
    }
)


def write_act(author: Computer, kind: str) -> Record:
    """Write one record of a type on a computer and leave it in the outbox.

    Args:
        author: The computer of the record's author.
        kind: The record's type.

    Returns:
        The record.
    """
    write = _READ_BODIES.get(kind)
    return put(author, kind, {"id": str(uuid.uuid4())}) if write is None else write(author)


@dataclass(frozen=True, slots=True)
class OneRoleWorld:
    """An organisation in which Vera holds one role.

    Attributes:
        world: The computers' shared world.
        olga: The coordinator who founded the organisation.
        vera: The computer of Vera, whose key Olga's computer countersigned.
        reader: Another computer, which receives every file and judges every act.
    """

    world: World
    olga: PersonId
    vera: Computer
    reader: Computer

    def send(self, *kinds: str) -> list[RecordId]:
        """Send one signed, stamped record file of Vera's with a record of each type.

        Her changed copy of PACHA writes the file with the core's own writer and never runs the
        arrival check on it, which would tell her that a record does not count.

        Args:
            *kinds: The types of the file's records, in order.

        Returns:
            The identifier of each record, in the same order.
        """
        self.world.advance()
        made = [write_act(self.vera, kind) for kind in kinds]
        path = self.vera.folder / "act.jsonl"
        sent = self.vera.outbox.write_file(SHARED, made, ORGANISATION, self.vera.signer, path)
        assert sent is not None  # The outbox writes no file only when it is given no record.
        stamps = [
            encode_stamp(notary.stamp_fingerprint(sent.fingerprint))
            for notary in self.world.notaries
        ]
        content = with_stamps(path.read_bytes(), stamps)
        self.world.store.write_file(
            store_path(first_line_of(content), self.world.clock.now()), content
        )
        return [record.identifier for record in made]

    def verdicts(self) -> dict[RecordId, tuple[Verdict | None, str | None]]:
        """Receive every file on the other computer and read what its history says of each record.

        Returns:
            Each record's verdict, with the reason in words when it does not count.
        """
        _exchange(self.world, self.reader)
        return {
            arrival.record.identifier: (arrival.record.verdict, arrival.record.reason)
            for arrival in self.reader.arrived()
        }


def _exchange(world: World, computer: Computer) -> None:
    # A request sends at most once a minute, so each exchange comes a few minutes later (D-589).
    world.advance()
    computer.synchronise(SynchronisationTrigger.REQUEST)


@contextmanager
def one_role_world(folder: Path, role: Role) -> Iterator[OneRoleWorld]:
    """Found an organisation in which Vera holds one role and her computer's key is trusted.

    No registry of the tests names Vera's key, so her files apply only through the countersignature
    of Olga's computer, as on a real computer (UC-10 V6, D-954).

    Args:
        folder: The test's own folder.
        role: Vera's one role.

    Yields:
        The organisation, with nothing waiting on Vera's computer.
    """
    with world_in(folder) as world:
        world.acts = MembershipCheck()
        olga = world.computer("olga", author=person_of("olga"))
        vera = world.computer("vera", author=person_of("vera"), register=False)
        reader = world.computer("reader", author=person_of("reader"), countersigned=True)
        # The reader's bus writes no rows here, and a countersignature counts only while the
        # module's own rows say that its author holds the coordinator role (D-954).
        make_coordinator(reader.own, olga.author)
        found(olga)
        grant(olga, olga.author, Role.COORDINATOR, world.clock.now())
        _exchange(world, olga)
        sign_up(vera)
        _exchange(world, vera)
        _countersign(olga, vera)
        grant(olga, vera.author, role, world.clock.now())
        _exchange(world, olga)
        yield OneRoleWorld(world, olga.author, vera, reader)


def _countersign(coordinator: Computer, member: Computer) -> None:
    key = ComputerKey.registered(
        member.author, ComputerId(uuid.uuid4()), member.signer.public_key()
    )
    maker = records.RecordMaker(coordinator.clock, coordinator.key)
    countersignature = key.countersign(coordinator.key)
    coordinator.outbox.append(countersignature.record_of(maker, key, coordinator.author))


@dataclass(frozen=True, slots=True)
class DrawnFile:
    """The content of one record file of Vera's, which holds an act outside her role.

    Attributes:
        role: Vera's one role.
        kinds: The types of the file's records, each once, in the order of the file.
    """

    role: Role
    kinds: tuple[str, ...]


@st.composite
def files_with_an_act_outside_a_role(draw: st.DrawFn) -> DrawnFile:
    """Draw the content of a file with an act outside its author's role, for the tamper suite.

    Up to three records of any other type stand beside that act, in any order.

    Returns:
        The file's content.
    """
    role = draw(st.sampled_from(Role))
    outside = draw(st.sampled_from([kind for kind in RECORD_TYPES if not may_count(kind, role)]))
    other = st.sampled_from([kind for kind in RECORD_TYPES if kind != outside])
    beside = draw(st.lists(other, max_size=3, unique=True))
    return DrawnFile(role, tuple(draw(st.permutations([outside, *beside]))))
