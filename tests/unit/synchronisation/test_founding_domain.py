"""The domain classes that founding an organisation builds: their rules, classes and boundaries.

Each rule has its own test, and the pure rules (the recovery code, the folder name) have a
property test beside the examples (D-1047, D-1119).
"""

import datetime as dt
import hashlib
import re

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import FoundingDetails
from pacha.shared_kernel.enumerations import (
    ClientAudience,
    InterfaceLanguage,
    PersonStatus,
    Role,
    RoleGrantState,
)
from pacha.shared_kernel.identifiers import ClientId, OrganisationId, PersonId
from pacha.shared_kernel.record_files import computer_key_of
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Interval
from pacha.synchronisation import records
from pacha.synchronisation.domain import (
    FOLDER_PREFIX,
    ComputerKey,
    ContactFingerprint,
    FoundingRecord,
    JoinCode,
    LocalSettings,
    Organisation,
    Person,
    SpareKey,
    StorageClient,
    folder_name_of,
    private_key_of_recovery_code,
    recovery_code_of,
)
from pacha.synchronisation.records import RecordMaker
from tests.support.clock import START, FakeClock
from tests.support.founding import CLIENT, DETAILS
from tests.support.synchronisation import FakeInterfaceLocale

CODE_FORM = re.compile(r"^([A-Z2-7]{4}-){12}[A-Z2-7]{4}$")


def _public(private: Ed25519PrivateKey) -> bytes:
    return private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def _maker(clock: FakeClock, computer_key: ComputerKey) -> RecordMaker:
    return RecordMaker(clock, computer_key.computer_key)


# -- Organisation -------------------------------------------------------------------------


def test_a_new_organisation_starts_with_the_initial_values_of_the_model() -> None:
    organisation = Organisation.create("Andean Camera Group", clock=FakeClock())

    assert organisation.name == "Andean Camera Group"
    assert organisation.recycle_bin_days == 30
    assert organisation.default_grouping_interval == dt.timedelta(seconds=30)
    assert organisation.arrival_photo_tolerance == dt.timedelta(minutes=30)
    assert organisation.test_share == 0.2
    assert organisation.inference_time_limit == dt.timedelta(hours=8)
    assert organisation.default_data_licence is None
    assert organisation.minimum_effort is None


def test_a_new_organisation_has_no_active_expert_and_no_calibration_clock_yet() -> None:
    organisation = Organisation.create("Andean Camera Group", clock=FakeClock())

    assert not organisation.has_active_expert
    assert not organisation.calibration_clock_on


@pytest.mark.parametrize("name", ["", " ", "\t\n  "])
def test_an_organisation_without_a_name_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="needs a name"):
        Organisation.create(name, clock=FakeClock())


def test_an_organisation_named_by_one_letter_is_made() -> None:
    assert Organisation.create("A", clock=FakeClock()).name == "A"


def test_two_organisations_made_in_one_instant_have_different_identifiers() -> None:
    clock = FakeClock()

    first = Organisation.create("One", clock=clock)
    second = Organisation.create("Two", clock=clock)

    assert first.id != second.id


# -- The founder and her grant ------------------------------------------------------------


def test_admitting_the_founder_makes_an_active_coordinator_of_the_organisation() -> None:
    clock = FakeClock()
    organisation = Organisation.create(DETAILS.organisation_name, clock=clock)

    admission = organisation.admit_founder(DETAILS, InterfaceLanguage.SPANISH, clock=clock)

    founder = admission.founder
    assert founder.organisation is organisation
    assert (founder.full_name, founder.contact) == (DETAILS.full_name, DETAILS.contact)
    assert founder.display_name == DETAILS.display_name
    assert founder.language is InterfaceLanguage.SPANISH
    assert founder.status is PersonStatus.ACTIVE
    assert not founder.anonymised
    assert admission.grant.person is founder
    assert admission.grant.role is Role.COORDINATOR
    assert admission.grant.state is RoleGrantState.GRANTED


def test_the_founders_grant_holds_from_now_with_no_end() -> None:
    clock = FakeClock()
    organisation = Organisation.create(DETAILS.organisation_name, clock=clock)

    grant = organisation.admit_founder(DETAILS, InterfaceLanguage.ENGLISH, clock=clock).grant

    assert grant.validity == Interval(START, None)
    assert grant.removed_at is None


