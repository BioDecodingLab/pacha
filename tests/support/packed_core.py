"""The rule that finds a GPL library among the packed core's files by its name (TC-2).

The test of the packed core runs only inside ``scripts/installer.sh``. The rule sits here, so that
the checks of every pull request test it on file names.
"""

import re
from typing import Final

# Windows names a library without the prefix «lib», as in postproc-58.dll. A letter right after the
# library's name makes another name of it, such as postprocess, a module of chardet under the 0BSD
# licence. Any other sign after the name keeps the file a library's: a dot, a hyphen, or the
# underscore of libx265_main10.so, the build of x265 for ten bits.
_GPL_LIBRARY: Final = re.compile(r"(lib)?(x264|x265|postproc)(?![a-z])")


def names_gpl_library(file_name: str) -> bool:
    """Tell whether a file's name is one of x264, x265 or FFmpeg's libpostproc.

    The three libraries are under the GPL, so no part of the packed core may carry them (TC-2).

    Args:
        file_name: The file's name without its folder, such as ``libx264.so.164``.

    Returns:
        True for a library's name on Linux, Windows or macOS, whatever its version. False for a
        name that only begins with the same letters, such as ``postprocess.cp312-win_amd64.pyd``.
    """
    return _GPL_LIBRARY.match(file_name) is not None
