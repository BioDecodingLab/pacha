"""A record file in a format that a later version of PACHA writes, for the tests of UC-10 E6.

Version 1.1 writes a second format of the record file, and version 1.0 reads only the first. The
format sits in the signed first line, so the same records go into a new file that the same key
signs again (D-1092). Nothing here changes a record's line.
"""

from pacha.shared_kernel.record_files import FirstLine, RecordSigner, write_record_file
from pacha.shared_kernel.records import LINE_END
from tests.support.exchange_world import HalfWritingStore


def in_format(content: bytes, signer: RecordSigner, number: int) -> bytes:
    """Write a record file again with another format number in its first line.

    Args:
        content: The file's bytes, as the outbox wrote them.
        signer: The key that signed the file, which signs the new one.
        number: The format number of the new file.

    Returns:
        The new file's bytes, with the same records and a fresh signature.
    """
    *lines, _last, _end = content.split(LINE_END)
    first = FirstLine.model_validate_json(lines.pop(0))
    written = write_record_file(first.model_copy(update={"format": number}), lines, signer)
    return written.content


def rewrite_the_only_file(store: HalfWritingStore, signer: RecordSigner, number: int) -> None:
    """Put the same records in a file of another format, in place of the store's one file.

    Args:
        store: The cloud store, which holds exactly one record file.
        signer: The key that signed that file.
        number: The format number of the new file.
    """
    ((path, content),) = store.files.items()
    store.files[path] = in_format(content, signer, number)
