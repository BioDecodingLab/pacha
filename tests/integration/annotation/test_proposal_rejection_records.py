"""Two coordinators reject one proposal on two computers, over the real file and record files.

Each rejection leaves in a signed record file that the Rust check accepts (D-581). The first to
arrive counts on every computer, and the other stays in the history, not counted (UC-37 V3.2,
D-370). A replay after a record that lands late gives the rows of the computer that received every
record in order (C52 of D-1079).
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.record_files import Ed25519Signer
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import write_and_check
from tests.support.bus import arrival
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test
from tests.support.rule_contract import RuleScene

_FIRST_REASON: Final = "The national list gives the species as Near Threatened"
_SECOND_REASON: Final = "The table repeats an old category"
_ROWS: Final = (
    "SELECT * FROM threat_category_proposal ORDER BY id",
    "SELECT id, counts, arrived_stamp FROM field_version WHERE supersedes IS NOT NULL ORDER BY id",
)


def _rows(world: PartitionWorld) -> list[list[tuple[object, ...]]]:
    return [world.rows(statement) for statement in _ROWS]


def _send(world: PartitionWorld, signer: Ed25519Signer, path: Path) -> Record:
    # The rejection leaves in a signed file that the Rust check accepts, and the cloud store
    # hands on the record that the file carries (D-581).
    checked = write_and_check(world, signer, path)
    assert checked.verdict is FileVerdict.ACCEPTED
    (record,) = checked.lines
    return record


def _land(world: PartitionWorld, *records: tuple[Record, int]) -> None:
    # Each record arrives at the minute beside it, and the bus hands it to the subscriber.
    world.history.land(*(arrival(record, minute) for record, minute in records))
    world.bus.catch_up()


def test_the_first_rejection_to_arrive_counts_on_both_computers_and_after_a_replay(
    tmp_path: Path,
) -> None:
    hers, his = signer_for_test(), signer_for_test()
    (tmp_path / "files").mkdir()
    with (
        PartitionWorld.open(tmp_path / "hers", key=hers.key) as greta,
        PartitionWorld.open(tmp_path / "his", key=his.key) as hugo,
        PartitionWorld.open(tmp_path / "fresh") as fresh,
    ):
        scene = RuleScene.found(greta)
        other = PersonId(uuid.uuid4())
        for world in (greta, hugo, fresh):
            scene.known_in(world)
            world.people.give(other, Role.COORDINATOR)
        shared = (scene.founding, scene.species_record, scene.proposal_record)
        _land(hugo, *zip(shared, (1, 2, 2), strict=True))
        # Hugo rejects first on his clock, so his record's identifier is the lower, yet Greta's
        # file reaches the cloud store first.
        hugo.service.reject_threat_category_proposal(other, scene.proposal, _SECOND_REASON)
        greta.clock.advance(dt.timedelta(minutes=1))
        greta.service.reject_threat_category_proposal(
            scene.coordinator, scene.proposal, _FIRST_REASON
        )
        hers_received = _send(greta, hers, tmp_path / "files" / "hers.jsonl")
        his_received = _send(hugo, his, tmp_path / "files" / "his.jsonl")
        late = scene.sign(accepted_proposals=frozenset())

        _land(hugo, (hers_received, 5))
        shown_to_hugo = hugo.rows("SELECT state, rejection_reason FROM threat_category_proposal")
        _land(hugo, (his_received, 6))
        _land(greta, (hers_received, 5), (his_received, 6))
        before_replay = _rows(greta)
        # A version signed over version 1 lands stamped before both rejections, so each computer
        # clears its derived rows and replays every arrived record (D-597, D-1091).
        _land(greta, (late, 4))
        _land(hugo, (late, 4))
        _land(
            fresh,
            *zip(shared, (1, 2, 2), strict=True),
            (late, 4),
            (hers_received, 5),
            (his_received, 6),
        )

        assert his_received.identifier < hers_received.identifier
        assert shown_to_hugo == [("Rejected", _FIRST_REASON)]
        assert greta.rows("SELECT state, rejection_reason FROM threat_category_proposal") == [
            ("Rejected", _FIRST_REASON)
        ]
        assert greta.rows(
            "SELECT id, counts FROM field_version WHERE supersedes IS NOT NULL ORDER BY counts"
        ) == [(str(his_received.identifier), 0), (str(hers_received.identifier), 1)]
        assert _rows(hugo) == _rows(greta) == _rows(fresh) == before_replay
