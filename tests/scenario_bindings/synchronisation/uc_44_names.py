"""The steps of UC-44 E13: two members took the same display name within minutes.

Each handler acts on the world of uc_44_world.py. Celia records two annotators who share a first
name, and each signs up on her own computer before either computer received the other's record.
The world's exchange then stamps each computer's file at the instant it sends, so the record
series puts the first sender's name first (D-933, D-1091). Every person and account is invented
(D-1082).
"""

import copy
import datetime as dt
import re
from typing import Final

from pacha.shared_kernel.dtos import PersonData
from pacha.shared_kernel.enumerations import Role, SynchronisationScope, SynchronisationTrigger
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.records import PERSON, PersonBody, read_body
from pacha.synchronisation.store import MembershipRows
from tests.acceptance.steps.scenario import Keyword
from tests.scenario_bindings.synchronisation.uc_44_world import (
    CELIA,
    INVITEES,
    ORGANISATION,
    SignUpWorld,
    Steps,
)
from tests.support.clock import START
from tests.support.founding import FoundingWorld
from tests.support.people import person_row

NAMES: Final = Steps(frozenset({"E13"}))
"""The handlers of UC-44 E13."""

_FIRST, _SECOND = "Laia Soler", "Laia Mir"
"""The two annotators, each a key of ``INVITEES``; the first writes the name first."""
_INDUCTION_DAY: Final = START.date() + dt.timedelta(days=1)
"""The day after Celia founds the organisation, when the volunteers sign up."""
_OTHER_VOLUNTEERS: Final = 10
"""The volunteers of the induction day beside the two annotators, twelve in all."""
_NEXT_EXCHANGE: Final = dt.timedelta(minutes=5)
"""How long after a sign-up its computer exchanges again. The scene's person files are at most this
old, so each computer exchanges at least this often (UC-44 E13)."""


def _at(clock_time: str) -> dt.datetime:
    """Give an instant of the induction day from a time such as «9:02», in UTC."""
    hour, minute = (int(part) for part in clock_time.split(":"))
    return dt.datetime.combine(_INDUCTION_DAY, dt.time(hour, minute), tzinfo=dt.UTC)


def _move_clock(computer: FoundingWorld, instant: dt.datetime) -> None:
    """Move a computer's trusted clock forward to an instant."""
    computer.clock.advance(instant - computer.clock.now())


def _counted_holder(computer: FoundingWorld, display_name: str) -> PersonId | None:
    """Give the holder of a display name whose record counts on a computer, as the store reads."""
    with computer.own.transaction() as connection:
        found = MembershipRows(connection).person_with_display_name(display_name)
    return None if found is None else found.id


