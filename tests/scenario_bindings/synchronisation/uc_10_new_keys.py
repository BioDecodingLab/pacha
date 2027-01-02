"""The steps of UC-10 V6 and E15: a new computer's key, a forged file and a forged key.

In V6 Nadia signs in on a second laptop, and Greta's computer countersigns its key. In E15 somebody
writes a file in Iker's name, and Kurt registers a key of his own under Nadia's record (the people
are invented). ``NamedWriters`` plays Google Drive, which names the account that wrote each file.
The handlers serve ``Uc10World`` of ``uc_10``.

Both scenarios end at the Ridge Trust, whose store is a network drive. Its steps of a later key
report pending, since no registration proves yet that its author knows the PACHA password (D-1114).
"""

import json
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from typing import TYPE_CHECKING, Final, NoReturn

import pytest

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.enumerations import NoticeKind, Role, StorageKind
from pacha.shared_kernel.record_files import signed_part
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import last_line_of, lines_of
from pacha.synchronisation.key_answers import KeyAnswers
from pacha.synchronisation.key_trust import KeyTrust
from pacha.synchronisation.ports import FileCopy
from pacha.synchronisation.records import COUNTERSIGNATURE, REGISTRATION_REJECTION
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.synchronisation.uc_10_refusals import advance_to
from tests.support.clock import START
from tests.support.desktop_shell import shell_in
from tests.support.exchange_world import Computer
from tests.support.membership import grant
from tests.support.named_writers import KeyOffice, account_of, counted
from tests.support.notice_audience import FakeAudience

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

type Handler = Callable[["Uc10World", Step], bool]

NEW_KEY_FLOWS: Final = frozenset({"V6", "E15"})
_MARCH_12: Final = START.replace(month=3, day=12, hour=8, minute=55)
_APRIL_9: Final = START.replace(month=4, day=9, hour=10, minute=0)
_LATER_KEY_TASK: Final = (
    "task S-NET-KEYS (issue #1154), which proves a later key on a network drive with the PACHA "
    "password of its person"
)


def _office_of(world: "Uc10World", *members: str) -> KeyOffice:
    """Open Greta's organisation on Google Drive, whose members already trust one another."""
    office = world.open_key_office(StorageKind.GOOGLE_DRIVE)
    world.shell = world.keep_open(shell_in(world.folder_for("shell")))
    # The shell tells of a new computer as soon as the countersignature of its key is written.
    coordinators = FakeAudience(coordinator_set=frozenset({office.greta.author}))
    office.greta.bus.subscribe(DesktopShellSubscriber(world.shell.own, coordinators).subscriber)
    # The command of the service signs with a key of the secure store, as the exchange's check does.
    office.greta.secrets.keep_private_key(office.greta.signer.private)
    for name in members:
        office.record_person(name)
        world.computers[name] = office.sign_up(name)
    office.synchronise(office.greta, *_others(world))
    return office


def _others(world: "Uc10World") -> list[Computer]:
    """List every computer but Greta's."""
    return [computer for name, computer in world.computers.items() if name != "greta"]


def _exchange(world: "Uc10World", *computers: Computer) -> None:
    """Let each computer synchronise in turn, and list what its exchange told in the shell."""
    office = world.key_office
    with _answers_through_the_operations(office.greta):
        office.synchronise(*computers)
    notices = ShellStoreNotices(world.shell.own, office.world.clock)
    for (person, kind, occasion), text in office.told.told.items():
        notices.tell(person, kind, text, occasion)


@contextmanager
def _answers_through_the_operations(greta: Computer) -> Iterator[None]:
    """Let the check of Greta's exchange answer each key through the operation of the catalog.

    The check and the two operations write an answer through one class, ``KeyAnswers``. Here the
    check's call goes to the operation that the scenario's step names, and the call that the
    operation makes inside goes on to the class.
    """
    inside: list[str] = []

    def through(method: str, operation: Callable[..., None]) -> Callable[..., None]:
        write = getattr(KeyAnswers, method)

        def answer(answers: KeyAnswers, *named: str) -> None:
            if inside:
                write(answers, *named)
                return
            inside.append(method)
            operation(*named)
            inside.clear()

        return answer

    service = greta.service
    with pytest.MonkeyPatch.context() as patch:
        for method, operation in (
            ("countersign", service.countersign_key_registration),
            ("reject", service.reject_key_registration),
        ):
            patch.setattr(KeyAnswers, method, through(method, operation))
        yield


def _told_to_greta(world: "Uc10World", kind: NoticeKind) -> list[str]:
    notices = world.shell.service.list_notices(world.key_office.greta.author, None)
    return [notice.text or "" for notice in notices if notice.kind is kind]


