"""Tests that a module reads another module's file through the views and can never write it.

Each module writes only its own file, and every other module reads it through the shared
kernel's views, opened read-only, so SQLite itself refuses a write through a view (D-1057,
D-1038). Publication and analysis reads several files at once with DuckDB, also read-only
(D-1050).
"""

import sqlite3
import sys
from pathlib import Path

import duckdb
import pytest

from pacha.annotation.tables import open_own_file as open_annotation
from pacha.shared_kernel import views
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.views import AnalysisFiles, OwnerFile, ReadOnlyView, SurveyView
from tests.support.module_files import ModuleFiles


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO card (id, label) VALUES ('card-2', 'CARD 9')",
        "UPDATE card SET label = 'CARD 0'",
        "DELETE FROM card",
        "DROP TABLE card",
        "CREATE TABLE stolen (a)",
    ],
)
def test_a_second_module_cannot_write_a_file_it_opened_through_a_view(
    module_files: ModuleFiles, statement: str
) -> None:
    module_files.arrange(Module.MEDIA, "card", {"id": "card-1", "label": "CARD 7"})
    media_file = module_files.owner_file(Module.MEDIA)
    before = media_file.digest()

    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        media_file.rows(statement)

    assert media_file.digest() == before
    assert media_file.rows("SELECT id, label FROM card") == [("card-1", "CARD 7")]


def test_a_view_reads_what_the_owner_committed_while_the_owner_keeps_writing(
    module_files: ModuleFiles,
) -> None:
    module_files.arrange(Module.ANNOTATION, "message", {"id": "m1", "text": "a first note"})
    annotation_file = module_files.owner_file(Module.ANNOTATION)

    with open_annotation(module_files.folder) as own:
        own.connection.execute("UPDATE message SET text = 'an edited note'")
        while_writing = annotation_file.rows("SELECT text FROM message")
        own.connection.commit()
        after_commit = annotation_file.rows("SELECT text FROM message")

    assert (while_writing, after_commit) == ([("a first note",)], [("an edited note",)])


def test_every_view_is_built_on_its_owner_file(module_files: ModuleFiles) -> None:
    helpers = {OwnerFile, ReadOnlyView, AnalysisFiles}
    view_classes = [
        member
        for member in vars(views).values()
        if isinstance(member, type)
        and member.__module__ == views.__name__
        and not issubclass(member, FrozenModel)
        and member not in helpers
    ]

    built = SurveyView(module_files.owner_file(Module.FIELD_REGISTER))

    assert len(view_classes) == 46
    assert all(issubclass(view, ReadOnlyView) for view in view_classes)
    assert isinstance(built, ReadOnlyView)


@pytest.mark.parametrize(
    "name",
    [
        "data #%",
        pytest.param(
            "data ?#%",
            marks=pytest.mark.skipif(
                sys.platform == "win32", reason="Windows refuses a «?» in a folder's name"
            ),
        ),
    ],
)
def test_a_view_reads_a_path_with_characters_that_a_uri_escapes(tmp_path: Path, name: str) -> None:
    folder = tmp_path / name
    folder.mkdir()
    ModuleFiles(folder).arrange(Module.MEDIA, "card", {"id": "card-1"})

    assert OwnerFile.of(folder, Module.MEDIA).rows("SELECT id FROM card") == [("card-1",)]


def test_publication_joins_two_modules_files_with_duckdb_and_cannot_write_them(
    module_files: ModuleFiles, duckdb_extensions: Path
) -> None:
    module_files.arrange(Module.FIELD_REGISTER, "deployment", {"id": "dep-1", "code": "ST-01"})
    module_files.arrange(Module.MEDIA, "card", {"id": "card-1", "deployment": "dep-1"})
    files = AnalysisFiles(
        module_files.folder, [Module.FIELD_REGISTER, Module.MEDIA], duckdb_extensions
    )
    before = module_files.owner_file(Module.MEDIA).digest()

    rows = files.rows(
        "SELECT card.id, deployment.code FROM media.card "
        "JOIN field_register.deployment ON deployment.id = card.deployment"
    )
    with pytest.raises(duckdb.Error, match="read-only"):
        files.rows("DELETE FROM media.card")

    assert rows == [("card-1", "ST-01")]
    assert module_files.owner_file(Module.MEDIA).digest() == before


def test_analysis_files_name_one_module_at_least(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="one module at least"):
        AnalysisFiles(tmp_path, [], tmp_path)
