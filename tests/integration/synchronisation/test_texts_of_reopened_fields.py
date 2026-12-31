"""An answer that a later file brings back stays when its field opens again in the same exchange.

A coordinator restricted a field, and an act took the answers that lay in too wide a folder. When
the coordinator opens the field again, the author's computer sends an answer once more in a second
file. An exchange may bring that file and the opening together, and it blanks once before Annotation
hears the opening. The answer then waits for the blanking after the modules, because a text that
left the store never comes back (UC-43 V7; rows BL4 and HC14 of the design page). The answer also
waits while a restriction that a coordinator saved on this computer has not arrived, since PACHA may
take that act back.

Greta and Lena are coordinators, Nadia is an annotator, and Iker is a volunteer. The people are
invented.
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import datetime as dt
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

import pytest

from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.identifiers import ObservationFieldId, RecordId
from pacha.shared_kernel.records import Record, new_record_id
from pacha.synchronisation.exchange_store import ExchangeOutcome, FileState
from pacha.synchronisation.outgoing import Outgoing
from pacha.synchronisation.ports import CloudStoreUnreachableError
from pacha.synchronisation.records import MISPLACED_COPY_REMOVAL
from tests.support.blanked_records import (
    FIELD,
    OPEN_FIELD,
    FieldModule,
    FieldWorld,
    RefusesSome,
    counts_on,
    exchange,
    files_in,
    held_texts,
    places_with,
    removals_on,
    save,
    silent_beyond,
    take_out,
    texts_in,
)
from tests.support.exchange_world import PERSON, Computer, World, world_in
from tests.support.moved_answers import FieldRows
from tests.support.store_acts import Desk
from tests.support.store_room import grant_role

_HOUSE: Final = "the owner's house is the blue one"
_OTHER_FIELD: Final = ObservationFieldId(uuid.UUID("0190f2a4-0000-7000-8000-0000000000aa"))


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path) as world:
        yield world


@dataclass(frozen=True)
class _RestrictedField:
    """A field that Greta restricted, with an answer of Nadia's that the others blanked.

    The computers of Lena and Iker learn who reads the field from the records that arrive, as the
    core does. Nadia's computer never hears of the restriction, so it files answers for everyone.
    """

    world: World
    fields: FieldWorld
    answer: Record
    modules: Mapping[str, FieldModule]

    @classmethod
    def in_world(cls, world: World) -> Self:
        """Send the answer, restrict the field with an act on it, and exchange on every computer."""
        fields = FieldWorld(world)
        everyone = dict.fromkeys((FIELD, OPEN_FIELD), FieldReaders.EVERY_MEMBER)
        nadia = fields.computer("nadia", rows=FieldRows(everyone))
        greta = fields.computer("greta", coordinator=True)
        modules = {"lena": FieldModule(), "iker": FieldModule()}
        learners = [
            fields.computer(name, coordinator=name == "lena", rows=module.rows)
            for name, module in modules.items()
        ]
        for learner in learners:
            modules[learner.name].join(world, learner)
        answer = fields.answer(nadia, _HOUSE)
        exchange(world, nadia, greta, *learners)
        fields.restrict(greta, fields.blanking(greta, answer))
        exchange(world, *[greta] * 3, *learners)
        assert places_with(world, _HOUSE, greta, *learners) == []
        return cls(world, fields, answer, modules)

    def open_again(self) -> RecordId:
        """Open the field to every member on Greta's computer, and name the version's record."""
        greta = self.world.computers["greta"]
        self.fields.lift(greta)
        (opening,) = (each for each in greta.waiting() if each.type == "ObservationField")
        return opening.identifier

    def restriction_on(self, computer: Computer) -> Record:
        """Make a version, signed on a computer, that leaves the field to the coordinators."""
        # Nobody signs two versions of a field in one millisecond.
        self.world.advance()
        return self.fields.version(computer, FieldReaders.COORDINATORS_ONLY)

    def send_again(self) -> str:
        """Send the answer beside a message in Nadia's second file, and give the file's path."""
        nadia = self.world.computers["nadia"]
        save(
            nadia,
            self.answer,
            nadia.record("Message", field=str(OPEN_FIELD), text="the batteries are flat"),
        )
        exchange(self.world, nadia)
        (path,) = places_with(self.world, _HOUSE)
        return path


@pytest.mark.parametrize("beside", ["no version", "an earlier renaming", "a later rival that lost"])
def test_an_answer_stays_when_its_second_file_and_the_opening_of_its_field_arrive_together(
    world: World, beside: str
) -> None:
    field = _RestrictedField.in_world(world)
    greta, nadia, lena, iker = (world.computers[n] for n in ("greta", "nadia", "lena", "iker"))
    if beside == "an earlier renaming":
        # A renaming repeats the readers of the version before it.
        field.fields.restrict(greta)
        world.advance()
    field.fields.lift(greta)
    if beside == "a later rival that lost":
        world.advance()
        rival = field.fields.version(greta, FieldReaders.COORDINATORS_ONLY)
        save(greta, rival)
        for module in field.modules.values():
            module.rows.refused.add(rival.identifier)
    exchange(world, greta)
    later = field.fields.answer(nadia, _HOUSE, field.answer)
    second = field.send_again()

    exchange(world, iker, lena, lena)

    assert second in places_with(world, _HOUSE)
    assert [counts_on(computer, later) for computer in (iker, lena)] == [True, True]
    assert counts_on(lena, field.answer)
    assert MISPLACED_COPY_REMOVAL not in [record.type for record in lena.waiting()]
    assert removals_on(lena) == []


def test_a_rejected_copy_stays_when_the_opening_of_its_answers_field_arrives_with_it(
    world: World,
) -> None:
    field = _RestrictedField.in_world(world)
    greta, lena = world.computers["greta"], world.computers["lena"]
    field.fields.lift(greta)
    exchange(world, greta)
    second = field.send_again()
    # Only a coordinator in force removes a copy from the store.
    grant_role(lena.own, PERSON, Role.COORDINATOR)
    # Someone edits a copy of the file, so the copy fails its check and still holds the answer.
    edited = second.replace("-0002", "-0002-edited")
    world.store.files[edited] = world.store.files[second].replace(b"batteries", b"cards")

    exchange(world, lena, lena)

    assert files_in(lena, FileState.REJECTED) == [edited]
    assert edited in world.store.files
    assert removals_on(lena) == []


@pytest.mark.parametrize("stopped_by", ["a silent store", "a module that fails"])
def test_an_answer_of_a_field_opened_again_counts_after_an_exchange_that_stops(
    world: World, monkeypatch: pytest.MonkeyPatch, stopped_by: str
) -> None:
    field = _RestrictedField.in_world(world)
    greta, nadia, iker = (world.computers[name] for name in ("greta", "nadia", "iker"))
    field.fields.lift(greta)
    exchange(world, greta)
    later = field.fields.answer(nadia, _HOUSE, field.answer)
    exchange(world, nadia)
    received = set(world.store.files)
    save(greta, greta.record("Message", text="the batteries are flat"))
    exchange(world, greta)

    if stopped_by == "a silent store":
        with silent_beyond(world, monkeypatch, received):
            exchange(world, iker)
    else:
        with monkeypatch.context() as patch:
            patch.setattr(FieldModule, "handle", _fail)
            exchange(world, iker)
    stopped = iker.store.last_outcome(iker.key)
    exchange(world, iker, iker)

    assert stopped is ExchangeOutcome.STOPPED
    assert [counts_on(computer, later) for computer in (nadia, iker)] == [True, True]


def _fail(*_: object) -> None:
    reason = "the disk is full"
    raise OSError(reason)


@pytest.mark.parametrize(
    "version",
    [
        "restricted again",
        "for coordinators, experts and specialists",
        "refused at its arrival",
        "of another field",
        "unreadable",
    ],
)
def test_an_answer_leaves_at_once_beside_a_version_that_gives_no_member_its_field_back(
    world: World, version: str
) -> None:
    check = RefusesSome()
    world.acts = check
    field = _RestrictedField.in_world(world)
    greta, lena = world.computers["greta"], world.computers["lena"]
    if version == "restricted again":
        field.fields.restrict(greta)
    elif version == "for coordinators, experts and specialists":
        readers = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS
        save(greta, field.fields.version(greta, readers))
    elif version == "refused at its arrival":
        check.refused.add(field.open_again())
    else:
        named = _OTHER_FIELD if version == "of another field" else FIELD
        given = "Everybody" if version == "unreadable" else FieldReaders.EVERY_MEMBER.value
        save(greta, greta.record("ObservationField", field=str(named), readers=given))
    exchange(world, greta)
    field.send_again()

    exchange(world, lena)

    # The store's copy loses the answer in the exchange that accepts the file.
    assert places_with(world, _HOUSE, lena) == []


@pytest.mark.parametrize("opening", ["refused by Annotation", "followed by a restriction"])
def test_an_answer_leaves_after_the_modules_when_the_opening_beside_it_is_not_in_force(
    world: World, opening: str
) -> None:
    field = _RestrictedField.in_world(world)
    greta, lena, iker = (world.computers[name] for name in ("greta", "lena", "iker"))
    opened = field.open_again()
    if opening == "refused by Annotation":
        for module in field.modules.values():
            module.rows.refused.add(opened)
    else:
        # Nobody signs two versions of a field in one millisecond.
        world.advance()
        field.fields.restrict(greta)
    exchange(world, greta)
    field.send_again()

    exchange(world, iker, lena)
    held = held_texts(iker, _HOUSE)
    exchange(world, lena)

    # The modules judged the versions in the exchange that brought them, and the repair of Lena's
    # next exchange writes the store's copy.
    assert held == 0
    assert places_with(world, _HOUSE, iker, lena) == []


def test_an_answer_leaves_at_once_although_its_file_arrives_before_an_opening_long_judged(
    world: World,
) -> None:
    field = _RestrictedField.in_world(world)
    greta, lena = world.computers["greta"], world.computers["lena"]
    field.send_again()
    late = take_out(world, _HOUSE)
    field.fields.lift(greta)
    exchange(world, greta, lena)
    field.fields.restrict(greta)
    exchange(world, *[greta, lena] * 5)
    assert places_with(world, _HOUSE, lena) == []

    # The late file brings a message that lands before the last records that the module heard, so
    # the module has every record still to hear again.
    world.store.files.update(late)
    exchange(world, lena)

    assert places_with(world, _HOUSE, lena) == []


@pytest.mark.parametrize(
    "stopped", ["before the upload", "in the middle of the upload", "after it received first"]
)
def test_an_answer_stays_when_pacha_takes_back_a_restriction_that_never_left(
    world: World, monkeypatch: pytest.MonkeyPatch, stopped: str
) -> None:
    field = _RestrictedField.in_world(world)
    greta, nadia, lena = (world.computers[name] for name in ("greta", "nadia", "lena"))
    field.fields.lift(greta)
    exchange(world, greta)
    later = field.fields.answer(nadia, _HOUSE, field.answer)
    field.send_again()
    # The coordinators' computers also copy the answers that the opening moves.
    exchange(world, *[greta, lena] * 3)
    places = places_with(world, _HOUSE, lena)
    if stopped == "after it received first":
        # A record of another key makes Lena's computer receive before it sends (UC-10 E12.3).
        save(lena, nadia.record("Answer", value="Bebe"))
    desk = Desk(lena)
    desk.save("restrict_observation_field", field.restriction_on(lena))

    with monkeypatch.context() as patch:
        if stopped == "before the upload":
            patch.setattr(Outgoing, "send", _go_silent)
        else:
            world.store.cut_next_write = True
        desk.send()
    ended = lena.store.last_outcome(lena.key)
    exchange(world, *[lena, greta] * 2)

    assert ended is ExchangeOutcome.STOPPED
    assert field.modules["lena"].rows.readers[FIELD] is FieldReaders.EVERY_MEMBER
    assert places_with(world, _HOUSE, lena) == places != []
    assert counts_on(lena, later)
    assert removals_on(lena) == []


def _go_silent(*_: object) -> None:
    reason = "the store went silent"
    raise CloudStoreUnreachableError(reason)


def test_an_answer_stays_when_pacha_takes_back_the_first_restriction_of_its_field(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    fields, module = FieldWorld(world), FieldModule()
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True, rows=module.rows)
    module.join(world, lena)
    answer = fields.answer(nadia, _HOUSE)
    # Greta's restriction lost to a rival, and the act that she signed with it still counts.
    save(greta, fields.blanking(greta, answer))
    exchange(world, nadia, *[greta, lena] * 2)
    places = places_with(world, _HOUSE, lena)
    desk = Desk(lena)
    desk.save("restrict_observation_field", fields.version(lena, FieldReaders.COORDINATORS_ONLY))

    with monkeypatch.context() as patch:
        patch.setattr(Outgoing, "send", _go_silent)
        desk.send()
    exchange(world, lena, lena)

    assert len(places) == 2
    assert places_with(world, _HOUSE, lena) == places
    assert counts_on(lena, answer)


def test_an_answer_stays_when_a_restriction_goes_back_to_an_opening_that_waits_for_its_stamps(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    field = _RestrictedField.in_world(world)
    lena = world.computers["lena"]
    world.silence_notaries()
    save(lena, field.fields.version(lena, FieldReaders.EVERY_MEMBER))
    exchange(world, lena)
    world.silence_notaries(silent=False)
    second = field.send_again()
    desk = Desk(lena)
    desk.save("restrict_observation_field", field.restriction_on(lena))

    # The exchange brings the second file and then fails to send the restriction.
    save(lena, world.computers["nadia"].record("Answer", value="Bebe"))
    with monkeypatch.context() as patch:
        patch.setattr(Outgoing, "send", _go_silent)
        desk.send()
    exchange(world, *[lena] * 3)

    assert field.modules["lena"].rows.readers[FIELD] is FieldReaders.EVERY_MEMBER
    assert second in places_with(world, _HOUSE)
    assert removals_on(lena) == []


def test_an_answer_stays_when_the_arrival_check_refuses_the_restriction_of_its_field(
    world: World,
) -> None:
    check = RefusesSome()
    world.acts = check
    field = _RestrictedField.in_world(world)
    greta, lena = world.computers["greta"], world.computers["lena"]
    field.fields.lift(greta)
    exchange(world, greta)
    second = field.send_again()
    exchange(world, lena, lena)
    refused = field.restriction_on(lena)
    check.refused.add(refused.identifier)
    save(lena, refused)

    exchange(world, *[lena] * 3)

    assert second in places_with(world, _HOUSE)
    assert counts_on(lena, field.answer)
    assert removals_on(lena) == []


@pytest.mark.parametrize(
    "versions",
    ["one restriction", "a second version after it", "an opening dated two hours early"],
)
def test_an_answer_leaves_in_the_exchange_that_brings_the_stamps_of_its_fields_restriction(
    world: World, versions: str
) -> None:
    field = _RestrictedField.in_world(world)
    greta, lena = world.computers["greta"], world.computers["lena"]
    if versions == "an opening dated two hours early":
        # Until a source of the time answers, the computer's clock dates its records, and that
        # clock may be wrong (D-371, UC-10 E19).
        early = new_record_id(world.clock.now() - dt.timedelta(hours=2))
        opening = field.fields.version(greta, FieldReaders.EVERY_MEMBER)
        save(greta, opening.model_copy(update={"identifier": early}))
    else:
        field.fields.lift(greta)
    exchange(world, greta)
    second = field.send_again()
    exchange(world, lena, lena)

    # No other computer counts the restriction before its stamps, and a rival may still win.
    world.silence_notaries()
    save(lena, field.restriction_on(lena))
    if versions == "a second version after it":
        # The field may still go back to the readers that it had before the first of the two.
        save(lena, field.restriction_on(lena))
    exchange(world, lena, lena)
    waiting = second in places_with(world, _HOUSE)
    world.silence_notaries(silent=False)
    exchange(world, *[lena] * 3)

    assert waiting
    assert places_with(world, _HOUSE, lena) == []


@pytest.mark.parametrize(
    "waiting",
    [
        "for experts too",
        "for experts too, after a lost opening",
        "a deletion",
        "two versions of another field",
    ],
)
def test_an_answer_leaves_at_once_beside_a_waiting_version_that_gives_no_member_its_field_back(
    world: World, waiting: str
) -> None:
    field = _RestrictedField.in_world(world)
    greta, lena = world.computers["greta"], world.computers["lena"]
    if waiting == "for experts too, after a lost opening":
        field.modules["lena"].rows.refused.add(field.open_again())
        exchange(world, greta, lena)
        world.advance()
    world.silence_notaries()
    if waiting == "a deletion":
        # A rival won over the deletion, so the field stays restricted on Lena's computer.
        save(lena, lena.record("ObservationField", field=str(FIELD), version=3))
    elif waiting == "two versions of another field":
        save(lena, field.fields.version(lena, FieldReaders.EVERY_MEMBER, _OTHER_FIELD))
        world.advance()
        save(lena, field.fields.version(lena, FieldReaders.COORDINATORS_ONLY, _OTHER_FIELD))
    else:
        save(lena, field.fields.version(lena, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS))
    exchange(world, lena)
    world.silence_notaries(silent=False)
    field.send_again()

    exchange(world, lena)

    # No member may read the field before Lena's version or after it.
    assert places_with(world, _HOUSE, lena) == []


def test_no_act_takes_an_answers_copy_for_a_restriction_that_then_loses(world: World) -> None:
    field = _RestrictedField.in_world(world)
    greta, lena = world.computers["greta"], world.computers["lena"]
    field.fields.lift(greta)
    # Greta's computer copies the answer back into the shared folder.
    exchange(world, *[greta, lena] * 3)
    copies = places_with(world, _HOUSE)
    lost = field.restriction_on(lena)
    world.silence_notaries()
    save(lena, lost)
    exchange(world, lena, lena)

    # A rival reaches the store first, so Annotation refuses the restriction once it arrives.
    field.modules["lena"].rows.refused.add(lost.identifier)
    world.silence_notaries(silent=False)
    # An act that Lena's computer signed meanwhile would need these exchanges for its stamps.
    exchange(world, *[lena, greta] * 4)

    assert len(copies) == 1
    assert places_with(world, _HOUSE) == copies


def test_no_repair_uploads_an_answer_that_an_unjudged_opening_may_give_back(world: World) -> None:
    fields, module = FieldWorld(world), FieldModule()
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True, rows=module.rows)
    module.join(world, lena)
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia, lena)
    # Greta's computer never reads the file, so it sends no copy and Lena's keeps the answer.
    file = take_out(world, _HOUSE)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, *[greta] * 3)
    world.store.files.update(file)
    exchange(world, lena, lena)
    assert held_texts(lena, _HOUSE) > 0

    # The store loses the file while Greta opens the field and restricts it again.
    take_out(world, _HOUSE)
    fields.lift(greta)
    exchange(world, greta)
    fields.restrict(greta)
    exchange(world, greta, lena)

    assert [path for path in world.store.files if nadia.key[:16] in path] != []
    assert texts_in(world, _HOUSE) == []
