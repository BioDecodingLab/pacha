"""The contract binding of get_analysis_inputs: a folder that holds a detection history.

No task writes analysis input files to a folder yet, so the destination is a fake that holds one
file and the record that signs it, as the folder will (UC-11 V3.2, D-587).
"""

# pylint: disable=duplicate-code  # The queries of the module share the shape of their binding.

import datetime as dt
import uuid

from pacha.publication.staging import Staging
from pacha.shared_kernel.dtos import AnalysisInputFile, AnalysisInputs, ReleaseRecord
from pacha.shared_kernel.enumerations import AnalysisInputKind, EvidenceLevel
from pacha.shared_kernel.identifiers import PersonId
from tests.contract_bindings.publication.query_table import (
    Arguments,
    QueryBinding,
    coordinator_exists,
    coordinator_holds_role,
    query_opener,
)
from tests.support.export_fakes import FakeDestination
from tests.support.publication import RULE_VERSION, PublicationWorld

_FILE = AnalysisInputFile(
    name="detection-history-tapirus-pinchaque.csv",
    kind=AnalysisInputKind.DETECTION_HISTORY,
    evidence_level=EvidenceLevel.FINAL_FIELDS,
    script="library(unmarked)",
)


_RECORD = ReleaseRecord(
    consensus_rule_version=RULE_VERSION,
    record_files_read=3,
    last_cloud_connection=dt.datetime(2026, 11, 2, 9, 30, tzinfo=dt.UTC),
    signed_by=PersonId(uuid.UUID(int=77)),
)


def _destination(staging: Staging) -> FakeDestination:
    return FakeDestination(staging, analysis=[_FILE], release=_RECORD)


def _holds(world: PublicationWorld, args: Arguments, result: object) -> bool:
    del world, args
    return result == AnalysisInputs(files=(_FILE,), release_record=_RECORD)


def _plain(world: PublicationWorld) -> Arguments:
    return {"coordinator": world.coordinator, "destination": str(world.out)}


open_world = query_opener(
    QueryBinding(
        plain=_plain,
        meets={
            "P1": coordinator_exists,
            "P2": coordinator_holds_role,
            "P3": lambda _, args: args["destination"] != "",
        },
        result=_holds,
        destination=_destination,
    )
)
