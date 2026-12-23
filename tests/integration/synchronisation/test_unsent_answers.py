"""The file of a person's unsent answers, over the real SQLite files and the outbox (D-769, D-929).

Iris is an expert whose laptop holds 12 waiting answers, 2 of them to «Marca de caza», when Elin
sets her inactive (UC-36 main-update.2). The coordinators are Elin, with a counting key and a
revoked one, and Ferran. The tests read the file with ``tests.support.unsent_answers``, which uses
none of the functions that write it. Every person, key and answer is invented.
"""

import datetime as dt
import json
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from unittest import mock

import pytest

from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.synchronisation_parts import unsent_answers_of
from pacha.synchronisation.exchange_sources import NoExtraKeys
from pacha.synchronisation.unsent_answers import NoCoordinatorKeyError, NoSigningKeyError
from tests.support.unsent_answers import (
    HUNTING_MARK,
    ORGANISATION,
    SPECIES,
    ExpertsLaptop,
    Laptop,
    experts_laptop,
    opened,
    signature_holds,
)

# The places, among the 12 answers, of the 2 to «Marca de caza».
_RESTRICTED = (3, 8)


@pytest.fixture
def laptop(tmp_path: Path) -> Iterator[ExpertsLaptop]:
    """Open Iris's laptop while she still has her access."""
    with experts_laptop(tmp_path) as opened_laptop:
        yield opened_laptop


def _twelve_answers(laptop: ExpertsLaptop) -> list[bytes]:
    return [
        laptop.write("Answer", HUNTING_MARK if place in _RESTRICTED else SPECIES, number=place)
        for place in range(12)
    ]


def _saved(laptop: ExpertsLaptop) -> Path:
    path = laptop.unsent().save()
    assert path is not None
    return path


def _names(folder: Path) -> list[str]:
    return sorted(file.name for file in folder.iterdir()) if folder.exists() else []


def test_the_file_holds_twelve_answers_of_which_only_coordinators_open_the_two_restricted(
    laptop: ExpertsLaptop,
) -> None:
    ferran, elins_old, elins_new = laptop.admit_coordinators()
    answers = _twelve_answers(laptop)
    laptop.set_inactive(laptop.iris.person)

    path = _saved(laptop)

    head, *lines, _end = path.read_bytes()[:-1].split(b"\n")
    assert json.loads(head) == {
        "kind": "unsent answers",
        "format": 1,
        "organisation": str(ORGANISATION),
        "key": laptop.iris.key,
        "saved_at": laptop.clock.now().isoformat().replace("+00:00", "Z"),
    }
    assert len(lines) == 12
    assert [line for place, line in enumerate(lines) if place not in _RESTRICTED] == [
        answer for place, answer in enumerate(answers) if place not in _RESTRICTED
    ]
    for place in _RESTRICTED:
        for coordinators in (laptop.founder, ferran):
            assert opened(lines[place], coordinators.private) == answers[place]
        for other in (laptop.iris, elins_old, elins_new):
            assert opened(lines[place], other.private) is None
        # The locked line names no field and no value beside its locked copies.
        assert set(json.loads(lines[place])) == {"locked_for"}


def test_a_change_of_any_byte_fails_the_check_of_the_file_s_signature(
    laptop: ExpertsLaptop,
) -> None:
    laptop.write("Answer", SPECIES, number=1)
    laptop.write("Answer", HUNTING_MARK, number=2)
    laptop.set_inactive(laptop.iris.person)

    content = _saved(laptop).read_bytes()

    assert signature_holds(content, laptop.iris.public_key)
    for place, byte in enumerate(content):
        changed = content[:place] + bytes([byte ^ 1]) + content[place + 1 :]
        assert not signature_holds(changed, laptop.iris.public_key), f"byte {place}"


def test_other_waiting_records_and_blankings_stay_out_of_the_file(laptop: ExpertsLaptop) -> None:
    laptop.write("Comment", SPECIES, text="the photo is dark")
    answer = laptop.write("Answer", SPECIES, number=1)
    laptop.write("Answer", SPECIES, blanked=True)
    laptop.set_inactive(laptop.iris.person)

    _head, *lines, _end = _saved(laptop).read_bytes()[:-1].split(b"\n")

    assert lines == [answer]


def test_a_span_goes_into_the_file_with_the_lock_of_the_answer_that_it_names(
    laptop: ExpertsLaptop,
) -> None:
    lines: list[bytes] = []
    for observation_field in (SPECIES, HUNTING_MARK):
        answer = laptop.write("Answer", observation_field, number=1)
        laptop.keep_in_annotation(answer, observation_field)
        lines += [answer, laptop.mark_span(answer)]
    laptop.set_inactive(laptop.iris.person)

    _head, *saved, _end = _saved(laptop).read_bytes()[:-1].split(b"\n")

    assert saved[:2] == lines[:2]
    assert [opened(line, laptop.founder.private) for line in saved[2:]] == lines[2:]
    assert [opened(line, laptop.iris.private) for line in saved[2:]] == [None, None]


def test_an_answer_to_a_restricted_field_stays_locked_once_the_field_is_deleted(
    laptop: ExpertsLaptop,
) -> None:
    # An answer that only waits does not stop a deletion, whose arrival erases the field's row.
    answer = laptop.write("Answer", HUNTING_MARK, number=1)
    laptop.delete_field(HUNTING_MARK)
    laptop.set_inactive(laptop.iris.person)

    _head, line, _end = _saved(laptop).read_bytes()[:-1].split(b"\n")

    assert opened(line, laptop.founder.private) == answer
    assert opened(line, laptop.iris.private) is None


