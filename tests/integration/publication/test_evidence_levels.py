"""The export reads the season at each level of evidence, over real files (UC-11 main.1, main.2).

The invented season of ``PublicationWorld`` sits in the files of the Field register, Media and
Annotation, with the first four sequences of the Final fields. This test adds what the other levels
decide on top of it: fields that are not Final with the values that their vote puts ahead and the
answers that gave them, and the proposals of models, each with its probability, in the files of
Annotation and of Models and datasets. DuckDB reads the files read-only, and each test reads its
own folder (D-1050, D-530, D-316, D-1119).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from types import MappingProxyType
from typing import Final, NamedTuple

import pytest

from pacha.publication.levels import NO_AUTOMATION
from pacha.publication.rows import PackageSources
from pacha.publication.sources import read_packages
from pacha.shared_kernel.copied_tables import CopiedTables
from pacha.shared_kernel.dtos import ExportScope
from pacha.shared_kernel.enumerations import (
    AnswerState,
    CaptureMethod,
    ClassificationMethod,
    EvidenceLevel,
    FieldReaders,
    FieldState,
    FileState,
    FinalKind,
    InferenceRunState,
    MediaKind,
    Role,
    TrackKind,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import FieldValueId, ModelId, SurveyId
from pacha.shared_kernel.model_results import AutomatedCategories
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.views import AnalysisFiles
from tests.support.module_files import ModuleFiles
from tests.support.publication import PublicationWorld
from tests.support.publication_season import SEASON, START, moment, text

FINAL = EvidenceLevel.FINAL_FIELDS
EXPERTS = EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS
EVERYONE = EvidenceLevel.EVERY_HUMAN_ANSWER
MODELS = EvidenceLevel.MODELS_ONLY
WHEN = dt.datetime(2025, 4, 2, 9, 0, tzinfo=dt.UTC)

# The fields of a sequence that the season holds, and those that the arrangement adds. Each
# sequence has one track, numbered as the season numbers them.
TAPIR_SPECIES = uuid.UUID(int=6001)
TAPIR_BEHAVIOUR = uuid.UUID(int=6003)
TAPIR_NOTES = uuid.UUID(int=6005)
GENUS_SPECIES = uuid.UUID(int=6006)
GENUS_COUNT = uuid.UUID(int=6007)
PERSON_TYPE = uuid.UUID(int=6008)
SILENT_SPECIES = uuid.UUID(int=6009)
GENUS_BEHAVIOUR, GENUS_LIFE_STAGE, GENUS_SEX, GENUS_COAT, GENUS_NOTES = (
    uuid.UUID(int=number) for number in range(6010, 6015)
)
SILENT_TIE, SILENT_COUNT, PERSON_SPECIES, SILENT_TYPE = (
    uuid.UUID(int=number) for number in range(6015, 6019)
)
BLUR_SPECIES, PERSON_BEHAVIOUR = uuid.UUID(int=6020), uuid.UUID(int=6021)
BLUR, BLUR_MEDIUM, BLUR_TRACK, BLUR_TYPE = (
    uuid.UUID(int=1005),
    uuid.UUID(int=1107),
    uuid.UUID(int=4005),
    uuid.UUID(int=6019),
)
QUIET, QUIET_MEDIUM = uuid.UUID(int=1006), uuid.UUID(int=1108)
TRACKS = {
    SEASON.tapir: uuid.UUID(int=4001),
    SEASON.genus: uuid.UUID(int=4002),
    SEASON.person: uuid.UUID(int=4003),
    SEASON.silent: uuid.UUID(int=4004),
    BLUR: BLUR_TRACK,
}
LIFE_STAGE_FIELD, SEX_FIELD, ADULT, MALE, BLANK = (
    uuid.UUID(int=2007),
    uuid.UUID(int=2008),
    uuid.UUID(int=3008),
    uuid.UUID(int=3009),
    uuid.UUID(int=3010),
)
CLASSIFIER, PERSON_MODEL, DETECTOR, UNTESTED = (uuid.UUID(int=number) for number in range(61, 65))
USUAL_RUN, RECOMPUTE_RUN, RUNNING_RUN = (uuid.UUID(int=71), uuid.UUID(int=72), uuid.UUID(int=73))
HUMAN = "human"
MACHINE = "machine"
SURE = 0.95
"""A probability above every threshold below, which a proposal has unless an entry names another."""


_AUTOMATED: AutomatedCategories = MappingProxyType(
    {
        ModelId(CLASSIFIER): {
            FieldValueId(SEASON.values[name]): 0.9
            for name in ("Mountain tapir", "Walks", "Private note")
        },
        ModelId(PERSON_MODEL): {FieldValueId(SEASON.values["Person"]): 0.8},
        ModelId(DETECTOR): {FieldValueId(BLANK): 0.2},
    }
)
"""What each model automated, with its threshold: the mountain tapir but not the tapir genus, and
the blank. The fourth model is not in the mapping, as a public model that nobody tested."""


class Seen(NamedTuple):
    """What a test looks at in one row of the observations table."""

    observation_type: str
    scientific_name: str | None = None
    animals: int | None = None
    behavior: str | None = None
    life_stage: str | None = None
    sex: str | None = None
    tags: tuple[str, ...] = ()
    method: str = HUMAN


type Summary = dict[uuid.UUID, list[Seen]]


@dataclasses.dataclass
class Reading:
    """A world with the season and its open fields arranged, and the way to read it at a level."""

    world: PublicationWorld

    def summary(self, level: EvidenceLevel, automated: AutomatedCategories = _AUTOMATED) -> Summary:
        """Read the season's one package at a level and sum up the rows of its observations."""
        package = self.package(level, automated)
        found: Summary = {}
        for row in package.observations:
            found.setdefault(row.sequence, []).append(
                Seen(
                    row.observation_type.value,
                    row.scientific_name,
                    row.count,
                    row.behavior,
                    row.life_stage,
                    row.sex,
                    tuple(tag.value for tag in row.tags),
                    row.classification_method.value,
                )
            )
        return {sequence: sorted(rows, key=str) for sequence, rows in found.items()}

    def package(
        self, level: EvidenceLevel, automated: AutomatedCategories = _AUTOMATED
    ) -> PackageSources:
        """Read the season's one package at a level, with the models' automated categories."""
        scope = ExportScope(
            surveys=frozenset({SurveyId(SEASON.survey)}), deployments=frozenset(), period=None
        )
        designs = self.world.deployments().sampling_designs_of(scope)
        modules = [Module.FIELD_REGISTER, Module.MEDIA, Module.ANNOTATION]
        if level is MODELS:
            modules.append(Module.MODELS)
        files = AnalysisFiles(self.world.files.folder, modules)
        with files.reading() as session:
            ((_, package),) = read_packages(
                session, scope, designs, level=level, automated=automated
            ).items()
        return package


