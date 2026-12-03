"""Records of models' weights and of roles, and one computer whose subscriber reads them.

A test of the weights' reactions arranges the records that Models and datasets writes, the role
grants that judge a deletion, and the arrival of each, then reads the flags that Synchronisation
and membership keeps (D-370, D-853). The records name invented people and models.
"""

import datetime as dt
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, ModelId, PersonId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.synchronisation import records
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.weights import MODEL, ModelWeights, WeightsRows
from tests.support.bus import History, Waiting, arrival
from tests.support.clock import START

EXPERT: Final = PersonId(uuid.UUID("3a9d0c52-7e41-4b8f-9d26-1c5e8a7b3f04"))
PRACTITIONER: Final = PersonId(uuid.UUID("8b2e6f13-4c7a-4d95-a1e8-6f0b3d9c2a57"))
ANNOTATOR: Final = PersonId(uuid.UUID("c5f1a8e2-9b3d-4a67-8e10-2d4c6b8a0f93"))
DETECTOR: Final = ModelId(uuid.UUID("0d4b8e2a-6c1f-4f39-b7a5-9e3d1c8a6b20"))
LAPTOP: Final = ComputerKeyId("cd" * 32)


def act(record_type: str, author: PersonId, model: ModelId, version: int = 1) -> Record:
    """Make a record of Models and datasets that names a model, signed on another laptop.

    A Model record names its model under «id»; the other three types name it under «model».

    Args:
        record_type: Model, WeightsDeletion, ModelRemoval or FileDeletedForGood.
        author: The person who made the act.
        model: The model that the act names.
        version: The record type's version.

    Returns:
        The record, without a verdict.
    """
    name = "id" if record_type == MODEL else "model"
    return _record(record_type, author, {name: str(model)}, version)


def grant(person: PersonId, role: Role) -> Record:
    """Make a RoleGrant record that holds from a year before the fake clock's start.

    Args:
        person: The person who holds the role.
        role: The role.

    Returns:
        The record, without a verdict.
    """
    body = records.RoleGrantBody(
        person=person, role=role, valid_from=START - dt.timedelta(days=365), valid_to=None
    )
    return _record(records.ROLE_GRANT, person, body.model_dump(mode="json"), 1)


def removal(granted: Record, removed_at: dt.datetime) -> Record:
    """Make the record by which a coordinator removes a grant, superseding its record (D-265).

    Args:
        granted: The RoleGrant record that gave the grant.
        removed_at: The instant of the removal.

    Returns:
        The record, without a verdict.
    """
    body = {**granted.body, "removed_at": removed_at.isoformat()}
    made = _record(records.ROLE_GRANT, granted.author, body, 1)
    return made.model_copy(update={"superseded_record": granted.identifier})


def _record(record_type: str, author: PersonId, body: Mapping[str, object], version: int) -> Record:
    return Record.model_validate(
        {
            "identifier": new_record_id(START),
            "type": record_type,
            "version": version,
            "author": author,
            "key": LAPTOP,
            "time": START,
            "superseded_record": None,
            "body": dict(body),
        }
    )


@dataclass
class Computer:
    """One computer's file of Synchronisation and membership, with its subscriber over it.

    Attributes:
        own: The module's file.
        history: The records that arrived on the computer.
        minute: The minute of the last arrival after the fake clock's start.
    """

    own: OwnFile
    history: History = field(default_factory=History)
    minute: int = 0

    def arrive(self, *made: Record, verdict: Verdict = Verdict.COUNTS) -> None:
        """Land records one minute apart, in order, and let the subscriber catch up.

        Args:
            *made: The records, without verdicts.
            verdict: The verdict of each record's arrival check.
        """
        for record in made:
            self.minute += 1
            self.history.land(arrival(record, self.minute, verdict))
        self.catch_up()

    def catch_up(self) -> None:
        """Hand the subscriber every record after its checkpoint, as a restart does."""
        SynchronisationSubscriber(self.own).subscriber.catch_up(self.history, Waiting(self.history))

    def weights(self) -> list[ModelWeights]:
        """Read the flags of every model that a record named.

        Returns:
            Each model with its flags.
        """
        return WeightsRows(self.own.connection).models()


@contextmanager
def computer(folder: Path) -> Iterator[Computer]:
    """Open a computer's file of Synchronisation and membership in a folder of the test.

    Args:
        folder: The data folder, created when missing.

    Yields:
        The computer, whose file closes when the with block ends.
    """
    folder.mkdir(parents=True, exist_ok=True)
    with open_own_file(folder) as own:
        yield Computer(own)
