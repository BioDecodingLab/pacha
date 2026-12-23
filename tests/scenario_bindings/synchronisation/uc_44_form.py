"""The steps of UC-44 V2 and E6: the form that a person leaves, declines or fills in wrong.

Each handler acts on the world of uc_44_world.py. Until the form passes, PACHA records nothing,
creates no key and copies nothing of the organisation (V2, E6). The window keeps what the person
typed after a refusal, since the core stores nothing of it, and the component tests of the sign-up
screens check the sentences (D-1047). V2 pends where Leo reads the commitment, which PACHA cannot
show on a computer that holds no record of the organisation (D-959).
"""

import re
from typing import Final

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.synchronisation.errors import DisplayNameInUse
from tests.acceptance.steps.scenario import Keyword
from tests.scenario_bindings.synchronisation.uc_44_checks import (
    assert_nothing_recorded,
    meet_refusal,
    monte_sol,
    organisations_found,
)
from tests.scenario_bindings.synchronisation.uc_44_world import (
    COMMITMENT,
    INVITEES,
    ORGANISATION,
    SignUpWorld,
    Steps,
    wait,
)
from tests.support.people import person_row, sign_up_request

FORM: Final = Steps(frozenset({"V2", "E6"}))
"""The handlers of UC-44 V2 and E6."""

_COMMITMENT_BEFORE_RECORDS: Final = (
    "a read of the commitment from the folder that was found: get_sign_up_prefill answers 404 on a"
    " computer that holds no record of the organisation, and no task on the board builds the read"
)


# V2: she withdraws before the record is saved, or declines the commitment -------------------