@pytest.fixture
def reading(tmp_path: Path) -> Iterator[Reading]:
    with PublicationWorld.open(tmp_path / "data") as world:
        world.season()
        _arrange_blur(world.files)
        _arrange_quiet(world.files)
        _arrange_open_fields(world.files)
        _arrange_proposals(world.files)
        yield Reading(world)


def _arrange_sequence(
    files: ModuleFiles, sequence: uuid.UUID, photo: uuid.UUID, file_name: str, day: int
) -> None:
    """Add a sequence with its one still photo at the east deployment, and nothing else."""
    files.arrange(Module.MEDIA, "sequence", {"id": sequence, "captured_at": START})
    files.arrange(
        Module.MEDIA,
        "media",
        {
            "id": photo,
            "kind": MediaKind.STILL,
            "file_state": FileState.AVAILABLE,
            "file_public": True,
        },
    )
    files.arrange(
        Module.MEDIA,
        "card_medium",
        {
            "id": photo,
            "file_name": file_name,
            "capture_method": CaptureMethod.ACTIVITY_DETECTION,
            "timestamp": moment(day),
            "camera_timestamp": moment(day),
            "deployment": SEASON.east,
            "sequence": sequence,
            "store_path": f"cards/{file_name}",
        },
    )


def _arrange_blur(files: ModuleFiles) -> None:
    """Add a fifth sequence whose animal the experts agreed that nobody can name."""
    _arrange_sequence(files, BLUR, BLUR_MEDIUM, "IMG_0006.JPG", 14)
    files.arrange(
        Module.ANNOTATION,
        "track",
        {"id": BLUR_TRACK, "number": 5, "kind": TrackKind.ANIMAL, "sequence": BLUR},
    )
    files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {
            "id": BLUR_TYPE,
            "track": BLUR_TRACK,
            "sequence": BLUR,
            "field": SEASON.fields["Observation type"],
            "state": FieldState.FINAL,
            "final_kind": FinalKind.UNKNOWN,
        },
    )