@NAMES.step(
    Keyword.GIVEN,
    r'twelve volunteers sign up for "(.+)" between (\d+:\d+) and \d+:\d+ at an induction day',
)
def _twelve_volunteers(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == ORGANISATION
    # Celia records the second annotator first, so the second has the older identifier, and
    # only the record series puts the first annotator's name first (D-933).
    for name in (_SECOND, _FIRST):
        world.invite(name, Role.ANNOTATOR)
        world.share_with(name)
    # The ten other volunteers stand as recorded people only: none signs up or writes a name.
    for number in range(1, _OTHER_VOLUNTEERS + 1):
        volunteer = PersonData(
            full_name=f"Voluntaria {number}",
            contact=f"voluntaria.{number}@example.org",
            roles=frozenset({Role.ANNOTATOR}),
            specialty=frozenset(),
        )
        world.office.service.create_person(world.people[CELIA], volunteer)
    for name in (_FIRST, _SECOND):
        # Each computer reads the person files as they stand now, before either sign-up. On the
        # one store of the world, the file of the first would stop the name of the second (E6).
        laptop = world.computer(name, cloud=copy.deepcopy(world.office.cloud))
        _move_clock(laptop, _at(found[2]))


@NAMES.step(
    Keyword.GIVEN,
    r"each computer holds the person files only up to its last exchange, up to five minutes old",
)
def _each_computer_exchanged_last_at_the_start(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # Each computer reads its copy of the shared folder from that time, which holds the person
    # files that Celia wrote. No sign-up has reached any computer, by its record or by its file.
    for name in (_FIRST, _SECOND):
        assert _counted_holder(world.computer(name), INVITEES[name].display_name) is None


@NAMES.step(
    Keyword.WHEN, r'(Laia Soler|Laia Mir), an annotator, writes the display name "(.+)" at (.+)'
)
def _she_writes_the_name(world: SignUpWorld, found: re.Match[str]) -> None:
    name, display_name = found[1], found[2]
    _move_clock(world.computer(name), _at(found[3]))
    world.sign_up(name, display_name)


@NAMES.step(Keyword.THEN, r"neither computer stops the name")
def _neither_computer_stops_the_name(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    for name in (_FIRST, _SECOND):
        row = world.rows[name]
        assert row is not None, f"{name}'s computer recorded her sign-up"
        assert row["display_name"] == INVITEES[name].display_name
        assert world.results[name].roles == {Role.ANNOTATOR}


@NAMES.step(Keyword.WHEN, r"the records arrive")
def _the_records_arrive(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # The exchange that ended each sign-up sent its records at once, so the notaries stamped the
    # first annotator's file first. This exchange sends nothing and only receives.
    for name in (_FIRST, _SECOND):
        laptop = world.computer(name)
        assert world.waiting(name) == []
        laptop.clock.advance(_NEXT_EXCHANGE)
        laptop.service.synchronise(
            world.people[name], SynchronisationTrigger.CLOCK, SynchronisationScope.RECORDS_ONLY
        )


@NAMES.step(
    Keyword.THEN,
    r"PACHA counts the record of Laia Soler, which comes first in the record series, and not"
    r" that of Laia Mir",
)
def _the_first_record_counts(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    display_name = INVITEES[_FIRST].display_name
    for name in (_FIRST, _SECOND):
        assert _counted_holder(world.computer(name), display_name) == world.people[_FIRST], name


@NAMES.step(Keyword.WHEN, r"Laia Mir's PACHA starts next")
def _her_pacha_starts(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # A start catches the module's subscriber up from its checkpoint (C52 of D-1079).
    world.computer(_SECOND).bus.catch_up()


@NAMES.step(
    Keyword.THEN,
    r'PACHA tells her that another member already uses "(.+)" and asks her for another',
)
def _pacha_tells_her_of_the_clash(world: SignUpWorld, found: re.Match[str]) -> None:
    laptop = world.computer(_SECOND)
    assert laptop.service.get_display_name_conflict(world.people[_SECOND]) == found[1]


@NAMES.step(Keyword.WHEN, r'Laia Mir writes "(.+)"')
def _she_writes_another_name(world: SignUpWorld, found: re.Match[str]) -> None:
    world.computer(_SECOND).service.change_display_name(world.people[_SECOND], found[1])


@NAMES.step(Keyword.THEN, r'PACHA writes "(.+)" as a record signed with her computer\'s key')
def _the_new_name_is_a_signed_record(world: SignUpWorld, found: re.Match[str]) -> None:
    named = [
        record
        for record in world.waiting(_SECOND)
        if record.type == PERSON and read_body(PersonBody, record).display_name == found[1]
    ]
    assert [(record.author, record.key) for record in named] == [
        (world.people[_SECOND], world.key_of(_SECOND))
    ]


@NAMES.step(Keyword.THEN, r"her person record, her role as annotator and her key stay as they are")
def _the_rest_stays(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop, person = world.computer(_SECOND), world.people[_SECOND]
    before, now = world.rows[_SECOND], person_row(laptop, person)
    assert before is not None
    assert now is not None
    assert {**now, "display_name": None} == {**before, "display_name": None}
    result = laptop.service.get_sign_up_result(INVITEES[_SECOND].account, world.organisation)
    assert result == world.results[_SECOND]
    assert result.roles == {Role.ANNOTATOR}


@NAMES.step(Keyword.THEN, r"PACHA does not ask her again for the commitment")
def _no_second_sign_up(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # The new name writes her Person record alone, so no second sign-up and no second acceptance
    # of the commitment follow, and no clash is left to ask about (UC-44 E13.4).
    assert [record.type for record in world.waiting(_SECOND)] == [PERSON]
    laptop = world.computer(_SECOND)
    assert laptop.service.get_display_name_conflict(world.people[_SECOND]) is None
