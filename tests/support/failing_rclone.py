"""An rclone that does not start, as an antivirus or a broken file of sign-ins leaves it.

The core reaches the organisation's folder through the rclone that PACHA carries (D-263). A test
of the running core gives it one of these programs in its place.
"""

import stat
import sys
from pathlib import Path


def failing_rclone(folder: Path, failure: str, token: str) -> Path:
    """Arrange a bundled rclone that an antivirus removed or blocked, or one that ends at once.

    The program of «blocked» and «ends» writes a token on its log, as an rclone that fails to
    read its file of sign-ins could; only «ends» may run.

    Args:
        folder: The test's folder, which gets the program's own folder.
        failure: «removed», «blocked» or «ends».
        token: The invented token that the program writes on its log.

    Returns:
        The program's path, where no file lies when it was removed.
    """
    program = folder / "bundled" / "rclone"
    program.parent.mkdir()
    if failure == "removed":
        return program
    lines = ("import sys", f"sys.stderr.write({token!r} + '\\n')", "sys.exit(3)")
    program.write_text("\n".join((f"#!{sys.executable}", *lines)) + "\n", encoding="utf-8")
    if failure == "ends":
        program.chmod(program.stat().st_mode | stat.S_IXUSR)
    return program