def _arrange_quiet(files: ModuleFiles) -> None:
    """Add a sixth sequence that no field reaches and no proposal covers: its photo, and no answer.

    The sequence gives no observation at any level, so each level's whole summary shows that none
    of them names it as unclassified, whatever else the file holds.
    """
    _arrange_sequence(files, QUIET, QUIET_MEDIUM, "IMG_0007.JPG", 15)


def _arrange_open_fields(files: ModuleFiles) -> None:
    """Add what the vote puts ahead on fields that are not Final, and the answers behind it."""
    annotation = Module.ANNOTATION
    for field, name, column in (
        (LIFE_STAGE_FIELD, "Etapa", "lifeStage"),
        (SEX_FIELD, "Sexo", "sex"),
    ):
        files.arrange(
            annotation,
            "observation_field",
            {
                "id": field,
                "name": text(name, None),
                "camtrap_column": column,
                "has_standard_column": True,
                "readers": FieldReaders.EVERY_MEMBER,
            },
        )
    for value, field, name, term in (
        (ADULT, LIFE_STAGE_FIELD, "Adulto", "adult"),
        (MALE, SEX_FIELD, "Macho", "male"),
        (BLANK, SEASON.fields["Observation type"], "Vacía", "blank"),
    ):
        files.arrange(
            annotation,
            "field_value",
            {"id": value, "name": text(name, None), "camtrap_term": term, "field": field},
        )
    values, fields = SEASON.values, SEASON.fields
    # Each entry: the new field of a sequence, its sequence, its field and the values ahead.
    added = [
        (GENUS_BEHAVIOUR, SEASON.genus, fields["Behaviour"], [values["Walks"]]),
        (GENUS_LIFE_STAGE, SEASON.genus, LIFE_STAGE_FIELD, [ADULT]),
        (GENUS_SEX, SEASON.genus, SEX_FIELD, [MALE]),
        (GENUS_COAT, SEASON.genus, fields["Coat"], [values["Wet"]]),
        (GENUS_NOTES, SEASON.genus, fields["Notes"], [values["Private note"]]),
        (SILENT_TIE, SEASON.silent, fields["Behaviour"], []),
        (SILENT_COUNT, SEASON.silent, fields["Count"], []),
        (PERSON_SPECIES, SEASON.person, fields["Species"], [values["Mountain tapir"]]),
        (PERSON_BEHAVIOUR, SEASON.person, fields["Behaviour"], [values["Walks"]]),
    ]
    for item, sequence, field, ahead in added:
        files.arrange(
            annotation,
            "field_of_a_sequence",
            {
                "id": item,
                "track": TRACKS[sequence],
                "sequence": sequence,
                "field": field,
                "state": FieldState.OPEN,
            },
        )
        for value in ahead:
            files.arrange(
                annotation,
                "field_of_a_sequence_values_ahead",
                {"field_of_a_sequence": item, "field_value": value},
            )
    # The season's open count of the genus and species of the silent sequence take their leads.
    files.arrange(
        annotation,
        "field_of_a_sequence_values_ahead",
        {"field_of_a_sequence": SILENT_SPECIES, "field_value": values["Mountain tapir"]},
        # A Final field never keeps a value ahead, yet a stale row must not change what it gives.
        {"field_of_a_sequence": TAPIR_SPECIES, "field_value": values["Tapir"]},
    )
    _lead_with_number(files, GENUS_COUNT, 3.0)
    _lead_with_number(files, SILENT_COUNT, 0.0)
    _arrange_answers(files)


def _lead_with_number(files: ModuleFiles, item: uuid.UUID, number: float) -> None:
    """Set the number that the vote of a field puts ahead, as the subscriber's judgement does."""
    with closing(open_file(files.path(Module.ANNOTATION))) as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET number_ahead = ? WHERE id = ?", (number, str(item))
        )
        connection.commit()


def _answer(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of an answer.
    files: ModuleFiles,
    item: uuid.UUID,
    sequence: uuid.UUID,
    role: Role,
    *,
    counted: bool = True,
    state: AnswerState = AnswerState.CURRENT,
    arrived: bool = True,
    flagged: bool = False,
) -> None:
    identifier = uuid.uuid4()
    files.arrange(
        Module.ANNOTATION,
        "observation",
        {
            "id": identifier,
            "classification_method": ClassificationMethod.HUMAN,
            "sequence": sequence,
            "field_of_a_sequence": item,
            "arrived_at": WHEN if arrived else None,
        },
    )
    files.arrange(
        Module.ANNOTATION,
        "answer",
        {
            "id": identifier,
            "author_role": role,
            "counted": counted,
            "state": state,
            "flagged": flagged,
        },
    )


