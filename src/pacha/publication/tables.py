"""The tables of the SQLite file that only Publication and analysis writes (D-1057).

The file holds one table per entity class of the module's class diagrams, a column per
attribute, and each link as the diagrams' notes say; the rules are those of
tools/module_tables/rules.py. tools/module_tables writes this file from the class
diagrams, so a change goes into the design, and the command runs again.
"""

# pylint: disable=duplicate-code  # One generator writes the tables of every module.
# pylint: disable=too-many-lines  # The generator writes every table of the module here.

from pathlib import Path
from typing import Final

from pacha.shared_kernel.files import Module, OwnFile, Tables, own_file_path
from pacha.shared_kernel.own_lock import open_file

TABLES: Final = Tables(
    module=Module.PUBLICATION,
    statements=(
        (
            'CREATE TABLE "licence_record" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the LicenceRecord\n'
            '  "default_data_licence" TEXT, -- Optional[str]\n'
            '  "default_media_licence" TEXT -- Optional[str]\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "named_view" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the NamedView\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "filters" TEXT NOT NULL, -- AnalysisFilters\n'
            '  "person" TEXT NOT NULL -- PersonId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "published_package" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the PublishedPackage\n'
            '  "version_number" TEXT NOT NULL, -- str\n'
            '  "title" TEXT NOT NULL, -- str\n'
            '  "sampling_design" TEXT NOT NULL, -- SamplingDesign\n'
            '  "surveys" TEXT NOT NULL, -- frozenset[SurveyId]\n'
            '  "observation_tags" TEXT NOT NULL, -- frozenset[ObservationFieldId]\n'
            '  "new_version_of" TEXT -- A176: PublishedPackage\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "release_record" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ReleaseRecord\n'
            '  "consensus_rule_version" INTEGER NOT NULL, -- RuleVersionNumber\n'
            '  "record_files_read" TEXT NOT NULL -- list[str]\n'
            ") STRICT"
        ),
        (
            'CREATE INDEX "published_package_by_new_version_of"\n'
            '  ON "published_package" ("new_version_of")'
        ),
        (
            'CREATE TABLE "subscriber_checkpoint" (\n'
            '  "subscriber" TEXT NOT NULL PRIMARY KEY, -- the module whose subscriber keeps it\n'
            '  "stamp" TEXT NOT NULL, -- DateTime: the later notary stamp of the file\n'
            '  "record" TEXT NOT NULL, -- RecordId\n'
            '  "arrived" INTEGER NOT NULL -- int: the records arrived up to this key\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "subscriber_reactions" (\n'
            '  "subscriber" TEXT NOT NULL PRIMARY KEY, -- the module whose subscriber keeps it\n'
            '  "declaration" TEXT NOT NULL -- JSON: the handler of each type, and REBUILT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "subscriber_waiting" (\n'
            "  -- Fingerprint: the line of a waiting record that a handler applied\n"
            '  "line" TEXT NOT NULL PRIMARY KEY\n'
            ") STRICT"
        ),
    ),
)


def open_own_file(folder: Path) -> OwnFile:
    """Open the module's own file for writing, in WAL mode, with its tables current.

    Args:
        folder: PACHA's data folder, which holds one file per module.

    Returns:
        The file, which a with block closes. Its outcome tells the module's subscriber whether
        to replay the record files (S2 of D-1061).
    """
    return OwnFile.prepare(open_file(own_file_path(folder, TABLES.module)), TABLES)
