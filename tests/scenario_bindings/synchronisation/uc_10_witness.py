"""The scenario binding of UC-10 E11: no notary, or only one, answers when a file goes up.

Greta, the coordinator, founds the organisation, so the chain of trust names her key and her
computer's witness counts (D-954, D-908). The world's first notary stands for Sectigo and its
second for DigiCert, as the list asks them in that order. Each Given opens an episode of its own.
"""

import datetime as dt
import weakref
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.enumerations import SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.exchange_store import Dating, FileState
from pacha.synchronisation.file_parts import last_line_of
from pacha.synchronisation.records import FILE_STAMPS, WITNESS_RECORD
from pacha.synchronisation.stamps import decode_stamp
from tests.acceptance.steps.scenario import Step
from tests.support.clock import START
from tests.support.clock_episodes import SetClockError
from tests.support.exchange_world import Computer, FixedCoordinators, World
from tests.support.membership import found, person_of, sign_up

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

type Handler = Callable[["Uc10World", Step], bool]

WITNESS_FLOWS: Final = frozenset({"E11"})
_DAY: Final = START.replace(hour=0, minute=0)
_ANSWERS: Final = 3  # The three fields that file 0003 touches.


@dataclass
class _Episode:
    """The parts of one episode of E11 that its steps read."""

    world: World
    computers: dict[str, Computer]
    file: Fingerprint | None = None
    path: str | None = None
    content: bytes | None = None


_EPISODES: "weakref.WeakKeyDictionary[Uc10World, _Episode]" = weakref.WeakKeyDictionary()


def _at(hour: int, minute: int, second: int = 0) -> dt.datetime:
    return _DAY.replace(hour=hour, minute=minute, second=second)


def _open(world: "Uc10World", start: dt.datetime, *, coordinator_online: bool) -> _Episode:
    """Open an episode of Greta, Iker and Olga; Greta's computer witnesses only when online."""
    world.open_episode(start)
    coordinators = FixedCoordinators({person_of("greta"): start})
    names = ("greta", "iker", "olga")
    computers = {
        name: world.world.computer(
            name,
            author=person_of(name),
            coordinators=coordinators,
            clock_error=SetClockError() if name == "greta" else None,
        )
        for name in names
    }
    found(computers["greta"])
    sign_up(computers["iker"])
    sign_up(computers["olga"])
    for name in names:
        _synchronise(computers[name])
    episode = _Episode(world.world, computers if coordinator_online else _without_greta(computers))
    _EPISODES[world] = episode
    return episode


def _without_greta(computers: dict[str, Computer]) -> dict[str, Computer]:
    return {name: computer for name, computer in computers.items() if name != "greta"}


def _synchronise(computer: Computer) -> None:
    # Each computer exchanges as its own person, who signs its witnesses (D-908).
    computer.service.synchronise(
        computer.author, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
    )


def _to(episode: _Episode, instant: dt.datetime) -> None:
    episode.world.advance((instant - episode.world.clock.current).total_seconds() / 60)


def _send_0003(episode: _Episode) -> None:
    """Iker answers three fields and sends them at 10:40 in his file 0003."""
    iker = episode.computers["iker"]
    iker.append(_ANSWERS)
    _to(episode, _at(10, 40))
    _synchronise(iker)
    # A file without a stamp waits, and one with a lone stamp counts provisionally (UC-10 E11.2).
    (pending,) = [
        file
        for file in [
            *iker.store.files_in(FileState.WAITING_FOR_STAMPS),
            *iker.store.files_in(FileState.ACCEPTED),
        ]
        if file.key == iker.key and (file.state is FileState.WAITING_FOR_STAMPS or file.provisional)
    ]
    episode.file = pending.fingerprint
    episode.path = pending.path
    held = None if pending.fingerprint is None else iker.store.held.content_of(pending.fingerprint)
    episode.content = pending.content or held


def _arrival(computer: Computer, file: Fingerprint | None) -> dt.datetime | None:
    accepted = None if file is None else computer.store.accepted_with(file)
    return None if accepted is None else accepted.arrived_at


# Given ---------------------------------------------------------------------------------------


def _greta_is_online(world: "Uc10World", _step: Step) -> bool:
    _open(world, _at(10, 30), coordinator_online=True)
    return True


