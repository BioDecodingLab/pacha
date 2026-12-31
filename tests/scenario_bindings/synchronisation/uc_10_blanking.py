"""The steps of UC-10 V8 and of the last case of E17, in which a record loses its text.

Each computer runs a real Field register beside its exchange, so Bruno's answer protects the
station by the Field register's own rule (D-949), and the blanking reads that protection. The
station of the scene stands for CAM09. Every step's text is the feature file's.

The step «Greta's computer is the first coordinator's computer to synchronise» runs the exchanges
that the scenario narrates after it, and the steps that follow only read what each one left.

In the last case of E17 someone copies back a file whose answer Greta blanked. The step opens an
episode of its own, with the field, its restriction and the blanking before the copy.

The blanking of V7 needs a scene with a dataset version and a packed week, so uc_10_erasure.py
runs that flow up to it and gives the reason (``_BLANKING_WAITS``).
"""

import datetime as dt
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.field_register.rules import generalise_protected
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.enumerations import FolderKind, NoticeKind, Role
from pacha.shared_kernel.files import from_column
from pacha.synchronisation.blanked_lines import listed_lines_of
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.records import MISPLACED_COPY_REMOVAL, RECORD_BLANKING
from tests.acceptance.steps.scenario import Step
from tests.support.blanked_records import (
    GRETA,
    FieldWorld,
    StationWorld,
    copy_of,
    held_texts,
    save,
    texts_in,
)
from tests.support.clock import START
from tests.support.desktop_shell import shell_in
from tests.support.exchange_world import PERSON, Computer
from tests.support.notice_audience import FakeAudience
from tests.support.plain_copies import contents_in_the_clear
from tests.support.store_room import grant_role

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

BLANKING_FLOWS: Final = frozenset({"V8"})
"""The flows of UC-10 whose steps this module performs whole; E17 borrows its last ones."""
_SATURDAY: Final = START.replace(hour=9, minute=0) + dt.timedelta(days=5)
_DEN: Final = "a den under the bridge"

type Handler = Callable[["Uc10World", Step], bool]


@dataclass
class BlankingEpisode:
    """The station's computers and what each exchange left in the store.

    Attributes:
        stations: The station and the store.
        greta: The coordinator's computer.
        laptops: The laptops of Nadia, Iker and Bruno, in that order.
        away: A laptop that copies the position and never synchronises again.
        fine: The station's position at about 1 km, as its first record holds it.
        backup: The backup of Nadia's computer, made before the blanking.
        writes: Each write of Greta's exchange after Bruno's answer: whether the file holds the
            act, and whether the store still held the position before the write.
    """

    stations: StationWorld
    greta: Computer
    laptops: tuple[Computer, ...]
    away: Computer
    fine: str
    backup: Path | None = None
    writes: list[tuple[bool, bool]] = field(default_factory=list)

    def exchange(self, *computers: Computer) -> None:
        """Run one exchange on each computer, some minutes apart."""
        for computer in computers:
            self.stations.world.advance()
            computer.synchronise()

    def coarse(self) -> Position:
        """Give the station's position at about 11 km."""
        return generalise_protected(_position(self.fine))


def _position(text: str) -> Position:
    read = from_column(Position, text)
    assert isinstance(read, Position)  # nosec B101 # The column holds a position.
    return read


def _episode(world: "Uc10World") -> BlankingEpisode:
    assert world.blanking is not None  # nosec B101 # The first Given sets it.
    return world.blanking


def _the_station_is_ordinary(world: "Uc10World", _step: Step) -> bool:
    world.open_episode(START)
    stations = world.keep_open(StationWorld.open(world.world))
    laptops = tuple(stations.computer(name) for name in ("nadia", "iker", "bruno"))
    episode = BlankingEpisode(
        stations,
        stations.computer("greta", coordinator=True),
        laptops,
        stations.computer("away"),
        stations.fine_position(),
    )
    world.blanking = episode
    save(episode.greta, *stations.placed())
    episode.exchange(episode.greta, *laptops, episode.away)
    return all(stations.position_on(laptop) == (episode.fine, False) for laptop in laptops)