def test_an_answer_of_another_key_of_hers_that_nobody_registered_here_is_saved_too(
    laptop: ExpertsLaptop,
) -> None:
    # A restored computer makes a new key, so its outbox may hold answers of two keys while the
    # registration of one is still on its way (UC-10 E12.3). One registered key names her.
    with_another_key = replace(laptop, iris=Laptop(laptop.iris.person))
    answers = [
        with_another_key.write("Answer", SPECIES, number=1),
        laptop.write("Answer", SPECIES, number=2),
    ]
    laptop.set_inactive(laptop.iris.person)

    _head, *lines, _end = _saved(laptop).read_bytes()[:-1].split(b"\n")

    assert lines == answers


def test_a_person_with_her_access_gets_no_file(laptop: ExpertsLaptop) -> None:
    _twelve_answers(laptop)

    assert laptop.unsent().save() is None
    # The revocation of a stolen laptop's key alone takes no access from her (UC-36 V4).
    laptop.revoke(laptop.iris)
    assert laptop.unsent().save() is None

    assert _names(laptop.documents) == []


def test_a_person_without_a_waiting_answer_gets_no_file(laptop: ExpertsLaptop) -> None:
    laptop.write("Comment", SPECIES, text="the photo is dark")
    laptop.set_inactive(laptop.iris.person)

    assert laptop.unsent().save() is None

    assert _names(laptop.documents) == []


def _lose_private_key(laptop: ExpertsLaptop) -> None:
    laptop.secrets.private_keys.clear()


def _revoke_key(laptop: ExpertsLaptop) -> None:
    laptop.revoke(laptop.iris)


@pytest.mark.parametrize("end_key", [_lose_private_key, _revoke_key])
def test_a_computer_whose_own_key_no_longer_counts_says_that_it_saved_nothing(
    laptop: ExpertsLaptop, end_key: Callable[[ExpertsLaptop], None]
) -> None:
    # A None would tell the caller that no answer waits, and the caller then deletes the outbox.
    laptop.write("Answer", SPECIES, number=1)
    end_key(laptop)
    laptop.set_inactive(laptop.iris.person)

    with pytest.raises(NoSigningKeyError, match="no key of its own"):
        laptop.unsent().save()

    assert _names(laptop.documents) == []


def test_a_restricted_answer_is_never_saved_open_when_no_coordinators_key_counts(
    laptop: ExpertsLaptop,
) -> None:
    laptop.write("Answer", SPECIES, number=1)
    laptop.write("Answer", HUNTING_MARK, number=2)
    laptop.set_inactive(laptop.founder.person)
    laptop.set_inactive(laptop.iris.person)

    with pytest.raises(NoCoordinatorKeyError, match="no coordinator's key"):
        laptop.unsent().save()

    assert _names(laptop.documents) == []


def test_open_answers_are_saved_even_when_no_coordinators_key_counts(
    laptop: ExpertsLaptop,
) -> None:
    answer = laptop.write("Answer", SPECIES, number=1)
    laptop.set_inactive(laptop.founder.person)
    laptop.set_inactive(laptop.iris.person)

    assert answer in _saved(laptop).read_bytes().split(b"\n")


# Windows cannot change a process's time zone, and its ``time`` has no ``tzset``.
if sys.platform != "win32":

    def test_the_file_s_name_carries_the_day_of_her_own_calendar(
        laptop: ExpertsLaptop, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        laptop.write("Answer", SPECIES, number=1)
        laptop.set_inactive(laptop.iris.person)
        # At 02:30 UTC on 8 January, her clock, five hours behind, still shows 7 January.
        night = dt.datetime(2030, 1, 8, 2, 30, tzinfo=dt.UTC)
        laptop.clock.advance(night - laptop.clock.now())
        monkeypatch.setenv("TZ", "<-05>5")
        time.tzset()
        try:
            path = _saved(laptop)
        finally:
            monkeypatch.undo()
            time.tzset()

        assert path.name == "PACHA - respuestas por enviar 2030-01-07.jsonl"


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux names the folder in user-dirs.dirs")
def test_the_core_saves_the_file_in_the_folder_that_the_system_names(
    laptop: ExpertsLaptop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    laptop.write("Answer", SPECIES, number=1)
    laptop.write("Answer", HUNTING_MARK, number=2)
    laptop.set_inactive(laptop.iris.person)
    settings = tmp_path / "config"
    settings.mkdir()
    named = tmp_path / "Mis documentos"
    (settings / "user-dirs.dirs").write_text(f'XDG_DOCUMENTS_DIR="{named}"\n', encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(settings))
    monkeypatch.delenv("XDG_DOCUMENTS_DIR", raising=False)
    # The start-up fills every part of the module, and the file takes six of them.
    parts = mock.Mock(
        spec=ComposedModule,
        own=laptop.own,
        outbox=laptop.outbox,
        secrets=laptop.secrets,
        folder=laptop.folder,
        clock=laptop.clock,
        exchange=mock.Mock(extra_keys=NoExtraKeys()),
    )

    path = unsent_answers_of(parts).save()

    assert path is not None
    assert path.parent == named
    _head, _species, mark, _end = path.read_bytes()[:-1].split(b"\n")
    assert opened(mark, laptop.founder.private) is not None
