"""Media's decoder behind Annotation's port of photo files, which the composition root plugs in.

Annotation may not import Media, so this adapter joins them (C14 of D-1066).
"""

from pathlib import Path

from pacha.media.local_copy import opens_as_image


class DecodedPhotoFiles:
    """Reads a given photo's file and decodes it with the decoders of the kept copy (UC-49)."""

    def opens_as_image(self, file: str) -> bool:
        """Tell whether the file exists and holds an image that PACHA can read.

        Args:
            file: The file as the expert gave it.

        Returns:
            False for a missing, unreadable, damaged or cut file, and for another kind of file.
        """
        try:
            content = Path(file).read_bytes()
        # A path that holds a NUL character raises ValueError, and it names no file either.
        except (OSError, ValueError):
            return False
        return opens_as_image(content)
