# The part of pi-heif that PACHA uses, since pi-heif ships no type information (D-1063). pi-heif
# is the decoder-only build of pillow-heif: Media reads HEIC photos with it, and the models worker
# lets Pillow open them (D-1048). A name that the code starts to use joins this stub first.

from typing import IO, Any

# An opened HEIF or HEIC file, whose image is decoded on the first read of `data`.
class HeifFile:
    # The file's metadata, such as its EXIF block under «exif».
    @property
    def info(self) -> dict[str, Any]: ...
    # The decoded pixels of the file's primary image.
    @property
    def data(self) -> bytes: ...

def open_heif(
    fp: IO[bytes], convert_hdr_to_8bit: bool = True, bgr_mode: bool = False
) -> HeifFile: ...

# Teaches Pillow's Image.open to read HEIF and HEIC files.
def register_heif_opener() -> None: ...
