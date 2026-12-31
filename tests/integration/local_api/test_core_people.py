"""Service tests of the people of an organisation over a composed core (UC-36 main, E3).

Synchronisation and membership asks Annotation's file which assignments a person holds open, and
the answer decides whether a coordinator may set the person inactive. A person's record also
counts what she imported, started and accepted, and the backups that may hold her files, from the
files of three other modules. Each test takes a batch through Annotation's own commands, arranges
the other rows and calls the local API over the core that reads every file. The rows that the
views read are tested in tests/unit/shared_kernel/.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from typing import Final

import keyring
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from pacha.annotation.adapters import ExpertsInForceView
from pacha.shared_kernel.enumerations import FileState, InterfaceLanguage, PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import PeopleView
from pacha.synchronisation.adapters import ADAPTERS
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.clock import START, FakeClock
from tests.support.models_api import ORGANISATION, local_api
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring

_LAUNCH_KEY: Final = "a-launch-key-for-the-people-0123456789"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH_KEY}"}
_COORDINATOR: Final = PersonId(uuid.UUID(int=61))
_FREE_ANNOTATOR: Final = PersonId(uuid.UUID(int=62))
_BACKED_UP: Final = START - dt.timedelta(days=1)
"""The end of the last run on the disk COPIA-A4, a day before the core starts."""


@dataclass(frozen=True, slots=True)
class _People:
    """An organisation of three active people, and the local API of the coordinator's computer.

    Attributes:
        api: The client of the local API.
        holder: The annotator who took a batch and has not ended it.
    """

    api: TestClient
    holder: PersonId

    def call(self, operation: str, **body: object) -> tuple[int, object]:
        """Call an operation of Synchronisation and membership as the coordinator."""
        answer = self.api.post(
            f"/synchronisation/{operation}",
            json={"coordinator": str(_COORDINATOR), **body},
            headers=_HEADERS,
        )
        return answer.status_code, answer.json() if answer.content else None

    def set_inactive(self, person: PersonId) -> tuple[int, object]:
        """Set a person inactive and change nothing else of theirs."""
        changes: dict[str, object] = {
            "roles_to_grant": [],
            "roles_to_remove": [],
            "specialty": None,
            "status": PersonStatus.INACTIVE,
        }
        return self.call("update_person", person=str(person), changes=changes)

    def listed(self) -> dict[str, tuple[str, int]]:
        """Give the status and the open load of each person that the listing shows."""
        status, listing = self.call("get_people_listing", role=None, status=None)
        assert status == 200
        assert isinstance(listing, dict)
        return {line["person"]: (line["status"], line["open_load"]) for line in listing["people"]}


@pytest.fixture(name="people")
def _people(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> Iterator[_People]:
    # The world reads the experts as the core does, so the core's start keeps the batch's rows,
    # as tests/integration/local_api/test_core_fields_to_answer.py explains.
    module_files.create(Module.SYNCHRONISATION)
    experts = ExpertsInForceView(
        PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    )
    with PartitionWorld.open(module_files.folder, experts=experts) as world:
        holder = AnswerScene.take(world).holder
    founded = {"id": ORGANISATION, "name": "Invented Camera Group"}
    module_files.arrange(Module.SYNCHRONISATION, "organisation", founded)
    for person, role in (
        (_COORDINATOR, Role.COORDINATOR),
        (_FREE_ANNOTATOR, Role.ANNOTATOR),
        (holder, Role.ANNOTATOR),
    ):
        active = {
            "id": person,
            "full_name": "Invented Member",
            "status": PersonStatus.ACTIVE,
            "language": InterfaceLanguage.ENGLISH,
            "specialties": frozenset(),
            "organisation": ORGANISATION,
        }
        module_files.arrange(Module.SYNCHRONISATION, "person", active)
        module_files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(person, role))
    # One store for the whole test, so the core finds the key that signs the coordinator's acts.
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    key = ADAPTERS.secret_store().keep_private_key(Ed25519PrivateKey.generate())
    owned = {"computer_key": key, "person": _COORDINATOR}
    module_files.arrange(Module.SYNCHRONISATION, "computer_key", owned)
    _arrange_work_of_the_free_annotator(module_files)
    with local_api(module_files.folder, _LAUNCH_KEY) as api:
        yield _People(api, holder)


def _arrange_work_of_the_free_annotator(files: ModuleFiles) -> None:
    """Give her one act of each kind that her record counts, and the organisation one backup.

    Each owner's file differs in its number of rows, so a count that reads the wrong table shows.
    """
    hers = {"imported_by": _FREE_ANNOTATOR}
    media = files.arrange(Module.MEDIA, "media", *[{**hers, "file_state": FileState.AVAILABLE}] * 3)
    files.arrange(Module.FIELD_REGISTER, "epicollect_entry", hers, hers)
    files.arrange(Module.MODELS, "training_run", {"started_by": _FREE_ANNOTATOR})
    files.arrange(Module.MODELS, "inference_run", {"started_by": _FREE_ANNOTATOR})
    [decision] = files.arrange(Module.MODELS, "model_decision", {"decided_by": _FREE_ANNOTATOR})
    files.arrange(Module.MODELS, "acceptance", {"id": decision})
    [deployment] = files.arrange(Module.FIELD_REGISTER, "deployment", {"code": "LOM07"})
    files.arrange(Module.MEDIA, "card_medium", {"id": media[0], "deployment": deployment})
    disk = {"name": "COPIA-A4", "last_run_at": _BACKED_UP}
    [place] = files.arrange(Module.MEDIA, "backup_place", disk)
    copy = {"media": media[0], "backup_place": place, "counts_as_verified": True}
    files.arrange(Module.MEDIA, "verified_copy", copy)


def _disk_in(listed: object) -> list[tuple[str, str, str]]:
    """Give the place, what it holds and its date for each backup of an answer."""
    assert isinstance(listed, list)
    return [(item["place"], item["holds"], item["backed_up_on"]) for item in listed]


_THE_DISK: Final = [("COPIA-A4", "LOM07", _BACKED_UP.date().isoformat())]


def test_a_persons_record_counts_what_she_imported_started_and_accepted(people: _People) -> None:
    status, record = people.call("get_person", person=str(_FREE_ANNOTATOR))

    assert status == 200
    assert isinstance(record, dict)
    assert (record["imported"], record["started"], record["accepted"]) == (5, 2, 1)


def _land_the_take(files: ModuleFiles) -> None:
    """Give the one assignment its arrival, as Annotation's subscriber writes it.

    The take waits in the outbox, and PACHA counts what is left of a batch only once its take has
    arrived (UC-01 main.4).
    """
    arrival = json.dumps({"stamp": START.isoformat(), "record": str(uuid.uuid4())})
    with closing(open_file(files.path(Module.ANNOTATION))) as connection:
        connection.execute(
            "UPDATE batch_assignment"
            " SET covered_sequences = json_set(covered_sequences, '$.arrival', json(?))",
            (arrival,),
        )
        connection.commit()


def test_a_persons_record_shows_how_far_her_assignment_went(
    people: _People, module_files: ModuleFiles
) -> None:
    _land_the_take(module_files)

    status, record = people.call("get_person", person=str(people.holder))

    assert status == 200
    assert isinstance(record, dict)
    (taken,) = record["assignments"]
    assert (taken["state"], taken["sequences_left"], taken["sequence_count"]) == ("Issued", 1, 1)


def test_the_warning_before_an_anonymisation_names_the_backup(people: _People) -> None:
    status, warning = people.call("get_anonymisation_warning", person=str(_FREE_ANNOTATOR))

    assert status == 200
    assert isinstance(warning, dict)
    assert _disk_in(warning["backups_holding_files"]) == _THE_DISK


def test_the_result_of_a_deletion_names_the_backup(people: _People) -> None:
    deleted = people.call("delete_person", person=str(_FREE_ANNOTATOR))

    status, removal = people.call("get_person_removal", person=str(_FREE_ANNOTATOR))

    assert (deleted, status) == ((204, None), 200)
    assert isinstance(removal, dict)
    assert _disk_in(removal["backups_not_cleaned"]) == _THE_DISK


def test_a_person_without_an_open_assignment_is_set_inactive(people: _People) -> None:
    answer = people.set_inactive(_FREE_ANNOTATOR)

    assert answer == (204, None)
    assert people.listed()[str(_FREE_ANNOTATOR)] == (PersonStatus.INACTIVE, 0)


def test_a_person_who_holds_an_open_assignment_stays_active(people: _People) -> None:
    answer = people.set_inactive(people.holder)

    assert answer == (409, {"exception": "PersonHoldsOpenAssignment"})
    assert people.listed()[str(people.holder)] == (PersonStatus.ACTIVE, 1)


def test_the_active_coordinators_are_listed(people: _People) -> None:
    status, coordinators = people.call("list_active_coordinators")

    assert status == 200
    assert isinstance(coordinators, list)
    assert [(line["person"], line["open_load"]) for line in coordinators] == [
        (str(_COORDINATOR), 0)
    ]