@FORM.step(Keyword.GIVEN, r'Adrián C\. has signed in and sees "(.+)"')
def _adrian_sees_the_organisation(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == ORGANISATION
    world.invite("Adrián", Role.ANNOTATOR)
    world.share_with("Adrián")
    world.found["Adrián"] = organisations_found(world, "Adrián", world.join_code)
    assert world.found["Adrián"] == [monte_sol(world)]


@FORM.step(
    Keyword.WHEN,
    r"Adrián stops before giving a display name, to ask Celia, a coordinator, which name"
    r" volunteers use",
)
@FORM.step(Keyword.WHEN, r"Adrián withdraws")
def _adrian_closes_the_form(world: SignUpWorld, found: re.Match[str]) -> None:
    del world, found
    # The form lives in the window until its last button, so leaving it calls no operation.


@FORM.step(Keyword.THEN, r"nothing is recorded")
def _nothing_recorded_for_adrian(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert_nothing_recorded(world.computer("Adrián"))


@FORM.step(Keyword.WHEN, r"Adrián signs up again later")
def _adrian_returns(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # He has pasted no code yet at this second start.
    world.found["Adrián"] = organisations_found(world, "Adrián")


@FORM.step(
    Keyword.THEN,
    r"PACHA asks him first for the join code and keeps nothing of his first attempt",
)
def _adrian_starts_afresh(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Adrián")
    # A code kept from his first attempt would open the organisation's folder now.
    assert world.found["Adrián"] == []
    assert laptop.service.get_signed_in_person() is None
    assert_nothing_recorded(laptop)


@FORM.step(
    Keyword.WHEN,
    r"on another day Leo Navas, a new volunteer, gives his names, reads the organisation's"
    r" commitment and declines it",
)
def _leo_declines_the_commitment(world: SignUpWorld, found: re.Match[str]) -> None:
    world.invite("Leo", Role.ANNOTATOR)
    world.share_with("Leo")
    leo, laptop = INVITEES["Leo"], world.computer("Leo")
    assert organisations_found(world, "Leo", world.join_code) == [monte_sol(world)]
    # Landing Celia's records first, as the other flows do, would hide the gap: the last step says
    # that nothing of the organisation reaches his laptop.
    try:
        form = laptop.service.get_sign_up_prefill(leo.account, world.organisation)
    except UnknownIdentifierError:
        wait(found, _COMMITMENT_BEFORE_RECORDS)
    assert form.commitment_text == COMMITMENT, "he declines the text that his organisation wrote"
    answers = sign_up_request(
        world.organisation, full_name=leo.full_name, display_name=leo.display_name
    )
    declined = answers.model_copy(update={"commitment_accepted": False})
    # His screen has no button for a declined form, so this request reaches the core only from a
    # window that fails, and the core refuses it all the same.
    meet_refusal(
        world,
        "Leo",
        laptop,
        InvalidInputError,
        lambda: laptop.service.sign_up(leo.account, declined),
    )


@FORM.step(Keyword.THEN, r"PACHA treats the decline as withdrawing")
def _the_decline_withdraws(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert "commitment" in str(world.refused["Leo"])
    assert world.computer("Leo").service.get_signed_in_person() is None


@FORM.step(
    Keyword.THEN,
    r"PACHA records nothing, creates no key and copies nothing of the organisation to his laptop",
)
def _nothing_recorded_for_leo(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert_nothing_recorded(world.computer("Leo"))


# E6: an empty full name, or a display name already in use -----------------------------------


@FORM.step(Keyword.GIVEN, r'Nuria, an expert, uses the display name "(.+)" in "(.+)"')
def _nuria_uses_a_name(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[2] == ORGANISATION
    world.invite("Nuria", Role.EXPERT)
    world.share_with("Nuria")
    world.copy_records("Nuria")
    world.sign_up("Nuria", found[1])


@FORM.step(Keyword.WHEN, r'Sara Quiles signs up and gives the display name "(.+)", a nickname')
def _sara_gives_a_used_name(world: SignUpWorld, found: re.Match[str]) -> None:
    world.invite("Sara", Role.ANNOTATOR)
    world.share_with("Sara")
    world.copy_records("Sara")
    _refuse_display_name(world, "Sara", found[1])


def _refuse_display_name(world: SignUpWorld, name: str, display_name: str) -> None:
    """Sign a person up with a display name that a member already uses, which PACHA refuses."""
    laptop, invitee = world.computer(name), INVITEES[name]
    request = sign_up_request(
        world.organisation, full_name=invitee.full_name, display_name=display_name
    )
    meet_refusal(
        world,
        name,
        laptop,
        DisplayNameInUse,
        lambda: laptop.service.sign_up(invitee.account, request),
    )


@FORM.step(
    Keyword.THEN,
    r"PACHA says that a member already uses that display name and keeps what Sara entered",
)
def _the_name_is_taken(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert isinstance(world.refused["Sara"], DisplayNameInUse)
    row = person_row(world.computer("Sara"), world.people["Sara"])
    assert row is not None, "her computer holds the record that Celia made"
    assert row["display_name"] is None, "the refused name stays in the form alone"


@FORM.step(Keyword.WHEN, r'Sara gives the display name "(.+)"')
def _sara_gives_a_free_name(world: SignUpWorld, found: re.Match[str]) -> None:
    world.sign_up("Sara", found[1])


@FORM.step(Keyword.THEN, r"PACHA accepts the name")
def _the_name_is_accepted(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    _assert_signed_up(world, "Sara", frozenset({Role.ANNOTATOR}))
    row = world.rows["Sara"]
    assert row is not None
    assert row["display_name"] == INVITEES["Sara"].display_name


@FORM.step(
    Keyword.WHEN,
    r'Teo, whom nobody invited in PACHA, signs up the same week and leaves "Tu nombre completo"'
    r" empty",
)
def _teo_leaves_his_name_empty(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # Celia shared the folder from the storage itself, so no record of Teo's exists (UC-44 E2).
    world.share_with("Teo")
    world.copy_records("Teo")
    laptop, teo = world.computer("Teo"), INVITEES["Teo"]
    request = sign_up_request(world.organisation, full_name="", display_name=teo.display_name)
    meet_refusal(
        world,
        "Teo",
        laptop,
        InvalidInputError,
        lambda: laptop.service.sign_up(teo.account, request),
    )


@FORM.step(
    Keyword.THEN,
    r"PACHA says that the full name is missing and that a first name and a surname are enough",
)
def _the_full_name_is_missing(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert "full name" in str(world.refused["Teo"])
    assert not world.computer("Teo").secrets.private_keys


@FORM.step(Keyword.WHEN, r"Teo writes a first name and a surname")
def _teo_writes_his_name(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    teo = INVITEES["Teo"]
    world.sign_up("Teo", teo.display_name, full_name=teo.full_name)


@FORM.step(Keyword.THEN, r"PACHA accepts the full name")
def _the_full_name_is_accepted(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # Nobody gave Teo a role, so he waits for one (UC-44 E2.2).
    _assert_signed_up(world, "Teo", frozenset())
    row = world.rows["Teo"]
    assert row is not None
    assert row["full_name"] == INVITEES["Teo"].full_name


def _assert_signed_up(world: SignUpWorld, name: str, roles: frozenset[Role]) -> None:
    """Check that a person's sign-up ended with the roles that a coordinator gave her."""
    laptop = world.computer(name)
    result = laptop.service.get_sign_up_result(INVITEES[name].account, world.organisation)
    assert result == world.results[name]
    assert result.roles == roles
