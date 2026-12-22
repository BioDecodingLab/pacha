"""The choices of an expert follow from their records, on the real SQLite file and record file.

A notice, a current species model, a current detector, a comparison model and a threshold go into a
real signed record file. A second computer reads the file's lines and applies them to a fresh file
of its own; both files must then hold the same rows (QA-4, S2 of D-1061). A third computer takes
the records in the opposite order, so each choice comes before the model it names, and still derives
the same choices. Annotation reads them through the read-only views (D-1058), so the test reads each
computer's choices through those views too.
"""

# pylint: disable=duplicate-code  # Every module writes its record file in the same steps.

from collections.abc import Sequence
from pathlib import Path

from pacha.shared_kernel.enumerations import ModelState
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import DetectorId, ModelId
from pacha.shared_kernel.record_files import FirstLine, write_record_file
from pacha.shared_kernel.records import Record, decode_record, encode_record
from pacha.shared_kernel.views import ModelsView, ModelView, OwnerFile
from tests.support.bus import arrival
from tests.support.models import (
    EXPERT,
    OBSERVATION_TYPE,
    ORGANISATION,
    SPECIES,
    ModelsWorld,
)
from tests.support.records import signer_for_test
from tests.support.settings import accepted_species_model, species_in_use

_CHOICES = (
    "SELECT job, current_model, comparison_model FROM job_setting ORDER BY job",
    "SELECT id, detection_threshold FROM detector ORDER BY id",
    "SELECT id, state FROM model ORDER BY id",
)


def _digest(folder: Path) -> str:
    return OwnerFile(own_file_path(folder, Module.MODELS)).digest()


def _read_by_annotation(folder: Path, detector: ModelId) -> tuple[object, ...]:
    """Give each job's model, the comparison model and the threshold as the views give them."""
    owner = OwnerFile.of(folder, Module.MODELS)
    view = ModelsView(owner)
    species = view.current_species_model()
    compared = view.comparison_model()
    return (
        None if species is None else species.model,
        None if compared is None else compared.model,
        view.usual_detection_threshold(),
        ModelView(owner).is_current_for(detector, OBSERVATION_TYPE),
        ModelView(owner).is_current_for(detector, SPECIES),
    )


def _through_a_record_file(records: Sequence[Record]) -> list[Record]:
    signer = signer_for_test()
    first = FirstLine(
        format=1,
        organisation=ORGANISATION,
        folder="shared",
        key=signer.key,
        number=1,
        previous=None,
    )
    written = write_record_file(first, [encode_record(r) for r in records], signer)
    return [decode_record(line) for line in written.content.split(b"\n")[1 : 1 + len(records)]]


def test_a_second_computer_derives_the_same_choices_from_the_record_file(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path / "author") as author:
        detector, species = species_in_use(author)
        compared = accepted_species_model(author, detector, "SpeciesNet compared")
        author.service.post_choice_notice(EXPERT, OBSERVATION_TYPE)
        author.service.set_current_model(
            EXPERT, OBSERVATION_TYPE, detector, warning_confirmed=False
        )
        author.service.set_comparison_model(EXPERT, compared)
        author.service.set_detection_threshold(EXPERT, DetectorId(detector), 0.35)
        author.arrive()
        read = _read_by_annotation(tmp_path / "author", detector)
        assert read == (species, compared, 0.35, True, False)
        records = _through_a_record_file(author.outbox.waiting.made)
        with ModelsWorld.open(tmp_path / "reader") as reader:
            reader.history.land(*(arrival(r, minute) for minute, r in enumerate(records)))
            reader.outbox.bus.catch_up()
            # The author sets the accepted state by hand, since the acceptance is another task's.
            reader.set_state(compared, ModelState.ACCEPTED)
            assert _digest(tmp_path / "reader") == _digest(tmp_path / "author")
            assert _read_by_annotation(tmp_path / "reader", detector) == read
        with ModelsWorld.open(tmp_path / "late") as late:
            late.history.land(*(arrival(r, minute) for minute, r in enumerate(reversed(records))))
            late.outbox.bus.catch_up()
            late.set_state(compared, ModelState.ACCEPTED)
            assert [late.rows(query) for query in _CHOICES] == [
                author.rows(query) for query in _CHOICES
            ]
