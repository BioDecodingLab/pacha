"""The rows that an anonymised Person record, a PersonRemoval and a BlankingAct give.

Anonymising cannot be undone, a deleted person never comes back, and each record handled twice
leaves the same rows (UC-36 main-update.2, D-228, C52 of D-1079, D-1119).
"""

import json
import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation import records
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.subscriber import BlankingActHandler
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import START, FakeClock
from tests.support.people import keep_arrived

_PERSON = PersonId(uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90"))
_OTHER = PersonId(uuid.UUID("1d2e3f40-5a6b-4c7d-8e9f-a0b1c2d3e4f5"))
_ORGANISATION = OrganisationId(uuid.UUID("0b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f"))
_KEY = ComputerKeyId("ab" * 32)


@contextmanager
def _file() -> Iterator[OwnFile]:
    # Hypothesis runs many examples in one test, so each example takes a folder of its own.
    with tempfile.TemporaryDirectory() as folder, open_own_file(Path(folder)) as own:
        yield own


def _person(person: PersonId = _PERSON, /, **fields: object) -> records.PersonBody:
    return records.PersonBody.model_validate_json(
        json.dumps(
            {"person": str(person), "organisation": str(_ORGANISATION), **fields}, default=str
        )
    )


def _put(own: OwnFile, *bodies: records.PersonBody) -> None:
    with own.transaction() as connection:
        organisation = records.OrganisationBody(organisation=_ORGANISATION, name="Bosque Alto")
        MembershipRows(connection).put_organisation(organisation)
        for body in bodies:
            MembershipRows(connection).put_person(body)


def _names(own: OwnFile, person: PersonId = _PERSON) -> tuple[object, ...] | None:
    row = own.connection.execute(
        'SELECT "display_name", "full_name", "contact", "anonymised" FROM "person" WHERE "id" = ?',
        (str(person),),
    ).fetchone()
    return None if row is None else tuple(row)


def _keep_names(own: OwnFile, full_name: str, contact: str) -> None:
    with own.transaction() as connection:
        MembershipRows(connection).put_person_names(_PERSON, full_name, contact)


def _remove(own: OwnFile, person: PersonId = _PERSON) -> None:
    with own.transaction() as connection:
        body = records.PersonRemovalBody(person=person, organisation=_ORGANISATION)
        MembershipRows(connection).put_person_removal(body)


def _naming(
    clock: FakeClock, person: PersonId, display_name: str, record_type: str = records.PERSON
) -> Record:
    body = _person(person, display_name=display_name).model_dump(mode="json")
    return make_record(
        clock,
        record_type=record_type,
        version=1,
        author=person,
        key=_KEY,
        body=body,
        superseded_record=None,
    )


_LATER_FIELDS = st.fixed_dictionaries(
    {},
    optional={
        "display_name": st.text(min_size=1, max_size=8),
        "language": st.sampled_from([language.value for language in InterfaceLanguage]),
        "anonymised": st.booleans(),
    },
)


@settings(max_examples=60, deadline=None)
@given(later=st.lists(_LATER_FIELDS, max_size=5))
def test_an_anonymised_person_keeps_no_name_whatever_record_comes_later(
    later: list[dict[str, object]],
) -> None:
    with _file() as own:
        _put(own, _person(display_name="Nuno P."))
        _keep_names(own, "Nuno Paredes", "nuno.paredes@example.org")

        _put(own, _person(anonymised=True), *(_person(**fields) for fields in later))

        assert _names(own) == (None, None, None, 1)


def test_an_anonymisation_handled_before_her_first_record_keeps_her_name_erased() -> None:
    # A file waits for its later notary stamp before its records are handled (D-1091), so another
    # computer can handle the anonymisation first and the record that named her afterwards.
    with _file() as own:
        _put(own, _person(anonymised=True), _person(display_name="Nuno P."))

        assert _names(own) == (None, None, None, 1)


def test_a_person_record_without_the_mark_leaves_her_names() -> None:
    with _file() as own:
        _put(own, _person(display_name="Nuno P."))
        _keep_names(own, "Nuno Paredes", "nuno.paredes@example.org")

        _put(own, _person(anonymised=False), _person(language=InterfaceLanguage.SPANISH.value))

        assert _names(own) == ("Nuno P.", "Nuno Paredes", "nuno.paredes@example.org", 0)


def test_a_removal_drops_the_row_and_a_later_record_of_hers_brings_nothing_back() -> None:
    with _file() as own:
        _put(own, _person(display_name="Nuno P."), _person(_OTHER, display_name="Lena A."))

        _remove(own)
        _put(own, _person(display_name="Nuno R."))

        with own.transaction() as connection:
            assert MembershipRows(connection).is_removed(_PERSON)
            assert not MembershipRows(connection).is_removed(_OTHER)
        assert _names(own) is None
        assert _names(own, _OTHER) == ("Lena A.", None, None, 0)


def test_a_removal_handled_twice_leaves_the_same_rows() -> None:
    with _file() as own:
        _put(own, _person(display_name="Nuno P."))
        _remove(own)
        once = database_digest(own.connection)

        _remove(own)

        assert database_digest(own.connection) == once


def _blanking_act(clock: FakeClock) -> Record:
    return make_record(
        clock,
        record_type=records.BLANKING_ACT,
        version=records.VERSION,
        author=_OTHER,
        key=_KEY,
        body={"person": str(_PERSON)},
    )


def _hand(own: OwnFile, act: Record, verdict: Verdict | None) -> None:
    arrived = None if verdict is None else ArrivalKey(START, act.identifier)
    with own.transaction():
        BlankingActHandler(own).handle(act.model_copy(update={"verdict": verdict}), arrived)


def test_a_blanking_act_blanks_only_her_person_records_and_a_repeat_changes_nothing() -> None:
    clock = FakeClock()
    hers, others = _naming(clock, _PERSON, "Nuno P."), _naming(clock, _OTHER, "Lena A.")
    # Only a Person record carries a display name today (D-933). A record of another type with a
    # field of that name stands in for a later type, whose text the act must leave whole.
    foreign = _naming(clock, _PERSON, "Nuno P.", record_type="Answer")
    with _file() as own:
        for record in (hers, others, foreign):
            keep_arrived(own, record)
        act = _blanking_act(clock)

        for _ in range(2):
            _hand(own, act, Verdict.COUNTS)

        with own.transaction() as connection:
            rows = MembershipRows(connection)
            kept = {record.type: record for record in rows.records_signed_by(_PERSON)}
            (kept_others,) = rows.records_signed_by(_OTHER)
        acts = own.connection.execute('SELECT "id", "person" FROM "blanking_act"').fetchall()
        assert [tuple(row) for row in acts] == [(str(act.identifier), str(_PERSON))]
        assert kept[records.PERSON].body == {**hers.body, "display_name": None}
        assert kept_others == others.model_copy(update={"verdict": "counts"})
        assert kept["Answer"] == foreign.model_copy(update={"verdict": "counts"})


@pytest.mark.parametrize(
    ("verdict", "acts_kept"), [(None, 1), (Verdict.NOT_COUNTED, 0)], ids=["waiting", "refused"]
)
def test_a_blanking_act_leaves_the_kept_records_whole_until_it_arrives_and_counts(
    verdict: Verdict | None, acts_kept: int
) -> None:
    # No replay could give the text back to the record series, so a waiting act takes nothing
    # from it (D-370).
    clock = FakeClock()
    hers = _naming(clock, _PERSON, "Nuno P.")
    with _file() as own:
        keep_arrived(own, hers)

        _hand(own, _blanking_act(clock), verdict)

        with own.transaction() as connection:
            (kept,) = MembershipRows(connection).records_signed_by(_PERSON)
        (acts,) = own.connection.execute('SELECT count(*) FROM "blanking_act"').fetchone()
        assert kept.body == hers.body
        assert acts == acts_kept


@pytest.mark.parametrize(
    ("asker", "expected"),
    [(None, _OTHER), (_PERSON, _OTHER), (_OTHER, _PERSON)],
)
def test_a_display_name_lookup_leaves_out_the_person_who_asks(
    asker: PersonId | None, expected: PersonId
) -> None:
    # Without an asker, the first person in the order of identifiers holds the name.
    with _file() as own:
        _put(own, _person(display_name="Nuno P."), _person(_OTHER, display_name="Nuno P."))

        with own.transaction() as connection:
            found = MembershipRows(connection).person_with_display_name("Nuno P.", other_than=asker)

        assert found is not None
        assert found.id == expected


def test_nobody_else_holds_a_name_that_only_the_asker_holds() -> None:
    with _file() as own:
        _put(own, _person(display_name="Nuno P."))

        with own.transaction() as connection:
            rows = MembershipRows(connection)
            assert rows.person_with_display_name("Nuno P.", other_than=_PERSON) is None