def _arrange_answers(files: ModuleFiles) -> None:
    """Add the answers that decide which open fields each level takes.

    The genus's count has an annotator's answer. Its behaviour has an annotator's and an expert's
    that a doubt flags. Its life stage, sex and coat each have one expert's answer that no longer
    stands, does not count or has not arrived, and its notes, a restricted field, an annotator's.
    The silent sequence's species has a specialist's answer, its tie an expert's and its count an
    annotator's. The person sequence's behaviour has an annotator's answer and an expert's, which
    shows that an expert's answer counts whoever else answered. Nobody answered the species of the
    person sequence.
    """
    genus, silent = SEASON.genus, SEASON.silent
    _answer(files, GENUS_COUNT, genus, Role.ANNOTATOR)
    _answer(files, GENUS_BEHAVIOUR, genus, Role.ANNOTATOR)
    _answer(files, GENUS_BEHAVIOUR, genus, Role.EXPERT, flagged=True)
    _answer(files, GENUS_LIFE_STAGE, genus, Role.EXPERT, state=AnswerState.SUPERSEDED)
    _answer(files, GENUS_SEX, genus, Role.EXPERT, counted=False)
    _answer(files, GENUS_COAT, genus, Role.EXPERT, arrived=False)
    _answer(files, GENUS_NOTES, genus, Role.ANNOTATOR)
    _answer(files, SILENT_SPECIES, silent, Role.SPECIALIST)
    _answer(files, SILENT_TIE, silent, Role.EXPERT)
    _answer(files, SILENT_COUNT, silent, Role.ANNOTATOR)
    _answer(files, PERSON_BEHAVIOUR, SEASON.person, Role.ANNOTATOR)
    _answer(files, PERSON_BEHAVIOUR, SEASON.person, Role.EXPERT)


class Proposed(NamedTuple):
    """One proposal to arrange: the field of a sequence that it is about, who made it and how."""

    item: uuid.UUID
    sequence: uuid.UUID
    model: uuid.UUID
    run: uuid.UUID
    value: uuid.UUID
    probability: float = SURE
    made: dt.datetime = WHEN
    arrived: bool = True


def _arrange_runs_and_fields(files: ModuleFiles) -> None:
    """Add the three runs, and the two open fields that hold nothing but a proposal."""
    for run, state, usual in (
        (USUAL_RUN, InferenceRunState.FINISHED, True),
        (RECOMPUTE_RUN, InferenceRunState.FINISHED, False),
        (RUNNING_RUN, InferenceRunState.RUNNING, True),
    ):
        files.arrange(
            Module.MODELS,
            "inference_run",
            {"id": run, "state": state, "uses_usual_settings": usual},
        )
    species, kind = SEASON.fields["Species"], SEASON.fields["Observation type"]
    # The silent sequence's observation type holds nothing but the detector's blank, and the blurred
    # sequence's species nothing but the proposal of a model that nobody tested.
    for item, sequence, field in (
        (SILENT_TYPE, SEASON.silent, kind),
        (BLUR_SPECIES, BLUR, species),
    ):
        files.arrange(
            Module.ANNOTATION,
            "field_of_a_sequence",
            {
                "id": item,
                "track": TRACKS[sequence],
                "sequence": sequence,
                "field": field,
                "state": FieldState.OPEN,
            },
        )


