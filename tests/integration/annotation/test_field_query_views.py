"""The queries of the observation fields over the real SQLite files of the modules (D-1057).

Each test arranges the rows that its read looks at, in the file of the module that owns them.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pacha.annotation.field_queries import FieldQueryReads
from pacha.annotation.field_use_views import FieldUseViews
from pacha.shared_kernel.enumerations import BatchState, MembershipEnd
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import FieldValueId, ModelId, ObservationFieldId, RecordId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.views import BlankingView, OwnerFile
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.field_restriction_contract import answer_the_field, create_burrow, restrict
from tests.support.fields import EXPERT, FieldScene
from tests.support.module_files import ModuleFiles

if TYPE_CHECKING:
    from pydantic import JsonValue

_FIELD = ObservationFieldId(uuid.UUID(int=71))
_OTHER = ObservationFieldId(uuid.UUID(int=72))


@pytest.fixture(name="annotation")
def fixture_annotation(module_files: ModuleFiles) -> Iterator[FieldQueryReads]:
    module_files.create(Module.ANNOTATION)
    with closing(open_file(module_files.path(Module.ANNOTATION))) as connection:
        yield FieldQueryReads(connection)


def _batch(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test names the parts it needs.
    files: ModuleFiles,
    code: str,
    state: BatchState,
    *,
    asked: ObservationFieldId | None = None,
    recorded: ObservationFieldId | None = None,
    memberships: tuple[tuple[bool, MembershipEnd | None], ...] = (),
) -> None:
    (batch,) = files.arrange(Module.ANNOTATION, "batch", {"code": code, "state": state})
    files.arrange(
        Module.ANNOTATION,
        "annotation_batch",
        {"id": batch, "recorded_fields": [] if recorded is None else [str(recorded)]},
    )
    if asked is not None:
        files.arrange(
            Module.ANNOTATION,
            "annotation_batch_asked_fields",
            {"annotation_batch": batch, "observation_field": str(asked)},
        )
    files.arrange(
        Module.ANNOTATION,
        "batch_membership",
        *({"batch": batch, "held": held, "freed_because": freed} for held, freed in memberships),
    )


def test_the_open_batches_that_ask_a_field_count_their_held_and_completed_sequences(
    module_files: ModuleFiles, annotation: FieldQueryReads
) -> None:
    held, completed = (True, None), (False, MembershipEnd.COMPLETE)
    removed = (False, MembershipEnd.MOVED_OUT_BY_A_COORDINATOR)
    _batch(
        module_files,
        "B-ASKS",
        BatchState.OPEN,
        asked=_FIELD,
        memberships=(held, completed, removed),
    )
    # A retirement or a restriction dropped the row, though the batch's record names the field.
    _batch(module_files, "B-LEFT", BatchState.OPEN, recorded=_FIELD, memberships=(held,))
    _batch(module_files, "B-SHUT", BatchState.COMPLETE, asked=_FIELD, memberships=(held,))
    _batch(module_files, "B-ELSE", BatchState.OPEN, asked=_OTHER, memberships=(held,))

    batches = annotation.asking_batches(_FIELD)

    assert batches == [("B-ASKS", 2)]


def test_the_tolerance_is_that_of_the_rule_in_force(
    module_files: ModuleFiles, annotation: FieldQueryReads
) -> None:
    old, current = module_files.arrange(
        Module.ANNOTATION,
        "consensus_rule",
        {"organisation_ruled": None},
        {"organisation_ruled": str(uuid.uuid4())},
    )
    module_files.arrange(
        Module.ANNOTATION,
        "number_field_setting",
        {"consensus_rule": old, "number_field": str(_FIELD), "tolerance": 9.0},
        {"consensus_rule": current, "number_field": str(_FIELD), "tolerance": 2.0},
    )

    found = annotation.tolerance_in_force(_FIELD), annotation.tolerance_in_force(_OTHER)

    assert found == (2.0, None)


def test_the_proposals_on_a_field_are_counted_by_model_and_narrowed_to_one_value(
    module_files: ModuleFiles, annotation: FieldQueryReads
) -> None:
    model, value = ModelId(uuid.uuid4()), FieldValueId(uuid.uuid4())
    (asked,) = module_files.arrange(
        Module.ANNOTATION, "field_of_a_sequence", {"field": str(_FIELD)}
    )
    (other,) = module_files.arrange(
        Module.ANNOTATION, "field_of_a_sequence", {"field": str(_OTHER)}
    )
    observations = module_files.arrange(
        Module.ANNOTATION,
        "observation",
        {"field_of_a_sequence": asked},
        {"field_of_a_sequence": asked},
        {"field_of_a_sequence": other},
    )
    module_files.arrange(
        Module.ANNOTATION,
        "proposal",
        *({"id": each, "proposed_by": str(model)} for each in observations),
    )
    module_files.arrange(
        Module.ANNOTATION,
        "observation_values",
        {"observation": observations[0], "field_value": str(value)},
    )

    every = annotation.proposals_naming(_FIELD, None)
    narrowed = annotation.proposals_naming(_FIELD, value)

    assert (every, narrowed) == ({model: 2}, {model: 1})


def test_the_versions_and_packages_that_carry_a_field_come_from_their_owners_files(
    module_files: ModuleFiles,
) -> None:
    first, second = module_files.arrange(
        Module.MODELS,
        "dataset_version",
        {"name": "sierra-2026-v1", "number": 1},
        {"name": "puna-2026-v1", "number": 1},
    )
    module_files.arrange(
        Module.MODELS,
        "carried_field",
        {"dataset_version": first, "field": str(_FIELD)},
        {"dataset_version": second, "field": str(_OTHER)},
    )
    module_files.arrange(
        Module.PUBLICATION,
        "published_package",
        {"title": "Monitoreo", "version_number": "1.0", "observation_tags": [str(_FIELD)]},
        {"title": "Otro", "version_number": "1.0", "observation_tags": [str(_OTHER)]},
    )
    uses = FieldUseViews.in_folder(module_files.folder)

    carrying = uses.versions_carrying(_FIELD), uses.packages_carrying(_FIELD)

    assert carrying == (("sierra-2026-v1",), ("Monitoreo 1.0",))


def _blanking_view(folder: Path) -> BlankingView:
    files = ModuleFiles(folder)
    files.create(Module.SYNCHRONISATION)
    # The core opens the outbox at its start, so its file is there whenever a query reads it.
    with RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)):
        pass
    return BlankingView(files.owner_file(Module.SYNCHRONISATION), OwnerFile(folder / OUTBOX_FILE))


def test_the_blanking_of_a_coordinator_counts_while_it_still_waits_to_be_sent(
    tmp_path: Path,
) -> None:
    with FieldScene.open(tmp_path) as scene:
        field = create_burrow(scene)
        answer_the_field(scene, field)
        restrict(scene.world.service, field, blank=True)

        blanked_at = _blanking_view(tmp_path).get_blanking_time(field)

        assert blanked_at == scene.world.clock.now()


def test_the_latest_blanking_that_counts_decides_and_a_refused_one_does_not(
    module_files: ModuleFiles,
) -> None:
    early = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.UTC)
    body = {"blanked": True, "field": str(_FIELD)}
    ordinary = {"field": str(_FIELD)}
    elsewhere = {"blanked": True, "field": str(_OTHER)}
    module_files.arrange(
        Module.SYNCHRONISATION,
        "record",
        {"type": "Answer", "verdict": Verdict.COUNTS, "time": early, "body": body},
        {
            "type": "Answer",
            "verdict": Verdict.COUNTS,
            "time": early + dt.timedelta(days=1),
            "body": body,
        },
        {
            "type": "Answer",
            "verdict": Verdict.NOT_COUNTED,
            "time": early + dt.timedelta(days=2),
            "body": body,
        },
        {
            "type": "Answer",
            "verdict": Verdict.COUNTS,
            "time": early + dt.timedelta(days=3),
            "body": ordinary,
        },
        {
            "type": "Answer",
            "verdict": Verdict.COUNTS,
            "time": early + dt.timedelta(days=4),
            "body": elsewhere,
        },
    )

    view = _blanking_view(module_files.folder)

    assert view.get_blanking_time(_FIELD) == early + dt.timedelta(days=1)


def test_a_waiting_ordinary_answer_or_blanking_of_another_field_does_not_move_the_time(
    module_files: ModuleFiles,
) -> None:
    early = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.UTC)
    bodies: tuple[dict[str, JsonValue], ...] = (
        {"blanked": True, "field": str(_FIELD)},
        {"field": str(_FIELD)},
        {"blanked": True, "field": str(_OTHER)},
    )
    view = _blanking_view(module_files.folder)
    with RecordOutbox(module_files.folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
        for day, body in enumerate(bodies):
            made_at = early + dt.timedelta(days=day)
            outbox.append(
                Record(
                    identifier=RecordId(new_record_id(made_at)),
                    type="Answer",
                    version=1,
                    author=EXPERT,
                    key=KEY,
                    time=made_at,
                    superseded_record=None,
                    body=body,
                )
            )

    assert view.get_blanking_time(_FIELD) == early


def test_a_field_that_no_act_blanked_has_no_blanking_time(module_files: ModuleFiles) -> None:
    module_files.arrange(Module.ANNOTATION, "batch", {"code": "B-1", "state": BatchState.OPEN})

    with pytest.raises(UnknownIdentifierError):
        _blanking_view(module_files.folder).get_blanking_time(_FIELD)
