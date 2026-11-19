"""The rules of deleting, anonymising and renaming a person, and of choosing a language.

The tests cover the boundary between what leaves a person deletable and what points at her
(UC-36 E2), the states in which anonymising refuses (UC-36 E7), a clash of display names
(UC-44 E13) and the key that signs a person's own change (D-1047, D-1119).
"""

import uuid
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import FolderKind, InterfaceLanguage, PersonStatus
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.synchronisation import domain, errors, records
from pacha.synchronisation.domain import Organisation, Person, PersonFile
from pacha.synchronisation.ports import SigningKeyMissingError
from tests.support.clock import FakeClock
from tests.support.founding import SHARED, FoundingWorld
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    NUNO,
    RODENTS,
    SELMA,
    add_person,
    arrive_record,
    deliver,
    founded_world,
    hand_in,
    joining_world,
    key_of,
    maker_of,
    name_person,
    organisation_of,
    person_row,
    record_by,
    set_inactive,
    sign_up_request,
)

_PERSON = PersonId(uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90"))
_OTHER = PersonId(uuid.UUID("1d2e3f40-5a6b-4c7d-8e9f-a0b1c2d3e4f5"))
_KEY = ComputerKeyId("ab" * 32)
_STAY_INACTIVE = PersonChanges(
    roles_to_grant=(), roles_to_remove=frozenset(), specialty=None, status=PersonStatus.INACTIVE
)
_ORGANISATION = OrganisationId(uuid.UUID("0b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f"))
_TYPES = st.sampled_from(
    [records.PERSON, records.COMPUTER_KEY_REGISTRATION, records.ROLE_GRANT, "Answer", "Import"]
)
# The acts that write a Person record about her, with the fields each act fills and whether the
# record leaves her deletable. She writes the first three herself; a coordinator writes the rest,
# even when she is that coordinator (UC-36 E2).
_ACTS: dict[str, tuple[dict[str, object], bool]] = {
    "her sign-up": ({"display_name": "Nuno P.", "language": InterfaceLanguage.SPANISH}, True),
    "her rename": ({"display_name": "Nuno Paredes"}, True),
    "her language": ({"language": InterfaceLanguage.ENGLISH}, True),
    "a specialty set": ({"specialties": frozenset({RODENTS})}, False),
    "a status set": ({"status": PersonStatus.INACTIVE}, False),
    "an anonymisation": ({"anonymised": True}, False),
}


def _body_of(record_type: str, about: PersonId, acts: frozenset[str]) -> dict[str, JsonValue]:
    if record_type != records.PERSON:
        return {"person": str(about)}
    fields: dict[str, object] = {}
    for act in acts:
        fields.update(_ACTS[act][0])
    body = records.PersonBody.model_validate(
        {"person": about, "organisation": _ORGANISATION, **fields}, strict=False
    )
    return body.model_dump(mode="json")


def _record_of(record_type: str, about: PersonId, acts: frozenset[str]) -> Record:
    return make_record(
        FakeClock(),
        record_type=record_type,
        version=1,
        author=_PERSON,
        key=_KEY,
        body=_body_of(record_type, about, acts),
        superseded_record=None,
    )


@given(
    record_type=_TYPES | st.text(min_size=1, max_size=12), about=st.sampled_from([_PERSON, _OTHER])
)
def test_only_her_own_sign_up_and_her_keys_leave_her_deletable(
    record_type: str, about: PersonId
) -> None:
    record = _record_of(record_type, about, frozenset({"her sign-up"}))
    own_record = record_type == records.PERSON and about == _PERSON

    points = domain.points_beyond_sign_up(record, _PERSON)

    assert points is not (own_record or record_type == records.COMPUTER_KEY_REGISTRATION)


@given(acts=st.frozensets(st.sampled_from(sorted(_ACTS)), min_size=1))
@example(acts=frozenset({"a specialty set"}))
@example(acts=frozenset({"a status set"}))
@example(acts=frozenset({"an anonymisation"}))
def test_a_person_record_about_her_leaves_her_deletable_only_with_her_name_or_language_alone(
    acts: frozenset[str],
) -> None:
    record = _record_of(records.PERSON, _PERSON, acts)

    points = domain.points_beyond_sign_up(record, _PERSON)

    assert points is not all(_ACTS[act][1] for act in acts)


def _value(world: FoundingWorld, person: PersonId, column: str) -> object:
    row = person_row(world, person)
    assert row is not None, f"{person} has no row"
    return row[column]


def _names_of(person: Person) -> tuple[str | None, str | None, str | None, bool]:
    return person.full_name, person.contact, person.display_name, person.anonymised


def _organisation(clock: FakeClock) -> Organisation:
    return Organisation.create("Bosque Alto", clock=clock)


def test_an_active_person_is_not_anonymised() -> None:
    clock = FakeClock()
    person = _organisation(clock).enrol(
        "Nuno Paredes", "Nuno P.", InterfaceLanguage.ENGLISH, clock=clock
    )

    with pytest.raises(ValueError, match="inactive"):
        person.anonymise(maker=records.RecordMaker(clock, _KEY), author=_OTHER)

    assert (person.full_name, person.display_name, person.anonymised) == (
        "Nuno Paredes",
        "Nuno P.",
        False,
    )


def test_anonymising_blanks_four_fields_and_makes_the_person_and_blanking_records() -> None:
    clock = FakeClock()
    person = _organisation(clock).enrol(
        "Nuno Paredes", "Nuno P.", InterfaceLanguage.ENGLISH, clock=clock
    )
    person.contact = "nuno.paredes@example.org"
    person.status = PersonStatus.INACTIVE

    made = person.anonymise(maker=records.RecordMaker(clock, _KEY), author=_OTHER)

    assert _names_of(person) == (None, None, None, True)
    assert [record.type for record in made] == [records.PERSON, records.BLANKING_ACT]
    assert made[0].body["anonymised"] is True
    assert made[0].body["display_name"] is None
    assert {record.author for record in made} == {_OTHER}


@pytest.mark.parametrize("name", ["", " ", "\t\n"])
def test_a_blank_display_name_is_refused(name: str) -> None:
    clock = FakeClock()
    person = _organisation(clock).enrol(
        "Nuno Paredes", "Nuno P.", InterfaceLanguage.ENGLISH, clock=clock
    )

    with pytest.raises(ValueError, match="blank"):
        person.rename(name)

    assert person.display_name == "Nuno P."


def test_a_one_letter_display_name_is_taken() -> None:
    clock = FakeClock()
    person = _organisation(clock).enrol(
        "Nuno Paredes", "Nuno P.", InterfaceLanguage.ENGLISH, clock=clock
    )

    assert person.rename("N").display_name == "N"


def test_an_organisation_removes_only_its_own_members() -> None:
    clock = FakeClock()
    person = _organisation(clock).enrol(
        "Nuno Paredes", "Nuno P.", InterfaceLanguage.ENGLISH, clock=clock
    )
    other = _organisation(clock)

    with pytest.raises(ValueError, match="no member"):
        other.remove_member(person, maker=records.RecordMaker(clock, _KEY), author=_OTHER)


def test_a_person_file_gives_the_erasure_of_its_own_folder() -> None:
    files = sorted(PersonFile(_PERSON, folder) for folder in reversed(domain.PERSON_FILE_FOLDERS))

    erasures = [file.destroy() for file in files]

    assert [(erasure.person, erasure.folder) for erasure in erasures] == [
        (_PERSON, FolderKind.COORDINATORS_FOLDER),
        (_PERSON, FolderKind.SHARED_FOLDER),
    ]


def _signed_up(founder: FoundingWorld, guest: FoundingWorld, coordinator: PersonId) -> PersonId:
    """Let Iris sign up on the guest computer, and keep her records on the founder's computer."""
    iris = add_person(founder, coordinator, IRIS)
    deliver(founder, guest)
    guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(guest)))
    deliver(guest, founder)
    for record in guest.outbox.records_for(SHARED):
        if record.author == iris:
            arrive_record(founder, record.model_copy(update={"verdict": Verdict.COUNTS}))
    return iris