def _arrange_proposals(files: ModuleFiles) -> None:
    """Add the proposals of four models, with the runs and fields that they need."""
    _arrange_runs_and_fields(files)
    values = SEASON.values
    tapir, later = values["Mountain tapir"], WHEN + dt.timedelta(hours=1)
    # The identifiers fall as the list goes on, so the genus's two proposals show that the moment
    # decides before the identifier. The classifier's threshold for the tapir is 0.9, the person
    # model's 0.8 and the detector's 0.2.
    entries = [
        Proposed(TAPIR_SPECIES, SEASON.tapir, CLASSIFIER, USUAL_RUN, tapir),
        Proposed(
            TAPIR_BEHAVIOUR, SEASON.tapir, CLASSIFIER, USUAL_RUN, values["Walks"], arrived=False
        ),
        Proposed(TAPIR_NOTES, SEASON.tapir, CLASSIFIER, USUAL_RUN, values["Private note"]),
        Proposed(GENUS_SPECIES, SEASON.genus, CLASSIFIER, USUAL_RUN, tapir),
        Proposed(GENUS_SPECIES, SEASON.genus, CLASSIFIER, USUAL_RUN, values["Tapir"], made=later),
        Proposed(SILENT_SPECIES, SEASON.silent, CLASSIFIER, RECOMPUTE_RUN, tapir),
        Proposed(SILENT_SPECIES, SEASON.silent, CLASSIFIER, RUNNING_RUN, tapir),
        Proposed(SILENT_TYPE, SEASON.silent, DETECTOR, USUAL_RUN, BLANK),
        Proposed(PERSON_TYPE, SEASON.person, PERSON_MODEL, USUAL_RUN, values["Person"], 0.85),
        Proposed(PERSON_SPECIES, SEASON.person, CLASSIFIER, USUAL_RUN, tapir, 0.3),
        Proposed(BLUR_SPECIES, BLUR, UNTESTED, USUAL_RUN, tapir, 0.99),
    ]
    for number, entry in enumerate(entries):
        identifier = uuid.UUID(int=8000 - number)
        files.arrange(
            Module.ANNOTATION,
            "observation",
            {
                "id": identifier,
                "classification_method": ClassificationMethod.MACHINE,
                "classification_timestamp": entry.made,
                "arrived_at": WHEN if entry.arrived else None,
                "sequence": entry.sequence,
                "field_of_a_sequence": entry.item,
            },
        )
        files.arrange(
            Module.ANNOTATION,
            "proposal",
            {
                "id": identifier,
                "proposed_by": entry.model,
                "inference_run": entry.run,
                "classification_probability": entry.probability,
            },
        )
        files.arrange(
            Module.ANNOTATION,
            "observation_values",
            {"observation": identifier, "field_value": entry.value},
        )


def test_the_first_level_gives_what_the_final_fields_took_whatever_else_the_files_hold(
    reading: Reading,
) -> None:
    assert reading.summary(FINAL) == {
        SEASON.tapir: [
            Seen("animal", "Tapirus pinchaque", 2, "Eats", tags=("Wet",)),
            Seen("animal", "Tapirus pinchaque", 2, "Walks", tags=("Wet",)),
        ],
        SEASON.genus: [Seen("animal", "Tapirus")],
        SEASON.person: [Seen("human")],
        BLUR: [Seen("unknown")],
    }


def test_the_second_level_adds_the_fields_that_an_expert_or_a_specialist_answered(
    reading: Reading,
) -> None:
    summary = reading.summary(EXPERTS)

    # The specialist's field takes its value ahead, and the expert's tie stays out. A field that an
    # annotator and an expert both answered takes it too, so the person sequence gains a behaviour.
    # The genus keeps what it had: an annotator's answer is not enough, a flagged expert's gives no
    # vote, and an expert's answer that does not count, no longer stands or has not arrived makes
    # no field answered by an expert. The tapir keeps its Final values beside a stale value ahead.
    assert summary == {
        **reading.summary(FINAL),
        SEASON.person: [Seen("human", behavior="Walks")],
        SEASON.silent: [Seen("animal", "Tapirus pinchaque")],
    }


def test_the_third_level_adds_every_field_that_a_person_answered(reading: Reading) -> None:
    summary = reading.summary(EVERYONE)

    # The annotator's answers take the genus's count and behaviour, and a number ahead of zero is
    # still a number. A lead that nobody answered, an answer that does not stand, count or arrive,
    # and a restricted field take no part.
    assert summary == {
        **reading.summary(FINAL),
        SEASON.genus: [Seen("animal", "Tapirus", 3, "Walks")],
        SEASON.person: [Seen("human", behavior="Walks")],
        SEASON.silent: [Seen("animal", "Tapirus pinchaque", 0)],
    }