def _olga_uploads_again(world: "Uc10World", writer: Computer) -> None:
    """Delete the file that registered a key, and let Olga's computer put it back.

    The upload takes a new name, and Drive names whoever uploaded a file last, whatever key signed
    its records.
    """
    office = world.key_office
    before = office.paths_of(writer)
    del office.world.store.files[before[0]]
    _exchange(world, world.computers["olga"])
    (again,) = set(office.paths_of(writer)) - set(before)
    office.storage.copies[again] = account_of("olga")


def _trusts(computer: Computer, writer: Computer) -> bool:
    return KeyTrust.read(computer.own).trusted.get(writer.key) == writer.author


def _later_key_waits(_world: "Uc10World", step: Step) -> NoReturn:
    pytest.skip(f"pending: the step «{step.text}» of UC-10 {step.flow} waits for {_LATER_KEY_TASK}")


# V6: the key of Nadia's second laptop ----------------------------------------------------------


def _nadia_signs_in_on_a_second_laptop(world: "Uc10World", _step: Step) -> bool:
    _office_of(world, "nadia", "olga")
    advance_to(world, _MARCH_12)
    return True


def _the_laptop_registers_its_key(world: "Uc10World", _step: Step) -> bool:
    world.computers["laptop"] = world.key_office.add_computer("nadia-second")
    return True


def _the_laptop_sends_14_answers(world: "Uc10World", _step: Step) -> bool:
    office, laptop = world.key_office, world.computers["laptop"]
    laptop.append(14)
    _exchange(world, laptop, office.mia, world.computers["olga"], world.computers["nadia"])
    return True


def _the_others_keep_them_waiting(world: "Uc10World", _step: Step) -> bool:
    laptop = world.computers["laptop"]
    sent = set(world.key_office.paths_of(laptop))
    return all(
        counted(other, laptop) == []
        and sent <= {file.path for file in other.store.files_in(FileState.WAITING_FOR_KEY)}
        for other in _others(world)
        if other is not laptop
    )


def _greta_receives_the_registration(world: "Uc10World", _step: Step) -> bool:
    greta = world.key_office.greta
    # Greta's own computer reads her countersignature back in its next exchange, as the others do.
    _exchange(world, greta, *_others(world), greta)
    return True


def _greta_checks_the_account_that_wrote_it(world: "Uc10World", _step: Step) -> bool:
    office, laptop = world.key_office, world.computers["laptop"]
    asked = set(office.paths_of(laptop)) & set(office.storage.asked)
    return bool(asked) and office.storage.accounts[laptop.key] == account_of("nadia")


def _greta_countersigns_it(world: "Uc10World", _step: Step) -> bool:
    office = world.key_office
    unsent = {record.type for record in office.greta.waiting()}
    answers = office.answers_about(world.computers["laptop"].key)
    return answers == [COUNTERSIGNATURE] and COUNTERSIGNATURE not in unsent


def _greta_hears_of_the_new_computer(world: "Uc10World", _step: Step) -> bool:
    nadia = str(world.computers["laptop"].author)
    told = [json.loads(text) for text in _told_to_greta(world, NoticeKind.COMPUTER_ADDED)]
    return told == [{"act": "make_computer_key", "person": nadia}]


def _the_14_answers_count(world: "Uc10World", _step: Step) -> bool:
    laptop = world.computers["laptop"]
    others = [each for each in world.computers.values() if each is not laptop]
    return all(counted(other, laptop).count("Answer") == 14 for other in others)


def _olga_uploads_nadia_s_registration_again(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _APRIL_9)
    office = world.key_office
    _olga_uploads_again(world, world.computers["laptop"])
    office.record_person("tania")
    world.computers["first-time"] = office.sign_up("tania")
    _exchange(world, office.greta, *_others(world))
    return True


def _drive_names_olga(world: "Uc10World", _step: Step) -> bool:
    office = world.key_office
    files = office.world.store.files
    writers = [
        office.storage.account_that_wrote(FileCopy(path, files[path]))
        for path in office.paths_of(world.computers["laptop"])
    ]
    return writers.count(account_of("olga")) == 1


def _every_computer_trusts_nadia_s_key(world: "Uc10World", _step: Step) -> bool:
    laptop = world.computers["laptop"]
    answers = world.key_office.answers_about(laptop.key)
    return answers == [COUNTERSIGNATURE] and all(
        _trusts(computer, laptop) for computer in world.computers.values()
    )


# E15: a forged file and a forged key -----------------------------------------------------------