def test_a_person_who_only_signed_up_is_deleted(tmp_path: Path) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "guest").mkdir()
    with (
        founded_world(tmp_path / "founder") as (founder, coordinator),
        joining_world(tmp_path / "guest", founder) as guest,
    ):
        iris = _signed_up(founder, guest, coordinator)

        founder.service.delete_person(coordinator, iris)

        assert person_row(founder, iris) is None


@pytest.mark.parametrize("verdict", [Verdict.COUNTS, Verdict.NOT_COUNTED])
def test_one_answer_beyond_her_sign_up_keeps_her(tmp_path: Path, verdict: Verdict) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "guest").mkdir()
    with (
        founded_world(tmp_path / "founder") as (founder, coordinator),
        joining_world(tmp_path / "guest", founder) as guest,
    ):
        iris = _signed_up(founder, guest, coordinator)
        answer = record_by(founder, iris, "Answer", {"value": "Tapirus terrestris"})
        reason = (
            None if verdict is Verdict.COUNTS else "the record arrived after its key's revocation"
        )
        arrive_record(founder, answer.model_copy(update={"verdict": verdict, "reason": reason}))

        with pytest.raises(errors.PersonHoldsRecords):
            founder.service.delete_person(coordinator, iris)

        assert person_row(founder, iris) is not None