@pytest.mark.parametrize("level", [FINAL, EVERYONE, MODELS])
def test_an_animal_that_counts_on_another_track_enters_the_package_once(
    reading: Reading, level: EvidenceLevel
) -> None:
    with closing(open_file(reading.world.files.path(Module.ANNOTATION))) as connection:
        ((genus_track,),) = connection.execute(
            "SELECT id FROM track WHERE sequence = ?", (str(SEASON.genus),)
        ).fetchall()
    before = reading.package(level)

    reading.world.files.arrange(
        Module.ANNOTATION,
        "removal_record",
        {"id": uuid.uuid4(), "removed": uuid.UUID(genus_track), "counts_on": uuid.uuid4()},
    )
    after = reading.package(level)

    # Annotation counts the track's answers on the track that stays, so its own fields give the
    # package no observation (UC-37 main.1, UC-11). The other sequences keep theirs.
    assert [row for row in before.observations if row.sequence == SEASON.genus]
    assert after.observations == tuple(
        row for row in before.observations if row.sequence != SEASON.genus
    )
    # The preview counts no field of the track either, as one that gave no value (UC-11 main.5).
    below = before.left_out.sequences_below_level, after.left_out.sequences_below_level
    # The models' level counts no field that waits for people.
    assert below[1] == below[0] - (level is not MODELS)


def test_the_models_level_gives_the_labels_of_automated_categories_as_a_machine_made_them(
    reading: Reading,
) -> None:
    # The tapir's label is above the classifier's threshold, so it stays classified. The following
    # three sequences go out as unclassified:
    # - The genus is the classifier's latest word, in a category that it did not automate.
    # - The silent sequence holds the detector's blank. A recompute and a run that is still going
    #   do not count.
    # - The blurred sequence holds a proposal of a model that is not in the mapping.
    # The person keeps the person model's label, and the classifier's tapir at 0.3, under its
    # threshold of 0.9, adds no species. A proposal that has not arrived and the proposal of a
    # restricted field give nothing. No proposal covers the quiet sequence, so it stays out.
    unclassified = [Seen("unclassified", method=MACHINE)]
    assert reading.summary(MODELS) == {
        SEASON.tapir: [Seen("animal", "Tapirus pinchaque", method=MACHINE)],
        SEASON.genus: unclassified,
        SEASON.person: [Seen("human", method=MACHINE)],
        SEASON.silent: unclassified,
        BLUR: unclassified,
    }


def test_the_models_level_gives_every_sequence_a_proposal_covers_as_unclassified_without_automation(
    reading: Reading,
) -> None:
    summary = reading.summary(MODELS, NO_AUTOMATION)

    assert {
        sequence: [row.observation_type for row in rows] for sequence, rows in summary.items()
    } == {
        sequence: ["unclassified"]
        for sequence in (SEASON.tapir, SEASON.genus, SEASON.person, SEASON.silent, BLUR)
    }


_COPIED_WHOLE: Final = {
    ("annotation", "field_value"),
    ("annotation", "individual"),
    ("annotation", "observation_field"),
    ("annotation", "species"),
    ("field_register", "camera"),
    ("field_register", "camera_make"),
    ("field_register", "camera_model"),
    ("field_register", "deployment"),
    ("field_register", "station"),
    ("field_register", "survey_deployments"),
    ("models", "inference_run"),
}
"""The tables that a session may copy whole, each by its module.

A season adds at most a few hundred rows to any of them.
"""


def _rows_copied_at_every_level(
    reading: Reading, monkeypatch: pytest.MonkeyPatch
) -> dict[tuple[str, str], int]:
    """Read the season at each level, and give the most rows that a session held of each table."""
    copied: dict[tuple[str, str], int] = {}
    plain_reading = AnalysisFiles.reading

    @contextmanager
    def watched(files: AnalysisFiles) -> Iterator[CopiedTables]:
        with plain_reading(files) as session:
            yield session
            counting = "SELECT database_name, table_name, estimated_size FROM duckdb_tables()"
            for module, table, rows in session.execute(counting).fetchall():
                copied[module, table] = max(rows, copied.get((module, table), 0))

    with monkeypatch.context() as patch:
        patch.setattr(AnalysisFiles, "reading", watched)
        for level in EvidenceLevel:
            reading.package(level)
    return copied


def test_no_level_copies_a_large_table_whole(
    reading: Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = reading.world.files
    stored: dict[tuple[str, str], int] = {}
    for module, table in _rows_copied_at_every_level(reading, monkeypatch):
        # Each table takes one row of another season, which only a copy of the whole table holds.
        files.arrange(Module(module), table, {})
        counting = f"SELECT count(*) FROM {table}"  # noqa: S608  # The file's schema names the table.
        ((rows,),) = files.owner_file(Module(module)).rows(counting)
        stored[module, table] = int(str(rows))

    copied = _rows_copied_at_every_level(reading, monkeypatch)

    whole = {place for place, rows in copied.items() if rows == stored[place]}
    assert whole == _COPIED_WHOLE