@pytest.mark.parametrize("full_name", ["", "   "])
def test_a_founder_without_a_full_name_is_refused(full_name: str) -> None:
    clock = FakeClock()
    organisation = Organisation.create(DETAILS.organisation_name, clock=clock)
    details = DETAILS.model_copy(update={"full_name": full_name})

    with pytest.raises(ValueError, match="full name"):
        organisation.admit_founder(details, InterfaceLanguage.ENGLISH, clock=clock)


@pytest.mark.parametrize("display_name", ["", "  "])
def test_a_founder_without_a_display_name_is_refused(display_name: str) -> None:
    clock = FakeClock()
    organisation = Organisation.create(DETAILS.organisation_name, clock=clock)
    details = FoundingDetails(
        organisation_name=DETAILS.organisation_name,
        full_name=DETAILS.full_name,
        display_name=display_name,
        contact=DETAILS.contact,
    )

    with pytest.raises(ValueError, match="display name"):
        organisation.admit_founder(details, InterfaceLanguage.ENGLISH, clock=clock)


def test_a_person_record_carries_her_display_name_and_keeps_out_her_full_name_and_contact() -> None:
    clock = FakeClock()
    organisation = Organisation.create(DETAILS.organisation_name, clock=clock)
    founder = organisation.admit_founder(DETAILS, InterfaceLanguage.ENGLISH, clock=clock).founder
    key = ComputerKey.create(founder.id, clock=clock)

    record = founder.record_of(_maker(clock, key))

    assert record.author == founder.id
    assert record.key == key.computer_key
    text = record.model_dump_json()
    assert DETAILS.full_name not in text
    assert DETAILS.contact not in text
    assert records.read_body(records.PersonBody, record).display_name == DETAILS.display_name


def test_a_person_without_a_display_name_has_a_person_record_that_leaves_it_empty() -> None:
    clock = FakeClock()
    organisation = Organisation.create(DETAILS.organisation_name, clock=clock)
    person = Person.create(
        "Ana Quispe", language=InterfaceLanguage.ENGLISH, organisation=organisation, clock=clock
    )
    key = ComputerKey.create(person.id, clock=clock)

    body = records.read_body(records.PersonBody, person.record_of(_maker(clock, key)))

    assert body.display_name is None
    assert body.person == person.id


# -- Keys ---------------------------------------------------------------------------------


def test_a_computer_key_is_named_by_the_fingerprint_of_its_public_part() -> None:
    clock = FakeClock()
    person = Person.create(
        "Ana Quispe",
        language=InterfaceLanguage.ENGLISH,
        organisation=Organisation.create("Group", clock=clock),
        clock=clock,
    )

    key = ComputerKey.create(person.id, clock=clock)

    assert key.person == person.id
    assert key.computer_key == computer_key_of(_public(key.private))
    assert key.public_key == _public(key.private)
    assert not key.revoked


def test_each_computer_key_is_new() -> None:
    clock = FakeClock()
    person = Person.create(
        "Ana Quispe",
        language=InterfaceLanguage.ENGLISH,
        organisation=Organisation.create("Group", clock=clock),
        clock=clock,
    )

    first = ComputerKey.create(person.id, clock=clock)
    second = ComputerKey.create(person.id, clock=clock)

    assert first.computer_key != second.computer_key
    assert first.computer != second.computer


def test_a_spare_key_gives_a_recovery_code_that_spells_its_private_part() -> None:
    spare = SpareKey.create(_person_id())

    again = private_key_of_recovery_code(spare.recovery_code)

    assert _public(again) == spare.public_key
    assert computer_key_of(spare.public_key) == spare.fingerprint


def _person_id() -> PersonId:
    clock = FakeClock()
    organisation = Organisation.create("Group", clock=clock)
    return Person.create(
        "Ana Quispe", language=InterfaceLanguage.ENGLISH, organisation=organisation, clock=clock
    ).id


@given(seed=st.binary(min_size=32, max_size=32))
def test_a_recovery_code_round_trips_for_every_seed(seed: bytes) -> None:
    private = Ed25519PrivateKey.from_private_bytes(seed)

    code = recovery_code_of(private)

    assert CODE_FORM.match(code)
    assert _public(private_key_of_recovery_code(code)) == _public(private)


@given(seed=st.binary(min_size=32, max_size=32), spaced=st.booleans())
def test_a_recovery_code_is_read_in_any_letter_case_and_with_spaces_for_hyphens(
    seed: bytes, *, spaced: bool
) -> None:
    private = Ed25519PrivateKey.from_private_bytes(seed)
    code = recovery_code_of(private).lower()
    typed = code.replace("-", " ") if spaced else code

    assert _public(private_key_of_recovery_code(typed)) == _public(private)


