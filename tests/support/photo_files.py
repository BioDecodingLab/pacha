"""A stand-in for Annotation's port of photo files, which the integration tests replace."""


class FakePhotoFiles:
    """Opens every file, since the worlds of most tests give photos that no file holds."""

    def opens_as_image(self, file: str) -> bool:
        """Say that the file holds an image.

        Args:
            file: The file as the expert gave it.

        Returns:
            True.
        """
        del file
        return True