def test_the_last_coordinator_who_holds_an_answer_is_kept_for_her_records_first(
    tmp_path: Path,
) -> None:
    # Both X1 and X3 of delete_person hold here, and the design lists X1 first (UC-36 E2, E9).
    with founded_world(tmp_path) as (world, coordinator):
        answer = record_by(world, coordinator, "Answer", {"value": "Tapirus terrestris"})
        arrive_record(world, answer.model_copy(update={"verdict": Verdict.COUNTS}))

        with pytest.raises(errors.PersonHoldsRecords):
            world.service.delete_person(coordinator, coordinator)

        assert person_row(world, coordinator) is not None


def test_a_coordinator_who_holds_an_answer_and_deletes_herself_is_kept_for_her_records_first(
    tmp_path: Path,
) -> None:
    # Selma is a second active coordinator, so X1 and X2 of delete_person both hold here, and the
    # design lists X1 first (UC-36 E2, E6).
    with founded_world(tmp_path) as (world, coordinator):
        add_person(world, coordinator, SELMA)
        answer = record_by(world, coordinator, "Answer", {"value": "Tapirus terrestris"})
        arrive_record(world, answer.model_copy(update={"verdict": Verdict.COUNTS}))

        with pytest.raises(errors.PersonHoldsRecords):
            world.service.delete_person(coordinator, coordinator)

        assert person_row(world, coordinator) is not None


