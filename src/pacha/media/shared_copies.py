"""The shared copy of a photo that carries GPS coordinates: the same photo without its tags.

The original of such a photo goes only to the coordinators' folder, and the shared folder gets a
copy written without the tags, so no shared file holds the camera's exact place (QA-0, D-355).
The import keeps the fingerprint of that copy with the medium (D-881), and the upload writes the
same bytes, because both call ``shared_copy_of``.

A JPEG loses no pixel: the copy drops the segments that hold tags and keeps every other byte.
Another format has no shared copy yet, so its medium keeps no fingerprint of one and the upload
of its original waits for a rule of its own.
"""

import hashlib

from pacha.shared_kernel.jpeg import without_tag_segments
from pacha.shared_kernel.values import Fingerprint


def shared_copy_of(content: bytes) -> bytes | None:
    """Write a photo without its tags.

    Args:
        content: The photo's bytes as the camera wrote them.

    Returns:
        The photo's bytes without the segments that hold tags, or None when the format has no
        shared copy yet or the file is not a well-formed JPEG.
    """
    return without_tag_segments(content)


def shared_copy_fingerprint(content: bytes) -> Fingerprint | None:
    """Compute the fingerprint of a photo's shared copy: the SHA-256 of its bytes (D-584).

    Args:
        content: The photo's bytes as the camera wrote them.

    Returns:
        The fingerprint, or None when the photo has no shared copy.
    """
    copy = shared_copy_of(content)
    return None if copy is None else Fingerprint(hashlib.sha256(copy).hexdigest())