def _greta_countersigned_iker_s_key(world: "Uc10World", _step: Step) -> bool:
    office = _office_of(world, "iker", "nadia", "olga", "kurt")
    iker = world.computers["iker"]
    iker.append(2)
    _exchange(world, iker, office.greta, *_others(world))
    return office.answers_about(iker.key) == [COUNTERSIGNATURE]


def _someone_signs_a_file_in_iker_s_name(world: "Uc10World", _step: Step) -> bool:
    """Let Kurt's key sign a file whose first line names Iker's key."""
    office, iker = world.key_office, world.computers["iker"]
    before = set(office.paths_of(iker))
    iker.append(10)
    _exchange(world, iker)
    (world.forged_path,) = set(office.paths_of(iker)) - before
    content = office.world.store.files[world.forged_path]
    last = last_line_of(content)
    signed = signed_part(lines_of(content)[0], last.fingerprints)
    forged = world.computers["kurt"].signer.sign(signed).hex()
    office.world.store.files[world.forged_path] = content.replace(
        last.signature.encode(), forged.encode()
    )
    return True


def _its_records_answer_ten_sequences(world: "Uc10World", _step: Step) -> bool:
    """Let every computer but Iker's receive the forged file with its ten answers."""
    office = world.key_office
    _exchange(world, office.greta, *_receivers(world))
    return True


def _receivers(world: "Uc10World") -> list[Computer]:
    return [computer for computer in _others(world) if computer is not world.computers["iker"]]


def _iker_s_earlier_answers_alone_count(world: "Uc10World", _step: Step) -> bool:
    iker = world.computers["iker"]
    readers = [world.key_office.greta, *_receivers(world)]
    return all(counted(reader, iker).count("Answer") == 2 for reader in readers)


def _the_file_stays_rejected(world: "Uc10World", _step: Step) -> bool:
    rejected = {file.path for file in world.key_office.greta.store.files_in(FileState.REJECTED)}
    return rejected == {world.forged_path} and world.forged_path in world.key_office.paths_of(
        world.computers["iker"]
    )


def _greta_hears_of_the_forged_file(world: "Uc10World", _step: Step) -> bool:
    iker = world.computers["iker"]
    texts = _told_to_greta(world, NoticeKind.RECORD_FILE_REJECTED)
    return len(texts) == 1 and iker.key in texts[0] and "signature" in texts[0]


def _olga_uploads_iker_s_registration_again(world: "Uc10World", _step: Step) -> bool:
    _olga_uploads_again(world, world.computers["iker"])
    _exchange(world, world.key_office.greta, *_receivers(world))
    return True


def _every_computer_trusts_iker_s_key(world: "Uc10World", _step: Step) -> bool:
    iker = world.computers["iker"]
    return world.key_office.answers_about(iker.key) == [COUNTERSIGNATURE] and all(
        _trusts(computer, iker) for computer in world.computers.values()
    )


def _kurt_registers_a_key_under_nadia_s_record(world: "Uc10World", _step: Step) -> bool:
    office = world.key_office
    forged = office.add_computer("nadia-forged", account="kurt")
    forged.append(3)
    _exchange(world, forged, office.greta, *_receivers(world), office.greta)
    world.computers["forged"] = forged
    return True


def _greta_sees_kurt_s_account(world: "Uc10World", _step: Step) -> bool:
    office, forged = world.key_office, world.computers["forged"]
    asked = set(office.paths_of(forged)) & set(office.storage.asked)
    return bool(asked) and office.storage.accounts[forged.key] == account_of("kurt")


def _greta_refuses_it_and_tells_the_account(world: "Uc10World", _step: Step) -> bool:
    office, forged = world.key_office, world.computers["forged"]
    told = [json.loads(text) for text in _told_to_greta(world, NoticeKind.KEY_REGISTRATION_REFUSED)]
    named = {"account": "kurt@example.org", "computer_key": forged.key}
    return (
        office.answers_about(forged.key) == [REGISTRATION_REJECTION]
        and told == [named | {"person": str(forged.author)}]
        and office.refusals_told(world.computers["nadia"]) == []
    )


def _no_computer_trusts_kurt_s_key(world: "Uc10World", _step: Step) -> bool:
    forged = world.computers["forged"]
    readers = [world.key_office.greta, *_receivers(world)]
    return not any(
        _trusts(reader, forged) or counted(reader, forged)
        for reader in readers
        if reader is not forged
    )


# The Ridge Trust, on a network drive -----------------------------------------------------------


def _the_ridge_trust_is_on_a_drive(world: "Uc10World", _step: Step) -> bool:
    office = world.open_key_office(StorageKind.NETWORK_DRIVE)
    # Edda coordinates the Ridge Trust, so the founder's computer of this office is hers.
    world.computers["edda"] = office.greta
    return True