@pytest.mark.parametrize(
    "code",
    [
        "",
        "ABCD-EFGH",
        "1BCD-" + "-".join(["ABCD"] * 12),
        "-".join(["ABCD"] * 14),
        "-".join(["ABCD"] * 13)[:-1],
    ],
    ids=["empty", "too short", "a character outside the alphabet", "too long", "one short"],
)
def test_a_recovery_code_that_does_not_spell_a_seed_is_refused(code: str) -> None:
    with pytest.raises(ValueError, match="recovery code"):
        private_key_of_recovery_code(code)


# -- The folder's name --------------------------------------------------------------------


def test_the_folder_is_named_pacha_dot_and_the_organisations_name() -> None:
    assert folder_name_of("Andean Camera Group") == "PACHA · Andean Camera Group"


def test_a_slash_or_a_backslash_in_the_name_becomes_a_hyphen() -> None:
    assert folder_name_of("North/South\\East") == "PACHA · North-South-East"


@given(name=st.text(min_size=1))
def test_a_folder_name_opens_no_folder_inside_a_folder(name: str) -> None:
    folder = folder_name_of(name)

    assert folder.startswith(FOLDER_PREFIX)
    assert "/" not in folder
    assert "\\" not in folder


# -- The computer's language --------------------------------------------------------------


@pytest.mark.parametrize(
    ("locale_name", "language"),
    [
        ("es_EC", InterfaceLanguage.SPANISH),
        ("ES", InterfaceLanguage.SPANISH),
        ("es", InterfaceLanguage.SPANISH),
        ("en_US", InterfaceLanguage.ENGLISH),
        ("fr_FR", InterfaceLanguage.ENGLISH),
        ("es-EC", InterfaceLanguage.SPANISH),
        ("es_EC.UTF-8", InterfaceLanguage.SPANISH),
        ("Spanish_Ecuador.1252", InterfaceLanguage.SPANISH),
        ("Spanish_Ecuador", InterfaceLanguage.SPANISH),
        ("Spanish_Spain", InterfaceLanguage.SPANISH),
        ("English_United States", InterfaceLanguage.ENGLISH),
        ("English_United States.1252", InterfaceLanguage.ENGLISH),
        ("Estonian_Estonia", InterfaceLanguage.ENGLISH),
        ("et_EE", InterfaceLanguage.ENGLISH),
        ("C", InterfaceLanguage.ENGLISH),
        ("", InterfaceLanguage.ENGLISH),
        (None, InterfaceLanguage.ENGLISH),
    ],
)
def test_the_language_of_the_computer_is_spanish_or_english_and_english_otherwise(
    locale_name: str | None, language: InterfaceLanguage
) -> None:
    assert LocalSettings(FakeInterfaceLocale(locale_name)).computer_language() is language


# -- The fingerprint of a contact -----------------------------------------------------------

CONTACT = "valeria.montes@example.org"
CONTACTS = st.text(alphabet=st.characters(blacklist_categories=["Cs"]), max_size=60)


def test_a_fingerprint_matches_the_contact_it_hides_and_no_other() -> None:
    fingerprint = ContactFingerprint.create(CONTACT)

    assert fingerprint.matches(CONTACT)
    assert not fingerprint.matches("valeria.montes@example.com")
    assert not fingerprint.matches("")


def test_the_same_contact_gives_a_different_fingerprint_to_each_person() -> None:
    first = ContactFingerprint.create(CONTACT)
    second = ContactFingerprint.create(CONTACT)

    assert first.salt != second.salt
    assert first.digest != second.digest


def test_a_guessed_contact_gives_no_match_without_the_salt_of_the_file() -> None:
    fingerprint = ContactFingerprint.create(CONTACT)

    assert fingerprint.digest.hex() != hashlib.sha256(CONTACT.encode()).hexdigest()
    assert ContactFingerprint.of(CONTACT, bytes(len(fingerprint.salt))).digest != fingerprint.digest


def test_a_computer_that_read_the_file_recomputes_the_fingerprint_from_its_salt() -> None:
    fingerprint = ContactFingerprint.create(CONTACT)

    assert ContactFingerprint.of(CONTACT, fingerprint.salt) == fingerprint


@settings(max_examples=10, deadline=None)  # Each example runs Argon2id, which is slow on purpose.
@given(contact=CONTACTS, other=CONTACTS)
def test_a_fingerprint_matches_a_contact_exactly_when_the_text_is_the_same(
    contact: str, other: str
) -> None:
    fingerprint = ContactFingerprint.create(contact)

    assert fingerprint.matches(other) is (contact == other)