def _the_laptops_hold_the_file(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    nadia = episode.laptops[0]
    episode.backup = copy_of(nadia.folder, nadia.folder.parent / "backup")
    copies = [held_texts(laptop, episode.fine) for laptop in episode.laptops]
    return bool(texts_in(episode.stations.world, episode.fine)) and all(copies)


def _bruno_names_a_sensitive_species(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    bruno = episode.laptops[2]
    save(bruno, episode.stations.sighting())
    episode.exchange(bruno)
    return True


def _the_station_is_protected(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    _, protected = episode.stations.position_on(episode.laptops[2])
    return protected


def _greta_synchronises_first(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    store = episode.stations.world.store
    write = store.write_file

    def noted(path: str, content: bytes) -> None:
        held = bool(texts_in(episode.stations.world, episode.fine))
        episode.writes.append((RECORD_BLANKING.encode() in content, held))
        write(path, content)

    store.write_file = noted  # type: ignore[method-assign]  # The steps read the writes' order.
    try:
        episode.exchange(episode.greta, episode.greta)
    finally:
        store.write_file = write  # type: ignore[method-assign]  # The store writes as before.
    episode.exchange(*episode.laptops)
    return True


def _greta_signs_the_act(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    acts = [
        item.record for item in episode.laptops[0].arrived() if item.record.type == RECORD_BLANKING
    ]
    named = {str(name) for act in acts for name in _names(act.body["records"])}
    held = {
        str(record.identifier)
        for record in episode.stations.placed()
        if record.type == "Station" and episode.fine == record.body["generalised_position"]
    }
    return [act.key for act in acts] == [episode.greta.key] and named == held


def _names(value: object) -> list[object]:
    return list(value) if isinstance(value, list) else []


def _the_act_goes_up_first(world: "Uc10World", _step: Step) -> bool:
    writes = _episode(world).writes
    act = next(number for number, (is_act, _) in enumerate(writes) if is_act)
    # The store still held the position when the act went up, and a later write took it away.
    return writes[act][1] and len(writes) > act + 1 and not writes[-1][0]


def _the_laptops_replace_their_copies(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    copies = [held_texts(laptop, episode.fine) for laptop in episode.laptops]
    return copies == [0, 0, 0] and texts_in(episode.stations.world, episode.fine) == []


def _nadia_sees_the_coarser_position(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    position, protected = episode.stations.position_on(episode.laptops[0])
    return protected and _position(position) == episode.coarse()


def _the_old_copies_keep_the_position(world: "Uc10World", _step: Step) -> bool:
    episode = _episode(world)
    assert episode.backup is not None  # nosec B101 # The second Given makes the backup.
    kept = contents_in_the_clear(episode.backup).values()
    position = episode.fine.replace('"', '\\"').encode()
    return held_texts(episode.away, episode.fine) > 0 and any(position in data for data in kept)


# E17: someone copies back a file whose answer a coordinator blanked --------------------------


def someone_copies_back_a_blanked_original(world: "Uc10World", _step: Step) -> bool:
    """Blank Iker's answer on every computer, then put the original of its file back."""
    world.open_episode(_SATURDAY)
    fields = FieldWorld(world.world)
    iker, nadia = fields.computer("iker"), fields.computer("nadia")
    greta = fields.computer("greta", coordinator=True)
    world.computers.update(iker=iker, nadia=nadia, greta=greta)
    folder = world.world.root / "greta-shell"
    folder.mkdir()
    world.shell = world.keep_open(shell_in(folder))
    audience = FakeAudience(coordinator_set=frozenset({GRETA}))
    greta.bus.subscribe(DesktopShellSubscriber(world.shell.own, audience).subscriber)
    answer = fields.answer(iker, _DEN)
    _exchange(world, iker, greta, nadia, iker)
    (original,) = texts_in(world.world, _DEN)
    whole = world.world.store.files[original]
    fields.restrict(greta, fields.blanking(greta, answer))
    _exchange(world, greta, greta, greta, iker, nadia)
    world.sent_paths, world.sent["blanked"] = (original,), [answer]
    # The blanking replayed Greta's records, which hold no grant, so the role that the removal
    # reads (D-190) comes back only now. Each exchange of this world runs for PERSON.
    grant_role(greta.own, PERSON, Role.COORDINATOR)
    # The copy takes a name of Saturday, as the storage gives it when someone copies the file.
    world.forged_path = original.replace("-0001.jsonl", "-0001 (1).jsonl")
    world.world.store.write_file(world.forged_path, whole)
    # Greta's computer removes the copy in the first exchange and reads its own record of the
    # removal in the second.
    _exchange(world, nadia, greta, greta, nadia)
    return True


def _exchange(world: "Uc10World", *computers: Computer) -> None:
    for computer in computers:
        world.world.advance()
        computer.synchronise()


def _greta_removes_the_whole_copy(world: "Uc10World", _step: Step) -> bool:
    removals = [
        item.record.body
        for item in world.computers["greta"].arrived()
        if item.record.type == MISPLACED_COPY_REMOVAL
    ]
    left = [path for path in texts_in(world.world, _DEN) if not path.startswith("coordinators/")]
    return (
        world.forged_path not in world.world.store.files
        and left == []
        and [removal["found_in"] for removal in removals] == [FolderKind.SHARED_FOLDER.value]
    )


def _the_coordinators_hear_of_the_removal(world: "Uc10World", _step: Step) -> bool:
    notices = world.shell.service.list_notices(GRETA, None)
    told = [json.loads(n.text or "{}") for n in notices if n.kind is NoticeKind.COPY_REMOVED]
    return [(body["computer_key"], body["number"]) for body in told] == [
        (world.computers["iker"].key, 1)
    ]


def _the_blanked_copy_counts(world: "Uc10World", _step: Step) -> bool:
    (original,), (answer,) = world.sent_paths, world.sent["blanked"]
    rows = [world.computers[name].store.file_at(original) for name in ("greta", "nadia")]
    lines = listed_lines_of(world.world.store.files[original])
    # Nadia reads no answer to the restricted field, and Greta reads it from the coordinators'
    # folder, so the blanked file still counts beside the copy of its answer.
    readers = [
        name
        for name in ("greta", "nadia")
        if answer.identifier in {i.record.identifier for i in world.computers[name].arrived()}
    ]
    return (
        all(row is not None and row.state is FileState.ACCEPTED for row in rows)
        and [line.is_blanked for line in lines] == [True]
        and readers == ["greta"]
    )


GIVEN: Final[Mapping[str, Handler]] = {
    "station CAM09 has been ordinary all season, so every member other than a coordinator sees "
    "it at about 1 km": _the_station_is_ordinary,
    "that position sits in a record file in the shared folder, copied by the laptops of Nadia, "
    "Iker and Bruno, annotators": _the_laptops_hold_the_file,
}
WHEN: Final[Mapping[str, Handler]] = {
    "on 14 March Bruno answers Leopardus pardinoides, a sensitive species, on a sequence from "
    "CAM09": _bruno_names_a_sensitive_species,
    "Greta's computer is the first coordinator's computer to synchronise after that answer": (
        _greta_synchronises_first
    ),
}
THEN: Final[Mapping[str, Handler]] = {
    "PACHA protects station CAM09 and writes its position at about 11 km from then on": (
        _the_station_is_protected
    ),
    "Greta's computer signs an act that blanks every earlier record that holds CAM09's position "
    "at about 1 km": _greta_signs_the_act,
    "Greta's computer uploads the act before the blanked copies": _the_act_goes_up_first,
    "at their next synchronisation the three laptops replace their copies": (
        _the_laptops_replace_their_copies
    ),
    "Nadia's laptop then shows CAM09 only at about 11 km": _nadia_sees_the_coarser_position,
    "a laptop that never synchronises again, and a backup made before the blanking, keep the "
    "old position": _the_old_copies_keep_the_position,
}
E17_THEN: Final[Mapping[str, Handler]] = {
    "Greta's computer finds the blanked text in it and removes the copy from Drive at once": (
        _greta_removes_the_whole_copy
    ),
    "PACHA tells the coordinators": _the_coordinators_hear_of_the_removal,
    "the blanked copy counts": _the_blanked_copy_counts,
}
"""The last steps of E17, whose notice shares its text with the notices of other flows."""