def test_a_deletion_leaves_the_person_files_until_its_records_arrive(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        nuno = add_person(world, coordinator, NUNO)
        files = {path for path in world.cloud.files if str(nuno) in path}

        world.service.delete_person(coordinator, nuno)

        assert len(files) == 2
        assert files <= set(world.cloud.files)


def test_an_anonymised_person_is_not_found_by_her_former_display_name(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        nuno = add_person(world, coordinator, NUNO)
        name_person(world, coordinator, nuno, "Nuno P.")
        set_inactive(world, coordinator, nuno)
        world.service.anonymise_person(coordinator, nuno)

        world.service.change_display_name(coordinator, "Nuno P.")

        assert _value(world, coordinator, "display_name") == "Nuno P."


def test_two_members_with_one_name_and_she_asks_for_it_again(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        nuno = add_person(world, coordinator, NUNO)
        # Both took «Ana Q.» within minutes (UC-44 E13), so she writes another.
        name_person(world, coordinator, nuno, "Ana Q.")

        with pytest.raises(errors.DisplayNameInUse):
            world.service.change_display_name(coordinator, "Ana Q.")
        world.service.change_display_name(coordinator, "Ana Quispe")

        assert _value(world, coordinator, "display_name") == "Ana Quispe"


def test_she_may_write_the_name_that_only_she_holds(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        world.service.change_display_name(coordinator, "Ana Q.")

        assert _value(world, coordinator, "display_name") == "Ana Q."


def test_a_rename_needs_her_own_key_on_this_computer(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        nuno = add_person(world, coordinator, NUNO)
        name_person(world, coordinator, nuno, "Nuno P.")

        with pytest.raises(SigningKeyMissingError):
            world.service.change_display_name(nuno, "Nuno Paredes")

        assert _value(world, nuno, "display_name") == "Nuno P."


def test_her_rename_on_her_own_computer_is_signed_by_her_key(tmp_path: Path) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "guest").mkdir()
    with (
        founded_world(tmp_path / "founder") as (founder, coordinator),
        joining_world(tmp_path / "guest", founder) as guest,
    ):
        iris = _signed_up(founder, guest, coordinator)
        before = len(guest.outbox.records_for(SHARED))

        guest.service.change_display_name(iris, "Iris C.")

        (made,) = guest.outbox.records_for(SHARED)[before:]
        assert (made.author, made.key, made.body["display_name"]) == (
            iris,
            key_of(guest, iris).computer_key,
            "Iris C.",
        )


def test_a_language_change_needs_her_own_key_on_this_computer(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        nuno = add_person(world, coordinator, NUNO)

        with pytest.raises(SigningKeyMissingError):
            world.service.change_language(nuno, InterfaceLanguage.SPANISH)

        assert _value(world, nuno, "language") == InterfaceLanguage.ENGLISH.value


def test_a_language_change_leaves_a_status_set_meanwhile(tmp_path: Path) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "guest").mkdir()
    with (
        founded_world(tmp_path / "founder") as (founder, coordinator),
        joining_world(tmp_path / "guest", founder) as guest,
    ):
        iris = _signed_up(founder, guest, coordinator)
        set_inactive(founder, coordinator, iris)

        guest.service.change_language(iris, InterfaceLanguage.ENGLISH)
        deliver(guest, founder)

        row = person_row(founder, iris)
        assert row is not None
        assert (row["language"], row["status"]) == (
            InterfaceLanguage.ENGLISH.value,
            PersonStatus.INACTIVE.value,
        )


def test_after_she_anonymises_him_a_change_meanwhile_stops_her_next_change(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        nuno = add_person(world, coordinator, NUNO)
        set_inactive(world, coordinator, nuno)
        # She anonymises him without opening his record first, so the version that her act leaves
        # counts as the one she read.
        world.service.anonymise_person(coordinator, nuno)
        # A change of his specialty, which stands in for another coordinator's, arrives after her
        # act (UC-36 E8).
        body = records.PersonBody(
            person=nuno, organisation=organisation_of(world), specialties=frozenset({RODENTS})
        )
        hand_in(world, coordinator, records.PERSON, body)
        before = len(world.outbox.records_for(SHARED))

        with pytest.raises(errors.PersonChangedMeanwhile):
            world.service.update_person(coordinator, nuno, _STAY_INACTIVE)

        assert len(world.outbox.records_for(SHARED)) == before


def test_the_records_of_a_deletion_are_signed_by_the_coordinators_key(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, coordinator):
        nuno = add_person(world, coordinator, NUNO)
        before = len(world.outbox.records_for(SHARED))

        world.service.delete_person(coordinator, nuno)

        made = world.outbox.records_for(SHARED)[before:]
        assert [record.type for record in made] == [
            records.PERSON_REMOVAL,
            records.BLANKING_ACT,
            records.PERSON_FILE_ERASURE,
            records.PERSON_FILE_ERASURE,
        ]
        assert {record.key for record in made} == {maker_of(world, coordinator).key}
        assert made[0].body["organisation"] == str(organisation_of(world))