# -- The founding record and the client record --------------------------------------------


def _founding(*, with_client: bool) -> tuple[FoundingRecord, ComputerKey, SpareKey, Record]:
    clock = FakeClock()
    organisation = Organisation.create(DETAILS.organisation_name, clock=clock)
    founder = organisation.admit_founder(DETAILS, InterfaceLanguage.ENGLISH, clock=clock).founder
    key = ComputerKey.create(founder.id, clock=clock)
    spare = SpareKey.create(founder.id)
    client = StorageClient.create(CLIENT) if with_client else None
    join_code = JoinCode.create(organisation.id) if with_client else None
    founding = FoundingRecord.create(
        organisation.id, key, spare, join_code, client, maker=_maker(clock, key)
    )
    return founding, key, spare, founding.made_record


def test_the_founding_record_names_the_first_coordinator_and_carries_both_keys() -> None:
    founding, key, spare, record = _founding(with_client=True)

    body = records.read_body(records.FoundingBody, record)

    assert record.type == records.FOUNDING_RECORD
    assert record.author == key.person == body.coordinator
    assert record.key == key.computer_key == body.computer_key == founding.computer_key
    assert body.computer_public_key == key.public_key.hex()
    assert body.spare_key == spare.fingerprint == founding.spare_key
    assert body.spare_public_key == spare.public_key.hex()
    assert body.organisation == founding.organisation
    assert founding.id == record.identifier


def test_the_founding_record_with_a_client_carries_its_facts_and_never_its_secret() -> None:
    founding, _key, _spare, record = _founding(with_client=True)

    body = records.read_body(records.FoundingBody, record)

    assert body.client == records.ClientFacts(
        client_id=CLIENT.client_id,
        secret_expiry=CLIENT.secret_expiry,
        audience=ClientAudience.EXTERNAL,
    )
    assert body.join_code
    assert founding.has_join_code
    assert founding.client == CLIENT.client_id
    assert CLIENT.secret is not None
    assert CLIENT.secret not in record.model_dump_json()


def test_the_founding_record_on_a_network_drive_has_no_client_and_no_join_code() -> None:
    founding, _key, _spare, record = _founding(with_client=False)

    body = records.read_body(records.FoundingBody, record)

    assert body.client is None
    assert not body.join_code
    assert not founding.has_join_code
    assert founding.client is None


def test_a_founding_record_read_back_from_the_file_holds_no_record() -> None:
    founding, _key, spare, _record = _founding(with_client=True)
    read_back = FoundingRecord(
        founding.id,
        founding.organisation,
        founding.computer_key,
        spare.fingerprint,
        has_join_code=True,
        client=founding.client,
    )

    with pytest.raises(ValueError, match="holds no record"):
        _ = read_back.made_record


def test_the_first_client_record_supersedes_nothing_and_leaves_the_founding_record() -> None:
    founding, key, _spare, founding_record = _founding(with_client=True)
    clock = FakeClock()
    replacement = StorageClient(
        ClientId("new-client"), dt.date(2033, 1, 1), ClientAudience.INTERNAL
    )

    coordinator = key.person

    made = founding.replace_client(
        replacement, maker=_maker(clock, key), author=coordinator, replaces=None
    )

    assert made.record.type == records.CLIENT_RECORD
    assert made.record.superseded_record is None
    assert made.record.author == coordinator
    assert made.client.client_id == "new-client"
    assert founding.client == CLIENT.client_id
    assert founding.made_record == founding_record
    body = records.read_body(records.ClientRecordBody, made.record)
    assert body.organisation == founding.organisation
    assert body.client.audience is ClientAudience.INTERNAL


def test_the_organisation_record_carries_its_name_and_identifier() -> None:
    clock = FakeClock()
    organisation = Organisation.create("Group", clock=clock)
    founder = organisation.admit_founder(
        FoundingDetails(
            organisation_name="Group", full_name="Ana Quispe", display_name="Ana", contact="a@b.c"
        ),
        InterfaceLanguage.ENGLISH,
        clock=clock,
    ).founder
    key = ComputerKey.create(founder.id, clock=clock)

    record = organisation.record_of(_maker(clock, key), founder.id)

    assert records.read_body(records.OrganisationBody, record) == records.OrganisationBody(
        organisation=OrganisationId(organisation.id), name="Group"
    )
    assert record.author == founder.id