def _no_coordinator_is_online(world: "Uc10World", _step: Step) -> bool:
    _open(world, _at(10, 30), coordinator_online=False)
    return True


def _only_sectigo_answers(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world, _at(10, 30), coordinator_online=False)
    episode.world.notaries[1].silent = True
    return True


def _olgas_file_0007_went_up_with_both_stamps(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world, _at(9, 50), coordinator_online=True)
    olga = episode.computers["olga"]
    olga.append()
    _to(episode, _at(9, 55))
    _synchronise(olga)
    (file,) = [f for f in olga.store.files_in(FileState.ACCEPTED) if f.number == 2]
    episode.file, episode.path = file.fingerprint, file.path
    return True


def _a_copy_lost_its_stamps(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    store = episode.world.store
    assert episode.path is not None
    copy = episode.path.replace(".jsonl", "-copy.jsonl")
    store.files[copy] = _without_stamps(store.files[episode.path])
    return True


def _without_stamps(content: bytes) -> bytes:
    stamps = content.rfind(b',"stamps":')
    return content[:stamps] + b',"stamps":[]}\n'


# When ----------------------------------------------------------------------------------------


def _no_notary_answers_and_0003_goes_up(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    episode.world.silence_notaries()
    _send_0003(episode)
    return True


def _greta_receives_0003_at_1041(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    _to(episode, _at(10, 41))
    _synchronise(episode.computers["greta"])
    return True


def _the_notaries_answer_at_1045(world: "Uc10World", _step: Step) -> bool:
    """The notaries answer; Iker's next file carries the stamps, and everyone exchanges."""
    episode = _EPISODES[world]
    episode.world.silence_notaries(silent=False)
    _to(episode, _at(10, 45, 21))
    for computer in episode.computers.values():
        _synchronise(computer)
    _to(episode, _at(10, 55))
    _synchronise(episode.computers["iker"])
    _to(episode, _at(10, 56))
    for computer in episode.computers.values():
        _synchronise(computer)
    return True


def _0003_receives_sectigos_stamp(world: "Uc10World", _step: Step) -> bool:
    """File 0003 goes up with Sectigo's stamp; at 10:45 DigiCert is silent, and Olga exchanges."""
    episode = _EPISODES[world]
    _send_0003(episode)
    _to(episode, _at(10, 45))
    _synchronise(episode.computers["iker"])
    _synchronise(episode.computers["olga"])
    return True


def _greta_witnesses_the_copy_at_1005(world: "Uc10World", _step: Step) -> bool:
    """Greta's computer sees only the copy at 10:05; the original is back at the next exchange."""
    episode = _EPISODES[world]
    store = episode.world.store
    assert episode.path is not None
    original = store.files.pop(episode.path)
    _to(episode, _at(10, 5))
    greta = episode.computers["greta"]
    _synchronise(greta)
    witnessed = any(record.type == WITNESS_RECORD for record in greta.waiting())
    store.files[episode.path] = original
    _to(episode, _at(10, 7))
    for computer in episode.computers.values():
        _synchronise(computer)
    return witnessed


# Then ----------------------------------------------------------------------------------------


def _the_three_fields_are_provisional(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    iker, olga = episode.computers["iker"], episode.computers["olga"]
    waiting = [record for record in iker.waiting() if record.type == "Answer"]
    return len(waiting) == _ANSWERS and _arrival(olga, episode.file) is None


def _greta_witnesses_0003_at_1041(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    greta = episode.computers["greta"]
    witnesses = [r.body for r in greta.waiting() if r.type == WITNESS_RECORD]
    return witnesses == [{"file": episode.file, "received_at": "2030-01-07T10:41:00Z"}]


def _iker_obtains_the_stamps_of_104521(world: "Uc10World", _step: Step) -> bool:
    return _carried_stamp_times(_EPISODES[world]) == [_at(10, 45, 21)] * 2


def _ikers_next_file_carries_them(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    carriers = {
        arrival.key.stamp
        for arrival in episode.computers["iker"].arrived()
        if arrival.record.type == FILE_STAMPS and arrival.record.body.get("file") == episode.file
    }
    return carriers == {_at(10, 55)}


def _carried_stamp_times(episode: _Episode) -> list[dt.datetime]:
    for arrival in episode.computers["iker"].arrived():
        record = arrival.record
        if record.type == FILE_STAMPS and record.body.get("file") == episode.file:
            texts = record.body.get("stamps")
            assert isinstance(texts, list)
            return [decode_stamp(str(text)).stamped_at for text in texts]
    return []


def _0003_never_changes(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    assert episode.path is not None
    return episode.world.store.files[episode.path] == episode.content


def _every_computer_counts_0003_from(instant: dt.datetime) -> Handler:
    def holds(world: "Uc10World", _step: Step) -> bool:
        episode = _EPISODES[world]
        return all(_arrival(c, episode.file) == instant for c in episode.computers.values())

    return holds


def _pacha_asks_digicert(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    sectigo, digicert = episode.world.notaries
    file = episode.file
    return file is not None and sectigo.asked.count(file) == 1 and digicert.asked.count(file) == 2


def _0003_stays_pending_from_1040(world: "Uc10World", _step: Step) -> bool:
    """Olga's computer counts file 0003 from 10:40, marked stamp pending.

    The move to the later stamp once DigiCert answers is checked by
    ``test_a_file_with_one_stamp_asks_the_next_notary_and_counts_from_the_later_stamp``, since a
    Then step only reads.
    """
    episode = _EPISODES[world]
    assert episode.content is not None
    (stamp,) = last_line_of(episode.content).stamps
    olga = episode.computers["olga"]
    counted = None if episode.file is None else olga.store.accepted_with(episode.file)
    provisional = counted is not None and counted.provisional is Dating.ONE_STAMP
    from_1040 = _arrival(olga, episode.file) == _at(10, 40)
    return decode_stamp(stamp).stamped_at == _at(10, 40) and provisional and from_1040


def _the_witness_changes_nothing(world: "Uc10World", step: Step) -> bool:
    return _every_computer_counts_0003_from(_at(9, 55))(world, step)


GIVEN: Final[Mapping[str, Handler]] = {
    "the computer of Greta, a coordinator, is online": _greta_is_online,
    "no coordinator's computer is online": _no_coordinator_is_online,
    "only Sectigo answers when Iker's file 0003 goes up at 10:40": _only_sectigo_answers,
    "Olga's file 0007 went up at 9:55 with both stamps": _olgas_file_0007_went_up_with_both_stamps,
    "someone removed the stamps of 9:55 from a copy of file 0007": _a_copy_lost_its_stamps,
}
WHEN: Final[Mapping[str, Handler]] = {
    "at 10:40 no notary answers and Iker's file 0003 goes up marked stamp pending": (
        _no_notary_answers_and_0003_goes_up
    ),
    "Greta's computer receives file 0003 at 10:41": _greta_receives_0003_at_1041,
    "at 10:45 the notaries answer": _the_notaries_answer_at_1045,
    "at 10:45 the notaries answer with stamps dated 10:45:21": (_the_notaries_answer_at_1045),
    "file 0003 receives Sectigo's stamp of 10:40": _0003_receives_sectigos_stamp,
    "at 10:05 Greta's computer witnesses that copy": _greta_witnesses_the_copy_at_1005,
}
THEN: Final[Mapping[str, Handler]] = {
    "the three fields that file 0003 touches are provisional": _the_three_fields_are_provisional,
    "Greta's computer checks that its clock is right and witnesses file 0003 at once with that "
    "time": _greta_witnesses_0003_at_1041,
    "Iker's computer obtains the stamps of file 0003's fingerprint, dated 10:45:21": (
        _iker_obtains_the_stamps_of_104521
    ),
    "Iker's next file, at 10:55, carries those stamps": _ikers_next_file_carries_them,
    "file 0003 itself never changes": _0003_never_changes,
    "every computer counts file 0003 from 10:41, and the stamps of 10:45:21 only confirm that "
    "order": _every_computer_counts_0003_from(_at(10, 41)),
    "every computer counts file 0003 from 10:45:21": _every_computer_counts_0003_from(
        _at(10, 45, 21)
    ),
    "PACHA asks DigiCert, the next notary of the list, for the second stamp": (
        _pacha_asks_digicert
    ),
    "file 0003 stays marked stamp pending and counts provisionally from 10:40 until the second "
    "stamp arrives": _0003_stays_pending_from_1040,
    "the witness changes nothing, and file 0007 still counts from 9:55": (
        _the_witness_changes_nothing
    ),
}
