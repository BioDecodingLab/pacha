"""Tests that a rebuilt file equals the live one, and that an update rebuilds only its module.

A module's file is a read model of the record files, so the module rebuilds it by replaying the
records in their arrival order (D-265). Two files that hold the same rows give the same digest,
whatever order their rows reached them in, so a test compares a rebuilt file with the live one,
and the files of two computers (QA-4). An update that changes one module's tables replaces only
that module's tables, and that module then replays the record files (S2 of D-1061).
"""

from collections.abc import Mapping
from contextlib import closing

from pacha.annotation import tables as annotation
from pacha.media import tables as media
from pacha.shared_kernel.files import Module, TablesOutcome
from pacha.shared_kernel.own_lock import open_file
from tests.support.module_files import ModuleFiles

# Invented answers' messages, as two computers would receive them in different orders.
MESSAGES: tuple[Mapping[str, object], ...] = tuple(
    {"id": f"message-{number}", "text": f"note {number}", "sequence": f"sequence-{number % 3}"}
    for number in range(12)
)


def test_a_file_rebuilt_in_another_order_has_the_digest_of_the_live_file(
    module_files: ModuleFiles,
) -> None:
    rebuilt = ModuleFiles(module_files.folder.parent / "rebuilt")
    rebuilt.folder.mkdir()

    module_files.arrange(Module.ANNOTATION, "message", *MESSAGES)
    rebuilt.arrange(Module.ANNOTATION, "message", *reversed(MESSAGES))

    live_digest = module_files.owner_file(Module.ANNOTATION).digest()
    assert rebuilt.owner_file(Module.ANNOTATION).digest() == live_digest


def test_a_file_missing_one_row_has_another_digest(module_files: ModuleFiles) -> None:
    other = ModuleFiles(module_files.folder.parent / "other")
    other.folder.mkdir()

    module_files.arrange(Module.ANNOTATION, "message", *MESSAGES)
    other.arrange(Module.ANNOTATION, "message", *MESSAGES[:-1])

    live_digest = module_files.owner_file(Module.ANNOTATION).digest()
    assert other.owner_file(Module.ANNOTATION).digest() != live_digest


def test_an_update_rebuilds_only_the_module_whose_tables_changed(
    module_files: ModuleFiles,
) -> None:
    module_files.arrange(Module.ANNOTATION, "message", *MESSAGES)
    module_files.arrange(Module.MEDIA, "card", {"id": "card-1", "label": "CARD 7"})
    live_digest = module_files.owner_file(Module.ANNOTATION).digest()
    media_digest = module_files.owner_file(Module.MEDIA).digest()
    # An earlier release left Annotation's file with tables of another version.
    with closing(open_file(module_files.path(Module.ANNOTATION))) as connection:
        connection.execute(f"PRAGMA user_version = {annotation.TABLES.version + 1}")
        connection.commit()

    with annotation.open_own_file(module_files.folder) as own:
        outcome = own.outcome
        emptied = own.connection.execute("SELECT count(*) FROM message").fetchone()
    with media.open_own_file(module_files.folder) as own_media:
        media_outcome = own_media.outcome
    module_files.arrange(Module.ANNOTATION, "message", *reversed(MESSAGES))

    assert (outcome, outcome.needs_replay, emptied) == (TablesOutcome.REPLACED, True, (0,))
    assert module_files.owner_file(Module.ANNOTATION).digest() == live_digest
    assert (media_outcome, module_files.owner_file(Module.MEDIA).digest()) == (
        TablesOutcome.CURRENT,
        media_digest,
    )