def _edda_coordinates(world: "Uc10World", _step: Step) -> bool:
    return _trusts(world.computers["edda"], world.computers["edda"])


def _edda_confirmed_petra_s_first_sign_up(world: "Uc10World", _step: Step) -> bool:
    office = world.key_office
    petra = office.sign_up("petra")
    office.synchronise(office.greta)
    waited = office.answers_about(petra.key) == []
    grant(office.greta, petra.author, Role.ANNOTATOR, office.world.clock.now())
    office.synchronise(office.greta, office.greta)
    return waited and office.answers_about(petra.key) == [COUNTERSIGNATURE]


GIVEN: Final[Mapping[str, Handler]] = {
    "on 12 March Nadia, an annotator, signs in on a second laptop": (
        _nadia_signs_in_on_a_second_laptop
    ),
    "the second laptop's PACHA makes its key and registers it under Nadia's record": (
        _the_laptop_registers_its_key
    ),
    "the Ridge Trust is an organisation whose store is a network drive, which has no storage "
    "accounts": _the_ridge_trust_is_on_a_drive,
    "Edda is the Ridge Trust's coordinator": _edda_coordinates,
    "Petra's first sign-up waited until Edda confirmed it in «Personas»": (
        _edda_confirmed_petra_s_first_sign_up
    ),
    "Greta's computer countersigned the registration of Iker's computer key": (
        _greta_countersigned_iker_s_key
    ),
    "the Ridge Trust is an organisation whose store is a network drive, and Edda is its "
    "coordinator": _the_ridge_trust_is_on_a_drive,
}
WHEN: Final[Mapping[str, Handler]] = {
    "at 9:05 the second laptop sends Nadia's first 14 answers from it": (
        _the_laptop_sends_14_answers
    ),
    "at 9:10 the computer of Greta, a coordinator, receives the registration": (
        _greta_receives_the_registration
    ),
    "in April someone deletes the record file that registered the key and Olga's computer uploads "
    "it again": _olga_uploads_nadia_s_registration_again,
    "weeks later Petra adds a second laptop": _later_key_waits,
    "someone with edit rights on the shared folder writes a file in Iker's name, signed with "
    "another key": _someone_signs_a_file_in_iker_s_name,
    "the file's records answer Venado on ten sequences of card CAM03_R1": (
        _its_records_answer_ten_sequences
    ),
    "Olga's computer uploads again the deleted file that registered Iker's key": (
        _olga_uploads_iker_s_registration_again
    ),
    "on another day Kurt, an annotator, writes from his own Drive account a registration of a key "
    "of his under Nadia's record": _kurt_registers_a_key_under_nadia_s_record,
    "Kurt writes a registration of a key of his own under Petra's record, on the day Petra adds a "
    "second laptop": _later_key_waits,
}
THEN: Final[Mapping[str, Handler]] = {
    "every other computer keeps the 14 answers waiting and applies none of them": (
        _the_others_keep_them_waiting
    ),
    "Greta's computer checks that the Drive account that wrote it is the account in Nadia's "
    "record": _greta_checks_the_account_that_wrote_it,
    "Greta's computer countersigns the registration in its next record file": (
        _greta_countersigns_it
    ),
    "PACHA tells the coordinators that Nadia added a computer": _greta_hears_of_the_new_computer,
    "each computer applies the 14 answers at its next exchange after the countersignature "
    "arrives": _the_14_answers_count,
    "Drive names Olga's account as the file's writer": _drive_names_olga,
    "every computer, a laptop synchronising for the first time included, still trusts Nadia's key "
    "by Greta's countersignature": _every_computer_trusts_nadia_s_key,
    "the 14 answers count everywhere": _the_14_answers_count,
    "no computer applies the file": _iker_s_earlier_answers_alone_count,
    "the file stays in the folder, marked rejected": _the_file_stays_rejected,
    "PACHA tells Greta, a coordinator, that a file claims Iker's computer without its signature": (
        _greta_hears_of_the_forged_file
    ),
    "every computer still trusts Iker's key by Greta's countersignature": (
        _every_computer_trusts_iker_s_key
    ),
    "Iker's answers keep counting": _iker_s_earlier_answers_alone_count,
    "Greta's computer sees that Kurt's account is not the account in Nadia's record": (
        _greta_sees_kurt_s_account
    ),
    "Greta's computer refuses to countersign the registration and tells the coordinators which "
    "account wrote it": _greta_refuses_it_and_tells_the_account,
    "no computer trusts that key, so no file it signs counts": _no_computer_trusts_kurt_s_key,
}
